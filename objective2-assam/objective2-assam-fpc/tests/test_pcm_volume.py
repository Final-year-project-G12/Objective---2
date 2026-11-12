"""Phase 5B-3 tests: PCM displacement of tank water and physical-volume accounting (PROVISIONAL, energy-only).

k is only a lump allowance for unmodelled shell, packing and voids; k_min = rho_s/rho_l is a mathematical minimum (~0 fully melted
margin), not an engineering allowance. These tests also guard: no imputed expansion, no PCM mass as tank capacity, nominal volume,
geometry, loss area and UA unchanged, and bit-identical water-only behaviour.
"""
import dataclasses
import hashlib
import math
import shutil
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import yaml

from src import pcm_volume as pv
from src.collector_fpc import CollectorParams
from src.pcm_node import PCMNode
from src.pcm_volume import (ASSUMED, CASE_BASE, CASE_KMIN, CASE_SENS, CASES, DERIVED, EXCLUDED, LABELS, REPORTED_DB,
                            PCMVolumeBasis, PCMVolumeError, basis_from_evidence, evidence_value, tank_with_displacement)
from src.simulate import run_window
from src.tank_mixed import Tank, TankGeometry, WaterProps, step, tank_geometry
from tests.common import CFG
from tests.test_pcm_coupling import TestFullEnergyBalance, run_ledgered, tank as small_tank
from tests.test_pcm_node import evidence_props
from tests.test_spinup import DEM, synthetic_block

ROOT = Path(__file__).resolve().parents[1]
FROZEN_DB = ROOT.parent / "phase0_input_package" / "objective1_frozen" / "pcm" / "pcm_database_final.csv"
WATER = WaterProps(4186.0, 1000.0)
PLAIN = Tank(500.0, 2.0, 0.8, WATER)
DT = 300.0

# hand values: m/rho*1000 (litres)
VS = {("OM46", 50.0): 54.526, ("OM46", 75.0): 81.788, ("OM46", 100.0): 109.051,
      ("OM49", 50.0): 61.275, ("OM49", 75.0): 91.912, ("OM49", 100.0): 122.549}
VL = {("OM46", 50.0): 56.818, ("OM46", 75.0): 85.227, ("OM46", 100.0): 113.636,
      ("OM49", 50.0): 64.103, ("OM49", 75.0): 96.154, ("OM49", 100.0): 128.205}
RHO = {"OM46": (917.0, 880.0), "OM49": (816.0, 780.0)}


