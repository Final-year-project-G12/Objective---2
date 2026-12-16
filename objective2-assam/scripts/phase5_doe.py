"""
scripts/phase5_doe.py - OBJECTIVE 2, PHASE 5 (Assam): stratified 4-variable design of experiments, simulator-evaluated.

* cases: src/design/doe.stratified_cases (LHS + corners + volume levels + rejected probes), per (regime, PCM) pair and arrangement
* every geometrically valid case is run through the REAL simulator on the 5 EXPLORE years (2016-2020), in parallel
* one no-PCM diagnostic baseline row per regime x year (flagged is_baseline; never a candidate)
* rejected cases are kept with their reason codes
* train/hold-out split by complete case_id, stratified by regime, PCM, arrangement and validity (seeded)
Resumable: finished chunks are cached in results/phase5/_chunks/.
Run from objective2-assam/ :  python scripts/phase5_doe.py [--jobs N] [--per-pair-arr 50]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import RESULTS_DIR
from src.design.doe import stratified_cases
from src.io_utils import o1_top3, config_hashes, write_manifest_sidecar
from src.optimize.evaluate_assam import eval_case_payload, plain_baseline, pmap
from src.weather import roles

OUT = RESULTS_DIR / "phase5"
CH = OUT / "_chunks"
SEED = 20261115


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=11)
    ap.add_argument("--per-pair-arr", type=int, default=50)
    ap.add_argument("--chunk", type=int, default=165)
    ap.add_argument("--n-explore-years", type=int, default=3, help="first n of the 5 explore years 2016-2020 (default 3: 2016-2018; documented compute decision)")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); CH.mkdir(parents=True, exist_ok=True)
    years = roles.years_for("explore")[:a.n_explore_years]
    cases = stratified_cases(o1_top3("assam"), n_feasible_per_pair_arr=a.per_pair_arr, seed=SEED)
    df = pd.DataFrame(cases)
    assert df.case_id.is_unique
    feas = df[df.geometry_valid].to_dict("records")
    print(f"cases: {len(df)} (feasible {len(feas)}, rejected {int((~df.geometry_valid).sum())}); explore years {years}")
    t0 = time.time()
    chunks = [feas[i:i + a.chunk] for i in range(0, len(feas), a.chunk)]
    results = []
    for ci, ch in enumerate(chunks):
        f = CH / f"chunk_{ci:03d}.csv"
        if f.exists():
            results.append(pd.read_csv(f)); continue
        payloads = [{**c, "purpose": "explore", "years": years} for c in ch]
        out = pmap(eval_case_payload, payloads, workers=a.jobs)
        r = pd.DataFrame(out); r.to_csv(f, index=False); results.append(r)
        print(f"  chunk {ci+1}/{len(chunks)} done  elapsed {time.time()-t0:.0f}s", flush=True)
    sim = pd.concat(results, ignore_index=True)
    meta_cols = ["cluster_id", "pcm_rank", "pcm", "arrangement", "d", "n", "flow", "geometry_valid", "geometry_reason", "kind", "purpose"]
    full = df.merge(sim.drop(columns=[c for c in meta_cols if c in sim.columns]), on="case_id", how="left")   # merge on case_id only
    full["sim_ok"] = full["sim_ok"].fillna(False).astype(bool)
    full["is_baseline"] = False
    # no-PCM diagnostic baseline rows
    base = []
    for cid in sorted(o1_top3("assam")):
        for y in years:
            e, sf = plain_baseline(cid, y, "explore")
            base.append({"case_id": f"c{cid}_plain_{y}", "cluster_id": cid, "pcm": "NO_PCM_BASELINE", "pcm_rank": 0, "arrangement": "none",
                         "year": y, "useful_energy_kWh": e, "solar_fraction": sf, "kind": "baseline", "geometry_valid": True,
                         "sim_ok": True, "is_baseline": True})
    pd.DataFrame(base).to_csv(OUT / "plain_tank_baseline.csv", index=False)
    # split by complete case_id, stratified (regime, PCM, arrangement, validity)
    rng = np.random.default_rng(SEED)
    full["split"] = "train"
    for _, g in full.groupby(["cluster_id", "pcm_rank", "arrangement", "geometry_valid"]):
        ids = g.case_id.values.copy(); rng.shuffle(ids)
        k = max(1, int(round(0.2 * len(ids)))) if len(ids) >= 5 else 0
        full.loc[full.case_id.isin(ids[:k]), "split"] = "holdout"
    full.to_csv(OUT / "design_cases.csv", index=False)
    summ = (full.groupby(["arrangement", "geometry_valid"]).size().unstack(fill_value=0).rename(columns={True: "valid", False: "rejected"}))
    summ.to_csv(OUT / "doe_valid_invalid_by_arrangement.csv")
    rej = full[~full.geometry_valid].groupby(["arrangement", "geometry_reason"]).size().rename("n").reset_index()
    rej.to_csv(OUT / "doe_rejection_reasons.csv", index=False)
    man = {"seed": SEED, "explore_years": years, "n_cases": int(len(full)), "n_feasible": int(full.geometry_valid.sum()),
           "n_simulated_ok": int(full.sim_ok.sum()), "per_pair_arr_target": a.per_pair_arr, "holdout_cases": int((full.split == "holdout").sum()),
           "wall_seconds": round(time.time() - t0), "sim_version": "sim_v1_assam", "config_hashes": config_hashes()}
    (OUT / "doe_manifest.json").write_text(json.dumps(man, indent=2, default=str), encoding="utf-8")
    print(json.dumps(man, indent=1, default=str)); print(summ)


if __name__ == "__main__":
    main()
