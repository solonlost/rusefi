# Citroen CX 2.5 (M25), uaEFI Pro: SD trigger logs, 13 Nov 2026

Real-engine trigger logs (`.teeth`) and crash reports from the ECU's SD card. Hardware and software:
- Spare unit 1, UID 1B0038.
- Firmware: branch `cx-p1-isr-hardening`, build of 10 Nov 2026, signature `rusEFI cx-p1-isr-hardening.2026.11.10.uaefi_pro.2239111524`, commit `a69f6c0f2a`.
- Tune: "firststart":
  - trigger 145P1 (type 99), trigger angle 441;
  - fixed timing 10°, wasted spark (two-wire), sequential injection;
  - dwell 2.5 ms × voltage correction (2.9 ms at 12 V), cranking dwell 3.5 ms.

## Format

CSV, as rusEFI writes it with "SD logger mode" = Trigger and format CSV:

`Time[s], Primary, Cam 1, Cam 2, Cam 3, Cam 4, Sync, TDC, Coils, Injectors, ACR, VBatt, ET`

- **Time:** seconds since boot, microsecond resolution (scheduler timer).
- **One line per event:** each trigger edge or coil/injector switch writes a line with all current levels.
- **Columns on this engine:**
  - **Primary:** 145-tooth ring gear, VR into the MAX9924 (C17).
  - **Cam 1:** cam Hall, one pulse per 720° (C5).
  - **Cam 2:** flywheel stud, the "+1" tooth once per revolution, VR into the discrete VR1 input (C18). The 145P1 decoder's second trigger channel, shown as Cam 2 by this firmware.
  - **Coils / Injectors:** bit masks (bit 0 = coil/injector 1).
  - **VBatt, ET:** battery voltage and coolant temperature, sampled when a buffer is written, not per line.
- **Line endings:** CRLF, kept as written (see `.gitattributes`).

A reader that prints revolutions, the stud position between ring teeth, the cam angle and coil timing lives in the project's tools (`teeth_read.py`, not part of this repository).

## Files

| File | What it is |
|---|---|
| `re_24.teeth` | **The one complete start attempt** (7 s, 2344 ring teeth, 15 stud and 7 cam pulses, 26 sparks, 28 injections). Cranking at about 160 rpm (124–212 within a revolution), firing from 3.6 s, run-up to 650 rpm by 4.6 s, then down to a stop. Recorded with the stud VR wires in the earlier polarity: the stud reads about 9.5° late (gap position 0.11–0.16 instead of about 0.35), which gave intake backfires. Coil charge time shows the dwell fault of this build during the run-up (0.8–2.8 ms against 2.9 ms). The unit tests replay this file (`unit_tests/tests/trigger/resources/citroen-cx-re24.teeth`). |
| `re_16.teeth`, `re_20.teeth`, `re_39.teeth`, `re_40.teeth` | Ignition on, engine standing. Only "phantom" ring-gear edge pairs (low, then high 2–3 µs later) at 4.087 s and every 2.45 s after. |
| `re_35.teeth`, `re_38.teeth`, `re_44.teeth` | Ignition on, engine standing: a burst of 6–8 ring edges about 1.21–1.28 s after boot (origin not established), then the 4.087 s phantom pair. |
| `re_42.teeth`, `re_45.teeth` | As above, but VBatt reads 0.00 V (12 V absent, ECU on USB power). The phantom pairs still come (4.088 s and 5.248 s; 6.537 s and 8.984 s). |
| `crash_reports/*_fail_*.txt` | The ECU's crash reports from the same day (see below). |

## The phantom edge pairs

They are real edges on the ring-gear input, made when the fuel pump output switches off; the firmware then keeps them coming:
- The tune primes the pump for 4.0 s after key-on. When priming ends, the pump output switches off and a 2–3 µs glitch shows on the ring-gear input.
- For this trigger, "engine moved recently" lasts 60 / `RPM_LOW_THRESHOLD` = 60 / 25 = 2.4 s, so each glitch switches the pump on again. Its switch-off 2.4 s later (in the 50 ms slow loop) makes the next one.
- TunerStudio logs of the same car show one phantom ring rise, then the pump switching on one sample later, every 2.45 s.
- `re_42` and `re_45` show the glitch with 12 V absent. The coupling is therefore from the output switching itself, not from the pump motor or relay current.

## Crash reports (`crash_reports/`)

All the ECU reboots on 13 Nov came about 18–19 µs after the coils of cylinders 1 and 4 fired. Every report carries the firmware's "last ignition event" record:

| Report | Fault | Last ignition event |
|---|---|---|
| `00001_fail_HardFault.txt` | HardFault, pc 0xecbb76ec | coils 1+4 off, 18 µs before the fault |
| `00003_fail_HardFault.txt` | HardFault, pc 0x55555554 (stack fill pattern), r0–r3 = 0 | coils 1+4 off, 18 µs before |
| `00005_fail_HardFault.txt` | BusFault at 0x48271030, pc 0x00246aa0 (`shaft_callback`: reading the trigger pin's GPIO register through a port address that is not a GPIO port; the firmware writes that pointer only at start-up) | coils 1+4 off, 19 µs before |
| `00007_fail_HardFault.txt` | HardFault, pc 0x00f0e36c, xpsr 0. SP was 0x20024330, inside the EXTI edge queue (0x20024328 in this build), and the "pc" is one of the queued trigger timestamps (4 MHz timer; they step alternately by about 0x555 and 0x672 ticks, the ring gear's rising and falling edges, so one tooth is about 3015 ticks = 754 µs: the engine was at about 550 rpm, not cranking). No firmware code moves SP there. | coils 1+4 off, 19 µs before |
| `00001_fail_none.txt`, `00007_fail_none.txt`, `00009_fail_none.txt` | No error recorded (watchdog or power reset) | |

Why these look electrical rather than a code path:
- The processor state is different every time.
- The timing relative to the spark is the same every time.
- The same scheduler-interrupt return path ends at nearly the same garbage address on two ECUs and two firmware builds: 0xecb864ec on 30 Oct (original ECU, 16 Oct build) and 0xecbb76ec here, with identical r0–r3 and lr.

Reading the dumps:
- The stack words under "SP" are copied upward from SP, but this build labels them downward (`sp - 4i`); later builds print `sp + 4i`.
- The matching ELF is not included. It can be rebuilt from commit `a69f6c0f2a` (board `uaefi_pro`).
