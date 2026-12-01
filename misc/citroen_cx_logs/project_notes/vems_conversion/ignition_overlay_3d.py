"""Both maps in one 3D view: the upper surface of (original VEO, VEMS), coloured by which map
is on top - i.e. where one pokes through the other. Colour strength = size of the gap.
Matplotlib cannot depth-sort two intersecting surfaces, so the envelope max(original, VEMS) is drawn
as a single surface; it is also the "most aggressive of both" map. Models from ignition_compare.py."""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, to_rgb
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from ignition_compare import factory, vems, INK, INK2, MUTED, SURFACE

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ignition_overlay_3d.png")
BLUE, ORANGE, NEUTRAL = np.array(to_rgb("#2a78d6")), np.array(to_rgb("#eb6834")), np.array(to_rgb("#d9d8d3"))
FULL_AT = 8.0      # degrees of gap at which the colour is fully saturated
SAME = 1.0         # within +/- this many degrees counts as "about equal"

r = np.linspace(500, 5500, 81)
k = np.linspace(20, 100, 65)
R, K = np.meshgrid(r, k)
F = np.vectorize(lambda a, b: float(factory(a, b)[2]))(R, K)
V = np.vectorize(lambda a, b: float(vems(float(a), b)))(R, K)
Z = np.maximum(F, V)
D = V - F                                   # > 0: VEMS on top

t = np.clip((np.abs(D) - SAME) / (FULL_AT - SAME), 0, 1)[..., None]
top = np.where(D[..., None] > 0, ORANGE, BLUE)
rgb = NEUTRAL * (1 - t) + top * t
flat_rgb = rgb.copy()
rgb = LightSource(azdeg=315, altdeg=50).shade_rgb(rgb, Z, fraction=0.6, blend_mode="soft")

# crossing line(s), D = 0, lifted onto the surface
cs = plt.figure().add_subplot().contour(R, K, D, levels=[0])
seams = [p for p in cs.allsegs[0] if len(p) > 1]
plt.close()

plt.rcParams.update({"font.family": "Inter", "font.size": 9.5, "axes.labelcolor": INK2,
                     "xtick.color": MUTED, "ytick.color": MUTED})
fig = plt.figure(figsize=(19, 7.4), facecolor=SURFACE)
gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 0.78])
for i, (azim, label) in enumerate([(-128, "Seen from the light-load / low-rpm corner"),
                                   (52, "Seen from the full-load / high-rpm corner")]):
    ax = fig.add_subplot(gs[0, i], projection="3d", facecolor=SURFACE)
    ax.plot_surface(R, K, Z, facecolors=rgb, rstride=1, cstride=1, linewidth=0, antialiased=False, shade=False)
    ax.set_xlim(500, 5500); ax.set_ylim(20, 100); ax.set_zlim(0, 50)
    ax.set_xlabel("rpm", labelpad=6); ax.set_ylabel("MAP (kPa)", labelpad=6); ax.set_zlabel("° BTDC", labelpad=4)
    ax.view_init(elev=27, azim=azim)
    for a in (ax.xaxis, ax.yaxis, ax.zaxis):
        a.pane.set_facecolor(SURFACE); a.pane.set_edgecolor("#e6e5e1")
        a._axinfo["grid"].update(color="#e6e5e1", linewidth=0.6)
    ax.set_title(label, color=INK2, fontsize=11, loc="left", pad=0)

# plan view: same colouring seen from straight above, with the crossing line
axp = fig.add_subplot(gs[0, 2], facecolor=SURFACE)
axp.imshow(flat_rgb, origin="lower", aspect="auto", extent=(r[0], r[-1], k[0], k[-1]), interpolation="bilinear")
for seg in seams:
    axp.plot(seg[:, 0], seg[:, 1], color=INK, lw=1.6)
axp.set_xlabel("rpm"); axp.set_ylabel("MAP (kPa)")
axp.set_xticks([1000, 2000, 3000, 4000, 5000]); axp.set_yticks([20, 30, 40, 50, 60, 70, 80, 90, 100])
for sp in axp.spines.values():
    sp.set_visible(False)
axp.set_title("Seen from above", color=INK2, fontsize=11, loc="left")

handles = [Patch(color="#2a78d6", label="Original VEO on top (more advance)"),
           Patch(color="#eb6834", label="VEMS map (Untitled) on top (more advance)"),
           Patch(color="#d9d8d3", label=f"Within ±{SAME:.0f}° of each other"),
           Line2D([], [], color=INK, lw=1.6, label="Where the two maps cross")]
fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.02, 0.93), ncol=4, frameon=False, labelcolor=INK2)
fig.suptitle("M25/659 ignition advance: where the original VEO and the VEMS map poke through each other",
             x=0.02, y=0.985, ha="left", fontsize=15, color=INK, fontweight="semibold")
fig.text(0.02, 0.015,
         f"Surface = the higher of the two at each rpm/MAP point (the 'most aggressive of both' map); colour = which map that is, "
         f"full colour at ≥{FULL_AT:.0f}° difference.\nOriginal = Vraagbaak fig. 5.8 / Citroën LA 8 + LD 4 (middle of band), vacuum from MAP at 1013 hPa. "
         "VEMS = map only (no retard below 40 °C intake air).", fontsize=8.5, color=MUTED)
fig.subplots_adjust(left=0.0, right=0.98, top=0.86, bottom=0.1, wspace=0.05)
fig.savefig(OUT, dpi=150, facecolor=SURFACE)
print("wrote", OUT, "| VEMS on top in", f"{(D > SAME).mean() * 100:.0f}% of the area, original on top in {(D < -SAME).mean() * 100:.0f}%")
