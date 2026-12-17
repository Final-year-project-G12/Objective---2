"""
scripts/r3b_merge_verification.py  -  merge the per-regime L3 files and evaluate gate G1 (plan R5, 4.2)
=======================================================================================================
Reads results/l3_timestep_r<c>.csv, l3_nodes_r<c>.csv, l3_standing_loss_r<c>.csv for every regime and writes
results/l3_timestep.csv, l3_nodes.csv, l3_standing_loss.csv and l3_gate.csv.

Gate (declared in the plan, not tuned): per regime and case, the production step is the coarsest dt whose NEXT halving changes
E_del45_window by < 0.05 %; the search step 150 s is kept only if its feasibility decisions (PCM <= 65 C, water <= 75 C) equal those
at the production step; energy residual <= 0.1 %; IS 12976 standing loss <= 8 K in 16 h. The 10 vs 20 node shift is reported for the band.
Usage: python scripts/r3b_merge_verification.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.weather.inventory import REGIMES     # noqa: E402

RES = ROOT / "results"
TOL_PCT, RESID_PCT = 0.05, 0.1


def main():
    ts = pd.concat([pd.read_csv(RES / f"l3_timestep_r{c}.csv") for c in REGIMES], ignore_index=True)
    nd = pd.concat([pd.read_csv(RES / f"l3_nodes_r{c}.csv") for c in REGIMES], ignore_index=True)
    sl = pd.concat([pd.read_csv(RES / f"l3_standing_loss_r{c}.csv") for c in REGIMES], ignore_index=True)
    ts.to_csv(RES / "l3_timestep.csv", index=False)
    nd.to_csv(RES / "l3_nodes.csv", index=False)
    sl.to_csv(RES / "l3_standing_loss.csv", index=False)
    rows = []
    for (c, case), g in ts.groupby(["regime", "case"]):
        g = g.sort_values("dt_s", ascending=False).reset_index(drop=True)
        prod = None
        for i in range(len(g) - 1):
            if abs(g.loc[i + 1, "chg_E_del45_window_kWh_pct"]) < TOL_PCT:
                prod = float(g.loc[i, "dt_s"])
                break
        feas = lambda r: (r.t_water_max <= 75.0) and (case == "plain" or r.t_pcm_max <= 65.0)     # noqa: E731
        f150 = feas(g[g.dt_s == 150].iloc[0])
        fprod = feas(g[g.dt_s == prod].iloc[0]) if prod is not None else None
        n10 = nd[(nd.regime == c) & (nd.case == case) & (nd.n_nodes == 10)].iloc[0]
        n20 = nd[(nd.regime == c) & (nd.case == case) & (nd.n_nodes == 20)].iloc[0]
        rows.append({"regime": c, "case": case, "production_dt_s": prod, "feasible_150": f150, "feasible_prod": fprod,
                     "search_150_ok": f150 == fprod, "max_residual_pct": float(g.residual_pct.abs().max()),
                     "residual_ok": float(g.residual_pct.abs().max()) <= RESID_PCT,
                     "node_shift_E_del45_window_pct": 100 * (n20.E_del45_window_kWh / n10.E_del45_window_kWh - 1),
                     "node_shift_g_window_kWh": (n20.get("g_window_kWh", float("nan")) - n10.get("g_window_kWh", float("nan")))})
    gate = pd.DataFrame(rows)
    sl_ok = sl.groupby("regime")["pass"].all().rename("standing_loss_ok")
    gate = gate.merge(sl_ok, left_on="regime", right_index=True)
    # plan R5: the production step must pass for EVERY case of the regime -> the finest per-case production step;
    # the declared report step (design_space model.report_timestep_s, 37.5 s) is kept if it is at or below that step
    reg = gate.groupby("regime").production_dt_s.min().rename("regime_coarsest_passing_dt_s")
    gate = gate.merge(reg, left_on="regime", right_index=True)
    from src.design.box import full_dt
    gate["report_dt_s"] = full_dt()
    gate["report_dt_ok"] = gate.report_dt_s <= gate.regime_coarsest_passing_dt_s
    gate["G1_pass"] = gate.production_dt_s.notna() & gate.search_150_ok & gate.residual_ok & gate.standing_loss_ok & gate.report_dt_ok
    gate.to_csv(RES / "l3_gate.csv", index=False)
    print(gate.round(3).to_string(index=False))
    print("\nG1:", "PASS" if gate.G1_pass.all() else "FAIL", "| production dt:", sorted(gate.production_dt_s.dropna().unique()))


if __name__ == "__main__":
    main()
