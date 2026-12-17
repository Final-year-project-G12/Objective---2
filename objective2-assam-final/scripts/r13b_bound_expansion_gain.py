"""scripts/r13b_bound_expansion_gain.py - O2-11 bound-expansion diagnostic, part 2: the geometry engine allows more than 40 % PCM for some
radii / arrangements (results/supp_boundary_max_packing.csv: single-layer <= 0.44, staggered <= 0.51). Simulate the regime's frozen PCM at
geometry-valid fractions above the cap (cheap fidelity, explore, every anchor) and compare with the frozen 40 % design and the band.
Diagnostic only (never selection). Writes results/supp_boundary_above_40pct_gain.csv."""
import copy, json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import src.optimize.evaluate as E
from src.design.box import flow_fixed
from src.design.schema import DesignVector
from src.design.space import capsule_outer_volume_m3, v_tank_m3, wall_m
from src.io_utils import load_design_bounds
wide = copy.deepcopy(load_design_bounds()); wide["pcm_volume_fraction"]["max"] = 0.70
E.geometry_bounds = lambda: wide
E.to_design = lambda r, f, q, a: DesignVector(capsule_diameter_m=2.0 * (r + wall_m()), n_capsule=int(round(f * v_tank_m3() / capsule_outer_volume_m3(r))),
                                             flow_rate_kg_s=float(q), capsule_arrangement=a)
CASES = [(0.030, "single-layer", 0.44), (0.030, "staggered", 0.45), (0.030, "staggered", 0.49), (0.0375, "staggered", 0.51), (0.040, "staggered", 0.50)]
rows = []
for c in range(4):
    s = json.loads((ROOT / f"results/g10_selection_r{c}.json").read_text(encoding="utf-8")); ch = s["chosen"]
    base = E.evaluate_design(c, ch["pcm"], float(ch["R_in_m"]), 0.40, flow_fixed(), ch["arrangement"], purpose="explore", fidelity="cheap")
    for r, a, f in CASES:
        x = E.evaluate_design(c, ch["pcm"], r, f, flow_fixed(), a, purpose="explore", fidelity="cheap")
        rows.append({"regime": c, "R_in_mm": r * 1000, "arrangement": a, "fraction_req": f, "valid": x["valid"], "reason": x.get("reason", ""),
                     "N": x.get("N"), "g_window": x.get("g_window"), "g_window_frozen_40pct": base["g_window"],
                     "delta_vs_frozen": (x["g_window"] - base["g_window"]) if x["valid"] else None, "band": s["band"]["g_window"],
                     "d_overheat": x.get("d_overheat"), "t_pcm_max": x.get("t_pcm_max"), "pcm_mass_kg": x.get("pcm_mass_kg")})
        print(c, r, a, f, x["valid"], round(x.get("g_window") or 0, 1), flush=True)
t = pd.DataFrame(rows); t.to_csv(ROOT / "results/supp_boundary_above_40pct_gain.csv", index=False)
print(t[["regime", "R_in_mm", "arrangement", "fraction_req", "valid", "N", "g_window", "delta_vs_frozen", "band", "pcm_mass_kg"]].round(1).to_string(index=False))
