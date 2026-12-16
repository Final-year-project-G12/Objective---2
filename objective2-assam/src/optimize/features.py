"""
src/optimize/features.py
=========================
Feature construction shared by the Phase 6 surrogate and the Phase 7 search (so training and scoring use identical columns).

Inputs per row: design (d, N, flow, arrangement), derived geometry, PCM properties, continuous regime climate descriptors.
Arrangement enters as a ONE-HOT categorical (3 columns) - plan Phase 6.
"""
import json
import math

import numpy as np
import pandas as pd

from config import RESULTS_DIR
from src.io_utils import load_pcm_database, load_system_config
from src.design.geometry import tank_dimensions_m

ARRS = ["single-layer", "staggered", "radial"]
V_TANK = tank_dimensions_m(load_system_config())["tank_volume_m3"]
GEOM_COLS = ["void_fraction", "n_layers", "stack_height_m", "pressure_drop_pa"]
PCM_COLS = ["Tm_C", "latent_heat_kJ_kg", "density_solid_kg_m3", "Cp_solid_kJ_kgK", "TC_W_mK"]
CLIMATE_KEYS = ["GHI_daily_kWh_mean", "Ta_mean", "RH_mean", "kt_daily_mean"]
DESIGN_COLS = ["d", "n", "flow", "fraction", "thickness"]


def climate_table():
    s = json.loads((RESULTS_DIR / "phase1" / "regime_weather_summary.json").read_text())
    return {int(k): {c: v[c] for c in CLIMATE_KEYS} for k, v in s.items()}


def pcm_table():
    db = load_pcm_database().set_index("name")
    return db[PCM_COLS]


def build_features(df: pd.DataFrame, with_geometry: bool = True) -> pd.DataFrame:
    """df needs columns: cluster_id, pcm, arrangement, d, n, flow (+ geometry columns when with_geometry)."""
    clim, pcm = climate_table(), pcm_table()
    X = pd.DataFrame(index=df.index)
    X["d"] = df["d"].astype(float)
    X["n"] = df["n"].astype(float)
    X["flow"] = df["flow"].astype(float)
    X["fraction"] = X["n"] * (math.pi / 6.0) * X["d"] ** 3 / V_TANK
    X["thickness"] = X["d"] / 2.0
    for a in ARRS:
        X[f"arr_{a}"] = (df["arrangement"] == a).astype(float)
    for c in PCM_COLS:
        X[c] = df["pcm"].map(pcm[c]).astype(float)
    for k in CLIMATE_KEYS:
        X[k] = df["cluster_id"].map(lambda c, k=k: clim[int(c)][k]).astype(float)
    if with_geometry:
        for g in GEOM_COLS:
            X[g] = df[g].astype(float)
    return X


def analytic_features(df: pd.DataFrame) -> pd.DataFrame:
    """Features available for geometry-REJECTED rows too (no engine-derived geometry): used by the feasibility classifier."""
    return build_features(df, with_geometry=False)
