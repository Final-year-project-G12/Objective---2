"""PCM case definition for the simulation plumbing (Phase 5B-4). PROVISIONAL, energy-only research model.

A `PCMCase` is one PCM scenario defined IN CODE (YAML configuration belongs to Phase 5B-5). It has NO defaults: PCM key, mass,
displacement case, PCM-water conductance and supercooling must all be supplied. Property data come from the read-only evidence
file and are gated by `sim_input` (the imputed volume expansion and other imputed items are never read).

`UA_W_K` is a CASE INPUT with no evidence behind it (the dominant uncertainty); results are not engineering performance.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import yaml

from .pcm_node import PCMProperties
from .pcm_volume import CASES, EVIDENCE_PATH, PCMVolumeBasis, PCMVolumeError, basis_from_evidence, tank_with_displacement
from .tank_mixed import Tank


class PCMCaseError(ValueError):
    """Invalid or ineligible PCM case input."""


_REPORTED_PROPS = ("Tm_melting_C", "latent_heat_kJ_kg", "Cp_solid_kJ_kgK", "Cp_liquid_kJ_kgK")


def _entry(data: dict, key: str, prop: str) -> dict:
    try:
        return data["pcms"][key]["properties"][prop]
    except KeyError as e:
        raise PCMCaseError(f"{key}.{prop} not found in the evidence file") from e


def props_from_evidence(key: str, mass_kg: float, supercooling_K: float | None = None,
                        evidence_path: Path | str | None = None) -> PCMProperties:
    """`PCMProperties` of OM46/OM49 from the evidence file (read only; every value must be a REPORTED sim_input).

    supercooling_K: None -> the evidence value, only when it is a plain simulation input (OM46). A given value must equal the
    evidence value or one of its listed `sensitivity_cases_K` (OM49: 1 / 3.5 / 6 K); nothing else is accepted (no invented cases)."""
    data = yaml.safe_load(Path(evidence_path or EVIDENCE_PATH).read_text(encoding="utf-8"))
    vals = {}
    for p in _REPORTED_PROPS:
        e = _entry(data, key, p)
        if e.get("sim_input") is not True or "value" not in e or e.get("label") != "REPORTED":
            raise PCMCaseError(f"{key}.{p} is not an eligible simulation input (label={e.get('label')!r}, "
                               f"sim_input={e.get('sim_input')!r})")
        vals[p] = float(e["value"])
    sc = _entry(data, key, "supercooling_K")
    allowed = {float(sc["value"]), *[float(x) for x in sc.get("sensitivity_cases_K", [])]}
    if sc.get("sim_input") not in (True, "with_sensitivity"):
        raise PCMCaseError(f"{key}.supercooling_K is not eligible (sim_input={sc.get('sim_input')!r})")
    if supercooling_K is None:
        if sc.get("sim_input") is not True:
            raise PCMCaseError(f"{key}: supercooling is a sensitivity parameter; choose one of {sorted(allowed)} explicitly")
        s = float(sc["value"])
    else:
        s = float(supercooling_K)
        if not any(math.isclose(s, a, rel_tol=0.0, abs_tol=1e-12) for a in allowed):
            raise PCMCaseError(f"{key}: supercooling {s} K is not an evidence value or sensitivity case {sorted(allowed)}")
    return PCMProperties(key, mass_kg, vals["Tm_melting_C"], s, vals["latent_heat_kJ_kg"] * 1000.0,
                         vals["Cp_solid_kJ_kgK"] * 1000.0, vals["Cp_liquid_kJ_kgK"] * 1000.0)


@dataclass(frozen=True)
class PCMCase:
    """One PCM scenario. No defaults."""
    key: str
    mass_kg: float
    k_case: str                 # displacement case of pcm_volume: "k1.00" | "k1.10" | "k_min"
    UA_W_K: float               # PCM-water conductance (CASE INPUT, no evidence); >= 0 (0 = inert displacement control)
    supercooling_K: float | None
    evidence_path: Path | str | None = None

    def __post_init__(self):
        if self.k_case not in CASES:
            raise PCMCaseError(f"k_case must be one of {CASES}, got {self.k_case!r}")
        ua = self.UA_W_K
        if isinstance(ua, bool) or not isinstance(ua, (int, float)) or not math.isfinite(ua) or ua < 0.0:
            raise PCMCaseError(f"UA_W_K must be a finite number >= 0, got {ua!r}")
        self.props()                                    # validates key, mass, supercooling and eligibility now
        self.basis()

    @classmethod
    def from_specific_conductance(cls, key: str, mass_kg: float, k_case: str, u_W_per_K_per_kg: float,
                                  supercooling_K: float | None, evidence_path=None) -> "PCMCase":
        """UA_pcm = u * mass (u in W/(K kg), a CASE INPUT)."""
        if isinstance(u_W_per_K_per_kg, bool) or not isinstance(u_W_per_K_per_kg, (int, float)) or not math.isfinite(
                u_W_per_K_per_kg) or u_W_per_K_per_kg < 0:
            raise PCMCaseError(f"u must be a finite number >= 0, got {u_W_per_K_per_kg!r}")
        return cls(key, mass_kg, k_case, u_W_per_K_per_kg * mass_kg, supercooling_K, evidence_path)

    def props(self) -> PCMProperties:
        return props_from_evidence(self.key, self.mass_kg, self.supercooling_K, self.evidence_path)

    def basis(self) -> PCMVolumeBasis:
        try:
            return basis_from_evidence(self.key, self.mass_kg, self.k_case, self.evidence_path)
        except PCMVolumeError as e:
            raise PCMCaseError(str(e)) from e

    def displaced_tank(self, plain_tank: Tank) -> Tank:
        """The same physical tank with this case's displaced volume removed from the water (never double-applied)."""
        if plain_tank.displaced_volume_L != 0.0:
            raise PCMCaseError("the tank passed in is already displaced; pass the plain nominal tank")
        return tank_with_displacement(plain_tank, self.basis())

    def inert(self) -> "PCMCase":
        """Same displacement and PCM, UA_pcm = 0 (the inert-displacement control)."""
        return PCMCase(self.key, self.mass_kg, self.k_case, 0.0, self.supercooling_K, self.evidence_path)
