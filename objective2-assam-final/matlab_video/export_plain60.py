"""
matlab_video/export_plain60.py - water-only comparison tank with the SAME WATER VOLUME as the PCM tank (60 L instead of 100 L).

The PCM tank of the frozen O2 design holds 40 % PCM, i.e. about 60 L of water in the 100 L shell. This exports a water-only tank of
60 L (system override tank.volume_L = 60; same H/D = 2, so its shell, loss area and layer geometry follow from 60 L, exactly as the
O2 supplementary 't150' plant case scales the tank), same collector, demand (150 L/day), weather (regime medoid, 2021), solver step and
always-charge control as matlab_m2/m2_r<c>_plain_B0.mat. Kernel inputs are captured from run_case (same route as
src/control/stepper.build_stepper) and the Python kernel output is stored as the reference for the MATLAB check.
Writes matlab_video/m2_r<c>_plain60_B0.mat. Usage: PYTHONPATH=. python matlab_video/export_plain60.py [regime ...]
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import src.simulation.tank_model_multinode as tm          # noqa: E402
from src.design.space import geometry_bounds, to_design     # noqa: E402
from src.simulation.run_case import run_case                # noqa: E402
from src.weather import roles                               # noqa: E402
from src.weather.inventory import CURRENT_MEDOIDS           # noqa: E402

YEAR, VOL_L = 2021, 60.0
NAMES = ["ghi_unused", "tamb", "hod", "coll_a", "coll_b", "coll_circ", "demand24", "m_w", "n_caps", "loss_ua", "P", "T0", "h0", "use_h0"]

for c in [int(a) for a in sys.argv[1:]] or [1]:
    ch = json.loads((ROOT / "results" / f"g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
    w = roles.load_point_year("assam", c, CURRENT_MEDOIDS[c], YEAR, purpose="select")
    dv = to_design(ch["R_in_m"], 0.02, ch["flow"], ch["arrangement"])   # water-only: no capsules are placed; a minimal design only passes the geometry check
    ref = loadmat(ROOT / "matlab_m2" / f"m2_r{c}_plain_B0.mat")
    orig, cap = tm._kernel, {}

    def spy(*a):
        r = orig(*a)
        if len(a[1]) > 1000:
            cap["a"] = a
        return r
    tm._kernel = spy
    try:
        r = run_case("assam", c, None, dv, design_bounds=geometry_bounds(), weather=w, tank_model="multinode", n_nodes=10,
                     stack_anchor="center", compute_tes_metrics=False,
                     system_config_overrides={"tank": {"volume_L": VOL_L}, "solver": {"timestep_s": float(ref["P"].ravel()[5])}})
    finally:
        tm._kernel = orig
    assert r["valid"], r.get("reason")
    args = list(cap["a"])
    hr, nT, nh, sc = tm._kernel(*args)
    d = {n: np.atleast_1d(np.asarray(v, dtype=float)) for n, v in zip(NAMES, args)}
    d.update(py_hr=hr, py_nodeT=nT, py_sc=sc, py_actions=np.ones(len(args[1])), py_step_maxdiff=np.array([0.0]), py_meta=np.array([c]))
    savemat(ROOT / "matlab_video" / f"m2_r{c}_plain60_B0.mat", d)
    assert d["n_caps"].sum() == 0, "water-only tank must have no capsules"
    print(f"regime {c}: water {d['m_w'].sum():.1f} kg (100 L tank: {ref['m_w'].sum():.1f}), loss UA {d['loss_ua'].sum():.3f} W/K "
          f"(100 L: {ref['loss_ua'].sum():.3f}), dt {d['P'][5]:.2f} s, demand {d['demand24'].sum():.0f} kg/day, "
          f"useful {hr[:, 5].sum() / 1000:.1f} kWh/yr, shield {(sc[26] + sc[27]) / 3600:.0f} h")
