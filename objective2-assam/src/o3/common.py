"""Shared Objective-3 helpers: contract loading, weather, rollout metrics, rule-based baselines."""
import json
from pathlib import Path

import numpy as np

from src.o3.env import TankEnvCore, MEDOID, STATE
from src.weather import roles

BASE = Path(__file__).resolve().parents[2]
TRAIN_YEARS = [2016, 2017, 2018, 2019, 2020]
VAL_YEARS = [2021, 2022, 2023]
TEST_YEARS = [2024, 2025]          # O3 final test: never used for training/selection of the controller
# 2011-2015 are the O2 one-shot held-out years: NOT used by O3 (contract rule).


def load_contract(cid):
    return json.load(open(BASE / "results/phase8" / f"obj3_environment_contract_assam_regime{cid}.json"))


def design_of(c):
    g = c["geometry"]
    return {"d": g["capsule_diameter_m"], "n": g["n_capsule"], "arrangement": g["arrangement"], "flow_kg_s": c["flow"]["nominal_kg_s"]}


_W = {}
def weather(cid, year):
    k = (cid, year)
    if k not in _W:
        _W[k] = roles.load_point_year(STATE, cid, MEDOID[cid], year, roles.role_of(year))
    return _W[k]


def make_core(cid, year, plain=False):
    c = load_contract(cid)
    return TankEnvCore(cid, design_of(c), None if plain else c["pcm"]["name"], weather(cid, year))


# ---- rule-based baselines: f(core) -> (pump_on, pcm_mode) ----
def pol_passive(core):            return 1, 2
def pol_water_only(core):         return 1, 2     # run on a plain core
def pol_water_first(core):
    """Do not charge the PCM while the water is below the delivery target: bypass the bed if water is cold and colder than... PCM."""
    return 1, (0 if (core.T_w < core.target and core.T_p < core.T_w) else 2)
def pol_discharge_only(core):
    """Connect the bed only to discharge (PCM hotter than water) or to absorb surplus (water above melt + 2 K)."""
    Tm = core.props.Tm_C
    return 1, (2 if (core.T_p > core.T_w + 1.0 or core.T_w > Tm + 2.0) else 0)
POLICIES = {"passive_pcm": pol_passive, "rule_water_first": pol_water_first, "rule_discharge_only": pol_discharge_only}


def rollout(core, policy, start=0):
    """Full-year rollout; policy(core)->(pump,mode). Returns annual metrics dict."""
    core.reset(start)
    t = dict(load=0.0, unmet=0.0, coll=0.0, draw=0.0, vol_ok=0.0, edel=0.0, sh_w=0, sh_p=0, viol=0, Tmw=0.0, Tmp=0.0, pcm_off_h=0, pump_off_h=0)
    mains = core.mains
    for _ in range(core.n_hours - start):
        a = policy(core)
        o = core.step(*a)
        t["load"] += o["q_load"]; t["unmet"] += o["q_unmet"]; t["coll"] += o["q_coll"]; t["draw"] += o["draw"]
        t["vol_ok"] += o["vol_ok"]; t["edel"] += o["edel"]; t["sh_w"] += o["sh_w"]; t["sh_p"] += o["sh_p"]; t["viol"] += o["viol"]
        t["Tmw"] = max(t["Tmw"], o["Tmax_w"]); t["Tmp"] = max(t["Tmp"], o["Tmax_p"])
        t["pcm_off_h"] += int(a[1] == 0); t["pump_off_h"] += int(a[0] == 0)
    ideal = t["draw"] * core.cp_w * (core.target - mains)
    return {"useful_kWh": t["load"] / 3.6e6, "unmet_kWh": t["unmet"] / 3.6e6,
            "solar_fraction": float(np.clip(1 - t["unmet"] / ideal, 0, 1)) if ideal > 0 else float("nan"),
            "collector_kWh": t["coll"] / 3.6e6, "E_del_target_kWh": t["edel"] / 3.6e6,
            "vol_frac_ge_target": t["vol_ok"] / t["draw"] if t["draw"] > 0 else float("nan"),
            "shield_water_substeps": t["sh_w"], "shield_pcm_substeps": t["sh_p"], "violation_substeps": t["viol"],
            "max_water_C": t["Tmw"], "max_pcm_C": t["Tmp"], "hours_pcm_bypassed": t["pcm_off_h"], "hours_pump_off_by_action": t["pump_off_h"]}
