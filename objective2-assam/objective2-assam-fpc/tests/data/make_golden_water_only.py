"""Generate the water-only golden snapshot (Phase 5B-2 safeguard).

Run ONLY against the pre-5B-2 code (before `src/tank_mixed.py` / `src/energy_balance.py` are touched), from the
project root:

    python -B tests/data/make_golden_water_only.py                    # writes tests/data/golden_water_only_5a.json
    python -B tests/data/make_golden_water_only.py --out other.json   # candidate for diffing after a change

It refuses to overwrite an existing file. Every float is stored with `float.hex()` so comparisons are exact.
The script reads the Phase 5A reference (`phase5a/phase5a_results.csv`) and the Phase 5A runner read-only; it
re-runs the runner's own test functions and requires their printed output to equal the stored reference text
byte for byte (timestamps excluded). It writes nothing except the one JSON file.
"""
import argparse
import csv
import hashlib
import importlib.util
import io
import itertools
import json
import platform
import random
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np                                    # noqa: E402
import pandas as pd                                   # noqa: E402

from src.collector_fpc import CollectorParams, collector_from_config      # noqa: E402
from src.config_loader import load_config                                 # noqa: E402
from src.demand import load_demand                                        # noqa: E402
from src.io_weather import load_regime_weather                            # noqa: E402
from src.simulate import run_with_spinup, spinup_settings_from_config     # noqa: E402
from src.tank_mixed import Tank, WaterProps, step, tank_from_config       # noqa: E402

STEP_FIELDS = ["T_new_C", "T_mean_C", "Q_u_W", "Q_avail_W", "Q_curtailed_W", "Q_load_W", "Q_loss_W", "Q_store_W",
               "pump_on", "pump_on_frac", "limited_by_Tmax"]
REC_COLUMNS = ["T_w_C", "T_out_C", "Q_u_W", "Q_avail_W", "Q_curtailed_W", "Q_load_W", "Q_loss_W", "Q_store_W"]
MDOT_100KG_HOUR = 100.0 / 3600.0