# ====================================================================================================== formulas / evidence
class TestVolumeFormulas(unittest.TestCase):
    def test_solid_and_liquid_volumes_against_hand_values(self):
        for (key, m), vs in VS.items():
            b = basis_from_evidence(key, m, CASE_BASE)
            with self.subTest(key=key, m=m):
                self.assertAlmostEqual(b.solid_volume_L, vs, places=3)
                self.assertAlmostEqual(b.liquid_volume_L, VL[(key, m)], places=3)
                self.assertAlmostEqual(b.solid_volume_L, 1000.0 * m / RHO[key][0], places=12)

    def test_densities_equal_the_frozen_database_read_only(self):
        fz = pd.read_csv(FROZEN_DB, encoding="utf-8").set_index("product_name")
        for key, pid in (("OM46", 9), ("OM49", 13)):
            row = fz[fz.pcm_id == pid].iloc[0]
            self.assertEqual(float(row.density_solid_kg_m3), RHO[key][0])
            self.assertEqual(float(row.density_liquid_kg_m3), RHO[key][1])
            self.assertEqual(evidence_value(key, "density_solid_kg_m3"), RHO[key][0])
            self.assertEqual(evidence_value(key, "density_liquid_kg_m3"), RHO[key][1])

    def test_frozen_database_hash_unchanged(self):
        want = yaml.safe_load((ROOT / "configs" / "pcm_input_evidence_assam.yaml").read_text(encoding="utf-8"))["sources"]["frozen_database"]["sha256"]
        self.assertEqual(hashlib.sha256(FROZEN_DB.read_bytes()).hexdigest(), want)
        self.assertTrue(want.startswith("0392633f"))

    def test_derived_melt_expansion_from_reported_densities(self):
        self.assertAlmostEqual(basis_from_evidence("OM46", 50.0, CASE_BASE).density_expansion_fraction, 917 / 880 - 1, places=12)
        self.assertAlmostEqual(basis_from_evidence("OM49", 50.0, CASE_BASE).density_expansion_fraction, 816 / 780 - 1, places=12)
        self.assertAlmostEqual(basis_from_evidence("OM46", 50.0, CASE_BASE).density_expansion_fraction, 0.0420, places=4)
        self.assertAlmostEqual(basis_from_evidence("OM49", 50.0, CASE_BASE).density_expansion_fraction, 0.0462, places=4)

    def test_three_allowance_cases_and_k_min_per_pcm(self):
        self.assertEqual(CASES, (CASE_BASE, CASE_SENS, CASE_KMIN))
        for key, (rs, rl) in RHO.items():
            ks = [basis_from_evidence(key, 75.0, c).k_allowance for c in CASES]
            self.assertEqual(ks[0], 1.00)
            self.assertEqual(ks[1], 1.10)
            self.assertEqual(ks[2], rs / rl)                                      # calculated separately for each PCM
        self.assertNotEqual(basis_from_evidence("OM46", 75.0, CASE_KMIN).k_allowance, basis_from_evidence("OM49", 75.0, CASE_KMIN).k_allowance)

    def test_displaced_volume_is_k_times_solid_volume(self):
        for key in RHO:
            for m in (50.0, 75.0, 100.0):
                for c in CASES:
                    b = basis_from_evidence(key, m, c)
                    self.assertEqual(b.displaced_volume_L, b.k_allowance * b.solid_volume_L)

    def test_no_defaults_and_validation(self):
        for f in dataclasses.fields(PCMVolumeBasis):
            self.assertIs(f.default, dataclasses.MISSING, f.name)
            self.assertIs(f.default_factory, dataclasses.MISSING, f.name)
        with self.assertRaises(TypeError):
            PCMVolumeBasis("x", 50.0, 917.0, 880.0, 1.0)                           # case omitted
        good = dict(name="x", mass_kg=50.0, rho_solid_kg_m3=917.0, rho_liquid_kg_m3=880.0, k_allowance=1.0, case=CASE_BASE)
        for bad in (dict(mass_kg=0.0), dict(mass_kg=-1.0), dict(mass_kg=float("nan")), dict(mass_kg=True), dict(rho_solid_kg_m3=0.0),
                    dict(rho_liquid_kg_m3=float("inf")), dict(k_allowance=0.99), dict(k_allowance=float("nan")), dict(case="k2"),
                    dict(rho_solid_kg_m3="917")):
            with self.subTest(bad=bad), self.assertRaises(PCMVolumeError):
                PCMVolumeBasis(**{**good, **bad})
        PCMVolumeBasis(**good)

    def test_mislabelled_allowance_is_refused(self):
        good = dict(name="x", mass_kg=50.0, rho_solid_kg_m3=917.0, rho_liquid_kg_m3=880.0)
        with self.assertRaises(PCMVolumeError):
            PCMVolumeBasis(**good, k_allowance=1.5, case=CASE_KMIN)               # not really k_min
        with self.assertRaises(PCMVolumeError):
            PCMVolumeBasis(**good, k_allowance=1.2, case=CASE_SENS)
        with self.assertRaises(PCMVolumeError):
            PCMVolumeBasis(**good, k_allowance=1.0, case=CASE_SENS)
        with self.assertRaises(PCMVolumeError):
            basis_from_evidence("OM46", 50.0, "k1.25")

    def test_unknown_pcm_or_property_rejected(self):
        with self.assertRaises(PCMVolumeError):
            evidence_value("OM99", "density_solid_kg_m3")
        with self.assertRaises(PCMVolumeError):
            evidence_value("OM46", "no_such_property")


