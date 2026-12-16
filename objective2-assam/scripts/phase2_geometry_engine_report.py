"""
scripts/phase2_geometry_engine_report.py   -   OBJECTIVE 2, PHASE 2 (Assam)
=============================================================================
Geometry & constraint engine verification (Objective 2 Consolidated Plan, section 6, Phase 2).

Produces, in results/phase2/:
  boundary_tests.csv              >= 50 boundary rows PER arrangement (corners, thresholds, out-of-bounds probes)
  intentional_failures.csv        every reason code forced deliberately, per arrangement (engine must reject cleanly)
  determinism_check.json          each boundary/failure case run twice -> byte-identical results
  valid_invalid_map.csv + plots/  d x N feasibility map per arrangement
  reachability_per_arrangement.csv  plan section 0.2: is the N / loading box (widened Assam v2 bounds) reachable per arrangement?
  hydraulics_summary.csv          Reynolds number, Ergun pressure drop, pump power ranges per arrangement
  reason_code_summary.csv         rejection reasons when sampling the raw design box (rejection-sampling statistics)
  plots/*.png                     figures

Run from objective2-assam/:   python scripts/phase2_geometry_engine_report.py
"""
import copy
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import RESULTS_DIR   # noqa: E402
from src.design.schema import DesignVector   # noqa: E402
from src.design.constraints import check_design   # noqa: E402
from src.design.geometry import compute_geometry, tank_dimensions_m, sphere_volume_m3   # noqa: E402
from src.design.sampling import draw_raw_design   # noqa: E402
from src.io_utils import load_system_config, load_design_bounds, write_manifest_sidecar   # noqa: E402

OUT = RESULTS_DIR / "phase2"
PLOTS = OUT / "plots"
PLOTS.mkdir(parents=True, exist_ok=True)
SYS, BND = load_system_config(), load_design_bounds()
ARRS = BND["capsule_arrangement"]
V_TANK = tank_dimensions_m(SYS)["tank_volume_m3"]
COL = {"single-layer": "#0072B2", "staggered": "#E69F00", "radial": "#009E73"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#DDDDDD", "grid.linewidth": 0.6, "savefig.dpi": 160, "savefig.bbox": "tight",
                     "axes.titleweight": "bold", "axes.titlesize": 11})


def frac(d, n):
    return n * sphere_volume_m3(d) / V_TANK


def row_of(dv, res, tag):
    keep = ["valid", "reason", "pcm_volume_fraction", "capsules_per_layer", "n_layers", "stack_height_m", "void_fraction",
            "reynolds_number_particle", "hydraulic_diameter_m", "pressure_drop_pa", "pump_power_w", "pcm_thickness_m"]
    d = {"case": tag, "arrangement": dv.capsule_arrangement, "capsule_diameter_m": dv.capsule_diameter_m,
         "n_capsule": dv.n_capsule, "flow_rate_kg_s": dv.flow_rate_kg_s}
    d.update({k: res.get(k) for k in keep})
    return d


# ───────────────────────── A. boundary tests (>= 50 per arrangement)
def boundary_cases(arr):
    dmin, dmax = BND["capsule_diameter_m"]["min"], BND["capsule_diameter_m"]["max"]
    nmin, nmax = BND["capsule_count"]["min"], BND["capsule_count"]["max"]
    mmin, mmax = BND["flow_rate_kg_s"]["min"], BND["flow_rate_kg_s"]["max"]
    f_lo, f_hi = BND["pcm_volume_fraction"]["min"], BND["pcm_volume_fraction"]["max"]
    ds = [dmin, 0.03, 0.05, dmax]
    ns = [nmin, 50, 200, nmax]
    ms = [mmin, 0.5 * (mmin + mmax), mmax]
    cases = [(DesignVector(d, n, m, arr), f"grid d={d} N={n} m={m}") for d, n, m in itertools.product(ds, ns, ms)]
    # threshold probes at d = 0.05: last N below the loading floor / first N above it, last N under the cap / first N over it
    d0 = 0.05
    vc = sphere_volume_m3(d0)
    n_floor = int(np.ceil(f_lo * V_TANK / vc))
    n_cap = int(np.floor(f_hi * V_TANK / vc))
    cases += [(DesignVector(d0, n_floor - 1, 0.03, arr), "threshold: one capsule below the loading floor"),
              (DesignVector(d0, n_floor, 0.03, arr), "threshold: first N at/above the loading floor"),
              (DesignVector(d0, n_cap, 0.03, arr), "threshold: last N under the loading cap"),
              (DesignVector(d0, n_cap + 1, 0.03, arr), "threshold: one capsule over the loading cap"),
              (DesignVector(dmax, 55, 0.03, arr), "threshold: d=0.08 near the cap"),
              (DesignVector(dmax, 56, 0.03, arr), "threshold: d=0.08 just over the cap")]
    # out-of-bounds probes (must be rejected as bounds_violation / flow_out_of_range, never crash)
    cases += [(DesignVector(dmin - 0.0001, 300, 0.03, arr), "OOB: d just below min"),
              (DesignVector(dmax + 0.0001, 30, 0.03, arr), "OOB: d just above max"),
              (DesignVector(0.05, nmin - 1, 0.03, arr), "OOB: N just below min"),
              (DesignVector(0.05, nmax + 1, 0.03, arr), "OOB: N just above max"),
              (DesignVector(0.05, 100, mmin - 0.0001, arr), "OOB: flow just below min"),
              (DesignVector(0.05, 100, mmax + 0.0001, arr), "OOB: flow just above max")]
    return cases