def hx(x):
    return float(x).hex()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_one_step(a):
    """a: dict of hex-encoded inputs -> result dict (hex floats / bools) or an error record."""
    tk = Tank(500.0, 2.0, float.fromhex(a["u"]), WaterProps(4186.0, 1000.0))
    col = CollectorParams(area_m2=float.fromhex(a["area"]), fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
    T_env = None if a["T_env"] is None else float.fromhex(a["T_env"])
    try:
        r = step(float.fromhex(a["T_old"]), float.fromhex(a["G"]), float.fromhex(a["T_amb"]), float.fromhex(a["T_mains"]),
                 float.fromhex(a["mdot"]), float.fromhex(a["dt"]), tk, col, 75.0, T_env, theta=float.fromhex(a["theta"]))
    except Exception as e:                            # recorded, not hidden
        return {"error": f"{type(e).__name__}: {e}"}
    out = {k: (hx(getattr(r, k)) if not isinstance(getattr(r, k), bool) else bool(getattr(r, k))) for k in STEP_FIELDS}
    out["residual_W"] = hx(r.residual_W)
    return out


def step_inputs():
    grid = []
    for th, u, area, T_old, G, T_amb, md, T_env in itertools.product(
            (1.0, 0.5), (0.0, 0.8), (2.0, 7.0), (12.0, 40.0, 70.0, 75.0), (0.0, 10.0, 150.0, 700.0, 950.0), (8.0, 32.0),
            (0.0, MDOT_100KG_HOUR), (None, 20.0)):
        grid.append(dict(theta=hx(th), u=hx(u), area=hx(area), T_old=hx(T_old), G=hx(G), T_amb=hx(T_amb), T_mains=hx(15.0),
                         mdot=hx(md), dt=hx(300.0), T_env=None if T_env is None else hx(T_env)))
    rnd = random.Random(20261112)
    for _ in range(150):
        grid.append(dict(theta=hx(rnd.choice((1.0, 0.5))), u=hx(rnd.choice((0.0, 0.4, 0.8, 1.5))),
                         area=hx(rnd.choice((2.0, 5.0, 7.0))), T_old=hx(rnd.uniform(8.0, 75.0)), G=hx(rnd.uniform(0.0, 1000.0)),
                         T_amb=hx(rnd.uniform(0.0, 40.0)), T_mains=hx(rnd.uniform(8.0, 28.0)),
                         mdot=hx(rnd.choice((0.0, MDOT_100KG_HOUR, 2 * MDOT_100KG_HOUR))), dt=hx(rnd.choice((60.0, 150.0, 300.0))),
                         T_env=None if rnd.random() < 0.5 else hx(rnd.uniform(0.0, 35.0))))
    return grid


def run_integration(cluster_id):
    cfg = load_config("configs/system_assam_fpc.yaml")
    w = load_regime_weather(cluster_id, cfg)
    res = run_with_spinup(w.data, tank_from_config(cfg, volume_L=500), collector_from_config(cfg, area_m2=2), load_demand(cfg),
                          start_date="2016-01-02", n_days=30, dt_s=300, T_max_C=75, settings=spinup_settings_from_config(cfg),
                          initial_mode="first_day_mains", theta=1.0, target_C=50, tol_K=0, T_env_C=None, require_convergence=True)
    h = hashlib.sha256()
    for c in REC_COLUMNS:
        h.update(np.ascontiguousarray(res.records[c].to_numpy(dtype="float64")).tobytes())
    cl = {k: hx(v) for k, v in res.closure.items()}
    return dict(regime=w.regime, point_id=w.point_id, n_records=len(res.records), passes=res.spinup.n_passes,
                converged=bool(res.spinup.converged), T_initial_C=hx(res.spinup.T_final_C), T_end_C=hx(res.T_end_C),
                SF=hx(res.metrics["SF"]), DS_event=hx(res.metrics["DS_event"]), DS_mass=hx(res.metrics["DS_mass"]),
                closure=cl, records_sha256=h.hexdigest())


def phase5a_reference_check():
    """Re-run the Phase 5A runner's own tests on the code as it is now; compare to the stored CSV output."""
    spec = importlib.util.spec_from_file_location("phase5a_runner", ROOT / "phase5a" / "run_phase5a_tests.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ref = {}
    with open(ROOT / "phase5a" / "phase5a_results.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ref[row["test_name"]] = row["output"].replace("\r\n", "\n").strip()
    out = {}
    for name, fn in mod.TESTS:
        buf = io.StringIO()
        with redirect_stdout(buf):
            print("TEST:", name)
            fn()
        out[name] = buf.getvalue().replace("\r\n", "\n").strip() == ref[name]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "tests" / "data" / "golden_water_only_5a.json"))
    ns = ap.parse_args()
    out = Path(ns.out)
    if out.exists():
        sys.exit(f"refusing to overwrite {out}")
    p5a = phase5a_reference_check()
    steps = [dict(inp=a, res=run_one_step(a)) for a in step_inputs()]
    ints = [run_integration(c) for c in (0, 1, 2)]
    doc = dict(
        meta=dict(purpose="water-only bit-identity golden for Phase 5B-2", python=platform.python_version(),
                  numpy=np.__version__, pandas=pd.__version__,
                  src_tank_mixed_sha256=sha256(ROOT / "src" / "tank_mixed.py"),
                  src_energy_balance_sha256=sha256(ROOT / "src" / "energy_balance.py"),
                  phase5a_results_csv_sha256=sha256(ROOT / "phase5a" / "phase5a_results.csv"),
                  n_step_cases=len(steps), n_step_errors=sum("error" in s["res"] for s in steps)),
        phase5a_reference_output_identical=p5a, steps=steps, integrations=ints)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print("written", out, "bytes", out.stat().st_size)
    print("step cases", len(steps), "errors recorded", doc["meta"]["n_step_errors"])
    print("phase5a reference identical:", sum(p5a.values()), "of", len(p5a), [k for k, v in p5a.items() if not v] or "all")
    for r in ints:
        print(r["regime"], r["point_id"], "SF", float.fromhex(r["SF"]), "E_coll_kWh", float.fromhex(r["closure"]["E_collector_kWh"]),
              "sha", r["records_sha256"][:16])


if __name__ == "__main__":
    main()
