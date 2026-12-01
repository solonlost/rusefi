"""Read a TunerStudio .mlg datalog (all fields).
Usage: python3 mlg_read.py <log.mlg> [out.pkl]   (prints a summary of the key channels)
The pickle holds (data dict name -> numpy array, [(field, units)], markers).
Useful channels: triggerPrimaryRise, triggerSecondaryRise, vvtEventRiseCounter 1, sync: We have sync,
sync: We Know Engine Phase, RPM, CX: * channels, rawClt, rawIat, rawTps1Primary, MAP, VBatt, Warning code 1..8.
"""
import pickle
import struct
import sys

import numpy as np

SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 8, 7: 4, 10: 1, 11: 2, 12: 4}
FMT = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'q', 7: 'f', 10: 'B', 11: 'H', 12: 'I'}
KEY = ['RPM', 'triggerPrimaryRise', 'triggerSecondaryRise', 'vvtEventRiseCounter 1', 'sync: We have sync',
       'sync: We Know Engine Phase', 'CX: ring teeth per sync', 'CX: cam angle after tooth 0',
       'CX: flywheel phase in ring gap', 'CX: count corrections', 'rawClt', 'rawIat', 'rawTps1Primary',
       'TPS', 'MAP', 'VBatt', 'Fuel: Cut Code', 'Ign: Cut Code']


def parse(path):
    b = open(path, 'rb').read()
    _magic, _ver, _ts, _info, dbeg, rlen, nf = struct.unpack('>6sHIIIHH', b[:24])
    fields, off, pos = [], 24, 0
    for _ in range(nf):
        typ = b[off]
        name = b[off + 1:off + 35].split(b'\0')[0].decode('latin-1')
        units = b[off + 35:off + 45].split(b'\0')[0].decode('latin-1')
        scale, transform = struct.unpack('>ff', b[off + 46:off + 54])
        fields.append((name, typ, scale, transform, units)); pos += SZ[typ]; off += 89
    assert pos == rlen, (pos, rlen)
    fmt = '>' + ''.join(FMT[f[1]] for f in fields)
    recs, marks, p = [], [], dbeg
    while p + 4 + rlen <= len(b):
        if b[p] == 0:
            recs.append(struct.unpack_from(fmt, b, p + 4)); p += 4 + rlen + 1
        elif b[p] == 1:
            marks.append(b[p + 4:p + 54].split(b'\0')[0].decode('latin-1')); p += 4 + 50
        else:
            raise ValueError(f"bad block type {b[p]} at {p}")
    a = np.array(recs, dtype=float)
    data = {name: (a[:, i] + tr) * sc for i, (name, _typ, sc, tr, _u) in enumerate(fields)}
    return data, [(f[0], f[4]) for f in fields], marks


if __name__ == '__main__':
    d, f, m = parse(sys.argv[1])
    if len(sys.argv) > 2:
        pickle.dump((d, f, m), open(sys.argv[2], 'wb'))
    t = d['Time']
    print(f"{len(t)} records, {t[0]:.1f}-{t[-1]:.1f} s, {len(f)} fields, markers {m[:5]}")
    for k in KEY:
        v = d.get(k)
        if v is None:
            continue
        ch = np.nonzero(np.diff(v))[0]
        first = f"  first change t={t[ch[0] + 1]:.2f}" if len(ch) else ""
        print(f"{k:32s} min {v.min():9.2f} max {v.max():9.2f} last {v[-1]:9.2f} changes {len(ch)}{first}")
