"""scripts/g31_criteria_export.py - Assam regime 0 'design criteria' study (the optimum + six alternatives, same idea as the Tamil Nadu Fluent criteria study),
evaluated in the node model, and the kernel inputs of each design exported for the MATLAB discharge simulation (matlab_criteria/crit_<k>.mat).
Gain = paired g_window on the select years 2020-2021, centre anchor (same metric as the O2 funnel); flow fixed at 0.030 kg/s (rule R6).
Writes results/g31_criteria_r0.csv. Consistency/visualisation study; it does not change or re-select any design."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.io import savemat
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import src.simulation.tank_model_multinode as tm
from src.design.space import capsule_outer_volume_m3, to_design
from src.optimize.evaluate import evaluate_design

ch = json.loads(Path("results/g10_selection_r0.json").read_text(encoding="utf-8"))["chosen"]
PCM, FLOW, ARR = ch["pcm"], ch["flow"], ch["arrangement"]
V_TANK = 0.100
frac_for_n = lambda r, n: n * capsule_outer_volume_m3(r) / V_TANK
cand = pd.read_csv("results/g10_selection_candidates_r0.csv"); cand = cand[cand.pcm.str.contains("OM46") & cand.feasible_select]
tgt = 0.85 * ch["g_window"]; mid = cand.iloc[(cand.g_window - tgt).abs().argmin()]
R0, N0 = ch["R_in_m"], ch["N"]
S = [
 ("0 OPTIMAL (reference)", dict(r=R0, f=ch["fraction"], a=ARR), "the funnel winner for regime 0"),
 ("1 MAX of every parameter", dict(r=0.040, f=0.40, a="staggered"), "largest capsule radius and the 40 % fraction cap, staggered"),
 ("2 MIN of every parameter", dict(r=0.010, f=0.02, a="single-layer"), "smallest radius, 2 % fraction, single-layer"),
 ("3 NOT optimal, but working", dict(r=float(mid.R_in_m), f=float(mid.fraction), a=str(mid.arrangement)), f"a real evaluated candidate from the O2 search ({100*float(mid.g_window)/ch['g_window']:.0f} % of the optimal gain)"),
 ("4 25 % of the optimal PCM", dict(r=R0, f=frac_for_n(R0, round(0.25 * N0)), a=ARR), "25 % of the optimal capsule count"),
 ("5 10 % of the optimal PCM", dict(r=R0, f=frac_for_n(R0, round(0.10 * N0)), a=ARR), "10 % of the optimal capsule count"),
 ("6 50 % of the optimal PCM", dict(r=R0, f=frac_for_n(R0, round(0.50 * N0)), a=ARR), "50 % of the optimal capsule count"),
]
cap = {}; orig = tm._kernel
def spy(*a):
    res = orig(*a); cap["args"] = a; return res
tm._kernel = spy
rows = []
for k, (name, d, why) in enumerate(S):
    res = evaluate_design(0, PCM, d["r"], d["f"], FLOW, d["a"], purpose="select", years=[2020, 2021], anchor="center")
    if not res.get("valid", True):
        print(k, name, "INVALID", res.get("reason")); continue
    names = ["ghi_unused", "tamb", "hod", "coll_a", "coll_b", "coll_circ", "demand24", "m_w", "n_caps", "loss_ua", "P", "T0", "h0", "use_h0"]
    a = {n: np.atleast_1d(np.asarray(v, dtype=float)) for n, v in zip(names, cap["args"])}
    # keep only what the discharge needs (the weather arrays are not used)
    keep = {n: a[n] for n in ("m_w", "n_caps", "loss_ua", "P")}
    keep.update(R_in=d["r"], N=res["N"], fraction=res["fraction"], g_window=res["g_window"], pcm_mass=res["pcm_mass_kg"], name=name, arrangement=d["a"])
    savemat(f"matlab_criteria/crit_{k}.mat", keep)
    rows.append(dict(k=k, name=name, rule=why, R_in_mm=round(d["r"] * 1000, 2), fraction=round(res["fraction"], 4), N=res["N"], arrangement=d["a"], pcm_mass_kg=round(res["pcm_mass_kg"], 2),
                     g_window_kWh=round(res["g_window"], 2), g_annual_kWh=round(res["g_annual"], 2), d_overheat_h=round(res["d_overheat"], 1), t_pcm_max=round(res["t_pcm_max"], 1)))
    print(rows[-1], flush=True)
df = pd.DataFrame(rows); df["pct_of_optimal_gain"] = (100 * df.g_window_kWh / df.g_window_kWh.iloc[0]).round(1)
df.to_csv("results/g31_criteria_r0.csv", index=False); print(df.to_string(index=False))
