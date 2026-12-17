"""
scripts/r13_bound_expansion.py - plan O2-11: "any boundary contact triggers a declared bound-expansion diagnostic". In Assam the 40 % PCM
fraction cap binds (Pareto fronts at the cap, g9_boundary_check.csv). This diagnostic evaluates each regime's frozen design (PCM, inner
radius, arrangement) at fractions 0.40, 0.45, 0.50, 0.55, 0.60 with the fraction cap of the geometry check lifted to 0.70 ONLY here, so the
geometry engine (packing, flow passage, spacing) decides what is physically feasible. Explore years, cheap fidelity (150 s, the
representative explore year), every robust anchor, paired with the water-only twin. Diagnostic only: never a selection input, the frozen
designs and the one-shot test are unchanged. Writes results/supp_boundary_above_40pct.csv.
"""
import copy
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import src.optimize.evaluate as E                        # noqa: E402
from src.design.box import flow_fixed                    # noqa: E402
from src.io_utils import load_design_bounds             # noqa: E402

FRACTIONS = (0.40, 0.45, 0.50, 0.55, 0.60)


def main():
    wide = copy.deepcopy(load_design_bounds())
    wide["pcm_volume_fraction"]["max"] = 0.70
    E.geometry_bounds = lambda: wide                     # lift the cap for this diagnostic only
    from src.design.schema import DesignVector
    from src.design.space import capsule_outer_volume_m3, v_tank_m3, wall_m

    def to_design_unclamped(r_in_m, fraction, flow_kg_s, arrangement):   # N follows the requested fraction (no 40 % count clamp)
        return DesignVector(capsule_diameter_m=2.0 * (r_in_m + wall_m()),
                            n_capsule=int(round(fraction * v_tank_m3() / capsule_outer_volume_m3(r_in_m))),
                            flow_rate_kg_s=float(flow_kg_s), capsule_arrangement=arrangement)
    E.to_design = to_design_unclamped
    rows = []
    for c in range(4):
        ch = json.loads((ROOT / f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
        band = json.loads((ROOT / f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["band"]["g_window"]
        for f in FRACTIONS:
            r = E.evaluate_design(c, ch["pcm"], float(ch["R_in_m"]), f, flow_fixed(), ch["arrangement"], purpose="explore", fidelity="cheap")
            rows.append({"regime": c, "pcm": ch["pcm"], "R_in_mm": float(ch["R_in_m"]) * 1000, "arrangement": ch["arrangement"],
                         "fraction_req": f, "valid": r["valid"], "reason": r.get("reason", ""), "N": r.get("N"),
                         "fraction": r.get("fraction"), "g_window": r.get("g_window"), "g_window_worst_anchor": r.get("g_window_worst_anchor"),
                         "d_overheat": r.get("d_overheat"), "t_pcm_max": r.get("t_pcm_max"), "t_water_max": r.get("t_water_max"),
                         "pcm_mass_kg": r.get("pcm_mass_kg"), "feasible": r.get("feasible"), "band_g_window": band})
            print(c, f, r["valid"], r.get("reason", ""), round(r.get("g_window") or 0, 1), flush=True)
    t = pd.DataFrame(rows)
    t.to_csv(ROOT / "results/supp_boundary_above_40pct.csv", index=False)
    print(t[["regime", "fraction_req", "valid", "N", "g_window", "d_overheat", "t_pcm_max", "feasible"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
