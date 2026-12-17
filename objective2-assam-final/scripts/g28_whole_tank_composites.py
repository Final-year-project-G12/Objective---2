"""scripts/g28_whole_tank_composites.py - side-by-side temperature | liquid-fraction panels (START, MID, END) per regime from the Fluent whole-tank pictures, plus a time-series plot."""
import sys, csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg

W = Path("cfd_ansys/whole_tank"); F = W / "figures"
for c in (0, 1, 2):
    for lab, name in (("START", "start"), ("MID", "mid"), ("END", "end")):
        a, b = F / f"a{c}_temp_{lab}.png", F / f"a{c}_liqfrac_{lab}.png"
        if not (a.exists() and b.exists()):
            continue
        fig, ax = plt.subplots(1, 2, figsize=(15, 6.2), facecolor="black")
        for x, pth in zip(ax, (a, b)):
            x.imshow(mpimg.imread(pth)); x.axis("off")
        fig.suptitle(f"Fluent discharge of the chosen design - Assam regime {c}, {lab} (2-D proxy, consistency cross-check, not validation)", color="white", fontsize=12, x=0.02, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig(F / f"composite_a{c}_{name}.png", dpi=110, facecolor="black"); plt.close(fig)
fig, ax = plt.subplots(1, 3, figsize=(16, 4.5))
for c in (0, 1, 2):
    p = W / f"a{c}_discharge_timeseries.csv"
    if not p.exists():
        continue
    rows = list(csv.DictReader(open(p)))
    t = [float(r["minute"]) for r in rows]
    ax[0].plot(t, [float(r["water_avg_C"]) for r in rows], label=f"regime {c}"); ax[1].plot(t, [float(r["liquid_fraction"]) for r in rows], label=f"regime {c}"); ax[2].plot(t, [float(r["heat_to_water_kJ_per_m"]) for r in rows], label=f"regime {c}")
for x, y in zip(ax, ("tank water average (C)", "capsule liquid fraction", "heat given to water (kJ per m depth)")):
    x.set_xlabel("minutes"); x.set_ylabel(y); x.grid(alpha=0.3); x.legend()
fig.suptitle("Assam whole-tank discharge (Fluent, 2-D proxy): water 30 C, capsules 70 C melted, no sun, adiabatic walls"); fig.tight_layout(); fig.savefig(F / "timeseries_all_regimes.png", dpi=110)
print("composites written")
