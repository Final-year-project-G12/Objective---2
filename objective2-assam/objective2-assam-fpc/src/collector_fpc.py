"""Flat-plate collector, Hottel-Whillier-Bliss form, written for horizontal-plane GHI.

    Q_u = A_c * [ F_R(ta) * G  -  F_R*U_L * (T_in - T_amb) ]          [W]

G is the NASA POWER horizontal GHI (W/m2). It is used directly, WITHOUT tilted-plane transposition.
T_in is the collector inlet temperature = the mixed tank temperature (direct single-node system).

Pump control (differential-controller behaviour, same intent as TN collector_model.py):
    pump runs only if   G > G_min   and   G > G_c(T_in, T_amb) = F_R*U_L*(T_in - T_amb) / F_R(ta)
so the collector never runs in reverse. For the implicit tank solve Q_u is linearised in the new tank
temperature:  Q_u = a - b*T_new,  a = A_c*(F_R(ta)*G + F_R*U_L*T_amb),  b = A_c*F_R*U_L.

F_R(ta), F_R*U_L and G_min are PROVISIONAL ASSUMPTIONS (see configs/system_assam_fpc.yaml).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CollectorParams:
    area_m2: float
    fr_tau_alpha: float          # F_R(tau*alpha)   [-]            PROVISIONAL
    fr_ul_W_m2K: float           # F_R*U_L          [W/m2K]        PROVISIONAL
    g_min_Wm2: float             # minimum irradiance for pump run PROVISIONAL

    def __post_init__(self):
        for name in ("area_m2", "fr_tau_alpha", "fr_ul_W_m2K"):
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} must be > 0")
        if self.g_min_Wm2 < 0:
            raise ValueError("g_min_Wm2 must be >= 0")


def collector_from_config(cfg, area_m2: float | None = None) -> CollectorParams:
    return CollectorParams(
        area_m2=float(cfg.get("design_baseline.collector_area_m2") if area_m2 is None else area_m2),
        fr_tau_alpha=float(cfg.get("collector.fr_tau_alpha")),
        fr_ul_W_m2K=float(cfg.get("collector.fr_ul_W_m2K")),
        g_min_Wm2=float(cfg.get("collector.min_irradiance_cutoff_Wm2")))


def useful_gain_unclipped_W(G: float, T_in_C: float, T_amb_C: float, p: CollectorParams) -> float:
    """HWB gain with no cutoff and no clipping (negative = collector would lose heat)."""
    return p.area_m2 * (p.fr_tau_alpha * G - p.fr_ul_W_m2K * (T_in_C - T_amb_C))


def critical_irradiance_Wm2(T_in_C: float, T_amb_C: float, p: CollectorParams) -> float:
    """Irradiance at which the HWB gain is zero (<= 0 means any sunlight gives gain)."""
    return p.fr_ul_W_m2K * (T_in_C - T_amb_C) / p.fr_tau_alpha


def stagnation_temperature_C(G: float, T_amb_C: float, p: CollectorParams) -> float:
    """Inlet temperature at which Q_u = 0 for this G and T_amb (= a/b)."""
    return T_amb_C + p.fr_tau_alpha * G / p.fr_ul_W_m2K


def pump_enabled(G: float, T_in_C: float, T_amb_C: float, p: CollectorParams) -> bool:
    """Both strict inequalities: G == G_min or G == G_c means pump off."""
    return G > p.g_min_Wm2 and G > critical_irradiance_Wm2(T_in_C, T_amb_C, p)


def useful_gain_W(G: float, T_in_C: float, T_amb_C: float, p: CollectorParams) -> float:
    """Useful gain with pump control: 0 if the pump is off, otherwise the (positive) HWB gain."""
    return useful_gain_unclipped_W(G, T_in_C, T_amb_C, p) if pump_enabled(G, T_in_C, T_amb_C, p) else 0.0


def linear_coeffs(G: float, T_amb_C: float, p: CollectorParams) -> tuple:
    """(a [W], b [W/K]) with Q_u = a - b*T_in. No gating: the caller applies pump control."""
    return (p.area_m2 * (p.fr_tau_alpha * G + p.fr_ul_W_m2K * T_amb_C), p.area_m2 * p.fr_ul_W_m2K)
