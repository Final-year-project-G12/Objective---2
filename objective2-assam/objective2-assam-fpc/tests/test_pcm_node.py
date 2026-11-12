"""Phase 5B-1: standalone PCM node unit tests (provisional energy-only model).

Expected values come from closed-form formulas written independently of the node's internals.
Real OM46/OM49 property values are read (read-only) from configs/pcm_input_evidence_assam.yaml and
cross-checked against the frozen Objective 1 database; no value is invented or defaulted here.
"""
import dataclasses
import math
import random
import unittest
from pathlib import Path

import pandas as pd
import yaml

from src.pcm_node import (FREEZING, LIQUID, MELTING, SOLID, PCMNode, PCMProperties, PCMPropertyError,
                          PCMStateError)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "configs" / "pcm_input_evidence_assam.yaml"
FROZEN_DB = ROOT.parent / "phase0_input_package" / "objective1_frozen" / "pcm" / "pcm_database_final.csv"


def P(m=100.0, Tm=47.0, sc=2.0, L=177e3, cps=2500.0, cpl=2700.0, name="TEST"):
    """Generic test properties (explicit values; no defaults exist in the production class)."""
    return PCMProperties(name, m, Tm, sc, L, cps, cpl)


def evidence_props(key, mass_kg, supercooling_K=None):
    props = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8"))["pcms"][key]["properties"]
    for n in ("Tm_melting_C", "latent_heat_kJ_kg", "Cp_solid_kJ_kgK", "Cp_liquid_kJ_kgK", "supercooling_K"):
        assert props[n]["sim_input"] in (True, "with_sensitivity"), f"{key}.{n} is not simulation-eligible"
    sc = props["supercooling_K"]["value"] if supercooling_K is None else supercooling_K
    return PCMProperties(key, mass_kg, props["Tm_melting_C"]["value"], sc, props["latent_heat_kJ_kg"]["value"] * 1000.0,
                         props["Cp_solid_kJ_kgK"]["value"] * 1000.0, props["Cp_liquid_kJ_kgK"]["value"] * 1000.0)


class TestPropertiesValidation(unittest.TestCase):
    def test_no_defaults_exist(self):
        for f in dataclasses.fields(PCMProperties):
            self.assertIs(f.default, dataclasses.MISSING, f.name)
            self.assertIs(f.default_factory, dataclasses.MISSING, f.name)
        with self.assertRaises(TypeError):
            PCMProperties()                                    # nothing can be omitted
        with self.assertRaises(TypeError):
            PCMProperties("x", 100.0, 47.0, 2.0, 177e3, 2500.0)   # cp_liquid omitted

    def test_invalid_values_rejected(self):
        bad = [dict(m=float("nan")), dict(m=float("inf")), dict(m=0.0), dict(m=-1.0), dict(L=0.0), dict(L=-5.0),
               dict(cps=0.0), dict(cpl=-2700.0), dict(sc=-1.0), dict(sc=float("nan")), dict(Tm=float("nan")),
               dict(m=None), dict(m=True), dict(Tm="47")]
        for kw in bad:
            with self.assertRaises(PCMPropertyError, msg=str(kw)):
                P(**kw)
        with self.assertRaises(PCMPropertyError):
            PCMProperties("", 100.0, 47.0, 2.0, 177e3, 2500.0, 2700.0)

    def test_excess_supercooling_rejected(self):
        # Kirchhoff L_f = L - (cpl - cps)*sc must stay positive
        with self.assertRaises(PCMPropertyError):
            P(L=1000.0, cps=2000.0, cpl=4000.0, sc=10.0)

    def test_derived_quantities(self):
        p = P()
        self.assertAlmostEqual(p.T_freeze_C, 45.0, places=12)
        self.assertAlmostEqual(p.latent_heat_freezing_J_kg, 177e3 - 200.0 * 2.0, places=9)
        m = 100.0
        self.assertAlmostEqual(p.H_liquid_at_Tm - p.H_solid_at_Tm, m * 177e3, places=3)
        self.assertAlmostEqual(p.H_liquid_at_Tf - p.H_solid_at_Tf, m * (177e3 - 400.0), places=3)   # m * L_f
        self.assertAlmostEqual(p.H_solid_at_Tm - p.H_solid_at_Tf, m * 2500.0 * 2.0, places=3)
        self.assertAlmostEqual(p.H_liquid_at_Tm - p.H_liquid_at_Tf, m * 2700.0 * 2.0, places=3)
        self.assertAlmostEqual(p.latent_capacity_kWh, 100 * 177 / 3600, places=9)

    def test_no_volume_expansion_or_density_fields(self):
        names = {f.name.lower() for f in dataclasses.fields(PCMProperties)}
        self.assertFalse(any("expan" in n or "dens" in n or "volume" in n for n in names), names)


