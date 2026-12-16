"""
src/optimize/robust_assam.py
==============================
Phase 8 robustness draws. EVERY draw runs through the real simulator (never the surrogate), paired with a plain-tank run under
the identical perturbation, so the reported gain is a paired quantity.

Uncertainty model (documented, seeded; distribution manifest written by scripts/phase8_robustness_cards.py):
  weather year        uniform over the 10 accepted Assam point-years 2016-2025 (the 2011-2015 held-out years are never used)
  GHI multiplier      Normal(1, 0.05)          (year-to-year / reanalysis scatter on top of the year draw)
  ambient delta       Normal(0, 1.0 K)
  PCM latent heat     Uniform(0.90, 1.10)       (plan: +/-10 %)
  PCM conductivity    Lognormal(sd 0.15) when the O1 record flags it as IMPUTED (e.g. n-Tricosane), Uniform(0.95,1.05) otherwise
  PCM density, Cp     same rule as conductivity (imputed: lognormal sd 0.10 ; measured: +/-3 %)
  demand volume       Uniform(0.85, 1.15)
  demand timing       Uniform(-1, +1) hours
  mains temperature   regime estimate + Normal(0, 2 K)
"""
import functools

import numpy as np
import pandas as pd

from src.design.schema import DesignVector
from src.io_utils import get_regime, get_pcm_properties
from src.simulation.run_case import run_case
from src.weather import roles

STATE = "assam"
MEDOID = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}
ROBUST_YEARS = list(range(2016, 2026))
DISTRIBUTIONS = {
    "weather_year": "uniform over 2016-2025 (10 accepted point-years; 2011-2015 held-out years excluded)",
    "ghi_multiplier": "Normal(mean 1.0, sd 0.05)", "tamb_delta_C": "Normal(mean 0, sd 1.0 K)",
    "latent_heat_multiplier": "Uniform(0.90, 1.10)",
    "conductivity_multiplier": "Lognormal(sd 0.15) if flagged imputed in Objective 1, else Uniform(0.95, 1.05)",
    "density_cp_multiplier": "Lognormal(sd 0.10) if imputed, else Uniform(0.97, 1.03)",
    "demand_volume_multiplier": "Uniform(0.85, 1.15)", "demand_timing_shift_h": "Uniform(-1, +1)",
    "mains_temperature_delta_C": "Normal(mean 0, sd 2.0 K) around the regime estimate",
}


@functools.lru_cache(maxsize=32)
def _year_frame(cid: int, year: int):
    return roles.load_point_year(STATE, cid, MEDOID[cid], year, roles.role_of(year))


def _imputed(rec: dict, name: str) -> bool:
    return bool(rec.get(f"{name}_imputed", False))


def draw_scenario(rng: np.random.Generator, pcm_name: str) -> dict:
    rec = get_pcm_properties(STATE, pcm_name)
    imp_tc = _imputed(rec, "TC_solid") or _imputed(rec, "TC_liquid")
    imp_cp = _imputed(rec, "Cp_solid") or _imputed(rec, "Cp_liquid")
    imp_rho = _imputed(rec, "density_solid") or _imputed(rec, "density_liquid")
    return {
        "year": int(rng.choice(ROBUST_YEARS)),
        "ghi_multiplier": float(rng.normal(1.0, 0.05)), "tamb_delta_C": float(rng.normal(0.0, 1.0)),
        "latent_heat_multiplier": float(rng.uniform(0.90, 1.10)),
        "conductivity_multiplier": float(rng.lognormal(0.0, 0.15) if imp_tc else rng.uniform(0.95, 1.05)),
        "density_multiplier": float(rng.lognormal(0.0, 0.10) if imp_rho else rng.uniform(0.97, 1.03)),
        "cp_multiplier": float(rng.lognormal(0.0, 0.10) if imp_cp else rng.uniform(0.97, 1.03)),
        "volume_multiplier": float(rng.uniform(0.85, 1.15)), "timing_shift_hours": float(rng.uniform(-1, 1)),
        "mains_delta_C": float(rng.normal(0.0, 2.0)),
        "imputed_flags": f"TC={imp_tc};Cp={imp_cp};rho={imp_rho}",
    }


def run_draw(p: dict) -> dict:
    """p: {design_id, cluster_id, pcm, arrangement, d, n, flow, draw_id, scenario{...}}. Paired PCM + plain run."""
    cid, pcm, sc = int(p["cluster_id"]), p["pcm"], p["scenario"]
    dv = DesignVector(float(p["d"]), int(p["n"]), float(p["flow"]), p["arrangement"])
    rec = get_pcm_properties(STATE, pcm)
    overrides = {"latent_heat_kJ_kg": rec["latent_heat_kJ_kg"] * sc["latent_heat_multiplier"],
                 "TC_W_mK": rec["TC_W_mK"] * sc["conductivity_multiplier"]}
    for k in ("density_solid_kg_m3", "density_liquid_kg_m3"):
        if rec.get(k) == rec.get(k):
            overrides[k] = rec[k] * sc["density_multiplier"]
    for k in ("Cp_solid_kJ_kgK", "Cp_liquid_kJ_kgK", "Cp_avg_kJ_kgK"):
        if rec.get(k) == rec.get(k):
            overrides[k] = rec[k] * sc["cp_multiplier"]
    mains = get_regime(STATE, cid)["T_mains_est_C"] + sc["mains_delta_C"]
    common = dict(weather=_year_frame(cid, sc["year"]), record_hourly=False, volume_multiplier=sc["volume_multiplier"],
                  timing_shift_hours=sc["timing_shift_hours"], mains_temp_override_C=mains,
                  weather_perturbation={"ghi_multiplier": sc["ghi_multiplier"], "tamb_delta_C": sc["tamb_delta_C"]})
    r = run_case(STATE, cid, pcm, dv, pcm_record_overrides=overrides, **common)
    b = run_case(STATE, cid, None, DesignVector(0.08, 20, float(p["flow"]), "staggered"), **common)
    out = {k: v for k, v in p.items() if k != "scenario"}
    out.update({f"scn_{k}": v for k, v in sc.items()})
    m, bm = r["metrics"], b["metrics"]
    out.update({"useful_energy_kWh": m["useful_energy_kWh"], "solar_fraction": m["solar_fraction"],
                "delivery_temp_hours": m["delivery_temp_hours"], "unmet_energy_kWh": m["unmet_energy_kWh"],
                "max_water_temp_C": m["max_water_temp_C"], "max_pcm_temp_C": m["max_pcm_temp_C"],
                "n_safety_violations": m["n_safety_violations"], "n_shield_water_activations": m["n_shield_water_activations"],
                "n_shield_pcm_activations": m["n_shield_pcm_activations"], "residual_pct": m["residual_pct_of_collector"],
                "plain_useful_energy_kWh": bm["useful_energy_kWh"], "plain_solar_fraction": bm["solar_fraction"],
                "gain_vs_plain_pct": 100 * (m["useful_energy_kWh"] - bm["useful_energy_kWh"]) / bm["useful_energy_kWh"]})
    return out
