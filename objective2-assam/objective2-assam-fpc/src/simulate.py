"""Hour loop around tank_mixed.step + spin-up -- FOUNDATION ONLY (short windows).

Not the 10-year design-grid runner: no result files, no parallelism. Draws are scheduled strictly by the
`hour_ist` column. The frozen weather frames are never modified (windows are selected, not edited).

SPIN-UP (`run_spinup`): the tank starts from the first day's mains temperature (PROVISIONAL). The FIRST
`block_days` of the evaluation window are simulated repeatedly -- each pass starts from the end state of the
previous pass. Pass k yields the end-of-block tank temperature T_k. Convergence criterion (mode "converge"):

    |T_k - T_(k-1)| <= tol_K      for some k >= 2

i.e. the end-of-block state no longer depends on where the block started. The converged end state becomes the
initial state of the evaluation run, which then covers ALL days of the window from day 1: no weather day is
discarded or altered, the spin-up only recycles the first block. The tank is a single state variable, so the
block-end temperature fully characterises the transient. Remaining error after convergence is estimated from the
contraction ratio rho = |dT_k|/|dT_(k-1)| as |dT_k|*rho/(1-rho). Caveat: the converged state is the periodic response
to the recycled first block, not the true state at the start of the window (the weather before it is not available).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .collector_fpc import CollectorParams
from .demand import DemandModel
from .energy_balance import EnergyLedger
from .metrics import compute_metrics
from .tank_mixed import Tank, step

REC_COLS = ["ist_date", "hour_ist", "substep", "timestamp_utc", "GHI_Wm2", "T_amb_C", "T_mains_C", "draw_kg",
            "T_w_C", "T_out_C", "Q_u_W", "Q_avail_W", "Q_curtailed_W", "Q_load_W", "Q_loss_W", "Q_store_W",
            "pump_on", "pump_on_frac", "limited_by_Tmax"]


class SpinupError(RuntimeError):
    pass


def initial_temperature_C(window: pd.DataFrame, mode: str) -> float:
    if mode == "first_day_mains":                    # PROVISIONAL (see config)
        return float(window.T_mains_C.iloc[0])
    raise ValueError(f"unsupported initial_temperature_mode: {mode!r}")


def select_days(weather: pd.DataFrame, start_date: str, n_days: int) -> pd.DataFrame:
    """Rows of n_days consecutive IST days starting at start_date (a view-copy; the source frame is untouched)."""
    dates = sorted(weather.ist_date.unique())
    if start_date not in dates:
        raise ValueError(f"start_date {start_date} not in weather")
    i0 = dates.index(start_date)
    sel = dates[i0:i0 + n_days]
    if len(sel) != n_days:
        raise ValueError(f"only {len(sel)} days available from {start_date}, {n_days} requested")
    d = pd.to_datetime(pd.Series(sel))
    if not (d.diff().dropna() == pd.Timedelta("1D")).all():
        raise ValueError("selected IST days are not consecutive")
    return weather[weather.ist_date.isin(sel)]


@dataclass
class Integration:
    T_end_C: float
    ledger: EnergyLedger
    E_ideal_J: float
    E_unmet_J: float
    records: pd.DataFrame | None = None


def integrate(weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *,
              dt_s: float, T_max_C: float, T0_C: float, theta: float = 1.0, T_env_C: float | None = None,
              target_C: float = 50.0, record: bool = False) -> Integration:
    if abs(3600 / dt_s - round(3600 / dt_s)) > 1e-9:
        raise ValueError("dt_s must divide 3600 s")
    n_sub = int(round(3600 / dt_s))
    cp = tank.water.cp_J_kgK
    G, Ta, Tm = (weather[c].to_numpy(float) for c in ("GHI_Wm2", "T_amb_C", "T_mains_C"))
    hr = weather.hour_ist.to_numpy(int)
    mdots = [demand.mass_flow_kg_s(int(h)) for h in hr]                  # IST hour, never UTC
    T, led, e_ideal, e_unmet, rows = float(T0_C), EnergyLedger(), 0.0, 0.0, []
    for i in range(len(G)):
        md, tm = mdots[i], Tm[i]
        for s in range(n_sub):
            res = step(T, G[i], Ta[i], tm, md, dt_s, tank, collector, T_max_C, T_env_C, theta)
            led.add_step(res, dt_s)
            if md > 0.0:
                m = md * dt_s
                e_ideal += m * cp * (target_C - tm)
                e_unmet += m * cp * max(0.0, target_C - res.T_mean_C)
            if record:
                rows.append((i, s, md * dt_s, T, res))
            T = res.T_new_C
    recs = None
    if record:
        ist_date, ts = weather.ist_date.to_numpy(), weather.timestamp_utc.reset_index(drop=True)
        recs = pd.DataFrame({
            "ist_date": [ist_date[r[0]] for r in rows], "hour_ist": [int(hr[r[0]]) for r in rows],
            "substep": [r[1] for r in rows],
            "timestamp_utc": [ts.iloc[r[0]] + pd.Timedelta(seconds=r[1] * dt_s) for r in rows],
            "GHI_Wm2": [G[r[0]] for r in rows], "T_amb_C": [Ta[r[0]] for r in rows],
            "T_mains_C": [Tm[r[0]] for r in rows], "draw_kg": [r[2] for r in rows],
            "T_w_C": [r[4].T_new_C for r in rows], "T_out_C": [r[4].T_mean_C for r in rows],
            "Q_u_W": [r[4].Q_u_W for r in rows], "Q_avail_W": [r[4].Q_avail_W for r in rows],
            "Q_curtailed_W": [r[4].Q_curtailed_W for r in rows], "Q_load_W": [r[4].Q_load_W for r in rows],
            "Q_loss_W": [r[4].Q_loss_W for r in rows], "Q_store_W": [r[4].Q_store_W for r in rows],
            "pump_on": [r[4].pump_on for r in rows], "pump_on_frac": [r[4].pump_on_frac for r in rows],
            "limited_by_Tmax": [r[4].limited_by_Tmax for r in rows]})[REC_COLS]
    return Integration(T, led, e_ideal, e_unmet, recs)


def run_window(weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *,
               dt_s: float, T_max_C: float, T0_C: float, T_env_C: float | None = None,
               start_date: str | None = None, n_days: int | None = None, theta: float = 1.0):
    """Returns (records DataFrame at sub-step resolution, EnergyLedger, T_end_C). No spin-up."""
    w = weather if start_date is None else (select_days(weather, start_date, n_days) if n_days else
                                            weather[weather.ist_date >= start_date])
    r = integrate(w, tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T0_C, theta=theta,
                  T_env_C=T_env_C, record=True)
    return r.records, r.ledger, r.T_end_C


# ------------------------------------------------------------------ spin-up
@dataclass(frozen=True)
class SpinupSettings:
    mode: str = "converge"          # "converge" | "fixed" | "none"
    block_days: int = 14
    tol_K: float = 0.1
    max_blocks: int = 10
    fixed_blocks: int = 2

    def __post_init__(self):
        if self.mode not in ("converge", "fixed", "none"):
            raise ValueError(f"unknown spin-up mode {self.mode!r}")
        if self.block_days < 1 or self.max_blocks < 2 or self.fixed_blocks < 1 or self.tol_K <= 0:
            raise ValueError("invalid spin-up settings")


def spinup_settings_from_config(cfg) -> SpinupSettings:
    g = cfg.get
    return SpinupSettings(mode=g("simulation.spinup.mode"), block_days=int(g("simulation.spinup.block_days")),
                          tol_K=float(g("simulation.spinup.tolerance_K")), max_blocks=int(g("simulation.spinup.max_blocks")),
                          fixed_blocks=int(g("simulation.spinup.fixed_blocks")))


@dataclass
class SpinupResult:
    settings: SpinupSettings
    T_initial_C: float
    T_final_C: float
    converged: bool | None              # None when convergence was not assessed (modes none / fixed)
    n_passes: int
    history: pd.DataFrame
    est_remaining_error_K: float = float("nan")


def run_spinup(block_weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *,
               dt_s: float, T_max_C: float, T0_C: float, settings: SpinupSettings, theta: float = 1.0,
               T_env_C: float | None = None, target_C: float = 50.0) -> SpinupResult:
    cols = ["pass", "T_start_C", "T_end_C", "dT_end_vs_previous_C", "E_collector_kWh", "SF_block"]
    if settings.mode == "none":
        return SpinupResult(settings, T0_C, T0_C, None, 0, pd.DataFrame(columns=cols))
    n_pass = settings.fixed_blocks if settings.mode == "fixed" else settings.max_blocks
    T, prev_end, rows, converged = float(T0_C), None, [], None if settings.mode == "fixed" else False
    for k in range(1, n_pass + 1):
        r = integrate(block_weather, tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T, theta=theta,
                      T_env_C=T_env_C, target_C=target_C)
        d = float("nan") if prev_end is None else r.T_end_C - prev_end
        rows.append(dict(**{"pass": k}, T_start_C=T, T_end_C=r.T_end_C, dT_end_vs_previous_C=d,
                         E_collector_kWh=r.ledger.E_collector_J / 3.6e6,
                         SF_block=1.0 - r.E_unmet_J / r.E_ideal_J if r.E_ideal_J > 0 else float("nan")))
        T, prev_end = r.T_end_C, r.T_end_C
        if settings.mode == "converge" and k >= 2 and abs(d) <= settings.tol_K:
            converged = True
            break
    hist = pd.DataFrame(rows, columns=cols)
    est = float("nan")
    d = hist.dT_end_vs_previous_C.abs().to_numpy()
    if len(d) >= 3 and d[-2] > 0 and d[-1] / d[-2] < 1.0:
        rho = d[-1] / d[-2]
        est = float(d[-1] * rho / (1.0 - rho))
    return SpinupResult(settings, float(T0_C), float(T), converged, len(hist), hist, est)


@dataclass
class ShortRun:
    records: pd.DataFrame
    ledger: EnergyLedger
    T_start_eval_C: float
    T_end_C: float
    spinup: SpinupResult
    metrics: dict
    closure: dict
    theta: float
    dt_s: float


def run_with_spinup(weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *,
                    start_date: str, n_days: int, dt_s: float, T_max_C: float, settings: SpinupSettings,
                    initial_mode: str = "first_day_mains", theta: float = 1.0, target_C: float = 50.0,
                    tol_K: float = 0.0, T_env_C: float | None = None, require_convergence: bool = True) -> ShortRun:
    """Spin-up on the first block of the window, then evaluate ALL n_days of the window."""
    window = select_days(weather, start_date, n_days)
    T0 = initial_temperature_C(window.head(24), initial_mode)
    if settings.mode != "none":
        if n_days < settings.block_days:
            raise ValueError(f"window of {n_days} days is shorter than the spin-up block ({settings.block_days} days)")
        block = select_days(weather, start_date, settings.block_days)
        sp = run_spinup(block, tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T0, settings=settings,
                        theta=theta, T_env_C=T_env_C, target_C=target_C)
        if settings.mode == "converge" and not sp.converged and require_convergence:
            raise SpinupError(f"spin-up did not converge within {settings.max_blocks} blocks "
                              f"(last |dT| = {abs(sp.history.dT_end_vs_previous_C.iloc[-1]):.4g} K > {settings.tol_K} K)")
    else:
        sp = run_spinup(window.head(24), tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T0, settings=settings)
    ev = integrate(window, tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=sp.T_final_C, theta=theta,
                   T_env_C=T_env_C, target_C=target_C, record=True)
    metrics = compute_metrics(ev.records, tank.water.cp_J_kgK, target_C, tol_K)
    closure = ev.ledger.closure(tank.capacity_J_K, sp.T_final_C, ev.T_end_C)
    return ShortRun(ev.records, ev.ledger, sp.T_final_C, ev.T_end_C, sp, metrics, closure, theta, dt_s)
