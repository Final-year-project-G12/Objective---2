"""Twin vs Python reference (full year 2023, 3 regimes, 3 arms): max temperature difference, annual energy, identical actions."""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from twin.core import load_params, load_policy, run_loop

rows = []
for cid in (0, 1, 2):
    P = load_params(cid); ref = pd.read_csv(ROOT / "export" / f"r{cid}" / "reference_2023.csv")
    for arm, plain, pol in (("plain", True, None), ("b0", False, None), ("ppo", False, load_policy(cid, "ppo"))):
        t = time.time(); s, df, _ = run_loop(P, policy=pol, plain=plain, interlock=False)
        r = ref[ref.arm == arm].reset_index(drop=True)
        dTw = np.abs(df.T_w.values - r.T_w.values).max(); dTp = np.abs(df.T_p.values - r.T_p.values).max()
        e_ref = r.q_load_J.sum() / 3.6e6; same = float((df.pump.values == r.pump.values).mean() * (df["mode"].values == r["mode"].values).mean())
        rows.append({"regime": cid, "arm": arm, "max_dT_water_C": dTw, "max_dT_pcm_C": dTp, "delivered_twin_kWh": s["delivered_kWh"], "delivered_python_kWh": e_ref,
                     "rel_diff": abs(s["delivered_kWh"] - e_ref) / e_ref, "identical_actions_pct": 100 * float(((df.pump.values == r.pump.values) & (df["mode"].values == r["mode"].values)).mean()),
                     "shield_twin": s["shield_water_substeps"], "shield_python": int(r.sh_w.sum()), "seconds": time.time() - t})
        print(rows[-1], flush=True)
out = pd.DataFrame(rows); (ROOT / "results").mkdir(exist_ok=True); out.to_csv(ROOT / "results" / "validation_twin_vs_python.csv", index=False)
print(out.round(10).to_string())
