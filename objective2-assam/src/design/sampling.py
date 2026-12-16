"""
src/design/sampling.py
=======================
`sample_feasible_design()` - rejection sampling performed INSIDE the engine, so callers never filter after the
fact (Objective 2 plan, section 6 Phase 2, item 7). Every returned design has already passed
constraints.check_design (bounds -> overlap -> volume -> passage -> pressure drop -> flow).

Free variables sampled: capsule diameter d (continuous), capsule count N (integer), flow rate (continuous) and
arrangement (categorical). PCM thickness (= d/2) and PCM volume fraction are DERIVED, never sampled.

Deterministic for a given numpy Generator state.
"""
from collections import Counter
from typing import Optional

import numpy as np

from src.design.schema import DesignVector
from src.design.constraints import check_design
from src.io_utils import load_system_config, load_design_bounds


def draw_raw_design(rng: np.random.Generator, bounds: dict, arrangement: Optional[str] = None) -> DesignVector:
    d = rng.uniform(bounds["capsule_diameter_m"]["min"], bounds["capsule_diameter_m"]["max"])
    n = int(rng.integers(bounds["capsule_count"]["min"], bounds["capsule_count"]["max"] + 1))
    m = rng.uniform(bounds["flow_rate_kg_s"]["min"], bounds["flow_rate_kg_s"]["max"])
    arr = arrangement or bounds["capsule_arrangement"][int(rng.integers(0, len(bounds["capsule_arrangement"])))]
    return DesignVector(capsule_diameter_m=float(d), n_capsule=n, flow_rate_kg_s=float(m), capsule_arrangement=arr)


def sample_feasible_design(rng: np.random.Generator, arrangement: Optional[str] = None, max_tries: int = 100000,
                           system_config: dict = None, design_bounds: dict = None):
    """Returns (design, geometry_result, info). info = {'n_tries', 'rejected_reasons': Counter}.
    Raises RuntimeError if no feasible design is found in `max_tries` (never returns an infeasible design)."""
    system_config = system_config or load_system_config()
    bounds = design_bounds or load_design_bounds()
    rejected = Counter()
    for t in range(1, max_tries + 1):
        dv = draw_raw_design(rng, bounds, arrangement)
        res = check_design(dv, system_config, bounds)
        if res["valid"]:
            return dv, res, {"n_tries": t, "rejected_reasons": rejected}
        rejected[res["reason"]] += 1
    raise RuntimeError(f"no feasible design in {max_tries} tries (arrangement={arrangement}); "
                       f"rejection reasons: {dict(rejected)}")


def sample_many_feasible(n: int, seed: int = 0, arrangement: Optional[str] = None):
    """n feasible designs (list of (design, result)) plus aggregate rejection counts."""
    rng = np.random.default_rng(seed)
    out, total_tries, rejected = [], 0, Counter()
    for _ in range(n):
        dv, res, info = sample_feasible_design(rng, arrangement)
        out.append((dv, res))
        total_tries += info["n_tries"]
        rejected.update(info["rejected_reasons"])
    return out, {"n_feasible": n, "total_tries": total_tries, "acceptance_rate": n / total_tries,
                 "rejected_reasons": dict(rejected)}
