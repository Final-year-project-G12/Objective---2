"""
scripts/m1_export_kernel_inputs.py - MATLAB checkpoint M1 (plan R18/L9). For the FROZEN Assam design of each regime (chosen PCM, centre anchor,
always-charge collector loop, explore year 2018, dt from the common config) and for the water-only tank, capture the exact numeric inputs of
the numba kernel and its outputs, and save them as matlab_m1/m1_r<c>_<case>.mat. matlab_m1/m1_kernel.m re-implements the kernel from the
equations independently; matlab_m1/run_m1.m compares the two. The shared inputs (geometry, layout, property values) come from Python,
so M1 checks the time-stepping numerics, not the geometry engine.
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy.io import savemat
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import src.simulation.tank_model_multinode as tm
from src.design.space import geometry_bounds, to_design
from src.simulation.run_case import run_case
from src.weather import roles
from src.weather.inventory import CURRENT_MEDOIDS

OUT = Path("matlab_m1"); OUT.mkdir(exist_ok=True)
_orig = tm._kernel
cap = {}


def spy(*a):
    res = _orig(*a)
    cap["args"], cap["res"] = a, res
    return res


tm._kernel = spy
YEAR = 2018
for c in (0, 1, 2):
    ch = json.loads(Path(f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
    w = roles.load_point_year("assam", c, CURRENT_MEDOIDS[c], YEAR, purpose="explore")
    dv = to_design(ch["R_in_m"], ch["fraction"], ch["flow"], ch["arrangement"])
    for case, pcm in (("pcm", ch["pcm"]), ("plain", None)):
        r = run_case("assam", c, pcm, dv, design_bounds=geometry_bounds(), weather=w, tank_model="multinode", n_nodes=10,
                     stack_anchor="center", compute_tes_metrics=False)
        assert r["valid"], r["reason"]
        names = ["ghi_unused", "tamb", "hod", "coll_a", "coll_b", "coll_circ", "demand24", "m_w", "n_caps", "loss_ua", "P", "T0", "h0", "use_h0"]
        d = {n: np.atleast_1d(np.asarray(v, dtype=float)) for n, v in zip(names, cap["args"])}
        hr, node_T, node_h, sc = cap["res"]
        d.update(py_hr=hr, py_nodeT=node_T, py_sc=sc, py_meta=np.array([c]))
        savemat(OUT / f"m1_r{c}_{case}.mat", d)
        print(c, case, "E_collector_kWh", sc[0] / 3.6e6, "E_load", sc[1] / 3.6e6, "maxT", sc[9], "saved", flush=True)
