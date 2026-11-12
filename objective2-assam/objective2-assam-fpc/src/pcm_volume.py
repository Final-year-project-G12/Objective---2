"""PCM volume accounting for the mixed tank (Phase 5B-3). PROVISIONAL, energy-only research model.

This module only decides HOW MUCH OF THE NOMINAL TANK VOLUME THE PCM TAKES from the water. It approves nothing about capsule
geometry, pressure, headspace, material safety or engineering feasibility.

EQUATIONS (litres unless stated; m in kg, densities in kg/m3):
    V_s  = 1000*m/rho_s                 solid PCM volume                        (from REPORTED densities)
    V_l  = 1000*m/rho_l                 fully melted PCM volume                 (from REPORTED densities)
    eps  = rho_s/rho_l - 1              apparent melt expansion                 (DERIVED, diagnostic only)
    D    = k*V_s                        displaced volume; k >= 1 is a LUMP ALLOWANCE
    V_w  = V_nom - D                    water volume;  M_w = rho_w*V_w/1000;  C_w = M_w*cp_w   (in tank_mixed.Tank)

Three allowance cases (reviewer-approved):
    k = 1.00   base: solid-volume displacement.
    k = 1.10   sensitivity.
    k = k_min = rho_s/rho_l   (calculated per PCM): the MATHEMATICAL MINIMUM that holds the fully melted PCM volume. Its
               fully-melted volume margin is ~0 L by construction. It is NOT a safe engineering design allowance.

k is ONLY a lump allowance for unmodelled shell, packing and voids. It is never a capsule thickness, a verified capsule volume
or a void fraction. Nominal tank volume, geometry, loss area and UA_tank do NOT change with the displacement. Water mass is
held CONSTANT while the PCM melts; no expansion vessel, water expulsion or pressure model exists. The melt-state PCM volume
V_p(phi) = V_s + phi*(V_l - V_s) (linear mixing, ASSUMED) and its margin D - V_p(phi) are DIAGNOSTICS: they never alter any mass,
volume or energy and nothing is clipped. PCM mass never adds tank capacity: the PCM enters the energy balance only through its
enthalpy (`pcm_node`). Densities carry no stated temperature in the source; water density is the constant of the configuration.

EXCLUDED (never used here): the imputed volume-expansion values (13.1 % OM46, 12.5 % OM49), capsule/shell thickness or volume,
headspace, fill fraction, pressure, safety limits, water temperature-dependence of density.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from .tank_mixed import Tank

# provenance labels (closed set)
REPORTED_DB = "REPORTED_DB"      # value in the frozen database / evidence file, primary datasheet citation still MISSING
DERIVED = "DERIVED"              # arithmetic on reported values only
ASSUMED = "ASSUMED"              # modelling assumption, not evidence
CASE_INPUT = "CASE_INPUT"        # chosen scenario input (not a property of the material)
EXCLUDED = "EXCLUDED"            # deliberately not used
LABELS = frozenset({REPORTED_DB, DERIVED, ASSUMED, CASE_INPUT, EXCLUDED})

CASE_BASE, CASE_SENS, CASE_KMIN = "k1.00", "k1.10", "k_min"
K_BASE, K_SENS = 1.00, 1.10
CASES = (CASE_BASE, CASE_SENS, CASE_KMIN)

EXCLUDED_ITEMS = ("imputed volume expansion (13.1 % OM46 / 12.5 % OM49)", "capsule or shell thickness / volume", "headspace",
                  "fill fraction", "pressure", "safety limits", "water expulsion / expansion vessel",
                  "temperature dependence of water density")

EVIDENCE_PATH = Path(__file__).resolve().parents[1] / "configs" / "pcm_input_evidence_assam.yaml"
_MARGIN_TOL_L = 1e-9


class PCMVolumeError(ValueError):
    """Invalid or ineligible volume input."""


def _pos(name: str, x) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
        raise PCMVolumeError(f"{name} must be a finite number > 0, got {x!r}")
    return float(x)


def evidence_value(key: str, prop: str, evidence_path: Path | str | None = None) -> float:
    """Read ONE property of OM46/OM49 from the evidence file (read only), only if it is simulation-eligible.

    Raises PCMVolumeError for an ineligible property (e.g. the imputed `volume_expansion_percent`: sim_input false, NOT_READY)."""
    data = yaml.safe_load(Path(evidence_path or EVIDENCE_PATH).read_text(encoding="utf-8"))
    try:
        entry = data["pcms"][key]["properties"][prop]
    except KeyError as e:
        raise PCMVolumeError(f"{key}.{prop} not found in the evidence file") from e
    if entry.get("sim_input") is not True or "value" not in entry or entry.get("label") != "REPORTED":
        raise PCMVolumeError(f"{key}.{prop} is not an eligible simulation input (label={entry.get('label')!r}, "
                             f"sim_input={entry.get('sim_input')!r}, status={entry.get('status')!r})")
    return float(entry["value"])


@dataclass(frozen=True)
class PCMVolumeBasis:
    """Volume basis of one PCM case. No defaults: every field must be supplied."""
    name: str
    mass_kg: float
    rho_solid_kg_m3: float
    rho_liquid_kg_m3: float
    k_allowance: float
    case: str

    def __post_init__(self):
        _pos("mass_kg", self.mass_kg)
        _pos("rho_solid_kg_m3", self.rho_solid_kg_m3)
        _pos("rho_liquid_kg_m3", self.rho_liquid_kg_m3)
        k = _pos("k_allowance", self.k_allowance)
        if k < 1.0:
            raise PCMVolumeError(f"k_allowance must be >= 1 (the PCM cannot occupy less than its own solid volume), got {k}")
        if self.case not in CASES:
            raise PCMVolumeError(f"case must be one of {CASES}, got {self.case!r}")
        expected = {CASE_BASE: K_BASE, CASE_SENS: K_SENS, CASE_KMIN: self.k_min}[self.case]
        if not math.isclose(k, expected, rel_tol=1e-12, abs_tol=0.0):
            raise PCMVolumeError(f"k_allowance {k} does not match case {self.case!r} (expected {expected}); a mislabelled "
                                 "allowance is refused")

    # ---- reported-density volumes
    @property
    def solid_volume_L(self) -> float:
        return 1000.0 * self.mass_kg / self.rho_solid_kg_m3

    @property
    def liquid_volume_L(self) -> float:
        return 1000.0 * self.mass_kg / self.rho_liquid_kg_m3

    @property
    def density_expansion_fraction(self) -> float:
        """DERIVED apparent melt expansion rho_s/rho_l - 1 (diagnostic; NOT the imputed volume-expansion column)."""
        return self.rho_solid_kg_m3 / self.rho_liquid_kg_m3 - 1.0

    @property
    def k_min(self) -> float:
        """Mathematical minimum allowance holding the fully melted volume: max(1, rho_s/rho_l). Not an engineering allowance."""
        return max(1.0, self.rho_solid_kg_m3 / self.rho_liquid_kg_m3)

    @property
    def displaced_volume_L(self) -> float:
        return self.k_allowance * self.solid_volume_L

    # ---- diagnostics only (never feed back into mass, volume or energy)
    def pcm_volume_L(self, liquid_fraction: float) -> float:
        if not 0.0 <= liquid_fraction <= 1.0:
            raise PCMVolumeError("liquid_fraction must be in [0, 1]")
        return self.solid_volume_L + liquid_fraction * (self.liquid_volume_L - self.solid_volume_L)   # linear mixing: ASSUMED

    def margin_L(self, liquid_fraction: float) -> float:
        """Displaced volume minus the PCM volume at that melt state; negative = the allowance is smaller than the PCM."""
        return self.displaced_volume_L - self.pcm_volume_L(liquid_fraction)

    @property
    def fully_melted_margin_L(self) -> float:
        return self.margin_L(1.0)

    @property
    def minimum_margin_L(self) -> float:
        return min(self.margin_L(0.0), self.margin_L(1.0))

    @property
    def holds_fully_melted_pcm(self) -> bool:
        """True if D >= V_l (within 1e-9 L). At k_min this is true with ~0 margin: a mathematical bound, not a safe design."""
        return self.fully_melted_margin_L >= -_MARGIN_TOL_L

    def water_volume_L(self, nominal_volume_L: float) -> float:
        return _pos("nominal_volume_L", nominal_volume_L) - self.displaced_volume_L

    @property
    def labels(self) -> dict:
        return {"mass_kg": CASE_INPUT, "rho_solid_kg_m3": REPORTED_DB, "rho_liquid_kg_m3": REPORTED_DB,
                "solid_volume_L": DERIVED, "liquid_volume_L": DERIVED, "density_expansion_fraction": DERIVED,
                "k_allowance": ASSUMED if self.case != CASE_KMIN else DERIVED,
                "displaced_volume_L": ASSUMED, "linear_mixing_pcm_volume": ASSUMED,
                "constant_water_mass_during_melting": ASSUMED, "volume_expansion_percent_imputed": EXCLUDED}

    @property
    def disclaimer(self) -> str:
        extra = (" k_min is a mathematical minimum with ~0 fully melted volume margin, not a safe engineering design allowance."
                 if self.case == CASE_KMIN else "")
        return ("k is a lump allowance for unmodelled shell, packing and voids; it is not a capsule thickness or a verified "
                "capsule volume. Provisional energy-only model; no feasibility, pressure, headspace or safety claim." + extra)


def basis_from_evidence(key: str, mass_kg: float, case: str, evidence_path: Path | str | None = None) -> PCMVolumeBasis:
    """Build the volume basis of OM46/OM49 from the REPORTED solid/liquid densities (sim_input-gated, read only)."""
    rho_s = evidence_value(key, "density_solid_kg_m3", evidence_path)
    rho_l = evidence_value(key, "density_liquid_kg_m3", evidence_path)
    if case == CASE_BASE:
        k = K_BASE
    elif case == CASE_SENS:
        k = K_SENS
    elif case == CASE_KMIN:
        k = max(1.0, rho_s / rho_l)
    else:
        raise PCMVolumeError(f"unknown displacement case {case!r}; choose one of {CASES}")
    return PCMVolumeBasis(key, mass_kg, rho_s, rho_l, k, case)


def tank_with_displacement(tank: Tank, basis: PCMVolumeBasis) -> Tank:
    """The same physical tank (nominal volume, geometry, loss area, UA) with the PCM's displaced volume removed from the water."""
    return replace(tank, displaced_volume_L=basis.displaced_volume_L)