class TestConstructors(unittest.TestCase):
    def test_solid_at_equilibrium(self):
        n = PCMNode.solid_at(P(), 12.0)
        self.assertEqual((n.mode, n.liquid_fraction), (SOLID, 0.0))
        self.assertAlmostEqual(n.T_C, 12.0, places=12)
        self.assertAlmostEqual(n.H_J, 100.0 * 2500.0 * 12.0, places=6)

    def test_solid_at_rejects_temperature_above_tm(self):
        with self.assertRaises(PCMStateError):
            PCMNode.solid_at(P(), 47.5)
        PCMNode.solid_at(P(), 47.0)                           # exactly Tm is allowed

    def test_liquid_at(self):
        p = P()
        n = PCMNode.liquid_at(p, 55.0)
        self.assertEqual((n.mode, n.liquid_fraction), (LIQUID, 1.0))
        self.assertAlmostEqual(n.T_C, 55.0, places=12)
        self.assertAlmostEqual(PCMNode.liquid_at(p, 46.0).T_C, 46.0, places=12)      # supercooled liquid
        with self.assertRaises(PCMStateError):
            PCMNode.liquid_at(p, 44.9)                         # below T_freeze

    def test_plateau_constructors(self):
        p = P()
        m = PCMNode.melting_at(p, 0.4)
        self.assertEqual((m.mode, round(m.liquid_fraction, 12), m.T_C), (MELTING, 0.4, 47.0))
        f = PCMNode.freezing_at(p, 0.7)
        self.assertEqual((f.mode, round(f.liquid_fraction, 12), f.T_C), (FREEZING, 0.7, 45.0))
        for bad in (-0.1, 1.1):
            with self.assertRaises(PCMStateError):
                PCMNode.melting_at(p, bad)
            with self.assertRaises(PCMStateError):
                PCMNode.freezing_at(p, bad)

    def test_inconsistent_state_rejected(self):
        p = P()
        with self.assertRaises(PCMStateError):
            PCMNode(p, p.H_solid_at_Tm + 1e6, SOLID)           # solid enthalpy above the melting start
        with self.assertRaises(PCMStateError):
            PCMNode(p, 0.0, "GAS")


class TestBranchesAndPlateaus(unittest.TestCase):
    def setUp(self):
        self.p = P()
        self.m = 100.0

    def test_solid_sensible_heating(self):
        n = PCMNode.solid_at(self.p, 20.0)
        n.add_energy(self.m * 2500.0 * 10.0)
        self.assertEqual(n.mode, SOLID)
        self.assertAlmostEqual(n.T_C, 30.0, places=9)

    def test_solid_cooling_has_no_lower_bound_within_solid(self):
        n = PCMNode.solid_at(self.p, 20.0)
        n.add_energy(-self.m * 2500.0 * 25.0)
        self.assertAlmostEqual(n.T_C, -5.0, places=9)

    def test_reaching_tm_starts_melting_plateau(self):
        n = PCMNode.solid_at(self.p, 20.0)
        n.add_energy(self.m * 2500.0 * 27.0)                   # exactly to Tm
        self.assertEqual((n.mode, n.liquid_fraction), (MELTING, 0.0))
        self.assertAlmostEqual(n.T_C, 47.0, places=9)

    def test_latent_plateau_is_isothermal_and_linear_in_energy(self):
        n = PCMNode.solid_at(self.p, 47.0)
        n.add_energy(0.25 * self.m * 177e3)
        self.assertEqual(n.mode, MELTING)
        self.assertAlmostEqual(n.T_C, 47.0, places=12)
        self.assertAlmostEqual(n.liquid_fraction, 0.25, places=12)
        n.add_energy(0.5 * self.m * 177e3)
        self.assertAlmostEqual(n.liquid_fraction, 0.75, places=12)
        self.assertAlmostEqual(n.T_C, 47.0, places=12)

    def test_full_melt_then_liquid_sensible(self):
        n = PCMNode.solid_at(self.p, 47.0)
        n.add_energy(self.m * 177e3 + self.m * 2700.0 * 6.0)
        self.assertEqual((n.mode, n.liquid_fraction), (LIQUID, 1.0))
        self.assertAlmostEqual(n.T_C, 53.0, places=9)

    def test_multi_boundary_single_call(self):
        n = PCMNode.solid_at(self.p, 20.0)
        n.add_energy(self.m * 2500.0 * 27.0 + self.m * 177e3 + self.m * 2700.0 * 8.0)
        self.assertEqual(n.mode, LIQUID)
        self.assertAlmostEqual(n.T_C, 55.0, places=9)
        self.assertAlmostEqual(n.n_complete_cycles, 0)