class TestEvidenceGate(unittest.TestCase):
    def test_imputed_volume_expansion_is_refused(self):
        for key in ("OM46", "OM49"):
            with self.assertRaisesRegex(PCMVolumeError, "not an eligible simulation input"):
                evidence_value(key, "volume_expansion_percent")

    def test_imputed_values_never_appear_in_any_output(self):
        for key in RHO:
            for c in CASES:
                b = basis_from_evidence(key, 75.0, c)
                text = repr(b) + b.disclaimer + repr(b.labels) + repr([getattr(b, a) for a in (
                    "solid_volume_L", "liquid_volume_L", "density_expansion_fraction", "displaced_volume_L", "k_allowance", "k_min")])
                for imputed in ("13.1", "12.5"):
                    self.assertNotIn(imputed, text)
                for v in (0.131, 0.125, 1.131, 1.125):
                    self.assertNotAlmostEqual(b.k_allowance, v, places=6)
                    self.assertNotAlmostEqual(b.density_expansion_fraction, v, places=6)

    def test_ineligible_density_in_a_modified_copy_is_refused(self):
        src = yaml.safe_load((ROOT / "configs" / "pcm_input_evidence_assam.yaml").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            for mutate, label in ((lambda e: e.update(sim_input=False), "sim_input false"),
                                  (lambda e: e.update(label="IMPUTED"), "imputed label"),
                                  (lambda e: e.pop("value"), "no value")):
                d = yaml.safe_load(yaml.safe_dump(src))
                mutate(d["pcms"]["OM46"]["properties"]["density_solid_kg_m3"])
                path = Path(td) / "ev.yaml"
                path.write_text(yaml.safe_dump(d), encoding="utf-8")
                with self.subTest(label), self.assertRaises(PCMVolumeError):
                    basis_from_evidence("OM46", 50.0, CASE_BASE, evidence_path=path)

    def test_labels_cover_every_quantity_with_the_closed_set(self):
        for c in CASES:
            lab = basis_from_evidence("OM46", 50.0, c).labels
            self.assertTrue(set(lab.values()) <= LABELS)
            self.assertEqual(lab["rho_solid_kg_m3"], REPORTED_DB)
            self.assertEqual(lab["rho_liquid_kg_m3"], REPORTED_DB)
            self.assertEqual(lab["density_expansion_fraction"], DERIVED)
            self.assertEqual(lab["displaced_volume_L"], ASSUMED)
            self.assertEqual(lab["linear_mixing_pcm_volume"], ASSUMED)
            self.assertEqual(lab["constant_water_mass_during_melting"], ASSUMED)
            self.assertEqual(lab["volume_expansion_percent_imputed"], EXCLUDED)
        self.assertEqual(basis_from_evidence("OM46", 50.0, CASE_BASE).labels["k_allowance"], ASSUMED)
        self.assertEqual(basis_from_evidence("OM46", 50.0, CASE_SENS).labels["k_allowance"], ASSUMED)
        self.assertEqual(basis_from_evidence("OM46", 50.0, CASE_KMIN).labels["k_allowance"], DERIVED)

    def test_disclaimers(self):
        for c in CASES:
            d = basis_from_evidence("OM49", 75.0, c).disclaimer
            self.assertIn("lump allowance for unmodelled shell, packing and voids", d)
            self.assertIn("not a capsule thickness or a verified capsule volume", d)
            self.assertIn("no feasibility", d)
        self.assertIn("mathematical minimum", basis_from_evidence("OM49", 75.0, CASE_KMIN).disclaimer)
        self.assertIn("not a safe engineering design allowance", basis_from_evidence("OM49", 75.0, CASE_KMIN).disclaimer)
        self.assertNotIn("k_min", basis_from_evidence("OM49", 75.0, CASE_BASE).disclaimer)
        self.assertTrue(any("volume expansion" in x for x in pv.EXCLUDED_ITEMS))

    def test_module_has_no_shell_headspace_or_pressure_parameters(self):
        names = {f.name for f in dataclasses.fields(PCMVolumeBasis)}
        for forbidden in ("shell", "thickness", "headspace", "fill", "pressure", "void", "expansion"):
            self.assertFalse(any(forbidden in n for n in names), forbidden)


class TestDiagnosticsOnly(unittest.TestCase):
    def test_melt_state_volume_and_margins(self):
        for key in RHO:
            for m in (50.0, 75.0, 100.0):
                b = basis_from_evidence(key, m, CASE_BASE)
                self.assertEqual(b.pcm_volume_L(0.0), b.solid_volume_L)
                self.assertAlmostEqual(b.pcm_volume_L(1.0), b.liquid_volume_L, places=12)
                v = [b.pcm_volume_L(i / 10) for i in range(11)]
                self.assertTrue(all(y > x for x, y in zip(v, v[1:])))
                self.assertAlmostEqual(b.margin_L(0.0), 0.0, places=12)               # base case: exactly the solid volume
                with self.assertRaises(PCMVolumeError):
                    b.pcm_volume_L(1.01)

    def test_base_case_is_not_volume_consistent_sensitivity_is_kmin_is_zero_margin(self):
        for key in RHO:
            for m in (50.0, 75.0, 100.0):
                base, sens, kmin = (basis_from_evidence(key, m, c) for c in CASES)
                self.assertLess(base.fully_melted_margin_L, -2.0)                     # allowance smaller than melted PCM
                self.assertFalse(base.holds_fully_melted_pcm)
                self.assertGreater(sens.fully_melted_margin_L, 3.0)
                self.assertTrue(sens.holds_fully_melted_pcm)
                self.assertAlmostEqual(kmin.fully_melted_margin_L, 0.0, delta=1e-9)   # ~0 margin by construction
                self.assertTrue(kmin.holds_fully_melted_pcm)
                self.assertEqual(kmin.minimum_margin_L, min(kmin.margin_L(0.0), kmin.margin_L(1.0)))
                self.assertAlmostEqual(kmin.displaced_volume_L, kmin.liquid_volume_L, places=9)

    def test_k_min_is_the_threshold(self):
        b = basis_from_evidence("OM46", 100.0, CASE_KMIN)
        below = 1000.0 * 100.0 / 917.0 * (b.k_min - 1e-6)
        self.assertLess(below, b.liquid_volume_L)
        self.assertGreaterEqual(b.k_min * b.solid_volume_L, b.liquid_volume_L - 1e-9)

    def test_diagnostics_never_change_the_displacement(self):
        b = basis_from_evidence("OM46", 75.0, CASE_BASE)
        d0 = b.displaced_volume_L
        for phi in (0.0, 0.3, 1.0):
            b.margin_L(phi)
            b.pcm_volume_L(phi)
        self.assertEqual(b.displaced_volume_L, d0)                                    # no clipping, no feedback
        self.assertEqual(tank_with_displacement(PLAIN, b).displaced_volume_L, d0)


# ====================================================================================================== Tank
class TestTankDisplacement(unittest.TestCase):
    def test_displaced_volume_is_the_final_optional_parameter_defaulting_to_zero(self):
        fields = dataclasses.fields(Tank)
        self.assertEqual([f.name for f in fields], ["volume_L", "h_over_d", "u_W_m2K", "water", "geometry", "displaced_volume_L"])
        self.assertEqual(fields[-1].default, 0.0)

    def test_existing_construction_forms_remain_valid_and_unchanged(self):
        g = tank_geometry(500.0, 2.0)
        for t in (Tank(500.0, 2.0, 0.8, WATER), Tank(500.0, 2.0, 0.8, WATER, g), Tank(volume_L=500.0, h_over_d=2.0, u_W_m2K=0.8, water=WATER, geometry=g),
                  Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=0.0)):
            self.assertEqual(t.mass_kg, 1000.0 * g.volume_m3)                          # exactly the Phase 5A expression
            self.assertEqual(t.capacity_J_K, 1000.0 * g.volume_m3 * 4186.0)
            self.assertEqual(t.displaced_volume_L, 0.0)
            self.assertEqual(t.water_volume_L, 500.0)

    def test_invalid_displacement_rejected(self):
        for bad in (-0.1, float("nan"), float("inf"), 500.0, 600.0, True, "10", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=bad)
        Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=499.9)

    def test_water_mass_and_capacity_follow_the_displacement(self):
        for d in (54.5, 100.0, 134.8):
            t = Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=d)
            self.assertAlmostEqual(t.water_volume_L, 500.0 - d, places=12)
            self.assertAlmostEqual(t.mass_kg, 500.0 - d, places=9)                     # 1 kg/L
            self.assertAlmostEqual(t.capacity_J_K, (500.0 - d) * 4186.0, places=6)

    def test_nominal_volume_geometry_loss_area_and_UA_unchanged(self):
        for key in RHO:
            for c in CASES:
                b = basis_from_evidence(key, 100.0, c)
                t = tank_with_displacement(PLAIN, b)
                self.assertEqual(t.volume_L, 500.0)
                self.assertEqual(t.geometry, PLAIN.geometry)
                self.assertEqual(t.geometry.area_total_m2, PLAIN.geometry.area_total_m2)
                self.assertEqual(t.UA_W_K, PLAIN.UA_W_K)
                self.assertEqual(t.h_over_d, PLAIN.h_over_d)
                self.assertEqual(t.u_W_m2K, PLAIN.u_W_m2K)

    def test_pcm_mass_is_never_added_to_tank_capacity(self):
        for key in RHO:
            for m in (50.0, 75.0, 100.0):
                for c in CASES:
                    b = basis_from_evidence(key, m, c)
                    t = tank_with_displacement(PLAIN, b)
                    self.assertLess(t.capacity_J_K, PLAIN.capacity_J_K)
                    self.assertAlmostEqual(PLAIN.capacity_J_K - t.capacity_J_K, 1000.0 * 4186.0 * b.displaced_volume_L / 1000.0, delta=1e-6)

    def test_tank_is_immutable(self):
        t = Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=50.0)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            t.displaced_volume_L = 0.0

    def test_pcm_none_step_is_bit_identical_with_explicit_zero_displacement(self):
        a = step(55.0, 600.0, 25.0, 18.0, 0.02, DT, Tank(500.0, 2.0, 0.8, WATER), CollectorParams(5.0, 0.75, 4.5, 10.0), 75.0)
        b = step(55.0, 600.0, 25.0, 18.0, 0.02, DT, Tank(500.0, 2.0, 0.8, WATER, displaced_volume_L=0.0), CollectorParams(5.0, 0.75, 4.5, 10.0), 75.0)
        for f in dataclasses.fields(a):
            self.assertEqual(getattr(a, f.name), getattr(b, f.name), f.name)