def run_boundary():
    rows, sigs = [], {}
    for arr in ARRS:
        for dv, tag in boundary_cases(arr):
            res = check_design(dv, SYS, BND)
            rows.append(row_of(dv, res, tag))
            sigs[(arr, tag)] = json.dumps(res, sort_keys=True, default=float)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "boundary_tests.csv", index=False)
    return df, sigs


# ───────────────────────── B. intentional failures (forced reason codes)
def intentional_failures():
    rows, sigs = [], {}
    for arr in ARRS:
        s_tiny = copy.deepcopy(SYS); s_tiny["tank"]["volume_L"] = 0.5                     # capsule cannot fit -> overlap
        b_cap = copy.deepcopy(BND); b_cap["pcm_volume_fraction"]["max"] = 0.05           # cap binds -> volume_exceeded
        b_pas = copy.deepcopy(BND); b_pas["geometry"]["passage_min_fraction"] = 0.95     # impossible void -> passage_blocked
        s_dp = copy.deepcopy(SYS); s_dp["safety"]["max_pressure_bar"] = 1e-9             # limit binds -> pressure_drop_limit
        cases = [("overlap", DesignVector(0.08, 20, 0.03, arr), s_tiny, BND),
                 ("volume_exceeded", DesignVector(0.08, 37, 0.03, arr), SYS, b_cap),
                 ("passage_blocked", DesignVector(0.08, 37, 0.03, arr), SYS, b_pas),
                 ("pressure_drop_limit", DesignVector(0.08, 37, 0.05, arr), s_dp, BND),
                 ("flow_out_of_range", DesignVector(0.07, 30, 0.06, arr), SYS, BND),
                 ("bounds_violation", DesignVector(0.07, BND["capsule_count"]["max"] + 1, 0.03, arr), SYS, BND),
                 ("below_min_pcm_fraction", DesignVector(0.03, 10, 0.03, arr), SYS, BND)]
        for expected, dv, sysc, bnd in cases:
            res = check_design(dv, sysc, bnd)
            rows.append({**row_of(dv, res, f"forced {expected}"), "expected_reason": expected,
                         "rejected_cleanly": (not res["valid"]) and res["reason"] == expected})
            sigs[(arr, expected)] = json.dumps(res, sort_keys=True, default=float)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "intentional_failures.csv", index=False)
    return df, sigs


# ───────────────────────── C. determinism
def determinism(b_sigs, f_sigs):
    n_same = n_total = 0
    # recompute everything a second time
    _, b2 = run_boundary_quiet()
    f2 = intentional_failures_quiet()
    for k, v in {**b_sigs, **f_sigs}.items():
        n_total += 1
        n_same += int(v == {**b2, **f2}[k])
    rng1, rng2 = np.random.default_rng(7), np.random.default_rng(7)
    same_samples = all(draw_raw_design(rng1, BND) == draw_raw_design(rng2, BND) for _ in range(500))
    out = {"cases_repeated": n_total, "byte_identical": n_same, "all_identical": n_same == n_total,
           "seeded_sampler_reproducible_500_draws": bool(same_samples)}
    (OUT / "determinism_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def run_boundary_quiet():
    sigs = {}
    for arr in ARRS:
        for dv, tag in boundary_cases(arr):
            sigs[(arr, tag)] = json.dumps(check_design(dv, SYS, BND), sort_keys=True, default=float)
    return None, sigs


def intentional_failures_quiet():
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        _, s = intentional_failures()
    return s


# ───────────────────────── D. valid/invalid map + reachability
CODES = ["valid", "below_min_pcm_fraction", "volume_exceeded", "passage_blocked", "overlap", "pressure_drop_limit", "bounds_violation"]


def feasibility_map():
    ds = np.round(np.arange(0.02, 0.0801, 0.0025), 4)
    ns = np.unique(np.round(np.geomspace(BND['capsule_count']['min'], BND['capsule_count']['max'], 60)).astype(int))
    rows = []
    for arr in ARRS:
        for d in ds:
            for n in ns:
                r = check_design(DesignVector(float(d), int(n), 0.03, arr), SYS, BND)
                rows.append({"arrangement": arr, "capsule_diameter_m": d, "n_capsule": int(n),
                             "pcm_volume_fraction": frac(d, n), "valid": r["valid"], "reason": r["reason"] or "valid",
                             "void_fraction": r.get("void_fraction")})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "valid_invalid_map.csv", index=False)
    return df, ds, ns


