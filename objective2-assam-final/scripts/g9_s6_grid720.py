"""
scripts/g9_s6_grid720.py - plan rule R10 / step O2-11: the 720-point dense-grid check per regime for the rank-1 O1 PCM.
With flow fixed (R6) the 720 points are 16 inner radii x 15 PCM fractions x 3 arrangements over the declared box (10-40 mm, 2-40 %),
cheap fidelity (150 s, representative explore year, every robust anchor), exactly the evaluation of scripts/g9_s6_grid.py. A check of
the search (front/grid discrepancy within the band; boundary contact triggers the bound-expansion diagnostic), never a selection input.
The earlier 240-point grid (8 x 10 x 3, inherited from the Rajasthan port) is kept as results/g9_s6_grid_r<c>_p1.csv.
Usage: python scripts/g9_s6_grid720.py <cluster_id> <n_procs>   -> results/g9_s6_grid720_r<c>_p1.csv
"""
import itertools
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.design.box import f_bounds, flow_fixed, r_bounds     # noqa: E402
from src.io_utils import get_regime                          # noqa: E402
from src.optimize.evaluate import evaluate_design, flatten   # noqa: E402

R_LEVELS = np.linspace(*r_bounds(), 16)
F_LEVELS = np.linspace(*f_bounds(), 15)
ARR = ("single-layer", "staggered", "radial")
POINTS = list(itertools.product(R_LEVELS, F_LEVELS, ARR))
assert len(POINTS) == 720


def one(args):
    cid, pcm, i = args
    r, f, a = POINTS[i]
    t0 = time.time()
    try:
        res = evaluate_design(cid, pcm, float(r), float(f), flow_fixed(), a, purpose="explore", fidelity="cheap")
        row = flatten(res)
        row["status"] = "ok" if res["valid"] else "geometry_rejected"
    except Exception as e:
        row = {"cluster": cid, "pcm": pcm, "R_in_m": r, "fraction_req": f, "flow": flow_fixed(), "arrangement": a,
               "valid": False, "reason": repr(e)[:120], "status": "error"}
    row.update({"grid_id": i, "runtime_s": time.time() - t0})
    return row


def main(cid, n):
    os.chdir(ROOT)
    out = Path(f"results/g9_s6_grid720_r{cid}_p1.csv")
    from src.optimize.early import claim, release
    if not claim(out):
        return
    pcm = get_regime("assam", cid)["pcm_shortlist"][0]
    with ProcessPoolExecutor(n) as ex:
        rows = list(ex.map(one, [(cid, pcm, i) for i in range(len(POINTS))], chunksize=4))
    pd.DataFrame(rows).to_csv(out, index=False)
    release(out)
    print("done", cid, len(rows), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
