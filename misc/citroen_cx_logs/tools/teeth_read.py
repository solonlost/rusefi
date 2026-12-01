"""Read a rusEFI SD trigger log (.teeth, CSV) from the CX: ring gear = Primary, cam Hall = Cam 1,
flywheel stud = Cam 2. Prints per revolution: rpm, teeth between studs, where the stud falls
between ring teeth (healthy 0.33-0.36), cam angle after tooth 0 (healthy ~705.4 in the 720 frame,
i.e. ~345.4 after the nearest stud), and the angles at which coils switch on/off.
Usage: python3 tools/teeth_read.py DataLogs/teeth/re_NN.teeth [-v]
"""
import csv
import sys

T = 360.0 / 145


def load(path):
    rows = list(csv.reader(open(path)))
    hdr = [h.strip() for h in rows[0]]
    out = []
    for r in rows[1:]:
        if len(r) != len(hdr):
            continue
        out.append([float(r[0])] + [int(x) for x in r[1:11]] + [float(r[11]), float(r[12])])
    return hdr, out


def main(path, verbose):
    hdr, ev = load(path)
    PRI, CAM1, CAM2, SYNC, TDC, COIL, INJ = 1, 2, 3, 6, 7, 8, 9
    ring, stud, cam, coil_on, coil_off, inj_on = [], [], [], [], [], []
    prev = None
    for e in ev:
        if prev is not None:
            if e[PRI] == 1 and prev[PRI] == 0:
                ring.append(e[0])
            if e[CAM2] == 1 and prev[CAM2] == 0:
                stud.append(e[0])
            if e[CAM1] == 1 and prev[CAM1] == 0:
                cam.append(e[0])
            for bit in range(8):
                m = 1 << bit
                if e[COIL] & m and not prev[COIL] & m:
                    coil_on.append((e[0], bit))
                if prev[COIL] & m and not e[COIL] & m:
                    coil_off.append((e[0], bit))
                if e[INJ] & m and not prev[INJ] & m:
                    inj_on.append((e[0], bit))
        prev = e
    print(f"{path}: {len(ev)} events, {ev[0][0]:.3f}-{ev[-1][0]:.3f} s after boot; ring rises {len(ring)}, stud {len(stud)}, cam {len(cam)}, "
          f"coil-on {len(coil_on)}, coil-off {len(coil_off)}, injections {len(inj_on)}; VBatt {min(e[11] for e in ev):.1f}-{max(e[11] for e in ev):.1f} V")
    if len(ring) < 10:
        return
    import bisect

    def pos(t):
        """(index of last ring rise at or before t, fraction of the gap to the next one)"""
        i = bisect.bisect_right(ring, t) - 1
        if i < 0 or i + 1 >= len(ring):
            return i, None
        return i, (t - ring[i]) / (ring[i + 1] - ring[i])

    # tooth 0 for each stud = first ring rise after it
    zero = []
    for s in stud:
        i, fr = pos(s)
        if fr is not None:
            zero.append((s, i + 1, fr))
    print("  stud edges: time, rpm over the revolution before, ring teeth since the previous stud, stud position in the ring gap")
    for k, (s, i0, fr) in enumerate(zero):
        if k == 0:
            print(f"    {s:8.3f}  first stud                         gap position {fr:.2f}")
        else:
            teeth = i0 - zero[k - 1][1]
            rpm = 60.0 / (s - zero[k - 1][0])
            print(f"    {s:8.3f}  {rpm:5.0f} rpm  {teeth:4d} teeth  gap position {fr:.2f}")

    def angle(t):
        """degrees after the last tooth 0 before t, and that stud's index"""
        k = bisect.bisect_right([z[0] for z in zero], t) - 1
        if k < 0:
            return None, None
        i, fr = pos(t)
        if fr is None:
            return None, k
        return (i - zero[k][1] + fr) * T, k

    print("  cam edges: time, degrees after the last tooth 0 (healthy ~345.4, i.e. 705.4 in the 720 frame)")
    for c in cam:
        a, k = angle(c)
        print(f"    {c:8.3f}  " + (f"{a:6.1f} deg after stud #{k + 1}" if a is not None else "before the first stud"))
    print("  coil events (bit 0 = coils 1+4, bit 2 = coils 3+2): on -> off, degrees after tooth 0, dwell ms")
    offs = list(coil_off)
    for t_on, bit in coil_on:
        t_off = next((t for t, b in offs if b == bit and t > t_on), None)
        a_on, _ = angle(t_on)
        a_off, _ = angle(t_off) if t_off else (None, None)
        name = {0: "1+4", 2: "3+2"}.get(bit, f"bit{bit}")
        if a_on is not None and a_off is not None:
            print(f"    {t_on:8.3f}  coils {name}: on {a_on:6.1f}  off {a_off:6.1f}  dwell {(t_off - t_on) * 1000:5.2f} ms")
        else:
            print(f"    {t_on:8.3f}  coils {name}: on {a_on}  off {a_off}")
    gaps = [(ring[i + 1] - ring[i], ring[i]) for i in range(len(ring) - 1)]
    last = ring[-1]
    print(f"  last ring tooth at {last:.3f} s; last tooth periods ms: {', '.join(f'{g * 1000:.1f}' for g, _ in gaps[-6:])}")
    if verbose:
        # rpm from each 29 teeth (1/5 revolution)
        print("  rpm profile (per 29 teeth):")
        for i in range(0, len(ring) - 29, 29):
            print(f"    {ring[i]:8.3f}  {60.0 / ((ring[i + 29] - ring[i]) * 5):6.0f} rpm")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]
    if not args:
        sys.exit(__doc__)
    for p in args:
        main(p, "-v" in sys.argv)