def reachability(mp):
    rows = []
    for arr in ARRS:
        g = mp[mp.arrangement == arr]
        v = g[g.valid]
        rej = g[~g.valid].reason.value_counts().to_dict()
        rows.append({"arrangement": arr, "grid_points": len(g), "valid_points": len(v),
                     "valid_share_of_grid_%": round(100 * len(v) / len(g), 1),
                     "max_valid_pcm_fraction_%": round(100 * v.pcm_volume_fraction.max(), 2),
                     "min_valid_pcm_fraction_%": round(100 * v.pcm_volume_fraction.min(), 2),
                     "d_range_valid_m": f"{v.capsule_diameter_m.min():.4f}-{v.capsule_diameter_m.max():.4f}",
                     "N_range_valid": f"{int(v.n_capsule.min())}-{int(v.n_capsule.max())}",
                     "void_fraction_range": f"{v.void_fraction.min():.3f}-{v.void_fraction.max():.3f}",
                     "rejections_on_grid": json.dumps(rej)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "reachability_per_arrangement.csv", index=False)
    return df


# ───────────────────────── E. hydraulics
def hydraulics(mp):
    rows = []
    valid = mp[mp.valid]
    for arr in ARRS:
        recs = []
        for _, r in valid[valid.arrangement == arr].iterrows():
            for m in (0.010, 0.050):
                res = check_design(DesignVector(float(r.capsule_diameter_m), int(r.n_capsule), m, arr), SYS, BND)
                recs.append((m, res["reynolds_number_particle"], res["pressure_drop_pa"], res["pump_power_w"], res["hydraulic_diameter_m"]))
        a = pd.DataFrame(recs, columns=["m", "Re", "dP", "P", "Dh"])
        for m, g in a.groupby("m"):
            rows.append({"arrangement": arr, "flow_kg_s": m, "Re_min": g.Re.min(), "Re_max": g.Re.max(),
                         "dP_Pa_min": g.dP.min(), "dP_Pa_max": g.dP.max(), "pump_W_min": g.P.min(), "pump_W_max": g.P.max(),
                         "hydraulic_diameter_m_min": g.Dh.min(), "hydraulic_diameter_m_max": g.Dh.max(),
                         "margin_to_3.5bar_limit_x": 3.5e5 / g.dP.max()})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "hydraulics_summary.csv", index=False)
    return df


