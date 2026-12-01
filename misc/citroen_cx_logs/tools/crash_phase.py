"""Where in the engine cycle did the ECU reboot? For every stretch of a .mlg log that ends in an ECU
restart (or the log ending) while ring teeth were still arriving, print the crank angle of the last
sample, which coil pair's ignition event comes next, and what the ECU was doing.

Usage: python3 tools/crash_phase.py DataLogs/<log>.mlg [more logs] [-v]
  -v also prints the last 15 samples of each stretch.

Angles are degrees after tooth 0 (the first ring tooth after the flywheel stud), from the ring-tooth
counter (triggerPrimaryRise) calibrated on the stud counter (Hardware events since boot 4); the
revolution of the 720-degree cycle comes from the cam counter (cam edge about 15 deg before the cycle
start). Fixed 10 deg timing with trigger angle 81/441: coils 1+4 fire near 71 (and 431), coils 2+3 near
251 (and 611). One log sample is 10 ms, so the reboot lies between the last sample and about two
sample steps later.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mlg_read

T = 360.0 / 145
PAIR14, PAIR23 = 71.0, 251.0        # spark angle after tooth 0, mod 360


def stretches(d):
    t, up, ring = d["Time"], d["Uptime"], d["triggerPrimaryRise"]
    n = len(t)
    cut = sorted(set([0] + [i + 1 for i in range(n - 1)
                            if ring[i + 1] < ring[i] or up[i + 1] < up[i] - 0.5 or t[i + 1] - t[i] > 0.3] + [n]))
    return list(zip(cut[:-1], cut[1:]))


def analyse(path, verbose):
    d, _f, _m = mlg_read.parse(path)
    t, up = d["Time"], d["Uptime"]
    ring, stud, cam = d["triggerPrimaryRise"], d["Hardware events since boot 4"], d["vvtEventRiseCounter 1"]
    n = len(t)
    found = 0
    for a, b in stretches(d):
        last = b - 1
        if b - a < 3 or stud[last] < 1 or ring[last] - ring[max(a, last - 4)] <= 3:
            continue                                    # not turning at the end: key-off, not a crash
        edges = [(ring[i - 1], ring[i]) for i in range(a + 1, b) if stud[i] > stud[i - 1] and ring[i] - ring[i - 1] < 60]
        if not edges:
            continue
        found += 1
        ref = edges[0][1]
        lo = max(r0 + 145 * round((ref - r1) / 145.0) - ref for r0, r1 in edges)
        hi = min(r1 + 145 * round((ref - r1) / 145.0) - ref for r0, r1 in edges)
        r_zero = ref + (lo + hi) / 2.0 + 0.5
        ang = ((ring - r_zero) % 145) * T
        rev = np.floor((ring - r_zero) / 145.0)
        cams = [(ring[i - 1] + ring[i]) / 2.0 for i in range(a + 1, b) if cam[i] > cam[i - 1] and ring[i] - ring[i - 1] < 60]
        par = {int((np.floor((c - r_zero) / 145.0) + 1) % 2) for c in cams}
        cyc = ang + 360 * ((rev - par.pop()) % 2) if len(par) == 1 else None
        k = max(a, last - 5)
        rpm = (ring[last] - ring[k]) / 145.0 / max(t[last] - t[k], 1e-3) * 60
        step = rpm * 6 * 0.010
        to14 = (PAIR14 - ang[last]) % 360
        to23 = (PAIR23 - ang[last]) % 360
        nxt = "coils 1+4" if to14 < to23 else "coils 2+3"
        ended = "log end" if b == n else "ECU restart"
        sync_i = next((i for i in range(a, b) if d["sync: We have sync"][i] > 0.5), a)
        print(f"\n{os.path.basename(path)}  samples {a}-{last}: {ended} at t={t[last]:.2f} s, {rpm:.0f} rpm, VBatt {d['VBatt'][last]:.2f} V")
        print(f"  last sample at {ang[last]:.0f} deg after tooth 0"
              + (f" ({cyc[last]:.0f} in the 720 cycle)" if cyc is not None else " (revolution unknown: no cam edge)")
              + f", tooth-0 calibration +-{max(hi - lo, 0) / 2 * T:.1f} deg" + ("" if hi >= lo else "  [ring/stud counts inconsistent]"))
        print(f"  next ignition event: {nxt}, {min(to14, to23):.0f} deg ahead (one sample step = {step:.0f} deg)"
              + ("  -> reboot at that event" if min(to14, to23) <= 2 * step + 5 else "  -> reboot NOT at an ignition event"))
        print(f"  {t[last] - t[sync_i]:.2f} s after sync; sparks {d['Ign: Spark counter'][last] - d['Ign: Spark counter'][a]:.0f}; "
              f"cranking flag {d['Idle: cranking'][last]:.0f}; fast-ADC errors {d['ECU: Fast ADC errors'][last]:.0f}"
              + (f", restarts {d['ECU: Fast ADC restarts'][last]:.0f}" if 'ECU: Fast ADC restarts' in d else "") + "; " +
              f"last warning {d['Warning: last'][last]:.0f}; coils at last sample "
              f"{''.join(str(int(d[f'coilState{c}'][last])) for c in (1, 2, 3, 4))}")
        if verbose:
            for i in range(max(a, last - 14), last + 1):
                print(f"    {i:5d} t={t[i]:8.3f} ang={ang[i]:5.0f} coils={''.join(str(int(d[f'coilState{c}'][i])) for c in (1, 2, 3, 4))} "
                      f"inj={''.join(str(int(d[f'injectorState{c}'][i])) for c in (1, 2, 3, 4))} spk={d['Ign: Spark counter'][i]:.0f} "
                      f"VBatt={d['VBatt'][i]:.2f} rawMap={d['rawMap'][i]:.3f} vref={d['internalVref'][i]:.3f} fADCerr={d['ECU: Fast ADC errors'][i]:.0f}")
    if not found:
        print(f"\n{os.path.basename(path)}: no restart with the engine turning ({len(t)} samples, max {d['RPM'].max():.0f} rpm, "
              f"stud edges {stud.max():.0f}, sparks {d['Ign: Spark counter'].max():.0f})")


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if x != "-v"]
    if not args:
        sys.exit(__doc__)
    for p in args:
        analyse(p, "-v" in sys.argv)
