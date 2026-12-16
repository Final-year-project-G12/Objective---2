"""
scripts/o2_plots.py - figures for Objective 2 Phases 5-8 (Assam) -> results/plots/
Run after phase8:  python scripts/o2_plots.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from config import RESULTS_DIR

OUT = RESULTS_DIR / "plots"
OUT.mkdir(parents=True, exist_ok=True)
ARRS = ["single-layer", "staggered", "radial"]
COL = {"single-layer": "#0072B2", "staggered": "#E69F00", "radial": "#009E73"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#DDDDDD",
                     "grid.linewidth": 0.6, "savefig.dpi": 160, "savefig.bbox": "tight", "axes.titleweight": "bold", "axes.titlesize": 11})


def short(s, n=22):
    s = str(s).replace("savE®", "savE").replace("�", "")
    return s if len(s) <= n else s[:n - 1] + "…"


def save(fig, name):
    fig.savefig(OUT / name); plt.close(fig); print("  ", name)


doe = pd.read_csv(RESULTS_DIR / "phase5" / "design_cases.csv")
ok = doe[doe.sim_ok & doe.geometry_valid]

# 1. DOE coverage
fig, axs = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
for ax, a in zip(axs, ARRS):
    g = doe[doe.arrangement == a]
    r = g[~g.geometry_valid]; v = g[g.geometry_valid]
    ax.scatter(r.d, r.n, s=16, marker="x", color="#999999", label="rejected (reason preserved)")
    ax.scatter(v.d, v.n, s=10, color=COL[a], alpha=0.7, label="feasible, simulated")
    ax.set_yscale("log"); ax.set_xlabel("Capsule diameter d (m)"); ax.set_title(a)
    if a == ARRS[0]:
        ax.set_ylabel("Capsule count N"); ax.legend(frameon=False, fontsize=8)
fig.suptitle("Phase 5 DOE coverage: stratified by arrangement (1 300 simulated feasible cases + preserved rejections)", fontweight="bold", y=1.02)
save(fig, "01_doe_coverage.png")

# 2. DOE gain by arrangement and loading
fig, axs = plt.subplots(1, 2, figsize=(12, 4.4))
data = [ok[ok.arrangement == a].gain_vs_plain_pct.values for a in ARRS]
bp = axs[0].boxplot(data, tick_labels=ARRS, patch_artist=True, widths=0.5)
for p, a in zip(bp["boxes"], ARRS):
    p.set_facecolor(COL[a]); p.set_alpha(0.7)
axs[0].set_ylabel("Paired gain over water-only tank (%)"); axs[0].set_title("DOE gain by arrangement")
for a in ARRS:
    g = ok[ok.arrangement == a]
    axs[1].scatter(100 * g.pcm_volume_fraction, g.gain_vs_plain_pct, s=9, alpha=0.5, color=COL[a], label=a)
axs[1].set_xlabel("PCM loading (% of tank)"); axs[1].set_ylabel("Gain (%)"); axs[1].set_title("Gain rises with PCM loading"); axs[1].legend(frameon=False, fontsize=8)
save(fig, "02_doe_gain_by_arrangement_and_loading.png")

# 3. surrogate by group (if present)
f = RESULTS_DIR / "phase6" / "surrogate_error_by_group.csv"
if f.exists():
    e = pd.read_csv(f); e = e[e.target == "gain_vs_plain_pct"]
    fig, axs = plt.subplots(1, 3, figsize=(14, 3.8))
    for ax, gname in zip(axs, ["regime", "pcm", "arrangement"]):
        g = e[e.group_by == gname]
        ax.bar([short(x, 14) for x in g.group.astype(str)], g.RMSE, color="#0072B2"); ax.set_title(f"Hold-out RMSE by {gname}")
        ax.set_ylabel("RMSE of gain (pp)"); ax.tick_params(axis="x", rotation=25)
    save(fig, "03_surrogate_error_by_group.png")

# 4. search: surrogate vs simulator
f = RESULTS_DIR / "phase7" / "optimized_designs.csv"
if f.exists():
    C = pd.read_csv(f)
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6))
    for a in ARRS:
        g = C[C.arrangement == a]
        axs[0].scatter(g.explore_gain_vs_plain_pct, g.pred_gain_pct, s=14, alpha=0.7, color=COL[a], label=a)
    lim = [min(C.explore_gain_vs_plain_pct.min(), C.pred_gain_pct.min()), max(C.explore_gain_vs_plain_pct.max(), C.pred_gain_pct.max())]
    axs[0].plot(lim, lim, "k--", lw=1); axs[0].set_xlabel("Simulator gain, explore years (%)"); axs[0].set_ylabel("Surrogate prediction (%)")
    axs[0].set_title("Surrogate vs simulator on the retained candidates"); axs[0].legend(frameon=False, fontsize=8)
    for a in ARRS:
        g = C[C.arrangement == a]
        axs[1].scatter(g.explore_gain_vs_plain_pct, g.select_gain_vs_plain_pct, s=14, alpha=0.7, color=COL[a])
    axs[1].plot(lim, lim, "k--", lw=1); axs[1].set_xlabel("Explore-year gain (%)"); axs[1].set_ylabel("Select-year gain (%) [unseen years]")
    axs[1].set_title("Do explore-year winners hold on select years?")
    save(fig, "04_search_confirmation.png")

# 5. selected design per pair + arrangement rationale
f = RESULTS_DIR / "phase7" / "selected_design_per_pair.csv"
if f.exists():
    P = pd.read_csv(f); P = P[P.status == "SELECTED"]
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
    for ax, cid in zip(axs, sorted(P.cluster_id.unique())):
        g = P[P.cluster_id == cid].sort_values("pcm_rank")
        x = np.arange(len(g))
        for j, a in enumerate(ARRS):
            ax.bar(x + (j - 1) * 0.26, g[f"arrangement_best_gain_{a.replace('-', '_')}"], 0.25, color=COL[a], label=a)
        ax.errorbar(x, g.select_gain_pct, yerr=g.select_gain_sd_years_pp, fmt="k_", capsize=5, label="selected ± across-year sd")
        ax.set_xticks(x); ax.set_xticklabels([short(p, 16) for p in g.pcm], rotation=15); ax.set_title(f"Regime {cid}")
        if cid == 0:
            ax.set_ylabel("Best select-year gain per arrangement (%)"); ax.legend(frameon=False, fontsize=7)
    fig.suptitle("Which arrangement wins? best confirmed gain per arrangement for each O1 PCM", fontweight="bold", y=1.02)
    save(fig, "05_arrangement_comparison.png")

# 6. robustness
f = RESULTS_DIR / "phase8" / "robustness_results.csv"
if f.exists():
    R = pd.read_csv(f)
    ids = sorted(R.design_id.unique())
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.boxplot([R[R.design_id == i].gain_vs_plain_pct.values for i in ids], tick_labels=[f"{i}\n{short(R[R.design_id==i].pcm.iloc[0],12)}" for i in ids],
               patch_artist=True, boxprops=dict(facecolor="#9ecae1"))
    ax.axhline(0, color="k", lw=0.8); ax.set_ylabel("Paired gain over water-only tank (%)")
    ax.set_title("Robustness: gain over plain tank across 120 simulator scenarios per design (weather year, GHI, ambient, PCM properties, demand, mains)")
    save(fig, "06_robustness_gain_distribution.png")
f = RESULTS_DIR / "phase8" / "robustness_summary.csv"
if f.exists():
    S = pd.read_csv(f)
    cols = ["P_gain_over_plain_positive", "P_any_safety_violation", "P_shield_water_active", "P_shield_pcm_active"]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    w = 0.2
    for j, c in enumerate(cols):
        ax.bar(np.arange(len(S)) + (j - 1.5) * w, S[c], w, label=c.replace("_", " "))
    ax.set_xticks(range(len(S))); ax.set_xticklabels([f"{d}\n{short(p, 12)}" for d, p in zip(S.design_id, S.pcm)], fontsize=8)
    ax.set_ylabel("Probability over scenarios"); ax.set_ylim(0, 1.05); ax.legend(frameon=False, fontsize=8, ncol=2)
    ax.set_title("Robustness probabilities per selected design")
    save(fig, "07_robustness_probabilities.png")

# 7. held-out
f = RESULTS_DIR / "phase8" / "held_out_results.csv"
if f.exists():
    H = pd.read_csv(f)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    x = np.arange(len(H))
    ax.bar(x - 0.2, H.select_gain_pct, 0.38, color="#0072B2", label="select years 2021-2023")
    ax.bar(x + 0.2, H.test_gain_pct, 0.38, color="#D55E00", label="held-out test 2011-2015 (one shot)")
    ax.set_xticks(x); ax.set_xticklabels([f"R{c}\n{short(p, 12)}" + ("\n(chosen)" if ch else "") for c, p, ch in zip(H.cluster_id, H.pcm, H.chosen_for_regime)], fontsize=8)
    ax.set_ylabel("Gain over water-only tank (%)"); ax.legend(frameon=False); ax.set_title("Held-out generalisation of the selected designs")
    save(fig, "08_held_out_vs_select.png")

# 8. consolidated table figure
f = RESULTS_DIR / "phase8" / "consolidated_cross_regime_table.csv"
if f.exists():
    X = pd.read_csv(f)
    fig, ax = plt.subplots(figsize=(15, 1.2 + 0.5 * len(X))); ax.axis("off")
    cell = X.astype(str).values.tolist()
    t = ax.table(cellText=cell, colLabels=list(X.columns), loc="center", cellLoc="center")
    t.auto_set_font_size(False); t.set_fontsize(7); t.scale(1, 1.8)
    ax.set_title("Consolidated Assam recommendation table (one row per regime)", pad=10, fontweight="bold")
    save(fig, "09_consolidated_table.png")
print("done")