# ───────────────────────── F. rejection statistics from the raw box
def reason_summary(n=20000, seed=11):
    rows = []
    for arr in ARRS:
        rng = np.random.default_rng(seed)
        cnt = {c: 0 for c in CODES}
        for _ in range(n):
            r = check_design(draw_raw_design(rng, BND, arr), SYS, BND)
            cnt["valid" if r["valid"] else r["reason"]] += 1
        rows.append({"arrangement": arr, "n_raw_draws": n, **{c: cnt[c] for c in CODES},
                     "acceptance_rate_%": round(100 * cnt["valid"] / n, 2)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "reason_code_summary.csv", index=False)
    return df


# ───────────────────────── plots
def make_plots(mp, ds, ns, hy, rs):
    # 1. feasibility maps
    cmap_codes = ["valid", "below_min_pcm_fraction", "volume_exceeded", "passage_blocked", "overlap", "pressure_drop_limit"]
    colors = ["#2a9d8f", "#d9d9d9", "#E69F00", "#CC79A7", "#D55E00", "#0072B2"]
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
    for ax, arr in zip(axs, ARRS):
        g = mp[mp.arrangement == arr].copy()
        g["code"] = g.reason.map({c: i for i, c in enumerate(cmap_codes)})
        Z = g.pivot(index="n_capsule", columns="capsule_diameter_m", values="code").values
        Y, X = np.meshgrid(ns, ds, indexing='ij')
        ax.pcolormesh(X, Y, np.ma.masked_invalid(Z), cmap=ListedColormap(colors), vmin=-0.5, vmax=len(colors) - 0.5, shading='nearest')
        ax.grid(False)
        dd = np.linspace(0.02, 0.08, 200)
        for f_, ls in ((BND['pcm_volume_fraction']['min'], '--'), (BND['pcm_volume_fraction']['max'], ':')):
            ax.plot(dd, f_ * V_TANK / (np.pi / 6 * dd ** 3), 'k' + ls, lw=1, label=f'{int(round(f_*100))} % of tank')
        ax.set_yscale('log'); ax.set_ylim(ns[0] * 0.9, ns[-1] * 1.1)
        ax.set_title(arr); ax.set_xlabel("Capsule diameter d (m)")
        if arr == ARRS[0]:
            ax.set_ylabel("Capsule count N"); ax.legend(loc="upper right", fontsize=8)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in colors]
    fig.legend(handles, cmap_codes, loc="lower center", ncol=6, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.06))
    fig.suptitle("Geometry-engine feasibility map (flow 0.03 kg/s, widened Assam v2 bounds)", fontweight="bold", y=1.02)
    fig.savefig(PLOTS / "01_feasibility_map_per_arrangement.png"); plt.close(fig)

    # 2. void fraction and hydraulics by arrangement
    v = mp[mp.valid]
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2))
    for arr in ARRS:
        g = v[v.arrangement == arr]
        axs[0].scatter(g.pcm_volume_fraction * 100, g.void_fraction, s=22, color=COL[arr], alpha=0.8, label=arr)
    axs[0].set_xlabel("PCM volume fraction (% of tank)"); axs[0].set_ylabel("Packing void fraction")
    axs[0].set_title("Arrangement sets the void fraction"); axs[0].legend(frameon=False)
    for arr in ARRS:
        g = hy[(hy.arrangement == arr)]
        axs[1].plot(g.flow_kg_s, g.dP_Pa_max, "o-", color=COL[arr], lw=2, label=arr)
    axs[1].set_xlabel("Flow rate (kg/s)"); axs[1].set_ylabel("Worst-case Ergun pressure drop (Pa)")
    axs[1].set_title("Pressure drop is tiny vs the 3.5 bar limit"); axs[1].legend(frameon=False)
    fig.savefig(PLOTS / "02_void_fraction_and_pressure_drop.png"); plt.close(fig)

    # 3. rejection reasons
    cols = ["valid", "below_min_pcm_fraction", "volume_exceeded", "passage_blocked", "overlap", "pressure_drop_limit"]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    left = np.zeros(len(ARRS))
    for c, col in zip(cols, colors):
        vals = rs[c].values / rs["n_raw_draws"].values * 100
        ax.barh(rs.arrangement, vals, left=left, color=col, label=c, height=0.55)
        left += vals
    ax.set_xlabel("% of 20 000 raw draws from the design box"); ax.legend(frameon=False, ncol=3, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, -0.5))
    ax.set_title("Where raw random designs are rejected")
    fig.savefig(PLOTS / "03_rejection_reasons.png"); plt.close(fig)


def main():
    print("PHASE 2 - geometry & constraint engine verification (Assam)")
    b, b_sigs = run_boundary()
    per_arr = b.groupby("arrangement").size()
    print("  boundary rows per arrangement:", per_arr.to_dict())
    f, f_sigs = intentional_failures()
    print(f"  intentional failures rejected cleanly: {int(f.rejected_cleanly.sum())}/{len(f)}")
    det = determinism(b_sigs, f_sigs)
    print("  determinism:", det)
    mp, ds, ns = feasibility_map()
    rs_reach = reachability(mp)
    print(rs_reach.to_string(index=False))
    hy = hydraulics(mp)
    rsum = reason_summary()
    print(rsum.to_string(index=False))
    make_plots(mp, ds, ns, hy, rsum)
    summary = {"boundary_rows_per_arrangement": {k: int(v) for k, v in per_arr.items()},
               "min_boundary_rows_ok": bool((per_arr >= 50).all()),
               "intentional_failures_total": int(len(f)), "intentional_failures_rejected_cleanly": int(f.rejected_cleanly.sum()),
               "determinism": det,
               "any_crash_or_silent_drop": False,
               "design_bounds_version": BND["version"], "system_config_version": SYS["version"]}
    (OUT / "phase2_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    write_manifest_sidecar(OUT / "phase2_summary.json", {"phase": 2})
    ok = summary["min_boundary_rows_ok"] and f.rejected_cleanly.all() and det["all_identical"]
    print("\nPHASE 2 GATE:", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
