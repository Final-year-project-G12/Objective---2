"""
make_all_plots.py - generate every Objective-2/3 (Assam) figure in one run  (counterpart of objective2-rajasthan/make_all_plots.py).

    python make_all_plots.py             all figures -> results/plots/*.png
    python make_all_plots.py --list      list figures
    python make_all_plots.py fig12 fig29 only figures whose name starts with one of these

fig01-fig09 come from scripts/o2_plots.py (DOE, surrogate, search, arrangement, robustness, held-out, table).
fig10+ are the extra Assam figures. fig60+ (Objective 3 controller) and fig70+ (ANSYS CFD cross-check) draw only if their result
files exist. Figures only READ saved files; nothing is simulated and no number is typed by hand. One failing figure does not stop the rest.
Rajasthan figures that need analyses not run for Assam (box-vertex, stack-anchor, Chen benchmark, GP-BO vs NSGA, seed stability,
time-step convergence, boundary retest, OpenFOAM) have no Assam counterpart; see docs/04_PLOTS_GUIDE.md.
"""
import json
import runpy
import sys
import time
import traceback
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from config import RESULTS_DIR  # noqa: E402

RD = Path(RESULTS_DIR)
OUT = RD / "plots"
REG = (0, 1, 2)
RC = {0: "#0072B2", 1: "#E69F00", 2: "#009E73"}
ARRS = ["single-layer", "staggered", "radial"]
AC = {"single-layer": "#0072B2", "staggered": "#E69F00", "radial": "#009E73"}
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .25, "axes.spines.top": False, "axes.spines.right": False})


def csv(name):
    return pd.read_csv(RD / name)


def short(s, n=16):
    s = str(s).replace("savE®", "savE").replace("�", "")
    return s if len(s) <= n else s[:n - 1] + "…"


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(); fig.savefig(OUT / f"{name}.png", dpi=150); plt.close(fig); print("  wrote", name)


def sel():
    d = csv("phase7/deployable_design_per_regime.csv")
    return d


def fig01_09_base():
    runpy.run_path(str(ROOT / "scripts" / "o2_plots.py"))


def fig10_chosen_designs():
    t = csv("phase8/consolidated_cross_regime_table.csv")
    fig, ax = plt.subplots(1, 4, figsize=(14, 3.8))
    lab = [f"R{r}\n{a}" for r, a in zip(t.Regime, t.Arrangement)]
    for a, col, ttl in zip(ax, ["Capsule diameter (m)", "N capsules", "Flow (kg/s)", "PCM vol. %"], ["Capsule diameter (m)", "Capsule count N", "Flow (kg/s)", "PCM loading (% tank)"]):
        a.bar(lab, t[col], color=[RC[r] for r in t.Regime]); a.set_title(ttl); a.tick_params(axis="x", labelsize=7)
    fig.suptitle("Selected Assam design per regime (savE OM46 in all three)", fontweight="bold")
    save(fig, "fig10_chosen_designs")


def fig12_gain_vs_pcm_mass():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid]
    fig, ax = plt.subplots(figsize=(7, 4.4))
    for a in ARRS:
        g = d[d.arrangement == a]; ax.scatter(g.pcm_mass_kg, g.gain_vs_plain_pct, s=8, alpha=.5, color=AC[a], label=a)
    ax.set_xlabel("PCM mass (kg)"); ax.set_ylabel("Paired gain vs water-only tank (%)"); ax.set_title("Gain vs PCM mass (DOE)"); ax.legend(frameon=False)
    save(fig, "fig12_gain_vs_pcm_mass")


def fig15_search_learning():
    o = csv("phase7/optimized_designs.csv")
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for a in ARRS:
        g = o[o.arrangement == a]; ax[0].scatter(g.rank_overall, g.explore_gain_vs_plain_pct, s=12, color=AC[a], label=a)
    ax[0].set_xlabel("Surrogate rank (within pair)"); ax[0].set_ylabel("Simulator explore-year gain (%)"); ax[0].set_title("Does a better surrogate rank give a better simulated gain?"); ax[0].legend(frameon=False, fontsize=8)
    ax[1].hist(o.surr_vs_sim_gain_abs_err_pp, bins=25, color="#0072B2"); ax[1].set_xlabel("|surrogate - simulator| gain (pp)"); ax[1].set_title("Surrogate error on retained candidates")
    save(fig, "fig15_search_learning")