class TestSupercoolingHysteresis(unittest.TestCase):
    def test_liquid_stays_liquid_between_tm_and_tfreeze(self):
        p = P(Tm=49.0, sc=3.5, L=224e3, cps=2100.0, cpl=2400.0)                # OM49-like numbers
        n = PCMNode.liquid_at(p, 55.0)
        n.add_energy(-100.0 * 2400.0 * 8.0)                                      # cool liquid to 47 C (below Tm)
        self.assertEqual((n.mode, n.liquid_fraction), (LIQUID, 1.0))
        self.assertAlmostEqual(n.T_C, 47.0, places=9)

    def test_freezing_plateau_at_t_freeze_with_kirchhoff_latent_heat(self):
        p = P()                                                                  # Tm 47, sc 2 -> T_freeze 45
        n = PCMNode.liquid_at(p, 45.0)
        n.add_energy(-1.0)                                                       # any further removal -> freezing
        self.assertEqual(n.mode, FREEZING)
        self.assertAlmostEqual(n.T_C, 45.0, places=12)
        n = PCMNode.liquid_at(p, 50.0)
        n.add_energy(-(100.0 * 2700.0 * 5.0 + 0.5 * 100.0 * (177e3 - 400.0)))   # to 45 C then half of L_f
        self.assertEqual(n.mode, FREEZING)
        self.assertAlmostEqual(n.liquid_fraction, 0.5, places=9)
        self.assertAlmostEqual(n.T_C, 45.0, places=12)

    def test_path_dependence_same_temperature_different_state(self):
        p = P(Tm=49.0, sc=3.5, L=224e3, cps=2100.0, cpl=2400.0)
        cooled = PCMNode.liquid_at(p, 55.0)
        cooled.add_energy(-100.0 * 2400.0 * 8.0)                                 # liquid at 47 C
        heated = PCMNode.solid_at(p, 20.0)
        heated.add_energy(100.0 * 2100.0 * 27.0)                                 # solid at 47 C
        self.assertAlmostEqual(cooled.T_C, heated.T_C, places=9)
        self.assertEqual((cooled.liquid_fraction, heated.liquid_fraction), (1.0, 0.0))
        self.assertGreater(cooled.H_J, heated.H_J + 100.0 * 224e3 * 0.9)         # ~ latent heat apart

    def test_zero_supercooling_freezes_at_tm(self):
        p = P(sc=0.0)
        n = PCMNode.liquid_at(p, 47.0)
        n.add_energy(-0.3 * 100.0 * 177e3)
        self.assertEqual(n.mode, FREEZING)
        self.assertAlmostEqual(n.T_C, 47.0, places=12)
        self.assertAlmostEqual(n.liquid_fraction, 0.7, places=12)

    def test_closed_cycle_returns_zero_net_energy(self):
        # analytic closed cycle: solid 20 C -> liquid 55 C -> solid 20 C
        m, Tm, sc, L, cps, cpl = 100.0, 47.0, 2.0, 177e3, 2500.0, 2700.0
        Tf, Lf = Tm - sc, L - (cpl - cps) * sc
        up = m * cps * (Tm - 20.0) + m * L + m * cpl * (55.0 - Tm)
        down = m * cpl * (55.0 - Tf) + m * Lf + m * cps * (Tf - 20.0)
        self.assertAlmostEqual(up, down, delta=1e-6)                             # Kirchhoff identity
        n = PCMNode.solid_at(P(), 20.0)
        H0 = n.H_J
        n.add_energy(up)
        self.assertEqual((n.mode, round(n.T_C, 9)), (LIQUID, 55.0))
        n.add_energy(-down)
        self.assertEqual(n.mode, SOLID)
        self.assertAlmostEqual(n.T_C, 20.0, places=7)
        self.assertAlmostEqual(n.H_J, H0, delta=1e-4)
        self.assertEqual(n.n_complete_cycles, 1)

    def test_cycle_closes_for_every_supercooling_case(self):
        for sc in (0.0, 1.0, 3.5, 6.0):
            p = P(Tm=49.0, sc=sc, L=224e3, cps=2100.0, cpl=2400.0)
            Tf, Lf = 49.0 - sc, 224e3 - (2400.0 - 2100.0) * sc
            up = 100 * (2100.0 * 29.0 + 224e3 + 2400.0 * 6.0)
            down = 100 * (2400.0 * (55.0 - Tf) + Lf + 2100.0 * (Tf - 20.0))
            n = PCMNode.solid_at(p, 20.0)
            n.add_energy(up)
            n.add_energy(-down)
            self.assertAlmostEqual(n.T_C, 20.0, places=7, msg=sc)
            self.assertEqual(n.mode, SOLID)


