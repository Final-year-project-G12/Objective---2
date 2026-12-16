"""
src/optimize/evaluate_assam.py
================================
Year-aggregated simulator evaluation of one design (used by Phases 5, 7 and 8) plus a process-pool helper.

evaluate_design(...)  runs the REAL grey-box simulator (src/simulation/run_case.py, sim_v1_assam) once per weather year of
the requested role (explore / select / test / robust) and returns the year-mean metrics plus the paired plain-tank baseline
(same regime, same year, same demand; the plain tank has no capsules so flow cannot change it in this model).

Year roles are enforced by src/weather/roles.load_point_year; the held-out 'test' years additionally require the lock.
"""
import functools
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from src.design.schema import DesignVector
from src.simulation.run_case import run_case
from src.weather import roles
from src.io_utils import get_regime

STATE = "assam"
SIM_VERSION = "sim_v1_assam"
MEDOID = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}

KEEP = ["useful_energy_kWh", "solar_fraction", "delivery_temp_hours", "unmet_energy_kWh", "pump_energy_kWh",
        "collector_energy_kWh", "loss_energy_kWh", "charge_energy_kWh", "discharge_energy_kWh", "residual_pct_of_collector",
        "pcm_mass_kg", "max_water_temp_C", "max_pcm_temp_C", "n_safety_violations", "n_shield_water_activations",
        "n_shield_pcm_activations", "mean_f_melt", "complete_melt_cycles"]


@functools.lru_cache(maxsize=64)
def _weather(cluster_id: int, year: int, purpose: str):
    return roles.load_point_year(STATE, cluster_id, MEDOID[cluster_id], year, purpose)


@functools.lru_cache(maxsize=256)
def plain_baseline(cluster_id: int, year: int, purpose: str, volume_multiplier: float = 1.0):
    """Water-only tank, same weather year / demand / mains: the paired baseline. A geometrically valid dummy design is used
    only to satisfy the engine (n_capsule is forced to 0 when no PCM is given)."""
    r = run_case(STATE, cluster_id, None, DesignVector(0.08, 20, 0.030, "staggered"), weather=_weather(cluster_id, year, purpose),
                 record_hourly=False, volume_multiplier=volume_multiplier)
    return r["metrics"]["useful_energy_kWh"], r["metrics"]["solar_fraction"]


def evaluate_design(cluster_id: int, pcm_name: str, design: DesignVector, purpose: str = "explore", years=None,
                    run_kwargs: dict = None, with_baseline: bool = True):
    """Returns dict: valid, reason, year-mean metrics, gain_vs_plain_pct (paired), per-year useful energy list."""
    years = list(years) if years is not None else roles.years_for(purpose)
    run_kwargs = run_kwargs or {}
    rows, reason = [], None
    for y in years:
        r = run_case(STATE, cluster_id, pcm_name, design, weather=_weather(cluster_id, y, purpose), record_hourly=False, **run_kwargs)
        if not r["valid"]:
            return {"valid": False, "reason": r["reason"], "geometry": r["geometry"]}
        m = r["metrics"]
        row = {k: m.get(k) for k in KEEP}
        row["year"] = y
        if with_baseline:
            vm = run_kwargs.get("volume_multiplier", 1.0)
            pe, ps = plain_baseline(cluster_id, y, purpose, vm)
            row["plain_useful_kWh"], row["plain_solar_fraction"] = pe, ps
            row["gain_vs_plain_pct"] = 100.0 * (row["useful_energy_kWh"] - pe) / pe if pe else np.nan
        rows.append(row)
    df = pd.DataFrame(rows)
    out = {"valid": True, "reason": None, "n_years": len(years), "geometry": r["geometry"]}
    for c in df.columns:
        if c != "year":
            out[c] = float(df[c].mean())
    out["useful_energy_kWh_by_year"] = df["useful_energy_kWh"].tolist()
    out["useful_energy_kWh_min_year"] = float(df["useful_energy_kWh"].min())
    out["max_water_temp_C_peak"] = float(df["max_water_temp_C"].max())
    out["max_pcm_temp_C_peak"] = float(df["max_pcm_temp_C"].max())
    out["n_safety_violations_total"] = float(df["n_safety_violations"].sum())
    return out


def _worker(args):
    fn, payload = args
    return fn(payload)


def pmap(fn, payloads, workers=None):
    """Process-pool map over picklable payloads with a top-level function `fn` (Windows spawn-safe)."""
    workers = workers or max(1, (os.cpu_count() or 4) - 1)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_worker, [(fn, p) for p in payloads], chunksize=2))


def eval_case_payload(p: dict) -> dict:
    """Top-level (picklable) worker: p = {case meta..., cluster_id, pcm, d, n, flow, arrangement, purpose, years}.
    Returns the meta plus flat year-mean metrics (or the geometry rejection reason)."""
    dv = DesignVector(float(p["d"]), int(p["n"]), float(p["flow"]), p["arrangement"])
    res = evaluate_design(int(p["cluster_id"]), p["pcm"], dv, p.get("purpose", "explore"), p.get("years"),
                          p.get("run_kwargs"))
    out = {k: v for k, v in p.items() if k not in ("run_kwargs", "years")}
    if not res["valid"]:
        out.update(sim_ok=False, reason=res["reason"])
        return out
    g = res["geometry"]
    out.update(sim_ok=True, reason="", pcm_volume_fraction=g["pcm_volume_fraction"], void_fraction=g["void_fraction"],
               n_layers=g["n_layers"], stack_height_m=g["stack_height_m"], pcm_thickness_m=g["pcm_thickness_m"],
               pressure_drop_pa=g["pressure_drop_pa"], reynolds_number_particle=g["reynolds_number_particle"])
    for k, v in res.items():
        if k not in ("valid", "reason", "geometry", "useful_energy_kWh_by_year"):
            out[k] = v
    out["useful_energy_kWh_by_year"] = ";".join(f"{x:.3f}" for x in res["useful_energy_kWh_by_year"])
    return out
