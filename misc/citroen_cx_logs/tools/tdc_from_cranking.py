"""Estimate where TDC lies from the cranking-speed dips in a rusEFI datalog (no fuel, no spark).

Usage: python3 tools/tdc_from_cranking.py <log.mlg> [--offset DEG] [--fit] [--pair14]
  --offset  globalTriggerAngleOffset in the tune that made the log (default 0)
  --fit     also fit a starter + inertia + gas-torque model
  --pair14  crank with the plugs of cylinders 2 and 3 removed: only 1/4 compress, one dip per
            revolution, folded over 360 deg. Settles 1/4 versus 2/3, and the long recovery after
            each dip shows the starter/inertia balance better than four dips per cycle do.

Each compression slows the crank, so the speed profile folded over 180 deg shows TDC modulo 180
(1/4 and 2/3 look the same). "Sync: TDC Engine Phase" is the angle of the last decoded tooth
(logged ~100x/s), so phase + offset = degrees after the decoder's tooth 0. The printed angle is
the trigger angle candidate X (and X + 180); a strobe crank settles which and how exactly.

Where the speed minimum sits relative to TDC depends on the starter's stiffness versus the
flywheel inertia: about 10-20 deg BTDC in the model. On 16 Oct (P1, stud) the model gives TDC
at 72-101 deg after tooth 0. Calibrating instead with the 10 July M1 log against the 228 deg
cam-edge measurement gives 61-67 deg. Hence the strobe start value 75.
"""
import sys

import numpy as np

from mlg_read import parse


def speed_profile(d, offset=0.0, K=1, period=180):
    t = d['Time']; ph = (d['Sync: TDC Engine Phase'] + offset) % 720
    sy = d['sync: We have sync']; pr = d['triggerPrimaryRise']
    idx = np.nonzero(sy > 0)[0]; idx = idx[np.r_[True, np.diff(pr[idx]) > 0]]
    tt = t[idx]; ang = np.unwrap(ph[idx] * np.pi / 360) * 360 / np.pi + 720 / 290 / 2  # +half tooth
    dA, dT = np.diff(ang), np.diff(tt)
    brk = np.nonzero((dT > 0.03) | (dA <= 0) | (dA > 40))[0]      # gaps or decoder re-syncs
    rel_l, x_l, rpm_l = [], [], []
    for a0, a1 in zip(np.r_[0, brk + 1], np.r_[brk + 1, len(ang)]):
        if a1 - a0 < 60:
            continue
        A, T = ang[a0:a1], tt[a0:a1]
        vel = (A[2*K:] - A[:-2*K]) / (T[2*K:] - T[:-2*K]); am = (A[2*K:] + A[:-2*K]) / 2
        trend = np.array([vel[np.abs(am - a) <= 180].mean() for a in am])  # one-revolution average
        keep = (am - am[0] > 180) & (am[-1] - am > 180)
        rel_l.append((vel / trend - 1)[keep]); x_l.append((am % period)[keep]); rpm_l.append(vel[keep] / 6)
        print(f"  stretch {T[0]:.2f}-{T[-1]:.2f} s, {(A[-1] - A[0]) / 360:.1f} rev, {vel.mean() / 6:.0f} rpm")
    if not rel_l:
        sys.exit("no synced cranking stretch found")
    return np.concatenate(rel_l), np.concatenate(x_l), np.concatenate(rpm_l)


