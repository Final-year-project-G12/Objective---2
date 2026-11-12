"""Standalone lumped PCM thermal node (Phase 5B-1) -- PROVISIONAL, ENERGY-ONLY research model.

Scope. This node is NOT coupled to the tank yet (that is Phase 5B-2). It models one lumped PCM mass whose
only interface is an energy increment (`add_energy`) or an exposure to a constant-temperature bath through a
conductance UA (`advance_in_bath`, exact event-driven solution). It says nothing about capsule geometry,
pressure, headspace, material safety or engineering feasibility.

MODEL (conventions are modelling choices, labelled ASSUMED where they are not property data)
* Sharp melting at Tm (ASSUMED: the database reports a single Tm; no melt band, no solidus/liquidus).
* Hysteretic freezing: a fully liquid PCM that cools below Tm stays liquid (supercooled) until
  T_freeze = Tm - supercooling_K, then freezes isothermally at T_freeze.  Supercooling arises only from the
  fully liquid state: a partially melted PCM refreezes at Tm (ASSUMED seed crystals exist).
* Separate solid and liquid specific heats (REPORTED properties).
* Thermodynamic consistency (DERIVED, not data): enthalpy is a state function, so a closed
  solid -> liquid -> supercooled liquid -> solid -> solid cycle returns exactly zero net energy.  With
  Cp_liquid != Cp_solid this requires the latent heat released at T_freeze to be
        L_f = L - (Cp_liquid - Cp_solid) * supercooling_K          (Kirchhoff)
  where L is the (REPORTED) latent heat of MELTING at Tm.  The separately reported freezing latent heat in the
  source dataset is not used (evidence file: sim_input false).
* Reversals (ASSUMED conventions): adding heat to a partly frozen PCM re-melts it at T_freeze until fully
  liquid at T_freeze; removing heat from a partly melted PCM re-freezes it at Tm until fully solid at Tm.
* Lumped node: a single uniform temperature; no natural convection, no moving-front resistance (UA is an
  input of the later coupling, not a property of this node).

NO DEFAULTS. `PCMProperties` has no default values.  Every physical field must be supplied and is validated;
a missing, None, NaN, non-positive or boolean value raises PCMPropertyError.  Nothing here falls back to a
"typical" Cp, density or supercooling (Tamil Nadu / Objective 1 code did; this must not be ported).

Units: kg, K / degC, J, W, s.  Enthalpy reference: solid at T_REF_C = 0 degC has H = 0 (only differences matter).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

T_REF_C = 0.0
_EPS_J = 1e-9                 # absolute energy tolerance (J) for boundary decisions
_EPS_K = 1e-12

SOLID, MELTING, LIQUID, FREEZING = "SOLID", "MELTING", "LIQUID", "FREEZING"
MODES = (SOLID, MELTING, LIQUID, FREEZING)


class PCMPropertyError(ValueError):
    """A PCM property is missing, non-finite, non-positive or otherwise invalid."""


class PCMStateError(ValueError):
    """A node state (mode / enthalpy / fraction) is invalid or inconsistent."""


def _number(name: str, value, *, positive: bool = False, non_negative: bool = False) -> float:
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PCMPropertyError(f"{name}: a real number is required, got {value!r} (no default values are allowed)")
    v = float(value)
    if not math.isfinite(v):
        raise PCMPropertyError(f"{name}: must be finite, got {value!r}")
    if positive and not v > 0.0:
        raise PCMPropertyError(f"{name}: must be > 0, got {v}")
    if non_negative and v < 0.0:
        raise PCMPropertyError(f"{name}: must be >= 0, got {v}")
    return v


@dataclass(frozen=True)
class PCMProperties:
    """Required, validated PCM data for one lumped PCM mass. All fields are mandatory (no defaults)."""
    name: str
    mass_kg: float
    Tm_C: float                    # melting temperature (REPORTED)
    supercooling_K: float          # T_freeze = Tm - supercooling (DERIVED / case parameter)
    latent_heat_J_kg: float        # latent heat of MELTING at Tm (REPORTED, converted from kJ/kg at the call site)
    cp_solid_J_kgK: float          # REPORTED
    cp_liquid_J_kgK: float         # REPORTED

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise PCMPropertyError("name: a non-empty string is required")
        for field, kw in (("mass_kg", dict(positive=True)), ("latent_heat_J_kg", dict(positive=True)),
                          ("cp_solid_J_kgK", dict(positive=True)), ("cp_liquid_J_kgK", dict(positive=True)),
                          ("supercooling_K", dict(non_negative=True)), ("Tm_C", dict())):
            object.__setattr__(self, field, _number(field, getattr(self, field), **kw))
        if not self.latent_heat_freezing_J_kg > 0.0:
            raise PCMPropertyError("supercooling too large: Kirchhoff freezing latent heat would be <= 0")

    # ---- derived temperatures / latent heat ----
    @property
    def T_freeze_C(self) -> float:
        return self.Tm_C - self.supercooling_K

    @property
    def latent_heat_freezing_J_kg(self) -> float:
        return self.latent_heat_J_kg - (self.cp_liquid_J_kgK - self.cp_solid_J_kgK) * self.supercooling_K

    # ---- enthalpy thresholds of the four branches (J, whole mass) ----
    @property
    def H_solid_at_Tm(self) -> float:        # end of solid heating / start of melting plateau
        return self.mass_kg * self.cp_solid_J_kgK * (self.Tm_C - T_REF_C)

    @property
    def H_liquid_at_Tm(self) -> float:       # end of melting plateau
        return self.H_solid_at_Tm + self.mass_kg * self.latent_heat_J_kg

    @property
    def H_liquid_at_Tf(self) -> float:       # start of freezing plateau (supercooled liquid at T_freeze)
        return self.H_liquid_at_Tm - self.mass_kg * self.cp_liquid_J_kgK * self.supercooling_K

    @property
    def H_solid_at_Tf(self) -> float:        # end of freezing plateau (solid at T_freeze)
        return self.H_solid_at_Tm - self.mass_kg * self.cp_solid_J_kgK * self.supercooling_K

    @property
    def latent_capacity_J(self) -> float:    # theoretical melting capacity of the whole mass
        return self.mass_kg * self.latent_heat_J_kg

    @property
    def latent_capacity_kWh(self) -> float:
        return self.latent_capacity_J / 3.6e6


class PCMNode:
    """Four-state lumped PCM node. State = (mode, enthalpy H [J]); temperature and liquid fraction follow."""

    def __init__(self, props: PCMProperties, H_J: float, mode: str):
        if not isinstance(props, PCMProperties):
            raise PCMStateError("props must be a PCMProperties instance")
        if mode not in MODES:
            raise PCMStateError(f"mode must be one of {MODES}, got {mode!r}")
        self.props = props
        self.H_J = _number("H_J", H_J)
        self.mode = mode
        self.check_consistency()
        # cumulative accounting (J); latent_* count plateau energy only
        self.E_in_J = 0.0
        self.E_out_J = 0.0
        self.latent_charged_J = 0.0
        self.latent_discharged_J = 0.0
        self.n_complete_cycles = 0
        self._reached_liquid = (mode == LIQUID)

    # ------------------------------------------------------------------ constructors
    @classmethod
    def solid_at(cls, props: PCMProperties, T_C: float) -> "PCMNode":
        """Fully solid at T_C (the approved baseline: solid in equilibrium with the initial water). T_C <= Tm."""
        T = _number("T_C", T_C)
        if T > props.Tm_C + _EPS_K:
            raise PCMStateError(f"solid_at: T_C={T} exceeds Tm={props.Tm_C}; not a solid state")
        return cls(props, props.mass_kg * props.cp_solid_J_kgK * (T - T_REF_C), SOLID)

    @classmethod
    def liquid_at(cls, props: PCMProperties, T_C: float) -> "PCMNode":
        """Fully liquid at T_C (sensitivity case). T_C >= T_freeze (a supercooled liquid is allowed below Tm)."""
        T = _number("T_C", T_C)
        if T < props.T_freeze_C - _EPS_K:
            raise PCMStateError(f"liquid_at: T_C={T} is below T_freeze={props.T_freeze_C}; liquid would have frozen")
        H = props.H_liquid_at_Tm + props.mass_kg * props.cp_liquid_J_kgK * (T - props.Tm_C)
        return cls(props, H, LIQUID)

    @classmethod
    def melting_at(cls, props: PCMProperties, liquid_fraction: float) -> "PCMNode":
        """Partly melted on the melting plateau at Tm (sensitivity case), 0 <= f <= 1."""
        f = _number("liquid_fraction", liquid_fraction)
        if not 0.0 <= f <= 1.0:
            raise PCMStateError("liquid_fraction must be within [0, 1]")
        return cls(props, props.H_solid_at_Tm + f * props.latent_capacity_J, MELTING)

    @classmethod
    def freezing_at(cls, props: PCMProperties, liquid_fraction: float) -> "PCMNode":
        """Partly frozen on the freezing plateau at T_freeze, 0 <= f <= 1 (f = 1: supercooled liquid at T_freeze)."""
        f = _number("liquid_fraction", liquid_fraction)
        if not 0.0 <= f <= 1.0:
            raise PCMStateError("liquid_fraction must be within [0, 1]")
        span = props.H_liquid_at_Tf - props.H_solid_at_Tf
        return cls(props, props.H_solid_at_Tf + f * span, FREEZING)

    # ------------------------------------------------------------------ state functions
    @property
    def T_C(self) -> float:
        p, m = self.props, self.props.mass_kg
        if self.mode == SOLID:
            return T_REF_C + self.H_J / (m * p.cp_solid_J_kgK)
        if self.mode == MELTING:
            return p.Tm_C
        if self.mode == LIQUID:
            return p.Tm_C + (self.H_J - p.H_liquid_at_Tm) / (m * p.cp_liquid_J_kgK)
        return p.T_freeze_C

    @property
    def liquid_fraction(self) -> float:
        p = self.props
        if self.mode == SOLID:
            return 0.0
        if self.mode == LIQUID:
            return 1.0
        if self.mode == MELTING:
            return min(max((self.H_J - p.H_solid_at_Tm) / p.latent_capacity_J, 0.0), 1.0)
        return min(max((self.H_J - p.H_solid_at_Tf) / (p.H_liquid_at_Tf - p.H_solid_at_Tf), 0.0), 1.0)

    @property
    def solid_fraction(self) -> float:
        return 1.0 - self.liquid_fraction

    def check_consistency(self) -> None:
        """Raise PCMStateError unless H lies within the valid range of the current mode."""
        p, H, e = self.props, self.H_J, _EPS_J * 1e3
        ok = {SOLID: H <= p.H_solid_at_Tm + e,
              MELTING: p.H_solid_at_Tm - e <= H <= p.H_liquid_at_Tm + e,
              LIQUID: H >= p.H_liquid_at_Tf - e,
              FREEZING: p.H_solid_at_Tf - e <= H <= p.H_liquid_at_Tf + e}[self.mode]
        if not ok:
            raise PCMStateError(f"enthalpy {H} J is outside the valid range of mode {self.mode}")

    def copy(self) -> "PCMNode":
        n = PCMNode.__new__(PCMNode)
        n.__dict__.update(self.__dict__)
        return n

    def peek_temperature_after(self, dH_J: float) -> float:
        """Temperature after adding dH_J, without changing this node."""
        n = self.copy()
        n.add_energy(dH_J)
        return n.T_C

    # ------------------------------------------------------------------ energy update
    def _to_mode(self, mode: str, H: float) -> None:
        if mode == LIQUID:
            self._reached_liquid = True
        if mode == SOLID and self.mode in (MELTING, FREEZING) and self._reached_liquid:
            self.n_complete_cycles += 1
            self._reached_liquid = False
        self.mode, self.H_J = mode, H

    def _plateau(self, amount: float) -> None:
        if amount > 0:
            self.latent_charged_J += amount
        else:
            self.latent_discharged_J += -amount

    def add_energy(self, dH_J: float) -> None:
        """Add (positive) or remove (negative) dH_J joules, crossing phase boundaries exactly."""
        rem = _number("dH_J", dH_J)
        if rem > 0:
            self.E_in_J += rem
        else:
            self.E_out_J += -rem
        p = self.props
        for _ in range(64):                                   # each pass consumes a boundary or finishes
            if abs(rem) <= _EPS_J:
                break
            if self.mode == SOLID:
                if rem <= 0:
                    self.H_J += rem
                    rem = 0.0
                else:
                    room = max(p.H_solid_at_Tm - self.H_J, 0.0)
                    if rem < room:
                        self.H_J += rem
                        rem = 0.0
                    else:
                        self._to_mode(MELTING, p.H_solid_at_Tm)
                        rem -= room
            elif self.mode == MELTING:
                if rem > 0:
                    room = max(p.H_liquid_at_Tm - self.H_J, 0.0)
                    if rem < room:
                        self.H_J += rem
                        self._plateau(rem)
                        rem = 0.0
                    else:
                        self._plateau(room)
                        self._to_mode(LIQUID, p.H_liquid_at_Tm)
                        rem -= room
                else:
                    room = max(self.H_J - p.H_solid_at_Tm, 0.0)
                    if -rem < room:
                        self.H_J += rem
                        self._plateau(rem)
                        rem = 0.0
                    else:
                        self._plateau(-room)
                        self._to_mode(SOLID, p.H_solid_at_Tm)
                        rem += room
            elif self.mode == LIQUID:
                if rem >= 0:
                    self.H_J += rem
                    rem = 0.0
                else:
                    room = max(self.H_J - p.H_liquid_at_Tf, 0.0)
                    if -rem < room:
                        self.H_J += rem
                        rem = 0.0
                    else:
                        self._to_mode(FREEZING, p.H_liquid_at_Tf)
                        rem += room
            else:                                              # FREEZING
                if rem < 0:
                    room = max(self.H_J - p.H_solid_at_Tf, 0.0)
                    if -rem < room:
                        self.H_J += rem
                        self._plateau(rem)
                        rem = 0.0
                    else:
                        self._plateau(-room)
                        self._to_mode(SOLID, p.H_solid_at_Tf)
                        rem += room
                else:
                    room = max(p.H_liquid_at_Tf - self.H_J, 0.0)
                    if rem < room:
                        self.H_J += rem
                        self._plateau(rem)
                        rem = 0.0
                    else:
                        self._plateau(room)
                        self._to_mode(LIQUID, p.H_liquid_at_Tf)
                        rem -= room
        else:
            raise RuntimeError("add_energy did not converge (state machine loop cap reached)")

    # ------------------------------------------------------------------ exact exposure to a constant bath
    def advance_in_bath(self, T_bath_C: float, UA_W_K: float, dt_s: float) -> float:
        """Expose the node to a bath at constant T_bath_C through conductance UA for dt_s seconds.

        Exact event-driven solution (no time-step error): exponential relaxation inside each sensible branch,
        constant power UA*(T_bath - T_plateau) on the melting/freezing plateaus, with phase boundaries located
        analytically. Returns the energy ABSORBED by the PCM (J, negative = released) and updates the state.
        """
        Tb = _number("T_bath_C", T_bath_C)
        UA = _number("UA_W_K", UA_W_K, non_negative=True)
        dt = _number("dt_s", dt_s, non_negative=True)
        H0, p, m = self.H_J, self.props, self.props.mass_kg
        if UA == 0.0 or dt == 0.0:
            return 0.0
        t_rem = dt
        for _ in range(64):
            if t_rem <= 1e-12:
                break
            if self.mode in (SOLID, LIQUID):
                cp = p.cp_solid_J_kgK if self.mode == SOLID else p.cp_liquid_J_kgK
                tau = m * cp / UA
                T0 = self.T_C
                t_hit = None
                if self.mode == SOLID and Tb > p.Tm_C:                   # heating towards the melting plateau
                    t_hit = 0.0 if T0 >= p.Tm_C - _EPS_K else tau * math.log((Tb - T0) / (Tb - p.Tm_C))
                    boundary_H = p.H_solid_at_Tm - self.H_J
                elif self.mode == LIQUID and Tb < p.T_freeze_C:          # cooling towards the freezing plateau
                    t_hit = 0.0 if T0 <= p.T_freeze_C + _EPS_K else tau * math.log((T0 - Tb) / (p.T_freeze_C - Tb))
                    boundary_H = p.H_liquid_at_Tf - self.H_J
                if t_hit is not None and t_hit <= t_rem:
                    self.add_energy(boundary_H)
                    t_rem -= t_hit
                    continue
                T_new = Tb + (T0 - Tb) * math.exp(-t_rem / tau)
                self.add_energy(m * cp * (T_new - T0))
                t_rem = 0.0
            else:                                                         # plateau: constant power
                T_pl = p.Tm_C if self.mode == MELTING else p.T_freeze_C
                Q = UA * (Tb - T_pl)
                if Q == 0.0:
                    break
                if self.mode == MELTING:
                    room = (p.H_liquid_at_Tm - self.H_J) if Q > 0 else (self.H_J - p.H_solid_at_Tm)
                else:
                    room = (p.H_liquid_at_Tf - self.H_J) if Q > 0 else (self.H_J - p.H_solid_at_Tf)
                room = max(room, 0.0)
                t_end = room / abs(Q)
                if t_end <= t_rem:
                    self.add_energy(math.copysign(room, Q))
                    t_rem -= t_end
                else:
                    self.add_energy(Q * t_rem)
                    t_rem = 0.0
        else:
            raise RuntimeError("advance_in_bath did not converge (event loop cap reached)")
        return self.H_J - H0

    def __repr__(self) -> str:
        return (f"PCMNode({self.props.name}, mode={self.mode}, T={self.T_C:.4f} C, "
                f"f_liquid={self.liquid_fraction:.4f}, H={self.H_J:.1f} J)")
