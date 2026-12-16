"""Config / data loaders and hashing for the Assam Objective-2 pipeline (Phase 1-2 subset)."""
import functools
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from config import CONFIGS_DIR, DATA_DIR, STATE

STATES_DIR = CONFIGS_DIR / "states"


def sha256_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_yaml(path):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@functools.lru_cache(maxsize=None)
def load_system_config():
    """FROZEN shared config (collector / tank / PCM integration / pump / safety / solver)."""
    return _load_yaml(CONFIGS_DIR / "system_config_shared.yaml")


@functools.lru_cache(maxsize=None)
def load_design_bounds():
    """Bounds dict consumed by the geometry engine (same schema as the Rajasthan engine)."""
    sp = _load_yaml(CONFIGS_DIR / "design_bounds_shared.yaml")
    v, tgt, ge = sp["variables"], sp["pcm_volume_fraction_target"], sp["geometry_engine"]
    d = v["capsule_diameter_m"]
    return {
        "version": sp["version"],
        "capsule_shape": [sp["fixed"]["capsule_shape"]],
        "capsule_arrangement": list(v["arrangement"]),
        "pcm_thickness_m": {"min": d["min"] / 2.0, "max": d["max"] / 2.0},   # derived = d/2
        "capsule_diameter_m": {"min": d["min"], "max": d["max"]},
        "capsule_count": {"min": v["capsule_count"]["min"], "max": v["capsule_count"]["max"]},
        "pcm_volume_fraction": {"min": tgt["min"], "max": tgt["max"]},
        "flow_rate_kg_s": dict(v["flow_rate_kg_s"]),
        "geometry": {"spacing_min_m": ge["spacing_min_m"], "passage_min_fraction": ge["passage_min_fraction"]},
    }


@functools.lru_cache(maxsize=None)
def load_state_config(state: str = STATE):
    return _load_yaml(STATES_DIR / f"{state}.yaml")


def config_hashes(state: str = STATE) -> dict:
    out = {
        "system_config_shared.yaml": {"version": load_system_config().get("version"),
                                      "sha256": sha256_of(CONFIGS_DIR / "system_config_shared.yaml")},
        "design_bounds_shared.yaml": {"version": load_design_bounds().get("version"),
                                      "sha256": sha256_of(CONFIGS_DIR / "design_bounds_shared.yaml")},
    }
    sp = STATES_DIR / f"{state}.yaml"
    if sp.exists():
        out[f"states/{state}.yaml"] = {"version": load_state_config(state).get("state_config_version"),
                                       "sha256": sha256_of(sp)}
    return out


def write_manifest_sidecar(results_path, extra: dict = None, state: str = STATE) -> Path:
    results_path = Path(results_path)
    m = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "state": state,
         "config_hashes": config_hashes(state)}
    if extra:
        m.update(extra)
    p = results_path.with_suffix(results_path.suffix + ".manifest.json")
    p.write_text(json.dumps(m, indent=2, default=str), encoding="utf-8")
    return p


# ───────────────────────── Phase 3+ loaders (ported from the Rajasthan reference, state-parameterised) ─────────────────
import pandas as pd
from config import BASE_DIR, RESULTS_DIR   # noqa: E402,F401

O1_TOPK_FILE = DATA_DIR / "objective1" / "mcdm_topk_by_cluster.csv"


@functools.lru_cache(maxsize=None)
def o1_top3(state: str = STATE) -> dict:
    """{cluster_id: [pcm names in O1 consensus-rank order]} from Objective 1's frozen mcdm_topk_by_cluster.csv."""
    df = pd.read_csv(O1_TOPK_FILE)
    out = {}
    for cid, g in df.groupby("cluster_id", sort=True):
        g = g.assign(_order=range(len(g))).sort_values(["consensus_rank", "_order"])
        out[int(cid)] = g["pcm_id"].tolist()
    return out


def o1_rank_ties(state: str = STATE) -> dict:
    df = pd.read_csv(O1_TOPK_FILE)
    return {int(c): g.loc[g["consensus_rank"] == 1, "pcm_id"].tolist() for c, g in df.groupby("cluster_id")}


def get_regime(state: str, cluster_id: int) -> dict:
    cfg = load_state_config(state)
    for r in cfg["regimes"]:
        if int(r["cluster_id"]) == int(cluster_id):
            return {**r, "pcm_shortlist": o1_top3(state)[int(cluster_id)]}
    raise KeyError(f"cluster_id {cluster_id} not found in states/{state}.yaml")


def list_regimes(state: str = STATE):
    return [r["cluster_id"] for r in load_state_config(state)["regimes"]]


@functools.lru_cache(maxsize=None)
def load_pcm_database(state: str = STATE) -> pd.DataFrame:
    return pd.read_csv(BASE_DIR / load_state_config(state)["pcm_database_file"])


def get_pcm_properties(state: str, pcm_name: str) -> dict:
    df = load_pcm_database(state)
    row = df[df["name"] == pcm_name]
    if row.empty:
        raise KeyError(f"PCM '{pcm_name}' not found in pcm_database for state={state}")
    return row.iloc[0].to_dict()


def drop_leap_day(df: pd.DataFrame) -> pd.DataFrame:
    """Remove 29 February (local date) so every simulated year is 8760 h."""
    if "local_date" in df.columns:
        is_leap_day = df["local_date"].astype(str).str.endswith("-02-29")
    else:
        ts = df["timestamp_utc"]
        is_leap_day = (ts.dt.month == 2) & (ts.dt.day == 29)
    return df.loc[~is_leap_day].reset_index(drop=True)


def load_hourly_weather(state: str, cluster_id: int, drop_29_feb: bool = True, year: int = 2018) -> pd.DataFrame:
    """One simulation year of medoid weather (default 2018, an EXPLORE year; verification gates only). Decision stages use
    src/weather/roles.load_point_year, which enforces year roles."""
    regime = get_regime(state, cluster_id)
    df = pd.read_csv(BASE_DIR / regime["weather_hourly"], parse_dates=["timestamp_utc"])
    df = df.sort_values("timestamp_utc").reset_index(drop=True)
    if year is not None:
        df = df[df["year"] == year].reset_index(drop=True)
    return drop_leap_day(df) if drop_29_feb else df


def load_demand_profile(state: str = STATE) -> pd.DataFrame:
    return pd.read_csv(BASE_DIR / load_state_config(state)["demand_profile"]["file"])
