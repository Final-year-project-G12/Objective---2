"""Shared paths and constants for the Assam Objective 2 NASA POWER weather pipeline.

All sources outside this folder are READ-ONLY. Scripts never write outside ROOT.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
O2_ROOT = ROOT.parent                                    # Objective---2
O1 = O2_ROOT.parent / "PCM-Selection-ML-model" / "era5-assam"
PHASE0 = O2_ROOT / "objective2-assam" / "phase0_input_package"

# ---- read-only sources ----
RAW_POWER_SRC = O1 / "data" / "raw" / "nasapower"
SUNTIMES_SRC = O1 / "data" / "processed" / "suntimes.csv"
AGREEMENT_SRC = O1 / "data" / "processed" / "era5_power_agreement_assam.csv"
PHASE0_FILES = {
    "assam_o2_regime_summary.csv": PHASE0 / "summary" / "assam_o2_regime_summary.csv",
    "o2_design_basis_assam.yaml": PHASE0 / "o2_design_basis_assam.yaml",
    "cluster_profiles_assam.csv": PHASE0 / "objective1_frozen" / "clustering" / "cluster_profiles_assam.csv",
    "climate_signatures_raw.csv": PHASE0 / "objective1_frozen" / "climate" / "climate_signatures_raw.csv",
}
PHASE0_DEMAND = {t: PHASE0 / "demand" / f"demand_profile_assam_{t}Lpd.csv" for t in (100, 150, 200)}

# ---- outputs (inside ROOT only) ----
INPUTS = ROOT / "data" / "inputs"
DEMAND = INPUTS / "demand"
RAW = ROOT / "data" / "weather" / "raw"
PROCESSED = ROOT / "data" / "weather" / "processed"
VALIDATION = ROOT / "data" / "weather" / "validation"
INPUT_MANIFEST = INPUTS / "input_manifest.csv"
RAW_MANIFEST = RAW / "raw_manifest.csv"
TRIM_LOG = PROCESSED / "boundary_trim_log.csv"

def hourly_file(cid): return PROCESSED / f"weather_regime_assam_cluster{cid}_hourly.csv"
def daily_file(cid): return PROCESSED / f"weather_regime_assam_cluster{cid}_daily.csv"
def mains_file(cid): return PROCESSED / f"mains_regime_assam_cluster{cid}_daily.csv"

# ---- fixed study definition ----
MEDOIDS = {0: ("ASP_0003", 26.125, 91.625), 1: ("ASP_0036", 27.375, 95.125), 2: ("ASP_0080", 26.625, 90.375)}
YEARS = list(range(2016, 2026))
POWER_PARAMS = ["ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "T2M", "RH2M", "WS10M"]
RENAME = {"ALLSKY_SFC_SW_DWN": "GHI_Wm2", "CLRSKY_SFC_SW_DWN": "GHI_clearsky_Wm2",
          "T2M": "T_amb_C", "RH2M": "RH_pct", "WS10M": "wind_ms"}
FILL_VALUE = -999.0

# Interval convention (EMPIRICALLY SUPPORTED ASSUMPTION, not an official NASA definition):
# row stamped HH (UTC) = mean over UTC [HH:00, HH+1:00) = IST [HH+5:30, HH+6:30).
# Row label = IST time of the interval MIDPOINT: hour_ist = (HH + 6) mod 24.
INTERVAL_START_TO_MID_IST_H = 6.0     # 5.5 h offset + 0.5 h half-interval
IST_OFFSET_H = 5.5

# Boundary trimming (approved): drop IST 2016-01-01 (incomplete) and IST 2026-01-01 (incomplete).
FIRST_IST_DATE = "2016-01-02"
LAST_IST_DATE = "2025-12-31"
N_TRIM_START, N_TRIM_END = 18, 6
N_ROWS_EXPECTED = 87_648
N_DAYS_EXPECTED = 3_652

# Mains (agreed): T_mains,d = max(5, mean_24h(T_amb) - 6)
MAINS_FLOOR_C, MAINS_OFFSET_K = 5.0, 6.0
DRAW_HOURS_IST = (7, 19)
