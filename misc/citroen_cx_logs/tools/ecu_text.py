"""Read the rusEFI console text buffer over USB (no pyserial needed), e.g. the boot messages
"Reset Cause: ...", "Power cycle count", "Last error type ..." that the ECU prints at every boot.

Usage: close TunerStudio first (it holds the port), then
    python3 tools/ecu_text.py [port] [--cmd "console command"]   one read
    python3 tools/ecu_text.py --watch [--all]                   keep reading until Ctrl-C
--watch polls the buffer every 0.25 s and reopens the port after the ECU reboots (USB drops and
comes back), so a start attempt shows the last messages before the reset and the boot messages
after it. --all also prints the version/pin lines the ECU adds to every read.
Default port: the rusEFI entry in /dev/serial/by-id, else /dev/ttyACM0. Output is also appended to
DataLogs/ecu_text_<date>.txt.

Protocol (firmware/console/binary/tunerstudio.cpp): request = u16 size BE + payload + CRC32 BE;
response = u16 size BE + status byte + data + CRC32 BE. 'S' = signature, 'G' = text buffer,
'E' + text = run a console command. Text is `key`value` pairs; console lines have key "msg".
"""
import glob
import os
import select
import struct
import sys
import termios
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "..", "DataLogs", f"ecu_text_{time.strftime('%Y-%m-%d')}.txt")
NOISE = {"rusEfiVersion", "outpin"}          # printed by the ECU on every text read


def find_port(args):
    if args:
        return args[0]
    ports = sorted(glob.glob("/dev/serial/by-id/*rusEFI*"))
    return ports[0] if ports else "/dev/ttyACM0"


def open_port(path):
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
    a = termios.tcgetattr(fd)
    a[0] = 0; a[1] = 0; a[3] = 0                      # raw: no input/output/local processing
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    a[4] = a[5] = termios.B115200
    a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, a)
    termios.tcflush(fd, termios.TCIOFLUSH)
    return fd


def read_exact(fd, n, timeout=2.0):
    buf, end = b"", time.time() + timeout
    while len(buf) < n:
        r, _, _ = select.select([fd], [], [], max(0.0, end - time.time()))
        if not r:
            raise TimeoutError(f"got {len(buf)} of {n} bytes")
        chunk = os.read(fd, n - len(buf))
        if not chunk:
            raise OSError("port closed")
        buf += chunk
    return buf


def request(fd, payload):
    os.write(fd, struct.pack(">H", len(payload)) + payload + struct.pack(">I", zlib.crc32(payload)))
    size = struct.unpack(">H", read_exact(fd, 2))[0]
    body = read_exact(fd, size)
    crc = struct.unpack(">I", read_exact(fd, 4))[0]
    if crc != zlib.crc32(body):
        raise IOError("bad CRC in response")
    if body[0] != 0:
        raise IOError(f"ECU answered status {body[0]}")
    return body[1:]


def lines(text, show_all):
    parts = text.split("`")
    for key, value in zip(parts[0::2], parts[1::2]):
        if show_all or key not in NOISE:
            yield value if key == "msg" else f"{key}: {value}"


def emit(line, out):
    stamped = f"{time.strftime('%H:%M:%S')} {line}"
    print(stamped, flush=True)
    out.write(stamped + "\n"); out.flush()


def busy_hint(e, out):
    if e.errno == 16:
        emit("port busy: close TunerStudio (or the rusEFI console) first", out)
    else:
        emit(f"cannot open port: {e}", out)


def once(args, cmd, show_all, out):
    port = find_port(args)
    try:
        fd = open_port(port)
    except OSError as e:
        busy_hint(e, out); return
    try:
        emit(f"--- {port}", out)
        emit("signature: " + request(fd, b"S").decode("latin-1").rstrip("\0"), out)
        if cmd:
            request(fd, b"E" + cmd.encode())
            time.sleep(0.3)
        for _ in range(3):
            for line in lines(request(fd, b"G").decode("latin-1"), show_all):
                emit(line, out)
            time.sleep(0.2)
    finally:
        os.close(fd)


def watch(args, show_all, out):
    fd, lost = None, False
    emit("--- watching; start the engine, Ctrl-C to stop", out)
    while True:
        if fd is None:
            try:
                fd = open_port(find_port(args))
                emit(f"=== connected: {request(fd, b'S').decode('latin-1').rstrip(chr(0))}", out)
                lost = False
            except OSError as e:
                if e.errno == 16 and not lost:
                    busy_hint(e, out)
                if fd is not None:
                    os.close(fd); fd = None
                lost = True
                time.sleep(0.2)
                continue
            except (TimeoutError, IOError):
                os.close(fd); fd = None
                time.sleep(0.2)
                continue
        try:
            for line in lines(request(fd, b"G").decode("latin-1"), show_all):
                emit(line, out)
        except (OSError, TimeoutError, IOError) as e:
            emit(f"=== connection lost ({e}) - ECU reboot or unplug; reconnecting", out)
            try:
                os.close(fd)
            except OSError:
                pass
            fd, lost = None, True
        time.sleep(0.25)


def main():
    args = sys.argv[1:]
    cmd = None
    if "--cmd" in args:
        i = args.index("--cmd"); cmd = args[i + 1]; del args[i:i + 2]
    show_all = "--all" in args
    mode_watch = "--watch" in args
    args = [a for a in args if a not in ("--all", "--watch")]
    with open(LOG, "a", encoding="utf-8") as out:
        try:
            watch(args, show_all, out) if mode_watch else once(args, cmd, show_all, out)
        except KeyboardInterrupt:
            emit("--- stopped", out)
    print(f"(saved in {os.path.normpath(LOG)})")


if __name__ == "__main__":
    main()