def features(rel, x, period=180):
    th = np.radians(x * 360 / period)
    M = np.c_[np.cos(th), np.sin(th), np.ones_like(th)]
    c, *_ = np.linalg.lstsq(M, rel, rcond=None)
    fmin = ((np.degrees(np.arctan2(c[1], c[0])) + 180) % 360) * period / 360
    rng = np.random.default_rng(1); bs = []
    for _ in range(300):
        i = rng.integers(0, len(rel), len(rel))
        cb, *_ = np.linalg.lstsq(M[i], rel[i], rcond=None)
        bs.append(((np.degrees(np.arctan2(cb[1], cb[0])) + 180) % 360) * period / 360)
    bs = (np.array(bs) - fmin + period / 2) % period - period / 2
    b = (x // 5).astype(int)
    prof = np.array([rel[b == k].mean() if np.any(b == k) else np.nan for k in range(period // 5)])
    sm = np.convolve(np.r_[prof[-2:], prof, prof[:2]], np.ones(5) / 5, 'valid')
    rise = np.diff(np.r_[sm, sm[0]])
    return fmin, bs.std(), np.hypot(c[0], c[1]), np.nanargmin(sm) * 5 + 2.5, np.nanargmax(rise) * 5 + 5, prof


# --- model: DC starter (torque falls with speed) + inertia + one compressing/expanding cylinder per 180 deg
BORE, STROKE, CR, ROD_R = 0.093, 0.092, 8.75, 3.2
STEP = 0.5


def gas_torque_period(ivc=45.0, nc=1.3, ne=1.38, leak=0.05, p_man=0.95e5, period=180):
    r = STROKE / 2; L = ROD_R * r; A = np.pi * BORE**2 / 4; Vc = A * STROKE / (CR - 1)
    thd = np.arange(-180, 180, STEP); th = np.radians(thd)
    s = np.sqrt(L**2 - (r * np.sin(th))**2)
    V = Vc + A * (r * (1 - np.cos(th)) + L - s)
    dxdth = r * np.sin(th) * (1 + r * np.cos(th) / s)
    p = np.full_like(V, p_man)
    V_ivc = V[np.argmin(np.abs(thd - (ivc - 180)))]
    comp = (thd >= ivc - 180) & (thd < 0)
    p[comp] = p_man * (V_ivc / V[comp]) ** nc
    ex = thd >= 0
    p[ex] = np.maximum(p_man * (V_ivc / Vc) ** nc * (1 - leak) * (Vc / V[ex]) ** ne, 0.3e5)
    g = (p - 1.0e5) * A * dxdth                  # T dtheta = F dx: negative while compressing
    if period == 360:                            # only one pair compresses: expansion, then the next compression
        tq = np.r_[g[thd >= 0], g[thd < 0]]
    else:
        tq = g[thd >= 0] + g[thd < 0]            # expansion of cyl k + compression of cyl k+1
    return tq - tq.mean()


def simulate(tq, tau, gain, rpm, period=180):
    w0 = rpm * 2 * np.pi / 60; w = w0; theta = 0.0; dt = 2e-4
    acc = np.zeros(len(tq)); cnt = np.zeros(len(tq))
    for it in range(int(3.0 / dt)):
        i = int((theta % period) / STEP)
        w += dt * (gain * tq[i] + (w0 - w)) / tau
        theta += np.degrees(w) * dt
        if it * dt > 1.5:
            acc[i] += w; cnt[i] += 1
    prof = acc / np.maximum(cnt, 1); prof = prof / prof.mean() - 1
    n = int(2 * 10e-3 * rpm * 6 / STEP)          # the log's +-1 sample velocity window
    ext = np.r_[prof[-n:], prof, prof[:n]]
    return np.convolve(ext, np.ones(n) / n, 'same')[n:-n]


def fit(rel, x, rpm, period=180):
    tq = gas_torque_period(period=period); grid = np.arange(0, period, STEP); res = []
    for tau in (0.01, 0.02, 0.04, 0.07, 0.1, 0.15, 0.25):
        for gain in (0.02, 0.04, 0.07, 0.1, 0.15, 0.25):
            prof = simulate(tq, tau, gain, rpm, period)
            if not np.all(np.isfinite(prof)):
                continue
            errs = [np.mean((rel - np.interp((x - phi) % period, grid, prof, period=period)) ** 2) for phi in range(period)]
            j = int(np.argmin(errs)); mn = grid[np.argmin(prof)]
            res.append((errs[j], tau, gain, j, mn - period if mn > period / 2 else mn))
    return sorted(res)


if __name__ == '__main__':
    args = sys.argv[1:]
    offset = float(args[args.index('--offset') + 1]) if '--offset' in args else 0.0
    period = 360 if '--pair14' in args else 180
    d, _f, _m = parse(args[0])
    print(f"{args[0]}  (offset in tune {offset:g}, folded over {period} deg)")
    rel, x, rpm = speed_profile(d, offset, period=period)
    fmin, fsd, amp, bmin, rise, prof = features(rel, x, period)
    print(f"{len(rel)} samples, {rpm.mean():.0f} rpm, speed fluctuation (fundamental) +-{amp * 100:.1f}%")
    print(f"speed vs degrees after tooth 0, mod {period} (%):",
          " ".join(f"{k * 5}:{p * 100:+.0f}" for k, p in enumerate(prof)))
    print(f"slowest point: fundamental {fmin:.1f} +- {fsd:.1f} deg, binned {bmin:.1f} deg; steepest rise {rise:.1f} deg")
    if '--fit' in args:
        res = fit(rel, x, rpm.mean(), period)
        print(f"model fits (TDC after tooth 0, mod {period}):")
        for e, tau, gain, phi, mn in res[:5]:
            print(f"  TDC {phi:3d} deg  (tau {tau:.2f} s, gain {gain:.2f}, speed min {mn:+.1f} deg from TDC, rms {np.sqrt(e) * 100:.1f}%)")
        if period == 360:
            print(f"trigger angle (TDC 1/4): {res[0][3]}")
        else:
            print(f"trigger angle candidates: {res[0][3]} or {res[0][3] + 180} (strobe to settle)")
