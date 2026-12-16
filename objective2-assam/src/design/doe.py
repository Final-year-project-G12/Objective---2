"""
src/design/doe.py
==================
Stratified Latin-hypercube design-of-experiments generator (Objective 2 plan, Phase 5).

For each (regime, PCM) pair and each arrangement (single-layer, staggered, radial):
  * LHS over (capsule diameter d, PCM volume fraction f, flow rate); the integer capsule count is ENUMERATED from
    N = round(f * V_tank / V_capsule(d)) clipped to the count bounds (plan items 1-2: LHS over the volume-related variable,
    then enumerate N), and the design is kept only if the geometry engine accepts it;
  * the 8 box corners (d_min/max x f_min/max x flow_min/max), per arrangement (plan item 4) and intended PCM-volume levels
    (plan item 5: f = 5, 10, 15, 20, 25 % at a mid diameter/flow);
  * a set of raw-box probe designs (N uniform) whose rejections are PRESERVED with reason codes (plan item 8).
Deterministic for a given seed.
"""
import numpy as np
from scipy.stats import qmc

from src.design.schema import DesignVector
from src.design.constraints import check_design
from src.design.geometry import sphere_volume_m3, tank_dimensions_m
from src.io_utils import load_system_config, load_design_bounds


def n_from_fraction(d, f, v_tank, bounds):
    n = int(round(f * v_tank / sphere_volume_m3(d)))
    return int(min(max(n, bounds["capsule_count"]["min"]), bounds["capsule_count"]["max"]))


def stratified_cases(shortlist: dict, n_feasible_per_pair_arr: int = 50, n_probe_per_pair_arr: int = 12, seed: int = 20261115):
    """shortlist: {cluster_id: [pcm names]}. Returns a list of dict cases (feasible + rejected), each with case_id/meta."""
    sysc, bnd = load_system_config(), load_design_bounds()
    v_tank = tank_dimensions_m(sysc)["tank_volume_m3"]
    d_lo, d_hi = bnd["capsule_diameter_m"]["min"], bnd["capsule_diameter_m"]["max"]
    f_lo, f_hi = bnd["pcm_volume_fraction"]["min"], bnd["pcm_volume_fraction"]["max"]
    m_lo, m_hi = bnd["flow_rate_kg_s"]["min"], bnd["flow_rate_kg_s"]["max"]
    arrs = bnd["capsule_arrangement"]
    cases, ss = [], np.random.SeedSequence(seed)
    child = iter(ss.spawn(len(shortlist) * 3 * len(arrs) * 4))
    for cid in sorted(shortlist):
        for rank, pcm in enumerate(shortlist[cid], start=1):
            for arr in arrs:
                seen, idx = set(), 0

                def add(d, n, m, kind):
                    nonlocal idx
                    key = (round(d, 6), n, round(m, 6))
                    if key in seen:
                        return None
                    seen.add(key)
                    dv = DesignVector(float(d), int(n), float(m), arr)
                    r = check_design(dv, sysc, bnd)
                    c = {"case_id": f"c{cid}_p{rank}_{arr[:3]}_{idx:03d}", "cluster_id": cid, "pcm_rank": rank, "pcm": pcm,
                         "arrangement": arr, "d": float(d), "n": int(n), "flow": float(m), "kind": kind,
                         "geometry_valid": bool(r["valid"]), "geometry_reason": r["reason"] or ""}
                    idx += 1
                    cases.append(c)
                    return c

                # corners (plan item 4)
                for d in (d_lo, d_hi):
                    for f in (f_lo, f_hi):
                        for m in (m_lo, m_hi):
                            add(d, n_from_fraction(d, f, v_tank, bnd), m, "corner")
                # intended PCM-volume levels at mid diameter / flow (plan item 5)
                for f in (0.05, 0.10, 0.15, 0.20, 0.25):
                    for d in (0.04, 0.06):
                        add(d, n_from_fraction(d, f, v_tank, bnd), 0.5 * (m_lo + m_hi), "volume_level")
                # LHS until n_feasible reached
                n_ok = sum(1 for c in cases if c["pcm"] == pcm and c["cluster_id"] == cid and c["arrangement"] == arr and c["geometry_valid"])
                batch = 0
                while n_ok < n_feasible_per_pair_arr and batch < 20:
                    rng = np.random.default_rng(next(child) if batch == 0 else np.random.SeedSequence([seed, cid, rank, arrs.index(arr), batch]))
                    s = qmc.LatinHypercube(d=3, seed=rng).random(n_feasible_per_pair_arr)
                    for u in s:
                        d = d_lo + u[0] * (d_hi - d_lo)
                        f = f_lo + u[1] * (f_hi - f_lo)
                        m = m_lo + u[2] * (m_hi - m_lo)
                        c = add(d, n_from_fraction(d, f, v_tank, bnd), m, "lhs")
                        if c and c["geometry_valid"]:
                            n_ok += 1
                        if n_ok >= n_feasible_per_pair_arr + 8:     # corners/levels already counted above
                            break
                    batch += 1
                # raw-box probes: rejections preserved with reason codes
                rng = np.random.default_rng(np.random.SeedSequence([seed, 999, cid, rank, arrs.index(arr)]))
                for _ in range(n_probe_per_pair_arr):
                    add(rng.uniform(d_lo, d_hi), int(rng.integers(bnd["capsule_count"]["min"], bnd["capsule_count"]["max"] + 1)),
                        rng.uniform(m_lo, m_hi), "probe")
    return cases
