"""Merge results_matlab/r0..r2/*.csv into results_matlab/*.csv (one table per experiment); the hourly traces are copied up."""
import shutil
from pathlib import Path
import pandas as pd
R = Path(__file__).resolve().parents[1] / "results_matlab"
names = sorted({p.name for c in range(3) for p in (R / f"r{c}").glob("*.csv") if not p.name.startswith("hourly_")})
for n in names:
    parts = [pd.read_csv(R / f"r{c}" / n) for c in range(3) if (R / f"r{c}" / n).exists()]
    out = pd.concat(parts, ignore_index=True); out.to_csv(R / n, index=False); print(n, out.shape)
for c in range(3):
    for p in (R / f"r{c}").glob("hourly_*.csv"):
        shutil.copy(p, R / p.name)