class TestReversals(unittest.TestCase):
    def test_partial_melt_refreezes_at_tm(self):
        p = P()
        n = PCMNode.solid_at(p, 47.0)
        n.add_energy(0.4 * 100.0 * 177e3)
        n.add_energy(-0.4 * 100.0 * 177e3 - 100.0 * 2500.0 * 3.0)
        self.assertEqual(n.mode, SOLID)
        self.assertAlmostEqual(n.T_C, 44.0, places=9)
        self.assertEqual(n.n_complete_cycles, 0)                                 # never fully liquid

    def test_partial_freeze_remelts_at_t_freeze_then_liquid(self):
        p = P()
        n = PCMNode.freezing_at(p, 0.6)
        n.add_energy(0.4 * 100.0 * (177e3 - 400.0) + 100.0 * 2700.0 * 1.0)      # remelt, then +1 K liquid
        self.assertEqual(n.mode, LIQUID)
        self.assertAlmostEqual(n.T_C, 46.0, places=9)

    def test_sign_flips_inside_each_plateau_keep_state_continuous(self):
        for factory in (lambda p: PCMNode.melting_at(p, 0.5), lambda p: PCMNode.freezing_at(p, 0.5)):
            n = factory(P())
            H0, T0 = n.H_J, n.T_C
            n.add_energy(1.0e5)
            n.add_energy(-1.0e5)
            self.assertAlmostEqual(n.H_J, H0, delta=1e-6)
            self.assertAlmostEqual(n.T_C, T0, places=12)


