"""
scripts/l8_criteria.py - L8 seven-criteria study around the NEW optimum (plan section 6, the Tamil Nadu criteria study re-run for Assam):
optimal, max-all, min-all, 80 capsules, 30 capsules, 10 % and 50 % of optimal (capsule count at the optimal radius). Reference optimum:
regime 1 (largest population; the four regime optima are the same PCM at 40 % and R_in 29.9-30.8 mm). The kWh numbers come from the node
model (paired g_window / g_annual / d_overheat on the select years 2020-2021, centre anchor, flow 0.030 kg/s) - never from Fluent.
Writes results/l8_criteria_r1.csv and cfd_ansys/whole_tank/specs/crit<k>.json (inputs of the Fluent 2-D proxy discharge).
A consistency/visualisation study; it does not change or re-select any design.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.design.space import capsule_outer_volume_m3      # noqa: E402
from src.optimize.evaluate import evaluate_design         # noqa: E402

REG = 1
ch = json.loads((ROOT / f"results/g10_selection_r{REG}.json").read_text(encoding="utf-8"))["chosen"]
PCM, FLOW, ARR, R0, N0 = ch["pcm"], ch["flow"], ch["arrangement"], float(ch["R_in_m"]), int(ch["N"])
V_TANK = 0.100


def frac_for_n(r, n):
    return n * capsule_outer_volume_m3(r) / V_TANK


S = [("0 optimal", R0, float(ch["fraction"]), ARR),
     ("1 max-all", 0.040, 0.40, ARR),
     ("2 min-all", 0.010, 0.02, ARR),
     ("3 80 capsules", R0, frac_for_n(R0, 80), ARR),
     ("4 30 capsules", R0, frac_for_n(R0, 30), ARR),
     ("5 10 % of optimal", R0, frac_for_n(R0, round(0.10 * N0)), ARR),
     ("6 50 % of optimal", R0, frac_for_n(R0, round(0.50 * N0)), ARR)]


def main():
    rows = []
    spec_dir = ROOT / "cfd_ansys/whole_tank/specs"; spec_dir.mkdir(parents=True, exist_ok=True)
    for k, (name, r, f, a) in enumerate(S):
        res = evaluate_design(REG, PCM, r, f, FLOW, a, purpose="select", anchors=("center",))
        row = {"k": k, "criterion": name, "pcm": PCM, "R_in_mm": r * 1000, "fraction_req": f, "arrangement": a, "valid": res["valid"],
               "reason": res.get("reason", ""), "N": res.get("N"), "fraction": res.get("fraction"),
               **{m: res.get(m) for m in ("g_window", "g_annual", "d_overheat", "t_pcm_max", "t_water_max", "pcm_mass_kg")}}
        rows.append(row)
        if res["valid"]:
            (spec_dir / f"crit{k}.json").write_text(json.dumps({"criterion": name, "regime": REG, "pcm": PCM, "R_in_m": r, "N": int(res["N"]),
                                                                "fraction": float(res["fraction"]), "arrangement": a,
                                                                "pcm_card": "cfd_ansys/cases/l8_n_Tricosane.json"}, indent=1), encoding="utf-8")
        print(name, {q: (round(v, 2) if isinstance(v, float) else v) for q, v in row.items() if q in ("valid", "N", "g_window", "d_overheat", "reason")}, flush=True)
    pd.DataFrame(rows).to_csv(ROOT / f"results/l8_criteria_r{REG}.csv", index=False)


if __name__ == "__main__":
    main()
