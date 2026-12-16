"""Phase 2 tests - geometry & constraint engine (run from objective2-assam/:  python -m pytest tests -q)."""
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.design.schema import DesignVector
from src.design.constraints import check_design
from src.design.geometry import compute_geometry, tank_dimensions_m, sphere_volume_m3
from src.design.sampling import sample_feasible_design, sample_many_feasible
from src.io_utils import load_system_config, load_design_bounds

SYS, BND = load_system_config(), load_design_bounds()
ARRS = ["single-layer", "staggered", "radial"]
V_TANK = tank_dimensions_m(SYS)["tank_volume_m3"]


def frac(d, n):
    return n * sphere_volume_m3(d) / V_TANK


@pytest.mark.parametrize("arr", ARRS)
def test_thickness_is_derived_not_free(arr):
    r = check_design(DesignVector(0.08, 37, 0.03, arr), SYS, BND)
    assert r["valid"] and r["pcm_thickness_m"] == pytest.approx(0.04)
    assert "pcm_thickness_m" not in DesignVector.__dataclass_fields__   # not a design variable


@pytest.mark.parametrize("arr", ARRS)
def test_loading_cap_enforced_and_high_loading_reachable(arr):
    ok = check_design(DesignVector(0.08, 49, 0.03, arr), SYS, BND)
    assert ok["valid"] and ok["pcm_volume_fraction"] == pytest.approx(frac(0.08, 49)) and ok["pcm_volume_fraction"] > 0.25
    over = check_design(DesignVector(0.08, 56, 0.03, arr), SYS, BND)
    assert (not over["valid"]) and over["reason"] == "volume_exceeded"


@pytest.mark.parametrize("arr", ARRS)
def test_below_loading_floor_rejected(arr):
    r = check_design(DesignVector(0.03, 10, 0.03, arr), SYS, BND)
    assert not r["valid"] and r["reason"] == "below_min_pcm_fraction"


@pytest.mark.parametrize("arr", ARRS)
@pytest.mark.parametrize("dv_kwargs", [dict(d=0.0199, n=20, m=0.03), dict(d=0.0801, n=20, m=0.03),
                                       dict(d=0.07, n=BND["capsule_count"]["min"] - 1, m=0.03), dict(d=0.07, n=BND["capsule_count"]["max"] + 1, m=0.03)])
def test_out_of_bounds_is_bounds_violation(arr, dv_kwargs):
    r = check_design(DesignVector(dv_kwargs["d"], dv_kwargs["n"], dv_kwargs["m"], arr), SYS, BND)
    assert not r["valid"] and r["reason"] == "bounds_violation"


@pytest.mark.parametrize("arr", ARRS)
@pytest.mark.parametrize("m", [0.0099, 0.0501])
def test_flow_out_of_range(arr, m):
    r = check_design(DesignVector(0.07, 30, m, arr), SYS, BND)
    assert not r["valid"] and r["reason"] == "flow_out_of_range"


@pytest.mark.parametrize("arr", ARRS)
def test_every_forced_reason_code(arr):
    s_tiny = copy.deepcopy(SYS); s_tiny["tank"]["volume_L"] = 0.5
    b_cap = copy.deepcopy(BND); b_cap["pcm_volume_fraction"]["max"] = 0.05
    b_pas = copy.deepcopy(BND); b_pas["geometry"]["passage_min_fraction"] = 0.95
    s_dp = copy.deepcopy(SYS); s_dp["safety"]["max_pressure_bar"] = 1e-9
    assert check_design(DesignVector(0.08, 20, 0.03, arr), s_tiny, BND)["reason"] == "overlap"
    assert check_design(DesignVector(0.08, 37, 0.03, arr), SYS, b_cap)["reason"] == "volume_exceeded"
    assert check_design(DesignVector(0.08, 37, 0.03, arr), SYS, b_pas)["reason"] == "passage_blocked"
    assert check_design(DesignVector(0.08, 37, 0.05, arr), s_dp, BND)["reason"] == "pressure_drop_limit"


def test_determinism_byte_identical():
    for arr in ARRS:
        dv = DesignVector(0.071, 29, 0.0237, arr)
        a = json.dumps(check_design(dv, SYS, BND), sort_keys=True, default=float)
        b = json.dumps(check_design(dv, SYS, BND), sort_keys=True, default=float)
        assert a == b


def test_arrangement_changes_hydraulics_not_mass_balance():
    res = {a: check_design(DesignVector(0.075, 30, 0.03, a), SYS, BND) for a in ARRS}
    assert all(r["valid"] for r in res.values())
    fr = {r["pcm_volume_fraction"] for r in res.values()}
    assert len(fr) == 1                                                # fraction is arrangement-agnostic
    voids = {a: round(r["void_fraction"], 6) for a, r in res.items()}
    assert len(set(voids.values())) == 3                                # each arrangement has its own packing void fraction
    assert len({round(r["pressure_drop_pa"], 9) for r in res.values()}) == 3   # ... hence its own Ergun pressure drop


@pytest.mark.parametrize("arr", ARRS)
def test_sampler_returns_only_feasible_and_is_seeded(arr):
    a, _ = sample_many_feasible(25, seed=3, arrangement=arr)
    b, _ = sample_many_feasible(25, seed=3, arrangement=arr)
    assert [x[0] for x in a] == [x[0] for x in b]
    for dv, res in a:
        assert res["valid"] and BND["pcm_volume_fraction"]["min"] - 1e-9 <= res["pcm_volume_fraction"] <= BND["pcm_volume_fraction"]["max"] + 1e-9
        assert BND["capsule_diameter_m"]["min"] <= dv.capsule_diameter_m <= BND["capsule_diameter_m"]["max"]
        assert BND["capsule_count"]["min"] <= dv.n_capsule <= BND["capsule_count"]["max"]


def test_radial_packing_can_block_passage_where_others_fit():
    r = {a: check_design(DesignVector(0.08, 50, 0.03, a), SYS, BND) for a in ARRS}
    assert r["single-layer"]["valid"] and r["staggered"]["valid"]
    assert (not r["radial"]["valid"]) and r["radial"]["reason"] == "passage_blocked"


def test_plan_v1_bounds_archived_for_sensitivity():
    assert (Path(__file__).resolve().parents[1] / "configs" / "archive" / "design_bounds_plan_v1_2026-11-15.yaml").exists()


def test_sampler_never_returns_infeasible_when_impossible():
    b_imp = copy.deepcopy(BND); b_imp["pcm_volume_fraction"]["min"] = 0.5     # unreachable loading floor
    with pytest.raises(RuntimeError):
        sample_feasible_design(np.random.default_rng(0), "staggered", max_tries=200, design_bounds=b_imp)


def test_shared_configs_unchanged_by_state():
    """Shared configs are frozen: hash recorded in the Phase-1 manifest must equal the file on disk."""
    from src.io_utils import config_hashes
    mf = Path(__file__).resolve().parents[1] / "results" / "phase1" / "freeze_manifest.json"
    if not mf.exists():
        pytest.skip("Phase 1 not run yet")
    rec = json.loads(mf.read_text())["configs"]
    now = config_hashes()
    assert rec["system_config_shared.yaml"]["sha256"] == now["system_config_shared.yaml"]["sha256"]
    assert rec["design_bounds_shared.yaml"]["sha256"] == now["design_bounds_shared.yaml"]["sha256"]
