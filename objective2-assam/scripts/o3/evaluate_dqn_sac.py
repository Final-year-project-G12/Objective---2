"""Evaluate DQN and SAC best-validation checkpoints on val + TEST years; merge into results/o3/o3_summary.csv (adds dqn_seed*/sac_seed* rows)."""
import sys, json
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from stable_baselines3 import DQN, SAC
from src.o3.common import make_core, rollout, VAL_YEARS, TEST_YEARS, BASE
from src.o3.gym_env import decode_action
MODE = {"dqn": "discrete8", "sac": "box"}; CLS = {"dqn": DQN, "sac": SAC}

def pol_of(m, mode):
    return lambda core: decode_action(mode, m.predict(core.obs(), deterministic=True)[0])

if __name__ == "__main__":
    ALGOS = tuple(a for a in sys.argv[1:] if a in ("dqn", "sac")) or ("dqn", "sac")
    rows = []
    for algo in ALGOS:
        for cid in (0, 1, 2):
            for seed in (1, 2):
                d = BASE / "results/o3" / f"{algo}_regime{cid}_seed{seed}"
                if not (d / "best_model.zip").exists():
                    print("no valid checkpoint (no zero-violation best)", d.name); continue
                pol = pol_of(CLS[algo].load(str(d / "best_model"), device="cpu"), MODE[algo])
                for role, yrs in (("val", VAL_YEARS), ("test", TEST_YEARS)):
                    for y in yrs:
                        rows.append({"cluster_id": cid, "role": role, "year": y, "controller": f"{algo}_seed{seed}", **rollout(make_core(cid, y), pol)})
                print(algo, cid, seed, "evaluated", flush=True)
    new = pd.DataFrame(rows); new.to_csv(BASE / f"results/o3/{'_'.join(ALGOS)}_eval_by_year.csv", index=False)
    cols = ["useful_kWh", "solar_fraction", "unmet_kWh", "E_del_target_kWh", "vol_frac_ge_target", "shield_water_substeps", "violation_substeps", "max_water_C", "max_pcm_C", "hours_pcm_bypassed", "hours_pump_off_by_action"]
    ns = new.groupby(["cluster_id", "role", "controller"])[cols].mean().reset_index()
    old = pd.read_csv(BASE / "results/o3/o3_summary.csv"); old = old[~old.controller.str.startswith(tuple(a + "_" for a in ALGOS))]
    out = pd.concat([old, ns]); out.to_csv(BASE / "results/o3/o3_summary.csv", index=False)
    pd.set_option("display.width", 250)
    t = out[out.role == "test"].pivot_table(index="cluster_id", columns="controller", values="useful_kWh").round(1); print(t)
    print(out[out.role == "test"].pivot_table(index="cluster_id", columns="controller", values="shield_water_substeps").round(0))
