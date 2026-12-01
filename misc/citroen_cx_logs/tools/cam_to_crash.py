"""Where does each ECU reboot sit relative to the last cam pulse? For every reboot with the engine
turning in the given .mlg logs: crank degrees travelled since the last cam edge (ring teeth counted
since the sample in which the cam counter stepped), which spark comes next, whether the phase was
known, and what the decoder's cam counters did just before.

Usage: python3 tools/cam_to_crash.py DataLogs/*.mlg ../CX_Prestige_Untitled_fw_2026-10-16/DataLogs/*.mlg

Cam edge at about 705.5 deg in the 720 deg cycle (15 deg before tooth 0). With fixed 10 deg and
trigger angle 81/441 the sparks are: coils 1+4 at 71 (86 deg after the cam edge, "first
revolution") and 431 (446 deg after), coils 3+2 at 251 (266) and 611 (626).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mlg_read

T = 360.0 / 145
EVENTS = [(85.5, "1+4 first rev"), (265.5, "3+2 first rev"), (445.5, "1+4 second rev"), (625.5, "3+2 second rev")]


def g(d, name, i, default=float("nan")):
    return d[name][i] if name in d else default


def scan(path):
    try:
        d, _f, _m = mlg_read.parse(path)
    except Exception as e:
        print(f"{os.path.basename(path)}: cannot read ({e})"); return []
    need = ("Time", "Uptime", "RPM", "triggerPrimaryRise", "vvtEventRiseCounter 1")
    if any(k not in d for k in need):
        return []
    t, up, rpm, ring, cam = (d[k] for k in need)
    n = len(t); out = []
    cuts = [0] + [i for i in range(1, n) if up[i] < up[i - 1] - 0.5] + [n]
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b == n or b - a < 5:
            continue
        last = b - 1
        if ring[last] - ring[max(a, last - 4)] <= 3:
            continue                                   # engine not turning at the reset
        steps = [i for i in range(a + 1, b) if cam[i] > cam[i - 1] and 0 <= ring[i] - ring[i - 1] < 80]
        k = max(a, last - 5)
        speed = (ring[last] - ring[k]) / 145.0 / max(t[last] - t[k], 1e-3) * 60
        step_deg = speed * 6 * 0.010
        row = dict(log=os.path.basename(path), t=t[last], rpm=speed, cams=cam[last] - cam[a], phase=g(d, "sync: We Know Engine Phase", last),
                   dis_changed=None, camang=g(d, "CX: cam angle after tooth 0", last), odd=0, since=None, nxt="?", ms=None)
        if "CX: cam angle after tooth 0" in d and steps:
            row["odd"] = sum(1 for i in steps if not 690 <= d["CX: cam angle after tooth 0"][i] <= 720)
        if "CX: cam disagreement" in d:
            v = d["CX: cam disagreement"]; row["dis_changed"] = any(v[i] != v[i - 1] for i in range(max(a + 1, last - 2), b))
        if steps:
            i = steps[-1]
            mid = (ring[i - 1] + ring[i]) / 2.0        # the edge fell somewhere in that sample
            row["since"] = (ring[last] - mid) * T; row["half"] = (ring[i] - ring[i - 1]) * T / 2.0; row["ms"] = (t[last] - t[i]) * 1000
            ahead = [(e - row["since"]) % 720 for e, _ in EVENTS]
            j = min(range(4), key=lambda q: ahead[q]); row["nxt"] = EVENTS[j][1]; row["ahead"] = ahead[j]; row["step"] = step_deg
        out.append(row)
    return out


if __name__ == "__main__":
    rows = []
    for p in sys.argv[1:]:
        rows += scan(p)
    print(f"{'log':24s} {'t s':>7} {'rpm':>5} {'cam edges':>9} {'phase':>5} {'deg since cam':>14} {'ms':>5}  {'next spark (deg ahead / deg per sample)':42s} {'cam disagr. changed':>19} {'odd cam angles':>14}")
    for r in rows:
        since = f"{r['since']:6.0f} +-{r['half']:3.0f}" if r["since"] is not None else "   no cam edge"
        nxt = f"{r['nxt']:15s} ({r['ahead']:4.0f} / {r['step']:3.0f})" if r["since"] is not None else "-"
        print(f"{r['log'][:24]:24s} {r['t']:7.1f} {r['rpm']:5.0f} {r['cams']:9.0f} {r['phase']:5.0f} {since:>14} {r['ms'] if r['ms'] is not None else float('nan'):5.0f}  {nxt:42s} {str(r['dis_changed']):>19} {r['odd']:14d}")
    tally = {}
    for r in rows:
        tally[r["nxt"]] = tally.get(r["nxt"], 0) + 1
    print("\nreboots by next spark:", ", ".join(f"{k}: {v}" for k, v in sorted(tally.items(), key=lambda z: -z[1])), f"| total {len(rows)}")
