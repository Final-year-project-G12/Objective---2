"""Evaluate trained PPO controllers (best-validation checkpoint per seed) on val (2021-23) and TEST (2024-25) full years,
next to the baselines. Writes results/o3/ppo_eval_by_year.csv and results/o3/o3_summary.csv"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from stable_baselines3 import PPO
from src.o3.common import make_core, rollout, VAL_YEARS, TEST_YEARS, BASE

def policy_from_model(model):
    def pol(core):
        a, _ = model.predict(core.obs(), deterministic=True)
        return int(a[0]), int(a[1])
    return pol

if __name__ == "__main__":
    rows = []
    for cid in (0, 1, 2):
        for seed in (1, 2):
            d = BASE / "results/o3" / f"ppo_regime{cid}_seed{seed}"
            curve = json.load(open(d / "val_curve.json"))
            m = PPO.load(str(d / "best_model"), device="cpu"); pol = policy_from_model(m)
            for role, yrs in (("val", VAL_YEARS), ("test", TEST_YEARS)):
                for y in yrs:
                    rows.append({"cluster_id": cid, "role": role, "year": y, "controller": f"ppo_seed{seed}", **rollout(make_core(cid, y), pol)})
            print("regime", cid, "seed", seed, "evaluated", flush=True)
    pd.DataFrame(rows).to_csv(BASE / "results/o3/ppo_eval_by_year.csv", index=False)
    b = pd.read_csv(BASE / "results/o3/baselines_by_year.csv"); b = b[b.role != "train"]
    a = pd.concat([b, pd.DataFrame(rows)])
    a["controller_group"] = a.controller.str.replace(r"_seed\d", "", regex=True)
    cols = ["useful_kWh", "solar_fraction", "unmet_kWh", "E_del_target_kWh", "vol_frac_ge_target", "shield_water_substeps", "violation_substeps", "max_water_C", "max_pcm_C", "hours_pcm_bypassed", "hours_pump_off_by_action"]
    s = a.groupby(["cluster_id", "role", "controller"])[cols].mean().reset_index()
    s.to_csv(BASE / "results/o3/o3_summary.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(s[["cluster_id", "role", "controller", "useful_kWh", "solar_fraction", "unmet_kWh", "violation_substeps", "max_water_C", "hours_pcm_bypassed"]].round(4).to_string())
