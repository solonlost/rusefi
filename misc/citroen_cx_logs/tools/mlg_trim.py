"""Copy only the real content of an SD-card .mlg log: the header and the run of valid records.
The ECU preallocates 32 MB per log file; after the last record the file holds whatever was on
those sectors before. A record block is: type 0, counter (+1 each block), 2-byte time, the data,
a checksum byte (sum of the data bytes). A marker block is type 1 with 50 bytes of text.
Usage: python3 tools/mlg_trim.py <card file> <output file>      prints what it kept
"""
import struct
import sys


def trim(src, dst):
    with open(src, "rb") as f:
        head = f.read(24)
        if head[:5] != b"MLVLG":
            return None
        _magic, _ver, _ts, _info, dbeg, rlen, nf = struct.unpack(">6sHIIIHH", head)
        rest = f.read(dbeg - 24)
        if len(rest) != dbeg - 24:
            return None
        out = open(dst, "wb"); out.write(head + rest)
        n, last = 0, None
        while True:
            b = f.read(1)
            if not b:
                break
            if b[0] == 0:
                blk = f.read(rlen + 4)
                if len(blk) != rlen + 4:
                    break
                counter, data, chk = blk[0], blk[3:3 + rlen], blk[-1]
                if (sum(data) & 0xFF) != chk or (last is not None and counter != (last + 1) & 0xFF):
                    break
                last = counter; out.write(b + blk); n += 1
            elif b[0] == 1:
                blk = f.read(53)
                if len(blk) != 53:
                    break
                out.write(b + blk)
            else:
                break
        out.close()
        return n, rlen


if __name__ == "__main__":
    r = trim(sys.argv[1], sys.argv[2])
    print("no valid log header" if r is None else "%d records kept (record length %d)" % r)
