"""
scripts/r1_o1_manifest.py  -  rebuild level L1 (O1 alignment, plan Option B)
=============================================================================
Writes results/o1_manifest_assam.json: one signed-style record per regime (state_id, regime_id, label, medoid, member point ids,
population, PCM shortlist, Tm target, mains estimate) plus the SHA-256 of every Objective 1 file the rebuild reads.

Option B (plan decision 9): the K = 4 Assam shortlists are kept as they are; 45 C is only the O2 service threshold.
The regime membership comes from Objective 1's cluster_assignments_assam_levelA.csv, copied once into data/objective1/ as
cluster_assignments_assam.csv by --copy (source: PCM-Selection-ML-model/era5-assam/data/processed, read-only). The script checks that
every copied file is byte-identical to the O1 source, that the medoids equal cluster_medoids_assam.csv and that each medoid belongs
to its regime.

Usage:  python scripts/r1_o1_manifest.py [--copy]
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.io_utils import load_state_config          # noqa: E402
from src.weather.inventory import CURRENT_MEDOIDS     # noqa: E402

O1 = ROOT / "data" / "objective1"
OUT = ROOT / "results" / "o1_manifest_assam.json"
SRC = ROOT.parent.parent / "PCM-Selection-ML-model" / "era5-assam" / "data" / "processed"
FILES = ["cluster_assignments_assam.csv", "cluster_profiles_assam.csv", "climate_signature_assam.csv",
         "mcdm_topk_by_cluster.csv", "cluster_medoids_assam.csv", "pcm_database_assam.csv"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


SAME_NAME = ["cluster_profiles_assam.csv", "climate_signature_assam.csv", "mcdm_topk_by_cluster.csv", "cluster_medoids_assam.csv"]


def check_same_run():
    """Every frozen copy must be byte-identical to the current O1 output (the O1 run of commit 52c0eaa)."""
    pairs = [(SRC / f, O1 / f) for f in SAME_NAME] + [(SRC / "cluster_assignments_assam_levelA.csv", O1 / "cluster_assignments_assam.csv")]
    bad = [b.name for a, b in pairs if sha(a) != sha(b)]
    assert not bad, f"frozen O1 copies differ from {SRC}: {bad}"
    med = pd.read_csv(O1 / "cluster_medoids_assam.csv").set_index("cluster_id")["medoid_point"].to_dict()
    assert {int(k): v for k, v in med.items()} == CURRENT_MEDOIDS, f"medoids {med} != CURRENT_MEDOIDS {CURRENT_MEDOIDS}"


def main(copy=False):
    if copy:
        for f in SAME_NAME:
            shutil.copy2(SRC / f, O1 / f)
        shutil.copy2(SRC / "cluster_assignments_assam_levelA.csv", O1 / "cluster_assignments_assam.csv")   # Level A = the 4 regimes
        print("copied the O1 inputs from", SRC)
    if SRC.exists():
        check_same_run()
    st = load_state_config("assam")
    asg = pd.read_csv(O1 / "cluster_assignments_assam.csv")
    top = pd.read_csv(O1 / "mcdm_topk_by_cluster.csv")
    regimes = []
    for r in st["regimes"]:
        k = int(r["cluster_id"])
        mem = asg[asg.cluster_id == k].sort_values("point_id")
        shortlist = top[top.cluster_id == k].sort_values("consensus_rank").pcm_id.tolist()
        assert shortlist == list(r["pcm_shortlist"]), f"regime {k}: state yaml shortlist differs from mcdm_topk_by_cluster.csv"
        assert len(mem) == int(r["n_points"]), f"regime {k}: {len(mem)} members vs n_points {r['n_points']}"
        medoid = CURRENT_MEDOIDS[k]
        assert medoid in set(mem.point_id), f"regime {k}: medoid {medoid} is not a member of its regime"
        regimes.append({
            "state_id": "assam", "regime_id": k, "label": r["label"],
            "medoid": medoid, "member_point_ids": mem.point_id.tolist(), "n_points": len(mem),
            "population_covered": float(mem.population.sum()), "min_membership_prob": float(mem.max_membership_prob.min()),
            "pcm_shortlist": shortlist, "Tm_C_by_shortlist": top[top.cluster_id == k].sort_values("consensus_rank").Tm_C.astype(float).tolist(),
            "L_required_kJ_per_kg": float(top[top.cluster_id == k].L_required_kJ_per_kg.iloc[0]),
            "T_mains_est_C": float(r["T_mains_est_C"]),
        })
    m = {
        "plan": "Unified O2+O3 Rebuild Plan, Revision 14; level L1, Option B (shortlists kept, 45 C only as the O2 service threshold)",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "o1_source": {"path": str(SRC.parent.parent), "commit": "52c0eaa (PCM-Selection-ML-model main, 2026-11-28)",
                      "note": "O1 project, Level A, K = 4 (05_cluster_assam.py); medoids from cluster_medoids_assam.csv"},
        "o1_frozen_copies_identical_to_source": bool(SRC.exists()),
        "files_sha256": {f: sha(O1 / f) for f in FILES},
        "regimes": regimes,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(m, indent=1), encoding="utf-8")
    print("wrote", OUT)
    for r in regimes:
        print(f"  regime {r['regime_id']}: medoid {r['medoid']}, {r['n_points']} points, pop {r['population_covered']:,.0f}, "
              f"shortlist {r['pcm_shortlist']}")


if __name__ == "__main__":
    main(copy="--copy" in sys.argv)