def fig17_doe_distribution():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid]
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    for r in REG:
        ax[0].hist(d[d.cluster_id == r].gain_vs_plain_pct, bins=30, alpha=.55, color=RC[r], label=f"R{r}")
    ax[0].set_xlabel("Gain (%)"); ax[0].set_title("DOE gain by regime"); ax[0].legend(frameon=False)
    ax[1].hist(d.pcm_volume_fraction * 100, bins=30, color="#555"); ax[1].set_xlabel("PCM loading (%)"); ax[1].set_title("DOE loading coverage")
    ax[2].hist(np.log10(d.n), bins=30, color="#555"); ax[2].set_xlabel("log10 N"); ax[2].set_title("DOE capsule-count coverage")
    save(fig, "fig17_doe_distribution")


def fig18_screening_anova():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid].copy()
    X = pd.DataFrame({"capsule d": d.d, "N (log)": np.log(d.n), "flow": d.flow, "PCM loading": d.pcm_volume_fraction, "PCM mass": d.pcm_mass_kg})
    for a in ARRS[1:]:
        X[f"arr={a}"] = (d.arrangement == a).astype(float)
    for p in sorted(d.pcm.unique())[1:]:
        X[f"pcm={short(p, 10)}"] = (d.pcm == p).astype(float)
    Z = (X - X.mean()) / X.std(); y = (d.gain_vs_plain_pct - d.gain_vs_plain_pct.mean()) / d.gain_vs_plain_pct.std()
    keep = [c for c in Z.columns if c not in ("PCM mass",)]
    b, *_ = np.linalg.lstsq(np.c_[np.ones(len(Z)), Z[keep]], y, rcond=None)
    eff = pd.Series(b[1:], index=keep).sort_values()
    fig, ax = plt.subplots(figsize=(7, 4.4)); ax.barh(eff.index, eff.values, color=["#D55E00" if "arr" in i else "#0072B2" for i in eff.index])
    ax.set_xlabel("Standardised regression effect on gain"); ax.set_title("Screening: which inputs move the gain (arrangement in orange)")
    save(fig, "fig18_screening_anova")


def fig19_surrogate_heatmap():
    m = csv("phase6/surrogate_metrics.csv"); m = m[m.split == "holdout"]
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.6))
    for a, tgt in zip(ax, ["gain_vs_plain_pct", "useful_energy_kWh"]):
        g = m[m.target == tgt].set_index("model")[["MAE", "RMSE", "R2"]]
        im = a.imshow(g.values / g.values.max(0), cmap="viridis", aspect="auto"); a.set_xticks(range(3)); a.set_xticklabels(g.columns); a.set_yticks(range(len(g))); a.set_yticklabels(g.index)
        for i in range(len(g)):
            for j in range(3):
                a.text(j, i, f"{g.values[i, j]:.3g}", ha="center", va="center", color="w", fontsize=8)
        a.set_title(f"Hold-out metrics: {tgt}"); a.grid(False)
    save(fig, "fig19_surrogate_heatmap")


def fig08_fraction_response():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid].copy()
    d["bin"] = pd.cut(d.pcm_volume_fraction * 100, [2, 5, 10, 15, 20, 25, 30.1])
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    for p, c in zip(sorted(d.pcm.unique()), ["#0072B2", "#E69F00", "#009E73"]):
        g = d[d.pcm == p].groupby("bin", observed=True).gain_vs_plain_pct.agg(["mean", "std"]); ax.errorbar(range(len(g)), g["mean"], g["std"], marker="o", capsize=3, color=c, label=short(p, 18))
    ax.set_xticks(range(len(g))); ax.set_xticklabels([str(i) for i in g.index], rotation=15); ax.set_xlabel("PCM loading bin (% of tank)"); ax.set_ylabel("Gain (%)")
    ax.set_title("Gain vs loading by PCM (monotone: optimum is the 30 % cap)"); ax.legend(frameon=False)
    save(fig, "fig08_fraction_response")