# ====================================================================================================== inert-displacement control
class TestInertDisplacementControl(unittest.TestCase):
    """UA_pcm = 0: the PCM exchanges no heat, so the run isolates the water-mass penalty of the displaced volume."""

    def test_inert_pcm_loss_only_matches_closed_form_with_reduced_water_mass(self):
        for c in CASES:
            b = basis_from_evidence("OM46", 100.0, c)
            t = tank_with_displacement(PLAIN, b)
            col = CollectorParams(2.0, 0.75, 4.5, 10.0)
            pc = PCMNode.solid_at(evidence_props("OM46", 100.0, 2.0), 30.0)
            H0, T, Tref = pc.H_J, 70.0, 70.0
            K, ua, T_env = t.capacity_J_K / DT, t.UA_W_K, 20.0
            for _ in range(24):
                r = step(T, 0.0, T_env, 15.0, 0.0, DT, t, col, 75.0, None, 1.0, pcm=pc, UA_pcm_W_K=0.0)
                Tref = (K * Tref + ua * T_env) / (K + ua)                              # backward-Euler loss-only, reduced mass
                T, pc = r.T_new_C, r.pcm
                self.assertAlmostEqual(T, Tref, places=10)
                self.assertEqual(r.Q_pcm_W, 0.0)
            with self.subTest(case=c):
                self.assertEqual(pc.H_J, H0)                                           # the PCM did not move at all
                self.assertEqual(pc.mode, "SOLID")

    def test_inert_displacement_equals_water_only_displaced_tank_bit_for_bit(self):
        t = tank_with_displacement(PLAIN, basis_from_evidence("OM49", 75.0, CASE_SENS))
        col = CollectorParams(5.0, 0.75, 4.5, 10.0)
        pc = PCMNode.solid_at(evidence_props("OM49", 75.0, 3.5), 30.0)
        for G, md in ((700.0, 0.0), (0.0, 0.03), (300.0, 0.03)):
            a = step(40.0, G, 25.0, 18.0, md, DT, t, col, 75.0)
            b = step(40.0, G, 25.0, 18.0, md, DT, t, col, 75.0, pcm=pc, UA_pcm_W_K=0.0)
            for f in ("T_new_C", "T_mean_C", "Q_u_W", "Q_load_W", "Q_loss_W", "Q_store_W"):
                self.assertEqual(getattr(a, f), getattr(b, f), f)

    def test_water_mass_penalty_displaced_tank_cools_and_heats_faster_with_same_UA(self):
        t = tank_with_displacement(PLAIN, basis_from_evidence("OM46", 100.0, CASE_BASE))
        col = CollectorParams(2.0, 0.75, 4.5, 10.0)
        Td = Tp = 70.0
        for _ in range(48):
            Td = step(Td, 0.0, 20.0, 15.0, 0.0, DT, t, col, 75.0).T_new_C
            Tp = step(Tp, 0.0, 20.0, 15.0, 0.0, DT, PLAIN, col, 75.0).T_new_C
        self.assertLess(Td, Tp)                                                        # less water mass, same loss area
        Td2 = step(30.0, 800.0, 25.0, 18.0, 0.0, DT, t, CollectorParams(5.0, 0.75, 4.5, 10.0), 75.0)
        Tp2 = step(30.0, 800.0, 25.0, 18.0, 0.0, DT, PLAIN, CollectorParams(5.0, 0.75, 4.5, 10.0), 75.0)
        self.assertGreater(Td2.T_new_C, Tp2.T_new_C)

    def test_draw_mixing_on_the_reduced_mass_matches_analytic(self):
        t = tank_with_displacement(PLAIN, basis_from_evidence("OM46", 100.0, CASE_KMIN))
        t0 = Tank(500.0, 2.0, 0.0, WATER, displaced_volume_L=t.displaced_volume_L)     # no loss: pure mixing
        md = 100.0 / 3600.0
        r = step(60.0, 0.0, 20.0, 15.0, md, DT, t0, CollectorParams(2.0, 0.75, 4.5, 10.0), 75.0)
        K, ml = t0.capacity_J_K / DT, md * 4186.0
        self.assertAlmostEqual(r.T_new_C, (K * 60.0 + ml * 15.0) / (K + ml), places=12)
        self.assertAlmostEqual(r.T_mean_C, r.T_new_C, places=12)


