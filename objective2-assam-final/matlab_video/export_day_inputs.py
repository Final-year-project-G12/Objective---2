"""
matlab_video/export_day_inputs.py - inputs for the O2 one-day tank animation (make_o2_day_videos.m).

For each regime, picks ONE day of the selection year 2021 (never a test year) at the regime medoid: the day with the largest daily
GHI (sunniest day, the day that exercises melting, the shield and the night discharge most). Writes matlab_video/day_r<c>.mat with
the row window of that day inside the full-year M2 kernel inputs (matlab_m2/m2_r<c>_{pcm,plain}_B0.mat, always-charge B0),
the day's GHI and ambient temperature, and the frozen O2 design record (results/g10_selection_r<c>.json).
Usage: PYTHONPATH=. python matlab_video/export_day_inputs.py
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.control.stepper import build_stepper        # noqa: E402
from src.weather.inventory import CURRENT_MEDOIDS     # noqa: E402

YEAR = 2021
OUT = ROOT / "matlab_video"

for c in range(4):
    st, w = build_stepper(c, YEAR, "select")
    m2 = loadmat(ROOT / "matlab_m2" / f"m2_r{c}_pcm_B0.mat")
    assert np.array_equal(m2["hod"].ravel().astype(int), w["local_hour"].to_numpy().astype(int)), "hour alignment"
    w = w.reset_index(drop=True)
    days = w.groupby("local_date")
    full = [d for d, g in days if len(g) == 24 and g["local_hour"].tolist() == list(range(24))]
    ghi_day = {d: days.get_group(d)["GHI_Wm2"].sum() / 1000 for d in full}
    day = max(ghi_day, key=ghi_day.get)
    rows = days.get_group(day).index.to_numpy()
    ch = json.loads((ROOT / "results" / f"g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
    savemat(OUT / f"day_r{c}.mat", {
        "regime": c, "date": str(day), "medoid": CURRENT_MEDOIDS[c], "year": YEAR,
        "row_first": int(rows[0]) + 1, "row_last": int(rows[-1]) + 1,          # 1-based rows of the full-year kernel inputs
        "ghi": w.loc[rows, "GHI_Wm2"].to_numpy(float), "tamb": w.loc[rows, "T_amb_C"].to_numpy(float),
        "ghi_day_kWh": ghi_day[day],
        "pcm": ch["pcm"], "R_in_mm": ch["R_in_m"] * 1000, "N": int(ch["N"]), "fraction": ch["fraction"],
        "arrangement": ch["arrangement"], "pcm_mass_kg": ch["pcm_mass_kg"], "g_window": ch["g_window"],
        "demand_L_day": float(m2["demand24"].sum()),
    })
    print(f"regime {c}: {day} ({ghi_day[day]:.2f} kWh/m2), rows {rows[0] + 1}-{rows[-1] + 1}, {ch['pcm']} N={ch['N']}")
