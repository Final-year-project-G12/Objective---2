"""PCM-aware simulation plumbing (Phase 5B-4): full / lean integration, spin-up with PCM state, run wrapper and the
three-run baseline decomposition. PROVISIONAL, energy-only research model; nothing here validates anything physically.

* `integrate_pcm`: the Phase 5A hour loop with an optional PCMNode carried through every sub-step. `pcm=None` is the plain tank
  (same `step` call as `simulate.integrate`). `full=True` additionally builds the per-sub-step record; lean mode keeps only
  streamed summaries and a streamed daily table. A coupling failure is re-raised as `PCMRunError` with date/hour/sub-step
  context, never swallowed, and the node is only replaced after a successful step.
* `run_spinup_pcm`: repeats the first block; state = (T_water, PCM enthalpy, PCM mode). Convergence needs BOTH |dT_w| <= tol_K
  AND |dH_pcm|/C_w <= tol_K (C_w = water thermal capacity of the tank used) AND an unchanged PCM mode, between consecutive
  complete blocks (k >= 2). Afterwards one verification block checks periodicity of the combined state. Unconverged ->
  SpinupError unless require_convergence=False, in which case the result says converged=False and a warning is issued.
* The PCM starts SOLID in equilibrium with the water (first-day mains temperature); T0 >= Tm raises.
* `decompose_baselines`: plain tank / displaced tank with UA_pcm = 0 / displaced tank with active PCM, identical weather, demand,
  collector, evaluation period and settings.
Results stay in memory; no files are written. T_env_C is passed through unchanged (no tank location is chosen here).
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field

import pandas as pd

from .collector_fpc import CollectorParams
from .demand import DemandModel
from .energy_balance import EnergyLedger
from .pcm_case import PCMCase
from .pcm_metrics import DayAccumulator, PCMStats, StreamMetrics, day_row
from .pcm_node import PCMNode
from .simulate import REC_COLS, SpinupError, initial_temperature_C, select_days
from .tank_mixed import PCMCouplingError, Tank, step

PCM_REC_COLS = ["T_p_C", "phi", "mode", "H_p_J", "Q_pcm_W", "latent_charged_cum_J", "latent_discharged_cum_J"]


class PCMRunError(RuntimeError):
    """A PCM coupling failure, with the position in the run."""


@dataclass
class PCMIntegration:
    T_start_C: float
    T_end_C: float
    pcm_start: PCMNode | None
    pcm_end: PCMNode | None
    ledger: EnergyLedger
    E_ideal_J: float
    E_unmet_J: float
    metrics: dict
    pcm_stats: dict | None
    daily: pd.DataFrame
    records: pd.DataFrame | None
    n_substeps: int


def integrate_pcm(weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *, dt_s: float,
                  T_max_C: float, T0_C: float, pcm: PCMNode | None = None, UA_pcm_W_K: float | None = None, theta: float = 1.0,
                  T_env_C: float | None = None, target_C: float = 50.0, tol_K: float = 0.0, full: bool = False,
                  daily: bool = True) -> PCMIntegration:
    if abs(3600 / dt_s - round(3600 / dt_s)) > 1e-9:
        raise ValueError("dt_s must divide 3600 s")
    if pcm is None and UA_pcm_W_K is not None:
        raise ValueError("UA_pcm_W_K was given without a pcm node")
    n_sub = int(round(3600 / dt_s))
    cp = tank.water.cp_J_kgK
    C_w = tank.capacity_J_K
    G, Ta, Tm = (weather[c].to_numpy(float) for c in ("GHI_Wm2", "T_amb_C", "T_mains_C"))
    hr = weather.hour_ist.to_numpy(int)
    dates = weather.ist_date.to_numpy()
    mdots = [demand.mass_flow_kg_s(int(h)) for h in hr]
    kw = {} if pcm is None else dict(pcm=pcm, UA_pcm_W_K=UA_pcm_W_K)
    node = None if pcm is None else pcm.copy()
    node0 = None if node is None else node.copy()
    T, led, e_ideal, e_unmet = float(T0_C), EnergyLedger(), 0.0, 0.0
    sm, stats = StreamMetrics(cp, target_C, tol_K), (PCMStats() if node is not None else None)
    rows, day_rows, acc = [], [], None
    prev = dict(T=float(T0_C), H=0.0 if node is None else node.H_J, lc=0.0 if node is None else node.latent_charged_J,
                ld=0.0 if node is None else node.latent_discharged_J)
    has = node is not None

    def close_day():
        r = day_row(acc, sm.event_means(), C_w, dt_s, prev["T"], prev["H"], prev["lc"], prev["ld"], has)
        day_rows.append(r)
        prev.update(T=acc.endT, H=acc.H_end if has else 0.0, lc=acc.lc_end, ld=acc.ld_end)

    for i in range(len(G)):
        md, tm = mdots[i], Tm[i]
        if daily and (acc is None or dates[i] != acc.date):
            if acc is not None:
                close_day()
            acc = DayAccumulator(dates[i], tm)
        for s in range(n_sub):
            try:
                if has:
                    res = step(T, G[i], Ta[i], tm, md, dt_s, tank, collector, T_max_C, T_env_C, theta, pcm=node,
                               UA_pcm_W_K=UA_pcm_W_K)
                else:
                    res = step(T, G[i], Ta[i], tm, md, dt_s, tank, collector, T_max_C, T_env_C, theta)
            except PCMCouplingError as e:
                raise PCMRunError(f"PCM coupling failed at ist_date={dates[i]} hour_ist={int(hr[i])} substep={s}: {e}") from e
            led.add_step(res, dt_s)
            if has:
                node = res.pcm
                stats.add(res, dt_s)
            m = md * dt_s
            if md > 0.0:
                e_ideal += m * cp * (target_C - tm)
                e_unmet += m * cp * max(0.0, target_C - res.T_mean_C)
            sm.add(dates[i], int(hr[i]), m, res.T_mean_C, tm)
            if daily:
                acc.n += 1
                acc.sT += res.T_new_C
                acc.minT, acc.maxT, acc.endT = min(acc.minT, res.T_new_C), max(acc.maxT, res.T_new_C), res.T_new_C
                acc.sQu += res.Q_u_W
                acc.sQloss += res.Q_loss_W
                acc.sQload += res.Q_load_W
                acc.sQcurt += res.Q_curtailed_W
                acc.sQpcm += res.Q_pcm_W
                acc.sG += G[i]
                acc.draw += m
                if has:
                    phi = node.liquid_fraction
                    acc.H_end, acc.Tp_end, acc.phi_end, acc.mode_end = node.H_J, node.T_C, phi, node.mode
                    acc.phi_max = max(acc.phi_max, phi)
                    acc.lc_end, acc.ld_end = node.latent_charged_J, node.latent_discharged_J
            if full:
                rows.append((i, s, m, res, None if not has else (node.T_C, node.liquid_fraction, node.mode, node.H_J,
                                                                  node.latent_charged_J, node.latent_discharged_J)))
            T = res.T_new_C
    if daily and acc is not None:
        close_day()
    from .pcm_metrics import DAILY_COLUMNS
    daily_df = pd.DataFrame(day_rows, columns=DAILY_COLUMNS)
    recs = None
    if full:
        ts = weather.timestamp_utc.reset_index(drop=True)
        d = {"ist_date": [dates[r[0]] for r in rows], "hour_ist": [int(hr[r[0]]) for r in rows], "substep": [r[1] for r in rows],
             "timestamp_utc": [ts.iloc[r[0]] + pd.Timedelta(seconds=r[1] * dt_s) for r in rows],
             "GHI_Wm2": [G[r[0]] for r in rows], "T_amb_C": [Ta[r[0]] for r in rows], "T_mains_C": [Tm[r[0]] for r in rows],
             "draw_kg": [r[2] for r in rows], "T_w_C": [r[3].T_new_C for r in rows], "T_out_C": [r[3].T_mean_C for r in rows]}
        for c in ("Q_u_W", "Q_avail_W", "Q_curtailed_W", "Q_load_W", "Q_loss_W", "Q_store_W", "pump_on", "pump_on_frac",
                  "limited_by_Tmax"):
            d[c] = [getattr(r[3], c) for r in rows]
        recs = pd.DataFrame(d)[REC_COLS]
        if has:
            recs["T_p_C"] = [r[4][0] for r in rows]
            recs["phi"] = [r[4][1] for r in rows]
            recs["mode"] = [r[4][2] for r in rows]
            recs["H_p_J"] = [r[4][3] for r in rows]
            recs["Q_pcm_W"] = [r[3].Q_pcm_W for r in rows]
            recs["latent_charged_cum_J"] = [r[4][4] for r in rows]
            recs["latent_discharged_cum_J"] = [r[4][5] for r in rows]
    pst = None if not has else stats.finalize(node0, node, float(UA_pcm_W_K))
    return PCMIntegration(float(T0_C), T, node0, node, led, e_ideal, e_unmet, sm.finalize(), pst, daily_df, recs, len(G) * n_sub)


# ------------------------------------------------------------------ spin-up
@dataclass(frozen=True)
class PCMSpinupSettings:
    """Numerical settings (not engineering parameters). Defaults mirror the existing config values; the config is not touched."""
    block_days: int = 14
    tol_K: float = 0.1                 # shared tolerance: water temperature (K) and PCM enthalpy as K of water capacity
    max_blocks: int = 10

    def __post_init__(self):
        for n, v in (("block_days", self.block_days), ("max_blocks", self.max_blocks)):
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ValueError(f"{n} must be an integer >= 1")
        if self.max_blocks < 2:
            raise ValueError("max_blocks must be >= 2 (convergence compares two complete blocks)")
        if isinstance(self.tol_K, bool) or not isinstance(self.tol_K, (int, float)) or not math.isfinite(self.tol_K) or self.tol_K <= 0:
            raise ValueError("tol_K must be a finite number > 0")


@dataclass
class PCMSpinupResult:
    settings: PCMSpinupSettings
    T_initial_C: float
    T_final_C: float
    node_final: PCMNode | None
    converged: bool
    n_passes: int                      # convergence passes (the verification block is not counted)
    history: pd.DataFrame
    final_dT_C: float
    final_dH_K: float
    final_mode_same: bool
    periodic_verified: bool
    verify_dT_C: float
    verify_dH_K: float
    verify_mode_same: bool
    est_remaining_error_K: float = float("nan")
    warnings: tuple = ()


HIST_COLS = ["pass", "kind", "T_start_C", "T_end_C", "dT_C", "H_end_J", "dH_J", "dH_K", "phi_end", "mode_end", "mode_same",
             "T_ok", "H_ok", "E_collector_kWh", "SF_block"]


def run_spinup_pcm(block_weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *, dt_s: float,
                   T_max_C: float, T0_C: float, node0: PCMNode | None, UA_pcm_W_K: float | None, settings: PCMSpinupSettings,
                   theta: float = 1.0, T_env_C: float | None = None, target_C: float = 50.0,
                   require_convergence: bool = True) -> PCMSpinupResult:
    C_w, tol = tank.capacity_J_K, settings.tol_K
    has = node0 is not None
    T, node, rows = float(T0_C), (None if not has else node0.copy()), []
    prev = None                         # (T_end, H_end, mode) of the previous complete block

    def one_pass(k, kind):
        nonlocal T, node, prev
        r = integrate_pcm(block_weather, tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T, pcm=node,
                          UA_pcm_W_K=UA_pcm_W_K, theta=theta, T_env_C=T_env_C, target_C=target_C, daily=False)
        Hn = r.pcm_end.H_J if has else 0.0
        mode = r.pcm_end.mode if has else ""
        phi = r.pcm_end.liquid_fraction if has else float("nan")
        if prev is None:
            dT = dH = dHK = float("nan")
            same, t_ok, h_ok = None, False, False
        else:
            dT, dH = r.T_end_C - prev[0], (Hn - prev[1]) if has else 0.0
            dHK, same = abs(dH) / C_w, (mode == prev[2])
            t_ok, h_ok = abs(dT) <= tol, dHK <= tol
        rows.append({"pass": k, "kind": kind, "T_start_C": T, "T_end_C": r.T_end_C, "dT_C": dT, "H_end_J": Hn, "dH_J": dH,
                     "dH_K": dHK, "phi_end": phi, "mode_end": mode, "mode_same": same, "T_ok": t_ok, "H_ok": h_ok,
                     "E_collector_kWh": r.ledger.E_collector_J / 3.6e6,
                     "SF_block": 1.0 - r.E_unmet_J / r.E_ideal_J if r.E_ideal_J > 0 else float("nan")})
        ok = prev is not None and t_ok and h_ok and bool(same)
        T, node, prev = r.T_end_C, (r.pcm_end if has else None), (r.T_end_C, Hn, mode)
        return ok

    converged, k = False, 0
    while k < settings.max_blocks:
        k += 1
        if one_pass(k, "spinup") and k >= 2:
            converged = True
            break
    final = rows[-1]
    T_conv, node_conv = T, (None if not has else node.copy())
    vT = vH = float("nan")
    vsame, verified = None, False
    if converged:                                       # periodicity check of the combined state over one more complete block
        one_pass(k + 1, "verify")
        v = rows[-1]
        vT, vH, vsame = v["dT_C"], v["dH_K"], bool(v["mode_same"])
        verified = bool(v["T_ok"] and v["H_ok"] and vsame)
    hist = pd.DataFrame(rows, columns=HIST_COLS)
    est = float("nan")
    sp = hist[hist.kind == "spinup"]
    e = [max(abs(a), (0.0 if b != b else b)) for a, b in zip(sp.dT_C.fillna(0.0), sp.dH_K)][1:]
    if len(e) >= 3 and e[-2] > 0 and e[-1] / e[-2] < 1.0:
        rho = e[-1] / e[-2]
        est = float(e[-1] * rho / (1.0 - rho))
    warns = []
    ok = converged and verified
    if not ok:
        why = ("not converged within max_blocks" if not converged else "periodicity verification block failed")
        msg = (f"PCM spin-up {why}: last |dT|={abs(final['dT_C']):.4g} K, |dH|/C_w={final['dH_K']:.4g} K, "
               f"mode_same={final['mode_same']}, tol={tol} K, blocks={k}")
        if require_convergence:
            raise SpinupError(msg)
        warns.append(msg)
        warnings.warn(msg, UserWarning, stacklevel=2)
    res = PCMSpinupResult(settings, float(T0_C), T_conv, node_conv, ok, k, hist, float(final["dT_C"]), float(final["dH_K"]),
                          bool(final["mode_same"]) if final["mode_same"] is not None else False, verified, vT, vH,
                          bool(vsame) if vsame is not None else False, est, tuple(warns))
    return res


# ------------------------------------------------------------------ run wrapper
@dataclass
class PCMRun:
    case: PCMCase | None
    tank: Tank
    spinup: PCMSpinupResult
    integration: PCMIntegration
    metrics: dict
    pcm_metrics: dict | None
    daily: pd.DataFrame
    records: pd.DataFrame | None
    closure: dict
    T_start_eval_C: float
    T_end_C: float
    theta: float
    dt_s: float


def run_with_spinup_pcm(weather: pd.DataFrame, tank: Tank, collector: CollectorParams, demand: DemandModel, *,
                        case: PCMCase | None, start_date: str, n_days: int, dt_s: float, T_max_C: float,
                        settings: PCMSpinupSettings, initial_mode: str = "first_day_mains", theta: float = 1.0,
                        target_C: float = 50.0, tol_K: float = 0.0, T_env_C: float | None = None,
                        require_convergence: bool = True, full: bool = False) -> PCMRun:
    """`tank` is the PLAIN nominal tank. With a case, the displaced tank is derived from it; case=None is the plain-tank baseline."""
    window = select_days(weather, start_date, n_days)
    if n_days < settings.block_days:
        raise ValueError(f"window of {n_days} days is shorter than the spin-up block ({settings.block_days} days)")
    T0 = initial_temperature_C(window.head(24), initial_mode)
    if case is None:
        use_tank, props, node0, UA = tank, None, None, None
    else:
        use_tank, props, UA = case.displaced_tank(tank), case.props(), case.UA_W_K
        if not T0 < props.Tm_C:
            raise ValueError(f"initial temperature {T0} C is not below Tm = {props.Tm_C} C: a solid start is not defined")
        node0 = PCMNode.solid_at(props, T0)
    block = select_days(weather, start_date, settings.block_days)
    sp = run_spinup_pcm(block, use_tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=T0, node0=node0, UA_pcm_W_K=UA,
                        settings=settings, theta=theta, T_env_C=T_env_C, target_C=target_C, require_convergence=require_convergence)
    ev = integrate_pcm(window, use_tank, collector, demand, dt_s=dt_s, T_max_C=T_max_C, T0_C=sp.T_final_C, pcm=sp.node_final,
                       UA_pcm_W_K=UA, theta=theta, T_env_C=T_env_C, target_C=target_C, tol_K=tol_K, full=full)
    dH = None if ev.pcm_end is None else ev.pcm_end.H_J - ev.pcm_start.H_J
    closure = ev.ledger.closure(use_tank.capacity_J_K, sp.T_final_C, ev.T_end_C, dH)
    return PCMRun(case, use_tank, sp, ev, ev.metrics, ev.pcm_stats, ev.daily, ev.records, closure, sp.T_final_C, ev.T_end_C,
                  theta, dt_s)


# ------------------------------------------------------------------ baseline decomposition
@dataclass
class Decomposition:
    plain: PCMRun
    inert: PCMRun
    active: PCMRun
    table: dict
    verdict: str


def decompose_baselines(weather, tank, collector, demand, case: PCMCase, **kw) -> Decomposition:
    """Three runs on identical inputs: plain tank, displaced tank with UA_pcm = 0, displaced tank with the active PCM.

    Signed changes (negative = worse): water_displacement_penalty = X_inert - X_plain; incremental_pcm_latent_benefit =
    X_active - X_inert; net_change_vs_plain = X_active - X_plain (= the sum). A negative net result is reported as such."""
    plain = run_with_spinup_pcm(weather, tank, collector, demand, case=None, **kw)
    inert = run_with_spinup_pcm(weather, tank, collector, demand, case=case.inert(), **kw)
    active = run_with_spinup_pcm(weather, tank, collector, demand, case=case, **kw)
    table = {}
    for name in ("SF", "DS_event", "DS_mass", "E_unmet_kWh", "E_over_kWh"):
        a, b, c = plain.metrics[name], inert.metrics[name], active.metrics[name]
        table[name] = dict(plain=a, inert_control=b, active_pcm=c, water_displacement_penalty=b - a,
                           incremental_pcm_latent_benefit=c - b, net_change_vs_plain=c - a)
    net = table["SF"]["net_change_vs_plain"]
    verdict = ("NET NEGATIVE: the active PCM tank has a LOWER solar fraction than the plain tank" if net < 0 else
               "NET ZERO" if net == 0 else "net positive solar fraction vs the plain tank (provisional, energy-only)")
    return Decomposition(plain, inert, active, table, verdict)
