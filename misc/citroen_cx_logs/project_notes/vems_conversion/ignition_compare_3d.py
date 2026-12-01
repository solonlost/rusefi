"""3D view of the same comparison: advance over rpm x MAP, factory (VEO) vs VEMS map,
plus a flat VEMS-minus-factory map at the VEMS table cells. Models come from ignition_compare.py."""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from ignition_compare import factory, vems, ign_rpm, ign_kpa, INK, INK2, MUTED, SURFACE

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ignition_factory_vs_vems_3d.png")
SEQ = LinearSegmentedColormap.from_list("blue", ["#cde2fb", "#6da7ec", "#2a78d6", "#1c5cab", "#0d366b"])
DIV = LinearSegmentedColormap.from_list("div", ["#a32e2e", "#e34948", "#f0efec", "#2a78d6", "#184f95"])

RPM_MAX, KPA_MIN, KPA_MAX = 5500, 20, 100
r = np.linspace(500, RPM_MAX, 56)
k = np.linspace(KPA_MIN, KPA_MAX, 41)
R, K = np.meshgrid(r, k)
F = np.vectorize(lambda a, b: float(factory(a, b)[2]))(R, K)
V = np.vectorize(lambda a, b: float(vems(float(a), b)))(R, K)

plt.rcParams.update({"font.family": "Inter", "font.size": 9.5, "axes.labelcolor": INK2,
                     "xtick.color": MUTED, "ytick.color": MUTED})
fig = plt.figure(figsize=(17, 6.6), facecolor=SURFACE)
VMIN, VMAX = 0, 50


def surface(pos, Z, title):
    ax = fig.add_subplot(pos, projection="3d", facecolor=SURFACE)
    ax.plot_surface(R, K, Z, cmap=SEQ, vmin=VMIN, vmax=VMAX, rstride=1, cstride=1,
                    linewidth=0.15, edgecolor=SURFACE, antialiased=True)
    ax.set_xlim(500, RPM_MAX); ax.set_ylim(KPA_MIN, KPA_MAX); ax.set_zlim(VMIN, VMAX)
    ax.set_xlabel("rpm", labelpad=6); ax.set_ylabel("MAP (kPa)", labelpad=6); ax.set_zlabel("° BTDC", labelpad=4)
    ax.view_init(elev=26, azim=-128)
    for a in (ax.xaxis, ax.yaxis, ax.zaxis):
        a.pane.set_facecolor(SURFACE); a.pane.set_edgecolor("#e6e5e1")
        a._axinfo["grid"].update(color="#e6e5e1", linewidth=0.6)
    ax.set_title(title, color=INK, fontsize=12, loc="left", pad=2)
    return ax


ax1 = surface(131, F, "Original VEO (curve A + B, middle of band)")
ax2 = surface(132, V, "VEMS map (Untitled)")
m = plt.cm.ScalarMappable(cmap=SEQ, norm=plt.Normalize(VMIN, VMAX))
cax = fig.add_axes([0.13, 0.115, 0.42, 0.022])
cb = fig.colorbar(m, cax=cax, orientation="horizontal")
cb.set_label("Advance at the plug (° BTDC), same scale for both", color=INK2); cb.outline.set_visible(False)

# difference at the VEMS table cells (what you'd edit in a table)
ax3 = fig.add_subplot(133, facecolor=SURFACE)
cr = ign_rpm[ign_rpm <= RPM_MAX]
ck = ign_kpa[(ign_kpa >= KPA_MIN) & (ign_kpa <= KPA_MAX)]
D = np.array([[float(vems(float(a), b)) - float(factory(a, b)[2]) for a in cr] for b in ck])
lim = np.ceil(np.abs(D).max())
im = ax3.imshow(D, origin="lower", aspect="auto", cmap=DIV, norm=TwoSlopeNorm(0, -lim, lim))
for i in range(len(ck)):
    for j in range(len(cr)):
        v = D[i, j]
        n = int(round(v))
        ax3.text(j, i, f"{n:+d}" if n else "0", ha="center", va="center", fontsize=8,
                 color="#ffffff" if abs(v) > 0.55 * lim else INK)
ax3.set_xticks(range(len(cr)), [f"{x:.0f}" for x in cr], rotation=90)
ax3.set_yticks(range(len(ck)), [f"{x:.0f}" for x in ck])
ax3.set_xlabel("rpm (VEMS table bins)"); ax3.set_ylabel("MAP kPa (VEMS table bins)")
for s in ax3.spines.values():
    s.set_visible(False)
ax3.set_title("VEMS minus original (°)", color=INK, fontsize=12, loc="left")
cb3 = fig.colorbar(im, ax=ax3, shrink=0.8, pad=0.02)
cb3.set_label("← VEMS less advance     VEMS more advance →", color=INK2); cb3.outline.set_visible(False)

fig.suptitle("M25/659 ignition advance over rpm and load: original VEO vs VEMS map", x=0.02, y=0.98,
             ha="left", fontsize=15, color=INK, fontweight="semibold")
fig.text(0.02, 0.012, "Original = Vraagbaak fig. 5.8 / Citroën LA 8 + LD 4, vacuum from MAP at 1013 hPa. "
         "VEMS = map only (knock/accel/MAT retard 0 below 40 °C intake air). Range 20–100 kPa, 500–5500 rpm.",
         fontsize=8.5, color=MUTED)
fig.subplots_adjust(left=0.02, right=0.97, top=0.88, bottom=0.23, wspace=0.12)
fig.savefig(OUT, dpi=150, facecolor=SURFACE)
print("wrote", OUT)
