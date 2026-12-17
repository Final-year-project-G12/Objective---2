"""
scripts/g9_s6_grid_chunked.py - finish a dense grid (g9_s6_grid.py) faster: keeps the rows already in the .partial.csv, evaluates the
missing grid ids in N parallel processes with exactly the same evaluation call, and writes the same final file. Speed only: the grid
points, fidelity, PCM and evaluation are those of g9_s6_grid.py (imported from it).
Usage: python scripts/g9_s6_grid_chunked.py <cluster_id> <n_procs> [--takeover-pid PID]
"""
import itertools
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import g9_s6_grid as G                                   # noqa: E402
from src.io_utils import get_regime                      # noqa: E402
from src.optimize.evaluate import evaluate_design, flatten   # noqa: E402

POINTS = list(itertools.product(G.R_LEVELS, G.F_LEVELS, G.Q_LEVELS, G.ARR))


def one(args):
    cid, pcm, i = args
    r, f, q, a = POINTS[i]
    t0 = time.time()
    try:
        res = evaluate_design(cid, pcm, float(r), float(f), float(q), a, purpose="explore", fidelity="cheap")
        row = flatten(res)
        row["status"] = "ok" if res["valid"] else "geometry_rejected"
    except Exception as e:
        row = {"cluster": cid, "pcm": pcm, "R_in_m": r, "fraction_req": f, "flow": q, "arrangement": a,
               "valid": False, "reason": repr(e)[:120], "status": "error"}
    row.update({"grid_id": i, "runtime_s": time.time() - t0})
    return row


def main(cid, n):
    os.chdir(ROOT)
    out = Path(f"results/g9_s6_grid_r{cid}_p1.csv")
    if out.exists():
        print("already complete"); return
    mark = out.with_suffix(".csv.running")
    mark.write_text(str(os.getpid()))                    # take over the claim BEFORE stopping the slow run
    if "--takeover-pid" in sys.argv:
        pid = sys.argv[sys.argv.index("--takeover-pid") + 1]
        os.system(f"taskkill /PID {pid} /F >NUL 2>&1")
        time.sleep(2)
    mark.write_text(str(os.getpid()))
    part = out.with_suffix(".partial.csv")
    done = pd.read_csv(part) if part.exists() else pd.DataFrame()
    have = set(done.grid_id.astype(int)) if len(done) else set()
    pcm = get_regime("assam", cid)["pcm_shortlist"][0]
    todo = [i for i in range(len(POINTS)) if i not in have]
    print(f"r{cid}: reuse {len(have)} rows, evaluate {len(todo)} in {n} processes", flush=True)
    with ProcessPoolExecutor(n) as ex:
        new = list(ex.map(one, [(cid, pcm, i) for i in todo]))
    df = pd.concat([done, pd.DataFrame(new)], ignore_index=True).sort_values("grid_id").reset_index(drop=True)
    assert df.grid_id.tolist() == list(range(len(POINTS))), "grid ids incomplete"
    df.to_csv(out, index=False)
    part.unlink(missing_ok=True)
    mark.unlink(missing_ok=True)
    print("done", cid, len(df), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
