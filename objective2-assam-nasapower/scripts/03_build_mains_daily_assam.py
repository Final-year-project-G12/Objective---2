"""03_build_mains_daily_assam.py -- daily-varying mains water temperature per regime.

T_mains,d = max(5, mean(T_amb_C over the 24 hourly rows of IST day d) - 6)
Computed from the processed HOURLY file (same rows as the daily file). A day with
!= 24 rows or any missing T_amb gets T_mains = NaN and day_complete = False
(script 04 then FAILS); nothing is filled.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
import config as C


def main():
    for cid, (pid, _, _) in C.MEDOIDS.items():
        h = pd.read_csv(C.hourly_file(cid), usecols=["ist_date", "T_amb_C"])
        g = h.groupby("ist_date", sort=True).T_amb_C
        d = pd.DataFrame({"n_hours": g.size(), "n_valid_T": g.count(), "Ta_mean_C": g.mean()})
        complete = (d.n_hours == 24) & (d.n_valid_T == 24)
        d.loc[~complete, "Ta_mean_C"] = np.nan
        raw = d.Ta_mean_C - C.MAINS_OFFSET_K
        d["T_mains_C"] = np.maximum(C.MAINS_FLOOR_C, raw).where(complete)
        d["floor_applied"] = (raw < C.MAINS_FLOOR_C) & complete
        d["day_complete"] = complete
        d["point_id"], d["cluster_id"] = pid, cid
        d.index.name = "ist_date"
        d.reset_index().to_csv(C.mains_file(cid), index=False)
        print(f"C{cid} {pid}: days={len(d)} incomplete={int((~complete).sum())} "
              f"T_mains {d.T_mains_C.min():.2f}..{d.T_mains_C.max():.2f} C, floor days={int(d.floor_applied.sum())}")


if __name__ == "__main__":
    main()