class TestEnergyConservationAndCounters(unittest.TestCase):
    def test_random_walk_invariants_and_energy_balance(self):
        rng = random.Random(2024)
        p = P(Tm=49.0, sc=3.5, L=224e3, cps=2100.0, cpl=2400.0)
        n = PCMNode.solid_at(p, 15.0)
        H0, total = n.H_J, 0.0
        for _ in range(2000):
            dH = rng.uniform(-0.45, 0.45) * p.latent_capacity_J
            n.add_energy(dH)
            total += dH
            n.check_consistency()
            self.assertTrue(0.0 <= n.liquid_fraction <= 1.0)
            if n.mode == MELTING:
                self.assertEqual(n.T_C, 49.0)
            if n.mode == FREEZING:
                self.assertEqual(n.T_C, 45.5)
        self.assertAlmostEqual(n.H_J - H0, total, delta=1e-3)
        self.assertAlmostEqual(n.E_in_J - n.E_out_J, total, delta=1e-3)
        self.assertLessEqual(n.latent_charged_J, n.E_in_J + 1e-6)
        self.assertLessEqual(n.latent_discharged_J, n.E_out_J + 1e-6)

    def test_latent_counters_and_cycle_count(self):
        p = P()
        n = PCMNode.solid_at(p, 47.0)
        n.add_energy(100.0 * 177e3)
        self.assertAlmostEqual(n.latent_charged_J, 100.0 * 177e3, delta=1e-3)
        self.assertEqual(n.mode, LIQUID)
        n.add_energy(-100.0 * (2700.0 * 2.0 + 177e3 - 400.0))                   # to 45 C then full freeze
        self.assertEqual(n.mode, SOLID)
        self.assertAlmostEqual(n.latent_discharged_J, 100.0 * (177e3 - 400.0), delta=1e-3)
        self.assertEqual(n.n_complete_cycles, 1)

    def test_energy_scales_with_mass(self):
        a, b = PCMNode.solid_at(P(m=50.0), 47.0), PCMNode.solid_at(P(m=100.0), 47.0)
        for n in (a, b):
            n.add_energy(n.props.latent_capacity_J * 0.5)
        self.assertAlmostEqual(b.latent_charged_J / a.latent_charged_J, 2.0, places=12)
        self.assertAlmostEqual(a.liquid_fraction, b.liquid_fraction, places=12)

    def test_copy_and_peek_do_not_mutate(self):
        n = PCMNode.solid_at(P(), 20.0)
        before = (n.H_J, n.mode)
        T = n.peek_temperature_after(100.0 * 2500.0 * 5.0)
        self.assertAlmostEqual(T, 25.0, places=9)
        self.assertEqual((n.H_J, n.mode), before)
        c = n.copy()
        c.add_energy(1e6)
        self.assertEqual((n.H_J, n.mode), before)
        self.assertNotEqual(c.H_J, n.H_J)

    def test_invalid_energy_rejected(self):
        n = PCMNode.solid_at(P(), 20.0)
        for bad in (float("nan"), float("inf"), None):
            with self.assertRaises(PCMPropertyError):
                n.add_energy(bad)


