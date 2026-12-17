"""
tests/test_o1_shortlist.py
=============================
The pipeline uses Objective 1's MCDM top-3 as written (data/objective1/mcdm_topk_by_cluster.csv); the
shortlist in configs/states/assam.yaml must agree with it.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src import io_utils
from src.io_utils import get_pcm_properties, get_regime, list_regimes, o1_rank_ties, o1_top3

EXPECTED = {     # Assam O1 (era5-assam, K = 4): the same three PCMs in every regime; regime 1 ranks OM49 first
    0: ["savE® OM46", "savE® OM49", "n-Tricosane (C23)"],
    1: ["savE® OM49", "savE® OM46", "n-Tricosane (C23)"],
    2: ["savE® OM46", "savE® OM49", "n-Tricosane (C23)"],
    3: ["savE® OM46", "savE® OM49", "n-Tricosane (C23)"],
}


def test_pcm_shortlist_is_the_o1_top3_as_written():
    for cid in list_regimes("assam"):
        r = get_regime("assam", cid)
        assert r["pcm_shortlist"] == EXPECTED[cid]


def test_state_yaml_shortlist_equals_the_o1_file():
    for r in io_utils.load_state_config("assam")["regimes"]:
        assert r["pcm_shortlist"] == o1_top3("assam")[int(r["cluster_id"])]


def test_matches_o1_file_and_every_pcm_is_in_the_database():
    df = pd.read_csv(io_utils.O1_TOPK_FILE)
    assert len(df) == 12 and (df.groupby("cluster_id").size() == 3).all()
    for cid, names in o1_top3("assam").items():
        assert set(names) == set(df.loc[df.cluster_id == cid, "pcm_id"])
        for n in names:
            assert get_pcm_properties("assam", n)["Tm_C"] > 0


def test_no_rank1_tie_in_assam():
    ties = o1_rank_ties("assam")
    assert all(len(ties[c]) == 1 for c in range(4))
