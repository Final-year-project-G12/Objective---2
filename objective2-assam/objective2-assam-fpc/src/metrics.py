"""Delivery success and solar fraction -- two SEPARATE metrics.

Input: sub-step records with columns ist_date, hour_ist, draw_kg (mass drawn in the sub-step),
T_out_C and T_mains_C.

OUTLET TEMPERATURE: `T_out_C` is the sub-step MEAN outlet temperature (= mean tank temperature during the
sub-step, `StepResult.T_mean_C`), not the end-of-step tank temperature `T_w_C`. It is the same quantity the energy
ledger uses for the load energy, so metrics and energy accounting agree.

Per draw event (ist_date, hour_ist): mass-weighted mean outlet temperature = sum(m_j*T_out_j) / sum(m_j).

Delivery success (temperature threshold, service quality):
  DS_event : fraction of draw events whose mass-weighted mean outlet temperature is >= target.
  DS_mass  : fraction of total drawn mass delivered at T_out >= target (sub-step resolution).

Solar fraction (energy, no auxiliary heater):
  E_ideal  = sum m*cp*(target - T_mains)
  E_useful = sum m*cp*(min(T_out, target) - T_mains)      delivered heating CAPPED at the target
  E_unmet  = sum m*cp*max(0, target - T_out)              shortfall; E_useful = E_ideal - E_unmet (identity)
  SF       = E_useful / E_ideal = 1 - E_unmet / E_ideal
  Energy above the target is NOT credited and is NOT allowed to offset a shortfall in another sub-step; it is
  reported separately: E_over = sum m*cp*max(0, T_out - target).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

_REQUIRED = ["ist_date", "hour_ist", "draw_kg", "T_out_C", "T_mains_C"]


def _check(rec: pd.DataFrame) -> None:
    missing = [c for c in _REQUIRED if c not in rec.columns]
    if missing:
        raise KeyError(f"records missing columns {missing}")


def event_table(rec: pd.DataFrame, target_C: float = 50.0, tol_K: float = 0.0) -> pd.DataFrame:
    """One row per draw event: mass, mass-weighted mean outlet temperature, lowest sub-step outlet, success flag."""
    _check(rec)
    d = rec.loc[rec.draw_kg > 0]
    if d.empty:
        return pd.DataFrame(columns=["ist_date", "hour_ist", "mass_kg", "T_out_mean_C", "T_out_min_C", "ok"])
    g = (d.assign(mT=d.draw_kg * d.T_out_C)
          .groupby(["ist_date", "hour_ist"], sort=True)
          .agg(mass_kg=("draw_kg", "sum"), mT=("mT", "sum"), T_out_min_C=("T_out_C", "min")))
    g["T_out_mean_C"] = g.mT / g.mass_kg
    g["ok"] = g.T_out_mean_C >= target_C - tol_K
    return g.drop(columns="mT").reset_index()[["ist_date", "hour_ist", "mass_kg", "T_out_mean_C", "T_out_min_C", "ok"]]


def compute_metrics(rec: pd.DataFrame, cp_J_kgK: float, target_C: float = 50.0, tol_K: float = 0.0) -> dict:
    _check(rec)
    d = rec.loc[rec.draw_kg > 0]
    nan = float("nan")
    if d.empty:
        return dict(DS_event=nan, DS_mass=nan, SF=nan, n_events=0)
    m = d.draw_kg.to_numpy(float)
    T = d.T_out_C.to_numpy(float)
    Tm = d.T_mains_C.to_numpy(float)
    thr = target_C - tol_K

    ds_mass = float(m[T >= thr].sum() / m.sum())
    ev = event_table(rec, target_C, tol_K)
    by_hour = ev.groupby("hour_ist").ok.mean().to_dict()

    e_ideal = float((m * cp_J_kgK * (target_C - Tm)).sum())
    e_useful = float((m * cp_J_kgK * (np.minimum(T, target_C) - Tm)).sum())
    e_unmet = float((m * cp_J_kgK * np.maximum(0.0, target_C - T)).sum())
    e_over = float((m * cp_J_kgK * np.maximum(0.0, T - target_C)).sum())
    sf = 1.0 - e_unmet / e_ideal if e_ideal > 0 else nan
    return dict(
        DS_event=float(ev.ok.mean()), DS_event_by_hour={int(k): float(v) for k, v in by_hour.items()},
        n_events=int(len(ev)), DS_mass=ds_mass,
        SF=sf, E_ideal_kWh=e_ideal / 3.6e6, E_useful_kWh=e_useful / 3.6e6, E_unmet_kWh=e_unmet / 3.6e6,
        E_over_kWh=e_over / 3.6e6, E_over_frac_of_ideal=e_over / e_ideal if e_ideal > 0 else nan,
        mean_event_T_out_C=float(ev.T_out_mean_C.mean()), min_event_T_out_C=float(ev.T_out_mean_C.min()))