class TestBathAnalytic(unittest.TestCase):
    """Exact event-driven exposure to a constant-temperature bath vs closed-form solutions."""
    m, Tm, sc, L, cps, cpl, UA = 100.0, 47.0, 2.0, 177e3, 2500.0, 2700.0, 300.0

    def test_solid_sensible_exponential(self):
        n = PCMNode.solid_at(P(), 30.0)
        tau = self.m * self.cps / self.UA
        dH = n.advance_in_bath(40.0, self.UA, 500.0)
        self.assertEqual(n.mode, SOLID)
        T_exp = 40.0 + (30.0 - 40.0) * math.exp(-500.0 / tau)
        self.assertAlmostEqual(n.T_C, T_exp, places=9)
        self.assertAlmostEqual(dH, self.m * self.cps * (T_exp - 30.0), delta=1e-6)

    def test_heating_through_melting_to_liquid(self):
        Tb = 60.0
        n = PCMNode.solid_at(P(), 30.0)
        tau_s, tau_l = self.m * self.cps / self.UA, self.m * self.cpl / self.UA
        t1 = tau_s * math.log((Tb - 30.0) / (Tb - self.Tm))
        t2 = self.m * self.L / (self.UA * (Tb - self.Tm))
        t3 = 1000.0
        dH = n.advance_in_bath(Tb, self.UA, t1 + t2 + t3)
        T_exp = Tb + (self.Tm - Tb) * math.exp(-t3 / tau_l)
        self.assertEqual((n.mode, n.liquid_fraction), (LIQUID, 1.0))
        self.assertAlmostEqual(n.T_C, T_exp, places=7)
        dH_exp = self.m * self.cps * (self.Tm - 30.0) + self.m * self.L + self.m * self.cpl * (T_exp - self.Tm)
        self.assertAlmostEqual(dH, dH_exp, delta=1e-3)
        self.assertAlmostEqual(t2, 4538.46, places=1)                              # hand-check of the plateau duration

    def test_stopping_mid_plateau(self):
        Tb = 60.0
        n = PCMNode.solid_at(P(), 30.0)
        t1 = self.m * self.cps / self.UA * math.log((Tb - 30.0) / (Tb - self.Tm))
        n.advance_in_bath(Tb, self.UA, t1 + 1000.0)
        self.assertEqual(n.mode, MELTING)
        self.assertAlmostEqual(n.T_C, self.Tm, places=12)
        self.assertAlmostEqual(n.liquid_fraction, self.UA * (Tb - self.Tm) * 1000.0 / (self.m * self.L), places=9)

    def test_cooling_supercooled_liquid_through_freezing(self):
        Tb, Tf = 30.0, self.Tm - self.sc
        Lf = self.L - (self.cpl - self.cps) * self.sc
        n = PCMNode.liquid_at(P(), 55.0)
        tau_l, tau_s = self.m * self.cpl / self.UA, self.m * self.cps / self.UA
        ta = tau_l * math.log((55.0 - Tb) / (Tf - Tb))
        tb = self.m * Lf / (self.UA * (Tf - Tb))
        tc = 500.0
        n.advance_in_bath(Tb, self.UA, ta + tb + tc)
        self.assertEqual(n.mode, SOLID)
        self.assertAlmostEqual(n.T_C, Tb + (Tf - Tb) * math.exp(-tc / tau_s), places=7)
        self.assertAlmostEqual(n.T_C, 38.23, places=2)                              # hand-check
        self.assertEqual(n.n_complete_cycles, 1)

    def test_bath_equal_to_plateau_temperature_does_nothing_on_plateau(self):
        n = PCMNode.melting_at(P(), 0.3)
        H0 = n.H_J
        n.advance_in_bath(47.0, self.UA, 1e5)
        self.assertEqual(n.H_J, H0)

    def test_zero_conductance_and_zero_time(self):
        n = PCMNode.solid_at(P(), 30.0)
        H0 = n.H_J
        self.assertEqual(n.advance_in_bath(80.0, 0.0, 1e4), 0.0)
        self.assertEqual(n.advance_in_bath(80.0, 300.0, 0.0), 0.0)
        self.assertEqual(n.H_J, H0)
        with self.assertRaises(PCMPropertyError):
            n.advance_in_bath(80.0, -1.0, 10.0)

    def test_semigroup_property_over_random_splits(self):
        rng = random.Random(7)
        for Tb, start in ((60.0, lambda: PCMNode.solid_at(P(), 30.0)), (30.0, lambda: PCMNode.liquid_at(P(), 55.0)),
                          (46.0, lambda: PCMNode.solid_at(P(), 20.0))):
            total = 14000.0
            ref = start()
            ref.advance_in_bath(Tb, self.UA, total)
            cuts = sorted(rng.uniform(0, total) for _ in range(5))
            parts = [b - a for a, b in zip([0.0] + cuts, cuts + [total])]
            n = start()
            for dt in parts:
                n.advance_in_bath(Tb, self.UA, dt)
            self.assertEqual(n.mode, ref.mode, Tb)
            self.assertAlmostEqual(n.H_J, ref.H_J, delta=1e-8 * abs(ref.H_J) + 1e-6, msg=Tb)

    def test_independent_small_step_cross_check(self):
        Tb, total, dt = 60.0, 6000.0, 0.5
        exact = PCMNode.solid_at(P(), 30.0)
        exact.advance_in_bath(Tb, self.UA, total)
        euler = PCMNode.solid_at(P(), 30.0)
        for _ in range(int(total / dt)):
            euler.add_energy(self.UA * (Tb - euler.T_C) * dt)
        self.assertEqual(euler.mode, exact.mode)
        self.assertAlmostEqual(euler.T_C, exact.T_C, delta=0.05)
        self.assertAlmostEqual(euler.H_J, exact.H_J, delta=2e-3 * abs(exact.H_J - PCMNode.solid_at(P(), 30.0).H_J))

    def test_energy_returned_equals_enthalpy_change(self):
        n = PCMNode.solid_at(P(), 25.0)
        H0 = n.H_J
        dH = n.advance_in_bath(65.0, 250.0, 9000.0)
        self.assertAlmostEqual(n.H_J - H0, dH, delta=1e-6)
        self.assertAlmostEqual(n.E_in_J - n.E_out_J, dH, delta=1e-6)

    def test_large_conductance_follows_the_bath(self):
        n = PCMNode.solid_at(P(), 20.0)
        n.advance_in_bath(55.0, 5000.0, 5000.0)                  # u = 50 W/K/kg class: reaches the bath in ~hours
        self.assertEqual(n.mode, LIQUID)
        self.assertAlmostEqual(n.T_C, 55.0, delta=0.5)


