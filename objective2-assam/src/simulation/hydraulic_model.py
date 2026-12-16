"""
src/simulation/hydraulic_model.py
====================================
Phase 3 / D2.3 — thin runtime wrapper around src/design/geometry.py's Ergun
pressure-drop calculation, used inside the timestep loop to report pump
power separately from thermal energy (framework doc Sec 4.6):

  P_pump = dP * V_dot / eta_pump,   integrated over time -> E_pump.

Kept separate from geometry.py because geometry.py is called once per
design (Phase 2, before any simulation) while this module is called once
PER TIMESTEP by tank_model.py during Phase 3 simulation — same physics,
different call site, so this module is a deliberately thin re-export
rather than a duplicate implementation.
"""

from src.design.geometry import compute_hydraulics


def pump_power_w(mdot_kg_s: float, capsule_diameter_m: float, void_fraction: float,
                  cross_section_area_m2: float, bed_length_m: float,
                  system_config: dict) -> float:
    h = compute_hydraulics(mdot_kg_s, capsule_diameter_m, void_fraction,
                            cross_section_area_m2, bed_length_m, system_config)
    return h["pump_power_w"]


import functools


@functools.lru_cache(maxsize=4096)
def _hyd_cached(mdot, d, eps, area, length, rho, eta, mu_key):
    cfg = {"water": {"density_kg_m3": rho}, "pump": {"efficiency": eta}}
    return compute_hydraulics(mdot, d, eps, area, length, cfg)


def pressure_drop_and_pump_power(mdot_kg_s: float, capsule_diameter_m: float, void_fraction: float,
                                  cross_section_area_m2: float, bed_length_m: float,
                                  system_config: dict) -> dict:
    """ASSAM speed-up (2026-11-15): constant for a fixed flow/design, so cached (identical numbers)."""
    return dict(_hyd_cached(float(mdot_kg_s), float(capsule_diameter_m), float(void_fraction), float(cross_section_area_m2),
                            float(bed_length_m), float(system_config["water"]["density_kg_m3"]),
                            float(system_config["pump"]["efficiency"]), 0))