def fig23_controls():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid]
    fig, ax = plt.subplots(figsize=(7, 4.4))
    for r in REG:
        g = d[d.cluster_id == r]; ax.scatter(g.plain_useful_kWh, g.useful_energy_kWh, s=6, alpha=.5, color=RC[r], label=f"R{r}")
    lim = [d.plain_useful_kWh.min(), d.useful_energy_kWh.max()]; ax.plot(lim, lim, "k--", lw=1)
    ax.set_xlabel("Water-only tank useful energy (kWh/yr)"); ax.set_ylabel("PCM tank useful energy (kWh/yr)"); ax.set_title("Control: every PCM design vs the paired water-only tank"); ax.legend(frameon=False)
    save(fig, "fig23_controls")


def fig25_shield_split():
    r = csv("phase8/robustness_results.csv")
    g = r.groupby("design_id")[["n_shield_water_activations", "n_shield_pcm_activations"]].mean()
    fig, ax = plt.subplots(figsize=(8, 4)); x = np.arange(len(g))
    ax.bar(x - .2, g.n_shield_water_activations, .4, label="water-side shield (72 C)"); ax.bar(x + .2, g.n_shield_pcm_activations, .4, label="PCM-side charge block (62 C)")
    ax.set_xticks(x); ax.set_xticklabels(g.index, fontsize=8); ax.set_ylabel("Mean activations (sub-steps / yr)"); ax.set_title("Safety shield activity per design (mean over 120 draws)"); ax.legend(frameon=False)
    save(fig, "fig25_shield_split")


def fig28_sizing():
    r = csv("phase8/robustness_results.csv")
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    for c in REG:
        g = r[r.cluster_id == c]; ax.scatter(g.plain_solar_fraction, g.solar_fraction, s=8, alpha=.5, color=RC[c], label=f"R{c}")
    ax.plot([.25, .45], [.25, .45], "k--", lw=1); ax.axhline(.30, color="#999", lw=.8); ax.set_xlabel("Water-only solar fraction"); ax.set_ylabel("PCM-tank solar fraction")
    ax.set_title("Sizing context: 50 L / 1.5 m2 vs 300 L/day -> SF ~ 0.35"); ax.legend(frameon=False)
    save(fig, "fig28_sizing")


def fig29_sensitivity_tornado():
    r = csv("phase8/robustness_results.csv")
    cols = [c for c in r.columns if c.startswith("scn_") and r[c].dtype != object and c != "scn_year"]
    rho = pd.Series({c: r[c].corr(r.gain_vs_plain_pct, method="spearman") for c in cols}).sort_values()
    rho2 = pd.Series({c: r[c].corr(r.useful_energy_kWh, method="spearman") for c in cols}).reindex(rho.index)
    fig, ax = plt.subplots(figsize=(8, 4.6)); y = np.arange(len(rho))
    ax.barh(y + .2, rho.values, .4, label="paired gain", color="#D55E00"); ax.barh(y - .2, rho2.values, .4, label="useful energy", color="#0072B2")
    ax.set_yticks(y); ax.set_yticklabels([c[4:] for c in rho.index]); ax.set_xlabel("Spearman rho (pooled 1 080 draws)"); ax.set_title("Robustness sensitivity: which uncertain input drives the result"); ax.legend(frameon=False)
    save(fig, "fig29_sensitivity_tornado")


def fig31_hydraulics():
    d = csv("phase5/design_cases.csv"); d = d[d.geometry_valid]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for a in ARRS:
        g = d[d.arrangement == a]; ax.scatter(g.n, g.pressure_drop_pa, s=8, alpha=.5, color=AC[a], label=a)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("N capsules"); ax.set_ylabel("Ergun pressure drop (Pa)"); ax.set_title("Hydraulics never bind (limit 3.5 bar = 350 000 Pa)"); ax.legend(frameon=False)
    save(fig, "fig31_hydraulics_negligible")


