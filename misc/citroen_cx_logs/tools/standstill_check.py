"""Do trigger edges appear with the engine standing? Checks the fuel-pump-to-ring-gear pick-up.

Before 16 Nov the fuel pump output switching off put a 3 us pulse pair on the ring-gear input:
first at 4.087 s after boot (end of the 4 s prime), then every 2.45 s, because each phantom edge
restarted the pump. With that gone, the ring edge counters stay at 0 after a boot with the engine
standing, and the pump stays off once its prime is over.

Usage: python3 tools/standstill_check.py [port] [seconds, default 12]
  TunerStudio and the rusEFI console must be closed. Switch the ignition on (a fresh ECU boot),
  leave the engine standing, then run it. Reads only; changes nothing on the ECU.

Output channel offsets are those of the 13 Nov 2026 builds (settings hash 2239111524).
"""
import struct
import sys
import time

import ecu_text

OFF_RPM, OFF_VBATT, OFF_SECONDS = 4, 40, 92          # U16, U16 x 0.001 V, U32
OFF_FALL, OFF_RISE, OFF_STUD_RISE = 392, 396, 404    # U32 edge counters: ring fall, ring rise, stud
OFF_PUMP_BITS, PUMP_BIT = 1336, 2                    # isFuelPumpOn
SPAN = OFF_PUMP_BITS + 4


def sample(fd):
    d = ecu_text.request(fd, b"O" + struct.pack("<HH", 0, SPAN))
    u16 = lambda o: struct.unpack_from("<H", d, o)[0]
    u32 = lambda o: struct.unpack_from("<I", d, o)[0]
    return dict(rpm=u16(OFF_RPM), vbatt=u16(OFF_VBATT) / 1000.0, up=u32(OFF_SECONDS), fall=u32(OFF_FALL),
                rise=u32(OFF_RISE), stud=u32(OFF_STUD_RISE), pump=(u32(OFF_PUMP_BITS) >> PUMP_BIT) & 1)


def main():
    args = [a for a in sys.argv[1:]]
    secs = float(args.pop()) if args and args[-1].replace(".", "").isdigit() else 12.0
    port = ecu_text.find_port(args)
    fd = ecu_text.open_port(port)
    sig = ecu_text.request(fd, b"S").decode(errors="replace")
    print(port, "|", sig)
    if "2239111524" not in sig:
        print("WARNING: not a 13 Nov build; the output channel offsets may differ")
    first = last = sample(fd)
    print(f"uptime {first['up']} s, VBatt {first['vbatt']:.2f} V, rpm {first['rpm']}, pump {'on' if first['pump'] else 'off'}, "
          f"ring edges since boot: {first['rise']} rise / {first['fall']} fall, stud {first['stud']}")
    t0, pump_changes, moved = time.time(), 0, False
    while time.time() - t0 < secs:
        time.sleep(0.05)
        s = sample(fd)
        if s["up"] < last["up"]:
            print(f"  +{time.time() - t0:5.2f} s  ECU restarted"); first = s
        if (s["rise"], s["fall"], s["stud"], s["pump"]) != (last["rise"], last["fall"], last["stud"], last["pump"]):
            pump_changes += s["pump"] != last["pump"]
            print(f"  +{time.time() - t0:5.2f} s  uptime {s['up']:3d} s  ring {s['rise']}/{s['fall']}  stud {s['stud']}  "
                  f"pump {'on' if s['pump'] else 'off'}  rpm {s['rpm']}")
        moved = moved or s["rpm"] > 0
        last = s
    print()
    if moved:
        print("The engine turned during the check: the counters prove nothing. Repeat with the engine standing.")
    elif last["rise"] == 0 and last["fall"] == 0 and not last["pump"] and last["up"] >= 6:
        print(f"CLEAN: no ring edge since boot ({last['up']} s ago) and the pump is off after its prime.")
    elif last["rise"] == 0 and last["fall"] == 0:
        print(f"No ring edge since boot, but uptime is {last['up']} s and the pump is {'on' if last['pump'] else 'off'}: "
              "wait until the 4 s prime is over and run it again.")
    else:
        print(f"PICK-UP STILL THERE: {last['rise']} rising / {last['fall']} falling ring edges with the engine standing, "
              f"{last['rise'] - first['rise']} of them during this check, pump switched {pump_changes} times.")


if __name__ == "__main__":
    main()
