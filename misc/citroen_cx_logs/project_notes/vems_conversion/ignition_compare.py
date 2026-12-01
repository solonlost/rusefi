"""Final ignition advance at the plug: factory M25/659 (VEO) vs the VEMS "Untitled" map.

Factory: total = A(rpm) + B(manifold depression), digitised from Vraagbaak fig. 5.8
(motortype M 25/659), which matches Citroen's LA 8 / LD 4 curves (workshop manual p.266).
The VEO has no separate static advance: curve A already sits at ~10 deg at idle.
Tolerance bands are kept (upper and lower lines of each curve).

VEMS: the n table (rpm x kPa, HIGHBOOST kPa = raw*2, deg = raw*0.25). Per VemsTune's spark
model the other terms are 0 for this config at normal intake temperatures: knock max retard 0,
accel retard 0, MAT/TPS retard 0 up to 40 C intake air (-2/-5/-7 deg at 60/80/100 C),
idle-speed ignition control averages 0 at target idle.
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from vemsdecode import read_cfg

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.expanduser(
    "~/Documents/VEMS_Files/250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.30.06.vemscfg")
OUT = os.path.join(HERE, "ignition_factory_vs_vems.png")
P_ATM = 101.3            # kPa
MMHG_PER_KPA = 7.50062

# --- factory curves (rpm or mmHg, degrees) ------------------------------------
A_HI = [(0, 12.0), (1000, 12.0), (1600, 26.3), (2540, 32.0), (4500, 26.9), (5000, 26.8)]
A_LO = [(0, 8.5), (1000, 8.7), (1640, 23.2), (2500, 29.0), (4500, 23.8), (5000, 23.4)]
B_HI = [(0, 0.0), (59, 0.0), (179, 18.3), (300, 18.0), (800, 18.0)]
B_LO = [(0, 0.0), (87, 0.0), (179, 14.4), (300, 14.1), (800, 14.1)]


def curve(pts, x):
    xs, ys = zip(*pts)
    return np.interp(x, xs, ys)


def factory(rpm, kpa):
    vac = np.clip((P_ATM - kpa) * MMHG_PER_KPA, 0, None)
    lo = curve(A_LO, rpm) + curve(B_LO, vac)
    hi = curve(A_HI, rpm) + curve(B_HI, vac)
    return lo, hi, (lo + hi) / 2


# --- VEMS map ----------------------------------------------------------------------
_, raw = read_cfg(CFG)
ign = np.array([raw[f"n[{i:X}]"] for i in range(12)], float) * 0.25
ign_rpm = np.array(raw["n[r]"], float) * 100
ign_kpa = np.array(raw["n[k]"], float) * 2


def vems(rpm, kpa):
    rpm = np.clip(rpm, ign_rpm[0], ign_rpm[-1]); kpa = np.clip(kpa, ign_kpa[0], ign_kpa[-1])
    col = np.array([np.interp(rpm, ign_rpm, row) for row in ign])
    return np.array([np.interp(kpa, ign_kpa, col[:, j]) for j in range(col.shape[1])]) if np.ndim(rpm) else np.interp(kpa, ign_kpa, col)


# --- chart ---------------------------------------------------------------------------
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#898781", "#e6e5e1", "#fcfcfb"
plt.rcParams.update({"font.family": "Inter", "font.size": 10, "axes.edgecolor": MUTED,
                     "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED})

def draw_2d():
    LOADS = [(35, "35 kPa · idle / overrun"), (50, "50 kPa · light cruise"), (70, "70 kPa · part load"),
             (85, "85 kPa · heavy part load"), (95, "95 kPa · near full load"), (100, "100 kPa · full load")]
    rpm = np.linspace(500, 5500, 201)

    fig, axes = plt.subplots(2, 3, figsize=(13, 7.6), sharex=True, sharey=True, facecolor=SURFACE)
    for ax, (kpa, title) in zip(axes.flat, LOADS):
        ax.set_facecolor(SURFACE)
        lo, hi, mid = factory(rpm, kpa)
        ax.fill_between(rpm, lo, hi, color=BLUE, alpha=0.15, linewidth=0)
        ax.plot(rpm, mid, color=BLUE, lw=2, label="Factory (VEO, A + B), band = tolerance")
        ax.plot(rpm, vems(rpm, kpa), color=ORANGE, lw=2, label="VEMS map (Untitled)")
        pts = ign_rpm[ign_rpm <= 5500]
        ax.plot(pts, vems(pts, kpa), "o", color=ORANGE, ms=4.5, mec=SURFACE, mew=1.5)
        ax.set_title(title, color=INK, fontsize=11, loc="left", fontweight="medium")
        ax.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_xlim(500, 5500); ax.set_ylim(0, 52)
        # direct labels at the right edge, pushed apart when the two end values are close
        f_end, v_end = float(mid[-1]), float(vems(5500.0, kpa))
        gap = 2.6 - abs(f_end - v_end)
        f_y, v_y = f_end, v_end
        if gap > 0:
            sign = 1 if f_end >= v_end else -1
            f_y += sign * gap / 2; v_y -= sign * gap / 2
        ax.annotate(f"{f_end:.0f}°", (rpm[-1], f_y), xytext=(4, 0), textcoords="offset points",
                    color=INK2, fontsize=9, va="center")
        ax.annotate(f"{v_end:.0f}°", (5500, v_y), xytext=(4, 0), textcoords="offset points",
                    color=INK2, fontsize=9, va="center")
    for ax in axes[1]:
        ax.set_xlabel("Engine speed (rpm)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Advance at the plug (° BTDC)")

    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper left", bbox_to_anchor=(0.06, 0.935), ncol=2, frameon=False, labelcolor=INK2)
    fig.suptitle("M25/659 ignition advance: original VEO vs VEMS map", x=0.06, y=0.985, ha="left",
                 fontsize=15, color=INK, fontweight="semibold")
    fig.text(0.06, 0.012,
             "Factory = curve A (rpm) + curve B (manifold vacuum), Vraagbaak fig. 5.8 / Citroën LA 8 + LD 4; no separate static "
             "advance on the VEO. VEMS = map only: knock, accel and\nMAT retard are 0 below 40 °C intake air "
             "(−2 / −5 / −7° at 60 / 80 / 100 °C); idle-speed ignition control (±5/−10°) averages 0 at target idle.",
             fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0.04, 0.05, 1, 0.92))
    fig.savefig(OUT, dpi=150, facecolor=SURFACE)

# --- table: VEMS minus factory (middle of band) -----------------------------------------
if __name__ == "__main__":
    draw_2d()
    rr = [800, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000]
    print("VEMS - factory (deg), rows kPa, cols rpm\n kPa " + "".join(f"{r:>6}" for r in rr))
    for kpa in (35, 50, 70, 85, 95, 100):
        print(f"{kpa:4} " + "".join(f"{vems(float(r), kpa) - factory(r, kpa)[2]:6.1f}" for r in rr))
    print("\nfactory mid / VEMS at 100 kPa:", [(r, round(float(factory(r, 100)[2]), 1), round(float(vems(float(r), 100)), 1)) for r in rr])
    print("factory mid / VEMS at 50 kPa:", [(r, round(float(factory(r, 50)[2]), 1), round(float(vems(float(r), 50)), 1)) for r in rr])
    print("wrote", OUT)
