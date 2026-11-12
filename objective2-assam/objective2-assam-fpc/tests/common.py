"""Shared fixtures for the tests (baseline objects built from the configuration)."""
from src.collector_fpc import CollectorParams
from src.config_loader import load_config
from src.tank_mixed import Tank, WaterProps

CFG = load_config()
BASE_COLLECTOR = CollectorParams(area_m2=2.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)   # hand values
WATER = WaterProps(4186.0, 1000.0)


def tank(volume_L=500.0, h_over_d=2.0, u=0.8) -> Tank:
    return Tank(volume_L, h_over_d, u, WATER)