# ====================================================================================================== integration
class TestDisplacedBalances(unittest.TestCase):
    """Full water + PCM balance on displaced tanks: collector - draws - losses = d(reduced water energy) + d(PCM enthalpy)."""

    def setUp(self):
        self.bal = TestFullEnergyBalance("test_three_day_balance_with_both_directions")

    def test_three_day_balance_for_every_k_case_both_pcms(self):
        for key in RHO:
            for c in CASES:
                b = basis_from_evidence(key, 75.0, c)
                t = tank_with_displacement(Tank(500.0, 2.0, 0.8, WATER), b)
                p = evidence_props(key, 75.0, 2.0 if key == "OM46" else 3.5)
                res = self.bal.check_balance(PCMNode.solid_at(p, 20.0), 3.0 * 75.0, 5.0, 72.0, tk=t)
                X = [r.Q_pcm_W for _, r in res["rows"]]
                with self.subTest(key=key, case=c):
                    self.assertGreater(sum(x > 0 for x in X), 100)
                    self.assertGreater(sum(x < 0 for x in X), 100)
                    self.assertLess(res["rel"], 1e-12)
                    self.assertLess(res["cl"]["residual_rel"], 1e-12)
                    self.assertAlmostEqual(res["cl"]["delta_stored_J"], res["dU"], delta=1e-6)
                    self.assertAlmostEqual(res["cl"]["delta_stored_J"],
                                           (500.0 - b.displaced_volume_L) * 4186.0 * (res["rows"][-1][1].T_new_C - 20.0), delta=1e-3)
                    self.assertLess(abs(res["cl"]["pcm_ledger_gap_J"]), 1e-4)
                    # using the full 500 L capacity in the balance would NOT close: the reduced capacity is what the model uses
                    wrong = abs(res["E_col"] - res["E_load"] - res["E_loss"] - PLAIN.capacity_J_K * (res["rows"][-1][1].T_new_C - 20.0) - res["dH"])
                    self.assertGreater(wrong, 1e5)

    def test_charging_and_discharging_windows_on_a_displaced_tank(self):
        b = basis_from_evidence("OM46", 50.0, CASE_SENS)
        t = tank_with_displacement(Tank(500.0, 2.0, 0.8, WATER), b)
        p = evidence_props("OM46", 50.0, 2.0)
        rc = self.bal.check_balance(PCMNode.solid_at(p, 20.0), 150.0, 5.0, 10.0, h0=6.0, tk=t)
        self.assertGreater(rc["dH"], 1e6)
        self.assertLess(rc["rel"], 1e-12)
        self.assertLess(rc["cl"]["residual_rel"], 1e-12)
        led, tk, T0, Tw, rows, nodes = run_ledgered(PCMNode.solid_at(p, 20.0), 150.0, 5.0, 16.0, tk=t, h0=6.0)
        rd = self.bal.check_balance(nodes[-1], 150.0, 5.0, 8.0, T0=Tw, h0=22.0, tk=t)
        self.assertLess(rd["dH"], -1e5)
        self.assertLess(rd["rel"], 1e-12)
        self.assertLess(rd["cl"]["residual_rel"], 1e-12)

    def test_hold_and_curtailment_with_displacement(self):
        b = basis_from_evidence("OM46", 50.0, CASE_BASE)
        t = tank_with_displacement(Tank(250.0, 2.0, 0.8, WATER), b)
        p = evidence_props("OM46", 50.0, 2.0)
        res = self.bal.check_balance(PCMNode.solid_at(p, 30.0), 150.0, 7.0, 36.0, T0=60.0, tk=t)
        self.assertGreater(sum(1 for _, r in res["rows"] if r.limited_by_Tmax), 10)
        self.assertLess(res["rel"], 1e-11)
        self.assertLess(res["cl"]["residual_rel"], 1e-11)
        self.assertLess(abs(res["cl"]["avail_identity_gap_J"]), 1e-3)

    def test_window_run_with_displaced_tank_and_no_pcm_closes_and_differs_from_plain(self):
        w = synthetic_block(days=3)
        col = CollectorParams(2.0, 0.75, 4.5, 10.0)
        out = {}
        for name, t in (("plain", PLAIN), ("displaced", tank_with_displacement(PLAIN, basis_from_evidence("OM49", 100.0, CASE_SENS)))):
            rec, led, T_end = run_window(w, t, col, DEM, dt_s=300.0, T_max_C=75.0, T0_C=20.0)
            cl = led.closure(t.capacity_J_K, 20.0, T_end)
            self.assertLess(cl["residual_rel"], 1e-12)
            self.assertEqual(set(cl), {"residual_J", "residual_rel", "delta_stored_J", "avail_identity_gap_J", "max_step_residual_W",
                                       "E_collector_kWh", "E_curtailed_kWh", "E_load_kWh", "E_loss_kWh"})   # no PCM keys: water-only
            out[name] = (T_end, cl["E_collector_kWh"])
        self.assertNotEqual(out["plain"][0], out["displaced"][0])
        self.assertGreater(out["displaced"][0], out["plain"][0])                       # smaller water mass warms faster under sun + draws


if __name__ == "__main__":
    unittest.main()
