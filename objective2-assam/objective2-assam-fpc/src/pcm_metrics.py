"""Streaming metrics, PCM run metrics and daily tables for PCM-aware runs (Phase 5B-4). PROVISIONAL, energy-only.

`StreamMetrics` reproduces `metrics.compute_metrics` WITHOUT a per-sub-step record (same per-sub-step formulas; draw events grouped
by (ist_date, hour_ist), mass-weighted mean outlet temperature, shortfall capped at the target, no offset between sub-steps).
`daily_table_from_records` is the record-based daily table; the lean path builds the same table from `DayAccumulator`s, and the two
are compared in the tests. Nothing here writes files.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .metrics import event_table

NAN = float("nan")
MODES = ("SOLID", "MELTING", "LIQUID", "FREEZING")

DAILY_COLUMNS = ["ist_date", "T_tank_mean_C", "T_tank_min_C", "T_tank_max_C", "T_tank_end_C", "GHI_daily_kWh_m2",
                 "E_collector_kWh", "E_loss_kWh", "E_draw_kWh", "E_curtailed_kWh", "E_pcm_kWh", "dE_water_kWh", "dH_pcm_kWh",
                 "E_residual_kWh", "T_pcm_end_C", "phi_end", "mode_end", "phi_max", "latent_charged_kWh",
                 "latent_discharged_kWh", "T_out_morning_C", "T_out_evening_C", "draw_kg", "T_mains_C"]


class StreamMetrics:
    """Streamed delivery / solar-fraction metrics; `finalize()` returns the same keys as `compute_metrics`."""

    def __init__(self, cp_J_kgK: float, target_C: float = 50.0, tol_K: float = 0.0):
        self.cp, self.target, self.thr = cp_J_kgK, target_C, target_C - tol_K
        self.m_sum = self.m_ok = self.e_ideal = self.e_useful = self.e_unmet = self.e_over = 0.0
        self.events: dict = {}

    def add(self, ist_date, hour_ist: int, m_kg: float, T_out_C: float, T_mains_C: float) -> None:
        if not m_kg > 0.0:
            return
        cp, tgt = self.cp, self.target
        self.m_sum += m_kg
        if T_out_C >= self.thr:
            self.m_ok += m_kg
        self.e_ideal += m_kg * cp * (tgt - T_mains_C)
        self.e_useful += m_kg * cp * (min(T_out_C, tgt) - T_mains_C)
        self.e_unmet += m_kg * cp * max(0.0, tgt - T_out_C)
        self.e_over += m_kg * cp * max(0.0, T_out_C - tgt)
        e = self.events.get((ist_date, int(hour_ist)))
        if e is None:
            self.events[(ist_date, int(hour_ist))] = [m_kg, m_kg * T_out_C, T_out_C]
        else:
            e[0] += m_kg
            e[1] += m_kg * T_out_C
            e[2] = min(e[2], T_out_C)

    def event_means(self) -> dict:
        return {k: v[1] / v[0] for k, v in sorted(self.events.items())}

    def finalize(self) -> dict:
        if not self.events:
            return dict(DS_event=NAN, DS_mass=NAN, SF=NAN, n_events=0)
        means = self.event_means()
        ok = {k: (v >= self.thr) for k, v in means.items()}
        by_hour: dict = {}
        for (d, h), o in ok.items():
            by_hour.setdefault(h, []).append(o)
        e_ideal = self.e_ideal
        vals = list(means.values())
        return dict(
            DS_event=float(np.mean(list(ok.values()))), DS_event_by_hour={int(h): float(np.mean(v)) for h, v in sorted(by_hour.items())},
            n_events=len(means), DS_mass=float(self.m_ok / self.m_sum),
            SF=1.0 - self.e_unmet / e_ideal if e_ideal > 0 else NAN, E_ideal_kWh=e_ideal / 3.6e6,
            E_useful_kWh=self.e_useful / 3.6e6, E_unmet_kWh=self.e_unmet / 3.6e6, E_over_kWh=self.e_over / 3.6e6,
            E_over_frac_of_ideal=self.e_over / e_ideal if e_ideal > 0 else NAN,
            mean_event_T_out_C=float(np.mean(vals)), min_event_T_out_C=float(min(vals)))


class DayAccumulator:
    """One IST day of streamed sub-step quantities (W values are summed per sub-step, like the record-based table)."""
    __slots__ = ("date", "n", "sT", "minT", "maxT", "endT", "sQu", "sQloss", "sQload", "sQcurt", "sQpcm", "sG", "draw", "Tm0",
                 "H_end", "Tp_end", "phi_end", "mode_end", "phi_max", "lc_end", "ld_end")

    def __init__(self, date, T_mains_C: float):
        self.date, self.n, self.sT, self.minT, self.maxT, self.endT = date, 0, 0.0, math.inf, -math.inf, NAN
        self.sQu = self.sQloss = self.sQload = self.sQcurt = self.sQpcm = self.sG = self.draw = 0.0
        self.Tm0 = T_mains_C
        self.H_end = self.Tp_end = self.phi_end = NAN
        self.mode_end = ""
        self.phi_max = 0.0
        self.lc_end = self.ld_end = 0.0


def day_row(acc: DayAccumulator, ev_means: dict, C_w_J_K: float, dt_s: float, T_prev_C: float, H_prev_J: float,
            lc_prev_J: float, ld_prev_J: float, has_pcm: bool) -> dict:
    k = dt_s / 3.6e6
    dEw = C_w_J_K * (acc.endT - T_prev_C) / 3.6e6
    dHp = (acc.H_end - H_prev_J) / 3.6e6 if has_pcm else 0.0
    e_u, e_l, e_d, e_c, e_p = acc.sQu * k, acc.sQloss * k, acc.sQload * k, acc.sQcurt * k, acc.sQpcm * k
    return dict(ist_date=acc.date, T_tank_mean_C=acc.sT / acc.n, T_tank_min_C=acc.minT, T_tank_max_C=acc.maxT,
                T_tank_end_C=acc.endT, GHI_daily_kWh_m2=acc.sG * dt_s / 3600.0 / 1000.0, E_collector_kWh=e_u, E_loss_kWh=e_l,
                E_draw_kWh=e_d, E_curtailed_kWh=e_c, E_pcm_kWh=e_p, dE_water_kWh=dEw, dH_pcm_kWh=dHp,
                E_residual_kWh=e_u - e_d - e_l - dEw - dHp, T_pcm_end_C=acc.Tp_end, phi_end=acc.phi_end, mode_end=acc.mode_end,
                phi_max=acc.phi_max if has_pcm else NAN, latent_charged_kWh=(acc.lc_end - lc_prev_J) / 3.6e6,
                latent_discharged_kWh=(acc.ld_end - ld_prev_J) / 3.6e6,
                T_out_morning_C=ev_means.get((acc.date, 7), NAN), T_out_evening_C=ev_means.get((acc.date, 19), NAN),
                draw_kg=acc.draw, T_mains_C=acc.Tm0)


def daily_table_from_records(rec: pd.DataFrame, capacity_J_K: float, dt_s: float, T_start_C: float, H_start_J: float = 0.0,
                             lc_start_J: float = 0.0, ld_start_J: float = 0.0) -> pd.DataFrame:
    """Record-based daily table (independent of the streaming path). PCM columns are used when present."""
    has = "H_p_J" in rec.columns
    k = dt_s / 3.6e6
    ev = event_table(rec)
    ev = ev.pivot(index="ist_date", columns="hour_ist", values="T_out_mean_C") if not ev.empty else pd.DataFrame()
    rows, T_prev, H_prev, lc_prev, ld_prev = [], T_start_C, H_start_J, lc_start_J, ld_start_J
    for d, g in rec.groupby("ist_date", sort=True):
        T_end = g.T_w_C.iloc[-1]
        e_u, e_l, e_d, e_c = g.Q_u_W.sum() * k, g.Q_loss_W.sum() * k, g.Q_load_W.sum() * k, g.Q_curtailed_W.sum() * k
        e_p = g.Q_pcm_W.sum() * k if has else 0.0
        dEw = capacity_J_K * (T_end - T_prev) / 3.6e6
        H_end = g.H_p_J.iloc[-1] if has else 0.0
        dHp = (H_end - H_prev) / 3.6e6 if has else 0.0
        lc, ld = (g.latent_charged_cum_J.iloc[-1], g.latent_discharged_cum_J.iloc[-1]) if has else (0.0, 0.0)
        rows.append(dict(
            ist_date=d, T_tank_mean_C=g.T_w_C.mean(), T_tank_min_C=g.T_w_C.min(), T_tank_max_C=g.T_w_C.max(), T_tank_end_C=T_end,
            GHI_daily_kWh_m2=g.GHI_Wm2.sum() * dt_s / 3600.0 / 1000.0, E_collector_kWh=e_u, E_loss_kWh=e_l, E_draw_kWh=e_d,
            E_curtailed_kWh=e_c, E_pcm_kWh=e_p, dE_water_kWh=dEw, dH_pcm_kWh=dHp, E_residual_kWh=e_u - e_d - e_l - dEw - dHp,
            T_pcm_end_C=g.T_p_C.iloc[-1] if has else NAN, phi_end=g.phi.iloc[-1] if has else NAN,
            mode_end=g["mode"].iloc[-1] if has else "", phi_max=g.phi.max() if has else NAN,
            latent_charged_kWh=(lc - lc_prev) / 3.6e6, latent_discharged_kWh=(ld - ld_prev) / 3.6e6,
            T_out_morning_C=ev.loc[d, 7] if 7 in ev.columns and d in ev.index else NAN,
            T_out_evening_C=ev.loc[d, 19] if 19 in ev.columns and d in ev.index else NAN,
            draw_kg=g.draw_kg.sum(), T_mains_C=g.T_mains_C.iloc[0]))
        T_prev, H_prev, lc_prev, ld_prev = T_end, H_end, lc, ld
    return pd.DataFrame(rows, columns=DAILY_COLUMNS)


class PCMStats:
    """Streamed PCM run statistics (post-step node state of every sub-step)."""

    def __init__(self):
        self.n = 0
        self.mode_counts = {m: 0 for m in MODES}
        self.phi_sum, self.phi_max = 0.0, 0.0
        self.Tp_max, self.Tp_min = -math.inf, math.inf
        self.n_exchange = self.n_hold = self.evals_total = self.evals_max = 0
        self.resid_max_J = 0.0
        self.E_in_J = self.E_out_J = 0.0

    def add(self, res, dt_s: float) -> None:
        node = res.pcm
        self.n += 1
        self.mode_counts[node.mode] += 1
        phi = node.liquid_fraction
        self.phi_sum += phi
        self.phi_max = max(self.phi_max, phi)
        T = node.T_C
        self.Tp_max, self.Tp_min = max(self.Tp_max, T), min(self.Tp_min, T)
        q = res.Q_pcm_W * dt_s
        if q != 0.0:
            self.n_exchange += 1
            if q > 0:
                self.E_in_J += q
            else:
                self.E_out_J += -q
        self.n_hold += bool(res.limited_by_Tmax)
        self.evals_total += res.pcm_solver_evals
        self.evals_max = max(self.evals_max, res.pcm_solver_evals)
        self.resid_max_J = max(self.resid_max_J, abs(res.pcm_solver_residual_J))

    def finalize(self, node_start, node_end, UA_W_K: float) -> dict:
        p = node_end.props
        cap = p.latent_capacity_J
        lc = node_end.latent_charged_J - node_start.latent_charged_J
        ld = node_end.latent_discharged_J - node_start.latent_discharged_J
        n = max(self.n, 1)
        return dict(
            n_substeps=self.n, UA_pcm_W_K=UA_W_K, latent_capacity_kWh=cap / 3.6e6,
            latent_charged_kWh=lc / 3.6e6, latent_discharged_kWh=ld / 3.6e6, latent_equiv_full_cycles_charged=lc / cap, latent_equiv_full_cycles_discharged=ld / cap,
            phi_max=self.phi_max, phi_mean=self.phi_sum / n, melted_any=self.phi_max > 0.0, fully_melted=self.phi_max >= 1.0,
            T_pcm_max_C=self.Tp_max if self.n else NAN, T_pcm_min_C=self.Tp_min if self.n else NAN,
            frac_time_in_mode={m: c / n for m, c in self.mode_counts.items()}, substeps_in_mode=dict(self.mode_counts),
            n_complete_cycles=node_end.n_complete_cycles - node_start.n_complete_cycles,
            E_pcm_in_kWh=self.E_in_J / 3.6e6, E_pcm_out_kWh=self.E_out_J / 3.6e6,
            E_pcm_net_kWh=(self.E_in_J - self.E_out_J) / 3.6e6, dH_pcm_kWh=(node_end.H_J - node_start.H_J) / 3.6e6,
            n_exchange_substeps=self.n_exchange, hold_limited_substeps=self.n_hold, solver_evals_max=self.evals_max,
            solver_evals_mean=self.evals_total / n, solver_residual_max_J=self.resid_max_J,
            mode_start=node_start.mode, mode_end=node_end.mode, T_pcm_start_C=node_start.T_C, T_pcm_end_C=node_end.T_C)
