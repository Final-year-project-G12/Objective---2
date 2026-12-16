"""O3 baselines: water-only, passive PCM (O2 design), two rule-based controllers; every regime x year in val/test sets."""
import sys, json
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.o3.common import make_core, rollout, POLICIES, VAL_YEARS, TEST_YEARS, BASE, TRAIN_YEARS
if __name__ == "__main__":
    rows = []
    for cid in (0, 1, 2):
        for role, yrs in (("train", TRAIN_YEARS), ("val", VAL_YEARS), ("test", TEST_YEARS)):
            for y in yrs:
                rows.append({"cluster_id": cid, "role": role, "year": y, "controller": "water_only", **rollout(make_core(cid, y, plain=True), POLICIES["passive_pcm"])})
                for n, p in POLICIES.items():
                    rows.append({"cluster_id": cid, "role": role, "year": y, "controller": n, **rollout(make_core(cid, y), p)})
        print("regime", cid, "done", flush=True)
    df = pd.DataFrame(rows); out = BASE / "results/o3"; out.mkdir(exist_ok=True)
    df.to_csv(out / "baselines_by_year.csv", index=False)
    pd.set_option("display.width", 220)
    print(df[df.role != "train"].groupby(["cluster_id", "role", "controller"])[["useful_kWh", "solar_fraction", "unmet_kWh", "shield_water_substeps", "violation_substeps"]].mean().round(4))
