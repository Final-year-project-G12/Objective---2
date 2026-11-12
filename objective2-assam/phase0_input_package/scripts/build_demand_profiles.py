"""
build_demand_profiles.py -- Assam O2 Phase 0 hot-water demand profiles.

Writes demand/demand_profile_assam_{100,150,200}Lpd.csv (24 IST hours) in the
same column layout as Tamil Nadu's demand_profile_tamilnadu.csv.
All values are MODELLING ASSUMPTIONS (user spec 2026-11-11): two equal draws
at 07:00 and 19:00 IST; 1 L of water taken as 1 kg (spec: "200 kg, ~200 L").
200 L/day is the baseline; 100 and 150 L/day are sensitivity scenarios.
"""
from pathlib import Path
import csv

PKG = Path(__file__).resolve().parents[1]
OUT = PKG / "demand"; OUT.mkdir(exist_ok=True)
DRAW_HOURS_IST = (7, 19)
KG_PER_L = 1.0

for total in (100, 150, 200):
    per = total / len(DRAW_HOURS_IST)
    with open(OUT / f"demand_profile_assam_{total}Lpd.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hour_ist", "draw_fraction", "draw_volume_L", "draw_mass_kg"])
        for h in range(24):
            v = per if h in DRAW_HOURS_IST else 0.0
            w.writerow([h, v / total, v, v * KG_PER_L])
print("written:", sorted(p.name for p in OUT.glob("demand_profile_assam_*Lpd.csv")))
