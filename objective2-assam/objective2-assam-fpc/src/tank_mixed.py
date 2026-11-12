"""Single fully mixed hot-water tank (one thermal node) + one implicit sub-step.

GOVERNING EQUATION (the physical model; unchanged by any numerical scheme below):

    M*cp*dT/dt = Q_u(T) - mdot*cp*(T - T_mains) - UA*(T - T_env)

* Draw: mass mdot*dt of mains water enters, the same mass leaves at the tank temperature (mixed node),
  so the outlet temperature at any instant equals the tank temperature T.
* Loss: UA = U_tank * A_tank, always active. T_env = T_amb unless a fixed T_env is passed.
* Collector: Q_u = a - b*T when the pump runs (collector_fpc.py).

TIME DISCRETISATION: theta-scheme over one sub-step with piecewise-constant forcing. With the sub-step MEAN
tank temperature T_th = theta*T_new + (1-theta)*T_old, every term of the balance is evaluated at T_th:

    M*cp*(T_new - T_old)/dt = Q_u(T_th) - mdot*cp*(T_th - T_mains) - UA*(T_th - T_env)

  theta = 1.0  backward Euler (the specified scheme, DEFAULT): T_th = T_new, first-order accurate.
  theta = 0.5  time-centred (Crank-Nicolson): T_th = (T_old + T_new)/2, second-order accurate.

OUTLET TEMPERATURE: the sub-step outlet temperature used by the metrics is T_th (`StepResult.T_mean_C`), i.e. the
time-mean of the tank temperature during the sub-step. The load energy mdot*cp*(T_th - T_mains) booked in the
energy ledger uses the same T_th, so energy accounting and delivered temperature are consistent for either theta.
(With theta = 1 the end-of-step value T_new is a first-order, systematically low estimate of the mean outlet.)

CONTROLLER (documented assumptions):
* The pump decision uses the tank temperature at the START of the sub-step (the measured value).
* Pump-off re-solve: if the pump-on solution gives Q_u < 0 the sub-step is re-solved with the pump off.
* HIGH LIMIT T_max: if the pump-on solution would end above T_max, the collector is MODULATED (equivalent to a
  thermostat / duty-cycled pump) so that T_new = T_max exactly; T_max is never exceeded. Heat delivered:
      Q_hold = K*(T_max - T_old) + mdot*cp*(T_th_h - T_mains) + UA*(T_th_h - T_env),  T_th_h = theta*T_max + (1-theta)*T_old
  Collector output AVAILABLE at that operating point is Q_avail = a - b*T_th_h (HWB gain at the actual inlet
  temperature). CURTAILED = Q_avail - Q_hold >= 0: heat the collector could have delivered at the actual operating
  point but the controller withheld. Therefore  E_avail = E_collector + E_curtailed  exactly.
  Not modelled: relief valve, stagnation temperatures above T_max, controller hysteresis, heat dump.

OPTIONAL PCM COUPLING (Phase 5B-2; `step(..., pcm=node, UA_pcm_W_K=...)`). PROVISIONAL, energy-only research model.
With `pcm=None` (the default) the water-only code path is executed unchanged and is bit-identical to Phase 5A.
Let X [J] be the SIGNED net energy delivered to the PCM during the sub-step (X > 0 charges, X < 0 discharges):

    water:  M*cp*(T_new - T_old)/dt = Q_u - mdot*cp*(T_th - T_mains) - UA*(T_th - T_env) - X/dt
    PCM:    H_new = H_old + X                      (PCMNode.add_energy: exact crossing of melt/freeze boundaries)
    link:   X = dt*UA_pcm*(T_th - Tbar_p),   Tbar_p = theta*T_p,new + (1-theta)*T_p,old

Solved implicitly for X: f(X) = X - dt*UA_pcm*D(X), D(X) = T_th(X) - Tbar_p(X). T_th(X) is non-increasing and
Tbar_p(X) non-decreasing and both are continuous, so f is strictly increasing with slope >= 1: the root is unique,
|X - X*| <= |f(X)|, and it lies in [0, X_e] (D(0) > 0) or [X_e, 0] (D(0) < 0) with X_e = dt*UA_pcm*D(0); D(0) = 0 gives
X* = 0. Backward Euler on a monotone map: unconditionally stable (no restriction of dt*UA_pcm/(m*cp)). One X feeds both
the water sink and the PCM, so the per-step balance closes to rounding whatever the solver tolerance. Heat flow is never
clamped: a negative X is a genuine PCM -> water discharge. The caller's PCMNode is never mutated (a copy is returned in
`StepResult.pcm`). UA_pcm_W_K has no default. `step` never reduces the water mass itself: the caller builds the Tank with
`displaced_volume_L` (Phase 5B-3, see src/pcm_volume.py); nominal volume, geometry, loss area and UA_tank are unchanged by it,
and PCM mass never adds tank capacity (the PCM enters only through its enthalpy).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from .collector_fpc import CollectorParams, linear_coeffs, pump_enabled
from .pcm_node import PCMNode

_TOL_K = 1e-9
_PCM_REL_TOL = 1e-10          # solver stop: |f(X)| <= max(_PCM_REL_TOL*|X_e|, rounding-noise floor)  (bound on |X - X*|)
_PCM_NOISE_ULPS = 64.0        # noise floor = 64 ulp * dt*UA_pcm*max(|T|): f(X) cannot be evaluated more accurately than this
_PCM_MAX_ITER = 400


class PCMCouplingError(RuntimeError):
    """The coupled water + PCM step cannot be completed (never silently clipped)."""


@dataclass(frozen=True)
class WaterProps:
    cp_J_kgK: float
    rho_kg_m3: float


@dataclass(frozen=True)
class TankGeometry:
    volume_m3: float
    diameter_m: float
    height_m: float
    area_side_m2: float
    area_caps_m2: float          # both end caps
    area_total_m2: float


def tank_geometry(volume_L: float, h_over_d: float) -> TankGeometry:
    """Vertical cylinder, V = pi/4*D^2*H with H = (H/D)*D.  Area = side + 2 end caps."""
    if volume_L <= 0 or h_over_d <= 0:
        raise ValueError("volume_L and h_over_d must be > 0")
    v = volume_L / 1000.0
    d = (4.0 * v / (math.pi * h_over_d)) ** (1.0 / 3.0)
    h = h_over_d * d
    side = math.pi * d * h
    caps = 2.0 * math.pi * d * d / 4.0
    return TankGeometry(v, d, h, side, caps, side + caps)


@dataclass(frozen=True)
class Tank:
    volume_L: float
    h_over_d: float
    u_W_m2K: float                # PROVISIONAL
    water: WaterProps
    geometry: TankGeometry = None
    displaced_volume_L: float = 0.0   # volume of the tank taken by PCM (+ unmodelled shell/packing/voids); water is the rest

    def __post_init__(self):
        if self.u_W_m2K < 0:
            raise ValueError("u_W_m2K must be >= 0")
        d = self.displaced_volume_L
        if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(d) or d < 0.0 or d >= self.volume_L:
            raise ValueError(f"displaced_volume_L must be a finite number with 0 <= D < volume_L ({self.volume_L} L), got {d!r}")
        # The shell is the physical nominal volume: geometry (hence loss area and UA) never depends on the displacement.
        object.__setattr__(self, "geometry", tank_geometry(self.volume_L, self.h_over_d))

    @property
    def water_volume_L(self) -> float:
        """Water volume = nominal volume - displaced volume."""
        return self.volume_L - self.displaced_volume_L

    @property
    def mass_kg(self) -> float:
        """Water mass. With no displacement this is exactly the Phase 5A expression (bit-identical)."""
        if self.displaced_volume_L == 0.0:
            return self.water.rho_kg_m3 * self.geometry.volume_m3
        return self.water.rho_kg_m3 * (self.geometry.volume_m3 - self.displaced_volume_L / 1000.0)

    @property
    def capacity_J_K(self) -> float:
        return self.mass_kg * self.water.cp_J_kgK

    @property
    def UA_W_K(self) -> float:
        return self.u_W_m2K * self.geometry.area_total_m2


def tank_from_config(cfg, volume_L: float | None = None) -> Tank:
    return Tank(volume_L=float(cfg.get("design_baseline.tank_volume_L") if volume_L is None else volume_L),
                h_over_d=float(cfg.get("tank.height_to_diameter_ratio")),
                u_W_m2K=float(cfg.get("tank.U_tank_W_m2K")),
                water=WaterProps(float(cfg.get("water.cp_J_kgK")), float(cfg.get("water.density_kg_m3"))))


@dataclass(frozen=True)
class StepResult:
    T_new_C: float            # tank temperature at the END of the sub-step (the state carried forward)
    T_mean_C: float           # sub-step mean tank temperature T_th = outlet temperature used by the metrics
    Q_u_W: float              # collector heat actually delivered to the tank (mean over the sub-step)
    Q_avail_W: float          # collector heat available at the operating point
    Q_curtailed_W: float      # Q_avail - Q_u when limited by the high limit (else 0)
    Q_load_W: float           # mdot*cp*(T_mean - T_mains)
    Q_loss_W: float           # UA*(T_mean - T_env)
    Q_store_W: float          # M*cp*(T_new - T_old)/dt
    pump_on: bool
    pump_on_frac: float       # Q_u / Q_avail (1 = unrestricted, <1 = duty-limited by T_max, 0 = off)
    limited_by_Tmax: bool
    # --- PCM coupling (Phase 5B-2); defaults describe the water-only case and change nothing there ---
    Q_pcm_W: float = 0.0              # SIGNED heat into the PCM, X/dt (>0 charging, <0 discharging)
    pcm: object = None                # updated PCMNode copy (None when no PCM); the caller's node is never mutated
    pcm_solver_residual_J: float = 0.0   # f(X*) at the accepted root (|X - X*| <= this)
    pcm_solver_evals: int = 0            # number of water-step evaluations used by the root-finder

    @property
    def residual_W(self) -> float:
        return self.Q_u_W - self.Q_load_W - self.Q_loss_W - self.Q_store_W - self.Q_pcm_W


def _water_core(T_old_C: float, G_Wm2: float, T_amb_C: float, T_mains_C: float, mdot_kg_s: float, dt_s: float,
                tank: Tank, collector: CollectorParams, T_max_C: float, T_env_C: float | None, theta: float,
                Q_sink_W: float, strict: bool) -> StepResult:
    """Water-only sub-step with an optional constant extra heat sink Q_sink_W (> 0 removes heat from the water).

    Q_sink_W == 0.0 performs no extra floating-point operation (bit-identical to the Phase 5A step). strict=False
    (used only for the PCM root-finder's trial points) returns the pump-off solution instead of raising when a
    discharge would push the tank above T_max; the accepted solution is then checked by `step`."""
    if dt_s <= 0:
        raise ValueError("dt_s must be > 0")
    if mdot_kg_s < 0:
        raise ValueError("mdot_kg_s must be >= 0")
    if not 0.5 <= theta <= 1.0:
        raise ValueError("theta must be in [0.5, 1.0] (0.5 = time-centred, 1.0 = backward Euler)")
    if T_old_C > T_max_C + _TOL_K:
        raise ValueError(f"T_old {T_old_C} C exceeds the high limit {T_max_C} C")
    cp = tank.water.cp_J_kgK
    T_env = T_amb_C if T_env_C is None else T_env_C
    K = tank.capacity_J_K / dt_s
    ml = mdot_kg_s * cp
    ua = tank.UA_W_K
    Kp = K / theta                                           # effective storage coefficient for the mean temperature
    denom0 = Kp + ml + ua
    rhs0 = Kp * T_old_C + ml * T_mains_C + ua * T_env
    if Q_sink_W != 0.0:
        rhs0 -= Q_sink_W

    def to_end(T_mean: float) -> float:                      # end-of-step temperature from the mean temperature
        return T_mean if theta == 1.0 else T_old_C + (T_mean - T_old_C) / theta

    T_mean = rhs0 / denom0                                    # pump-off solution
    T_new, Q_u, Q_avail, Q_curt, frac, pump_on, limited = to_end(T_mean), 0.0, 0.0, 0.0, 0.0, False, False
    # Controller decision uses the measured (old) tank temperature.
    if pump_enabled(G_Wm2, T_old_C, T_amb_C, collector):
        a, b = linear_coeffs(G_Wm2, T_amb_C, collector)
        if theta < 1.0 and (1.0 - theta) * (b + ml + ua) / K >= 1.0:
            raise ValueError("time step too large for the time-centred scheme (would oscillate); reduce dt_s or use theta=1")
        Tm_on = (rhs0 + a) / (denom0 + b)
        Q_on = a - b * Tm_on
        if Q_on < 0.0:
            pass                                              # pump-off re-solve: keep the pump-off solution, Q_u = 0
        else:
            T_new_on = to_end(Tm_on)
            if T_new_on > T_max_C:
                Tm_h = theta * T_max_C + (1.0 - theta) * T_old_C
                Q_hold = K * (T_max_C - T_old_C) + ml * (Tm_h - T_mains_C) + ua * (Tm_h - T_env)
                if Q_sink_W != 0.0:
                    Q_hold += Q_sink_W                         # the hold power must also cover the PCM sink
                if Q_hold < 0.0:
                    if strict:
                        raise RuntimeError("inconsistent state: negative hold power although T_old <= T_max")
                    # PCM discharge alone would exceed T_max: keep the pump-off solution (continuous extension, the
                    # caller checks the accepted solution and raises PCMCouplingError; nothing is clipped here)
                else:
                    Q_avail = a - b * Tm_h                     # > Q_hold because T_new_on > T_max
                    T_new, T_mean, Q_u, Q_curt = T_max_C, Tm_h, Q_hold, Q_avail - Q_hold
                    frac, pump_on, limited = Q_hold / Q_avail, Q_hold > 0.0, True
            else:
                T_new, T_mean, Q_u, Q_avail, frac, pump_on = T_new_on, Tm_on, Q_on, Q_on, 1.0, Q_on > 0.0
    if strict and T_new > T_max_C + _TOL_K:
        raise RuntimeError(f"numerical overshoot: T_new {T_new} C > T_max {T_max_C} C")
    return StepResult(T_new, T_mean, Q_u, Q_avail, Q_curt, ml * (T_mean - T_mains_C), ua * (T_mean - T_env),
                      K * (T_new - T_old_C), pump_on, frac, limited)


def step(T_old_C: float, G_Wm2: float, T_amb_C: float, T_mains_C: float, mdot_kg_s: float, dt_s: float,
         tank: Tank, collector: CollectorParams, T_max_C: float, T_env_C: float | None = None,
         theta: float = 1.0, *, pcm: PCMNode | None = None, UA_pcm_W_K: float | None = None) -> StepResult:
    """One implicit sub-step. `pcm=None`: the unchanged water-only step. With a PCMNode, solves the coupled water + PCM
    sub-step for the signed exchange X (see the module docstring); returns the updated PCM COPY in `StepResult.pcm`."""
    if pcm is None:
        if UA_pcm_W_K is not None:
            raise ValueError("UA_pcm_W_K was given without a pcm node")
        return _water_core(T_old_C, G_Wm2, T_amb_C, T_mains_C, mdot_kg_s, dt_s, tank, collector, T_max_C, T_env_C, theta,
                           0.0, True)
    if not isinstance(pcm, PCMNode):
        raise TypeError("pcm must be a PCMNode or None")
    if UA_pcm_W_K is None:
        raise ValueError("UA_pcm_W_K is required when a pcm node is given (no default: the PCM-water conductance is an input)")
    UA = float(UA_pcm_W_K)
    if not math.isfinite(UA) or UA < 0.0:
        raise ValueError("UA_pcm_W_K must be finite and >= 0")
    pcm.check_consistency()
    Tp_old = pcm.T_C
    args = (T_old_C, G_Wm2, T_amb_C, T_mains_C, mdot_kg_s, dt_s, tank, collector, T_max_C, T_env_C, theta)
    evals = 0

    def trial(X: float):
        """Water step with sink X/dt and the resulting temperature difference D(X) = T_th(X) - Tbar_p(X)."""
        nonlocal evals
        evals += 1
        r = _water_core(*args, X / dt_s, False)
        Tp_new = pcm.peek_temperature_after(X) if X != 0.0 else Tp_old
        return r, r.T_mean_C - (theta * Tp_new + (1.0 - theta) * Tp_old)

    r0, D0 = trial(0.0)
    Xe = dt_s * UA * D0                                       # signed explicit estimate = bracket end (sign of D(0))
    tol = max(_PCM_REL_TOL * abs(Xe),
              _PCM_NOISE_ULPS * math.ulp(1.0) * dt_s * UA * max(abs(T_old_C), abs(Tp_old), 1.0))
    a, fa = 0.0, -Xe                                          # f(0) = -Xe
    X, r, fX = 0.0, r0, fa
    if abs(fa) > tol:                                         # else X* = 0 to within rounding: D(0) == 0, UA == 0, or at equilibrium
        b = Xe
        rb, Db = trial(b)
        fb = b - dt_s * UA * Db
        if abs(fb) <= tol:
            X, r, fX = b, rb, fb
        elif fa * fb > 0.0:
            raise PCMCouplingError(f"root bracket [0, {Xe}] J does not change sign (f(0)={fa}, f(X_e)={fb}); the monotone "
                                   "water/PCM response assumed by the coupling is violated")
        else:
            side = 0
            for it in range(_PCM_MAX_ITER):
                c = None
                if it % 4 != 3:                               # Illinois step; every 4th iteration is a bisection
                    c = (a * fb - b * fa) / (fb - fa)
                    if not min(a, b) < c < max(a, b):
                        c = None
                if c is None:
                    c = 0.5 * (a + b)
                rc, Dc = trial(c)
                fc = c - dt_s * UA * Dc
                if abs(fc) <= tol:
                    X, r, fX = c, rc, fc
                    break
                if fc * fb > 0.0:
                    b, fb = c, fc
                    if side == -1:
                        fa *= 0.5
                    side = -1
                else:
                    a, fa = c, fc
                    if side == 1:
                        fb *= 0.5
                    side = 1
            else:
                raise PCMCouplingError(f"PCM exchange root-finder did not converge in {_PCM_MAX_ITER} iterations")
    if r.T_new_C > T_max_C + _TOL_K:
        raise PCMCouplingError(f"PCM discharge would raise the tank to {r.T_new_C} C > T_max {T_max_C} C (not clipped)")
    new_pcm = pcm.copy()
    if X != 0.0:
        new_pcm.add_energy(X)
    return replace(r, Q_pcm_W=X / dt_s, pcm=new_pcm, pcm_solver_residual_J=fX, pcm_solver_evals=evals)