def fig32_melt_cycles():
    d = csv("phase5/design_cases.csv"); d = d[d.sim_ok & d.geometry_valid]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].scatter(d.pcm_volume_fraction * 100, d.complete_melt_cycles, s=8, alpha=.5, color="#555"); ax[0].set_xlabel("PCM loading (%)"); ax[0].set_ylabel("Complete melt cycles / yr"); ax[0].set_title("Full melt/freeze cycles")
    ax[1].scatter(d.pcm_volume_fraction * 100, d.mean_f_melt, s=8, alpha=.5, color="#555"); ax[1].set_xlabel("PCM loading (%)"); ax[1].set_ylabel("Mean liquid fraction"); ax[1].set_title("Mean melt state")
    save(fig, "fig32_melt_cycles")


def fig50_weather_inputs():
    inv = ROOT / "data" / "weather" / "point_years" / "assam"
    rows = []
    for f in sorted(inv.rglob("*.csv")):
        try:
            df = pd.read_csv(f, usecols=lambda c: c in ("GHI_Wm2", "T_amb_C"))
            n = f.stem
            yr = [int(t) for t in n.replace("-", "_").split("_") if t.isdigit() and 2010 < int(t) < 2030]
            pt = [t for t in n.split("_") if t.startswith("ASP")] or ["?"]
            rows.append({"year": yr[0] if yr else np.nan, "point": f.parent.name + "/" + n, "ghi": df.GHI_Wm2.mean(), "tamb": df.T_amb_C.mean()})
        except Exception:
            pass
    w = pd.DataFrame(rows).dropna()
    if w.empty:
        raise RuntimeError("no point-year weather files found")
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for pnt, g in w.groupby(w.point.str.contains("0003") * 1 + w.point.str.contains("0036") * 2 + w.point.str.contains("0080") * 3):
        ax[0].plot(g.year, g.ghi, "o-", label={1: "R0", 2: "R1", 3: "R2"}.get(pnt, "?")); ax[1].plot(g.year, g.tamb, "o-")
    ax[0].set_ylabel("Mean GHI (W/m2)"); ax[1].set_ylabel("Mean ambient (C)"); ax[0].legend(frameon=False)
    for a in ax:
        a.set_xlabel("Year"); [a.axvspan(*s, alpha=.07) for s in [(2010.5, 2015.5)]]
    ax[0].set_title("Weather inputs by year (2011-15 shaded = held-out)")
    save(fig, "fig50_weather_inputs")


# ---- Objective 3 / CFD figures are registered by their own modules when results exist ----
def _optional(modname):
    p = ROOT / "scripts" / f"{modname}.py"
    if p.exists():
        runpy.run_path(str(p))


def fig60_o3():
    _optional("o3_plots")


def fig70_cfd():
    _optional("cfd_plots")


FIGS = [fig01_09_base, fig10_chosen_designs, fig08_fraction_response, fig12_gain_vs_pcm_mass, fig15_search_learning, fig17_doe_distribution,
        fig18_screening_anova, fig19_surrogate_heatmap, fig23_controls, fig25_shield_split, fig28_sizing, fig29_sensitivity_tornado,
        fig31_hydraulics, fig32_melt_cycles, fig50_weather_inputs, fig60_o3, fig70_cfd]

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--list" in sys.argv:
        for f in FIGS:
            print(f.__name__)
        sys.exit(0)
    todo = [f for f in FIGS if not args or any(f.__name__.startswith(a) for a in args)]
    ok, bad = [], []
    for f in todo:
        t = time.time()
        try:
            f(); ok.append(f.__name__)
        except Exception as e:
            bad.append((f.__name__, f"{type(e).__name__}: {e}")); traceback.print_exc()
    print(f"\n{len(ok)} ok, {len(bad)} failed")
    for n, e in bad:
        print("  FAILED", n, e)
    sys.exit(1 if bad else 0)
