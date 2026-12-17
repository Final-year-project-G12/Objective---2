"""scripts/g30_openfoam_compare.py - OpenFOAM single-capsule melting (ideal 70 C bath, buoyancy on) vs the Fluent capsule run and the node model.
Reads cfd_openfoam/cases/r{c}_charge_70_n40_al/postProcessing/meltAndTemp, results/g26_fluent_crosscheck.csv, cfd_ansys/runs/a{c}_OM46_melt_history.csv.
Writes cfd_openfoam/results/of_compare.csv and of_melt_curves.png. Consistency cross-check, not validation."""
import csv
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = Path(__file__).resolve().parent.parent; OF = R / "cfd_openfoam"
def of_curve(c):
    a = np.loadtxt(OF / "cases" / f"r{c}_charge_70_n40_al" / "postProcessing" / "meltAndTemp" / "0" / "volFieldValue.dat", comments="#")
    return a[:, 0], a[:, 2], a[:, 1] - 273.15
def of_conv(c, kind):
    a = np.loadtxt(OF / "cases" / f"r{c}c_conv_55_n40_film_{kind}" / "postProcessing" / "meltAndTemp" / "0" / "volFieldValue.dat", comments="#")
    return a[:, 0], a[:, 2]
def fluent_curve(c):
    a = np.genfromtxt(R / "cfd_ansys" / "runs" / f"a{c}_OM46_melt_history.csv", delimiter=",", names=True)
    return a["time_s"], a["liquid_fraction"]
node = {}
for r in csv.DictReader(open(R / "results" / "g26_fluent_crosscheck.csv")):
    node.setdefault(int(r["regime"]), {})[float(r["time_s"])] = (float(r["f_node_model"]), float(r["f_node_model_Nu2"]))
def t_at(t, f, lvl):
    i = np.argmax(f >= lvl); return float(t[i]) if f[i] >= lvl else float("nan")
for_c = {}
rows = []; fig, ax = plt.subplots(1, 3, figsize=(16, 4.6), sharey=True)
for c in (0, 1, 2):
    t, f, T = of_curve(c); tf, ff = fluent_curve(c)
    tn_, fn_ = of_conv(c, "node"); t2_, f2_ = of_conv(c, "nu2")
    for tt in (600, 1800, 3600):
        rows.append(dict(regime=c, time_s=tt, f_openfoam_ideal70=float(np.interp(tt, t, f)), f_openfoam_h_node=float(np.interp(tt, tn_, fn_)), f_openfoam_h_nu2=float(np.interp(tt, t2_, f2_)), f_fluent=float(np.interp(tt, tf, ff)), f_node=node[c][tt][0], f_node_Nu2=node[c][tt][1]))
    rows[-1].update(t50_ideal70_s=t_at(t, f, .5), t50_h_node_s=t_at(tn_, fn_, .5), t90_h_node_s=t_at(tn_, fn_, .9), t100_h_node_s=t_at(tn_, fn_, .999))
    ax[c].plot(t / 60, f, "b:", label="OpenFOAM, ideal 70 C wall"); ax[c].plot(tn_ / 60, fn_, "b-", label="OpenFOAM, 55 C water, node-model film h"); ax[c].plot(t2_ / 60, f2_, "c-", label="OpenFOAM, 55 C water, Nu=2 film h"); ax[c].plot(tf / 60, ff, "r-", label="Fluent (55 C water, low flow, 2-D)")
    nt = sorted(node[c]); ax[c].plot([0] + [x / 60 for x in nt], [0] + [node[c][x][0] for x in nt], "ko--", label="node model"); ax[c].plot([0] + [x / 60 for x in nt], [0] + [node[c][x][1] for x in nt], "s:", color="gray", label="node model, Nu=2")
    ax[c].set_title(f"Assam regime {c}"); ax[c].set_xlabel("minutes"); ax[c].grid(alpha=.3)
ax[0].set_ylabel("capsule liquid fraction"); ax[0].legend(fontsize=8); fig.suptitle("Assam single capsule, savE OM46, start solid at 30 C: OpenFOAM vs Fluent vs node model (consistency cross-check)"); fig.tight_layout()
(OF / "results").mkdir(exist_ok=True); fig.savefig(OF / "results" / "of_melt_curves.png", dpi=110)
keys = sorted({k for r in rows for k in r}, key=lambda k: ["regime", "time_s"].index(k) if k in ("regime", "time_s") else 9)
w = csv.DictWriter(open(OF / "results" / "of_compare.csv", "w", newline=""), fieldnames=keys); w.writeheader(); [w.writerow(r) for r in rows]
for r in rows: print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