class TestRealOM46OM49(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = pd.read_csv(FROZEN_DB, encoding="utf-8").set_index("pcm_id")

    def test_values_match_frozen_database(self):
        for key, pid in (("OM46", 9), ("OM49", 13)):
            p, r = evidence_props(key, 100.0), self.db.loc[pid]
            self.assertIn(key[2:], r.product_name)
            self.assertAlmostEqual(p.Tm_C, r.Tm_C, places=9)
            self.assertAlmostEqual(p.latent_heat_J_kg / 1000.0, r.latent_heat_kJ_kg, places=9)
            self.assertAlmostEqual(p.cp_solid_J_kgK / 1000.0, r.Cp_solid_kJ_kgK, places=9)
            self.assertAlmostEqual(p.cp_liquid_J_kgK / 1000.0, r.Cp_liquid_kJ_kgK, places=9)

    def test_approved_supercooling_cases_and_freezing_temperatures(self):
        self.assertAlmostEqual(evidence_props("OM46", 50.0).T_freeze_C, 45.0, places=9)
        for sc, tf in ((1.0, 48.0), (3.5, 45.5), (6.0, 43.0)):
            p = evidence_props("OM49", 75.0, sc)
            self.assertAlmostEqual(p.T_freeze_C, tf, places=9)
            self.assertGreater(p.latent_heat_freezing_J_kg, 0.0)
        self.assertEqual(yaml.safe_load(EVIDENCE.read_text(encoding="utf-8"))["pcms"]["OM49"]["properties"]
                         ["supercooling_K"]["sensitivity_cases_K"], [1.0, 3.5, 6.0])

    def test_latent_capacity_matches_sizing_table(self):
        expected = {("OM46", 50): 2.458, ("OM46", 75): 3.688, ("OM46", 100): 4.917,
                    ("OM49", 50): 3.111, ("OM49", 75): 4.667, ("OM49", 100): 6.222}
        latent = {"OM46": 177.0, "OM49": 224.0}                          # kJ/kg (REPORTED)
        for (key, mass), kwh in expected.items():
            cap = evidence_props(key, float(mass)).latent_capacity_kWh
            self.assertAlmostEqual(cap, mass * latent[key] / 3600.0, places=12)   # exact formula m*L/3600
            self.assertAlmostEqual(cap, kwh, delta=5.1e-4)                        # earlier table was rounded to 3 decimals

    def test_baseline_initial_state_solid_in_equilibrium_with_water(self):
        for key in ("OM46", "OM49"):
            n = PCMNode.solid_at(evidence_props(key, 100.0), 11.7)       # e.g. a first-day mains temperature
            self.assertEqual((n.mode, n.liquid_fraction), (SOLID, 0.0))
            self.assertAlmostEqual(n.T_C, 11.7, places=9)

    def test_melting_all_cases_absorbs_exactly_the_latent_capacity(self):
        for key, mass, sc in [("OM46", 50.0, None), ("OM46", 100.0, None), ("OM49", 50.0, 1.0), ("OM49", 100.0, 6.0)]:
            p = evidence_props(key, mass, sc)
            n = PCMNode.solid_at(p, p.Tm_C)
            n.add_energy(p.latent_capacity_J)
            self.assertEqual(n.mode, LIQUID)
            self.assertAlmostEqual(n.latent_charged_J, p.latent_capacity_J, delta=1e-3)

    def test_imputed_volume_expansion_is_not_a_simulation_input(self):
        y = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8"))["pcms"]
        for key in ("OM46", "OM49"):
            ve = y[key]["properties"]["volume_expansion_percent"]
            self.assertIs(ve["sim_input"], False)
            self.assertEqual(ve["status"], "NOT_READY")
            self.assertNotIn("value", ve)


if __name__ == "__main__":
    unittest.main()
