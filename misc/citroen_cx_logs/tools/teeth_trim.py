"""Copy a .teeth trigger log off the SD card, keeping only its real content.

The firmware reserves 32 MB for every log file. A file that was still open at a reset keeps that
size (13 Nov 2026 builds, once the first sync has run): the CSV log, followed by whatever was on
the card before. This copies the CSV part and stops reading at the first line that is not a log
row (or whose time jumps back by more than a second: an older log's rows left in the reserved space).

Usage: python3 tools/teeth_trim.py --copy <file on the card> <local file>
       python3 tools/teeth_trim.py <local file> [...]          trim copies made earlier, in place
"""
import os
import re
import sys

ROW = re.compile(rb"^\d+\.\d+(, *-?\d+(\.\d+)?){12}\r?\n$")


def content(path):
    """Yield the lines that belong to the log."""
    last_t = None
    with open(path, "rb") as f:
        for n, line in enumerate(f):
            if n == 0 and line.startswith(b"Time[s]") and line.endswith(b"\n"):
                yield line; continue
            if not ROW.match(line):
                return
            t = float(line.split(b",", 1)[0])
            if last_t is not None and t < last_t - 1.0:
                return
            last_t = t
            yield line


def copy(src, dst):
    with open(dst, "wb") as out:
        for line in content(src):
            out.write(line)
    st = os.stat(src)
    os.utime(dst, (st.st_atime, st.st_mtime))
    return os.path.getsize(dst)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "--copy":
        copy(a[1], a[2])
    elif a and a[0] != "--copy":
        for p in a:
            keep = sum(len(line) for line in content(p)); size = os.path.getsize(p)
            if keep < size:
                os.truncate(p, keep); print(f"{os.path.basename(p)}: trimmed {size} -> {keep} bytes")
    else:
        sys.exit(__doc__)
