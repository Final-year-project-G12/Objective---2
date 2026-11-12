"""Phase 5B-4 tests: PCM-aware simulation plumbing (PROVISIONAL, energy-only; software tests, no physical validation).

Covers: evidence-gated case loader, bit-identity of the plain / inert paths with the Phase 5A integrator, streamed metrics vs the
record-based `compute_metrics`, lean vs full agreement, energy closure, PCM-aware spin-up (two-part criterion, periodicity
verification, non-convergence handling), error context, and the three-run baseline decomposition.
"""
import dataclasses
import math
import shutil
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import yaml

from src import simulate_pcm as sp
from src.collector_fpc import CollectorParams
from src.metrics import compute_metrics
from src.pcm_case import PCMCase, PCMCaseError, props_from_evidence
from src.pcm_metrics import daily_table_from_records
from src.pcm_node import PCMNode
from src.simulate import SpinupError, SpinupSettings, integrate, run_spinup, run_with_spinup
from src.simulate_pcm import (PCMRunError, PCMSpinupSettings, decompose_baselines, integrate_pcm, run_spinup_pcm,
                              run_with_spinup_pcm)
from src.tank_mixed import PCMCouplingError, Tank, WaterProps
from tests.common import tank
from tests.test_spinup import DEM, synthetic_block

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "configs" / "pcm_input_evidence_assam.yaml"
COL5 = CollectorParams(area_m2=5.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
DT = 300.0
PLAIN = tank(500.0)


def case46(k="k1.10", u=3.0, mass=50.0):
    return PCMCase.from_specific_conductance("OM46", mass, k, u, None)


def run(w, case, tk=PLAIN, T0=20.0, full=True, col=COL5, **kw):
    node = None if case is None else PCMNode.solid_at(case.props(), T0)
    t = tk if case is None else case.displaced_tank(tk)
    ua = None if case is None else case.UA_W_K
    return t, integrate_pcm(w, t, col, DEM, dt_s=DT, T_max_C=75.0, T0_C=T0, pcm=node, UA_pcm_W_K=ua, full=full, **kw)


def close(a, b, rel=1e-12, abs_=1e-12):
    return math.isclose(a, b, rel_tol=rel, abs_tol=abs_)


def frames_close(a, b, rtol=1e-12, atol=1e-12):
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_exact=False, rtol=rtol, atol=atol)


class TestCase(unittest.TestCase):
    def test_no_defaults_for_required_fields(self):
        for f in dataclasses.fields(PCMCase):
            if f.name != "evidence_path":
                self.assertIs(f.default, dataclasses.MISSING, f.name)

    def test_properties_come_from_evidence(self):
        p = case46().props()
        self.assertEqual((p.Tm_C, p.supercooling_K, p.latent_heat_J_kg, p.cp_solid_J_kgK, p.cp_liquid_J_kgK, p.mass_kg),
                         (47.0, 2.0, 177000.0, 2500.0, 2700.0, 50.0))
        p9 = props_from_evidence("OM49", 75.0, 6.0)
        self.assertEqual((p9.Tm_C, p9.T_freeze_C, p9.latent_heat_J_kg), (49.0, 43.0, 224000.0))

    def test_ua_from_specific_conductance(self):
        self.assertEqual(case46().UA_W_K, 150.0)

    def test_supercooling_must_be_an_evidence_case(self):
        for key, sc in (("OM49", 2.0), ("OM46", 3.0), ("OM49", 4.0)):
            with self.assertRaises(PCMCaseError):
                props_from_evidence(key, 50.0, sc)
        with self.assertRaises(PCMCaseError):                    # OM49: sensitivity parameter must be chosen explicitly
            props_from_evidence("OM49", 50.0, None)
        for sc in (1.0, 3.5, 6.0):
            self.assertEqual(props_from_evidence("OM49", 50.0, sc).supercooling_K, sc)

    def test_ineligible_property_in_a_modified_copy_is_refused(self):
        d = Path(tempfile.mkdtemp())
        try:
            y = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8"))
            y["pcms"]["OM46"]["properties"]["latent_heat_kJ_kg"]["sim_input"] = False
            p = d / "e.yaml"
            p.write_text(yaml.safe_dump(y), encoding="utf-8")
            with self.assertRaises(PCMCaseError):
                props_from_evidence("OM46", 50.0, None, p)
        finally:
            shutil.rmtree(d)

    def test_invalid_inputs(self):
        for kw in (dict(k_case="k2"), dict(UA_W_K=-1.0), dict(UA_W_K=float("nan")), dict(UA_W_K=True), dict(key="X"),
                   dict(mass_kg=0.0)):
            a = dict(key="OM46", mass_kg=50.0, k_case="k1.00", UA_W_K=10.0, supercooling_K=None)
            a.update(kw)
            with self.assertRaises((PCMCaseError, ValueError)):
                PCMCase(**a)

    def test_displaced_tank_and_no_double_displacement(self):
        c = case46()
        t = c.displaced_tank(PLAIN)
        self.assertAlmostEqual(t.displaced_volume_L, 1.10 * 1000 * 50.0 / 917.0, places=9)
        self.assertEqual(t.volume_L, 500.0)
        with self.assertRaises(PCMCaseError):
            c.displaced_tank(t)

    def test_inert_case(self):
        c = case46().inert()
        self.assertEqual((c.UA_W_K, c.k_case, c.mass_kg), (0.0, "k1.10", 50.0))


class TestEquivalenceWithPhase5A(unittest.TestCase):
    """The plumbing must add nothing: plain and UA_pcm = 0 paths equal the unmodified Phase 5A integrator bit for bit."""

    def test_plain_tank_is_bit_identical_to_simulate_integrate(self):
        w = synthetic_block(3)
        ref = integrate(w, PLAIN, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, record=True)
        _, r = run(w, None)
        self.assertEqual(r.T_end_C, ref.T_end_C)
        self.assertEqual(vars(r.ledger), vars(ref.ledger))
        self.assertEqual((r.E_ideal_J, r.E_unmet_J), (ref.E_ideal_J, ref.E_unmet_J))
        pd.testing.assert_frame_equal(r.records[list(ref.records.columns)], ref.records, check_exact=True)

    def test_inert_pcm_is_bit_identical_to_displaced_water_only(self):
        w = synthetic_block(3)
        c = case46().inert()
        t, r = run(w, c)
        ref = integrate(w, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, record=True)
        self.assertEqual(r.T_end_C, ref.T_end_C)
        self.assertEqual(vars(r.ledger), vars(ref.ledger))
        pd.testing.assert_frame_equal(r.records[list(ref.records.columns)], ref.records, check_exact=True)
        self.assertEqual(r.pcm_end.H_J, r.pcm_start.H_J)                   # the PCM never moves
        self.assertEqual(r.pcm_stats["phi_max"], 0.0)
        self.assertEqual(r.ledger.E_pcm_J, 0.0)

    def test_hold_and_cold_cases_also_match(self):
        for kw in (dict(T_amb=-5.0, peak=150.0), dict(T_amb=40.0, peak=1000.0)):
            w = synthetic_block(2, **kw)
            t, r = run(w, case46().inert())
            ref = integrate(w, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, record=True)
            self.assertEqual(vars(r.ledger), vars(ref.ledger))


class TestStreamedMetrics(unittest.TestCase):
    def check(self, w, case, tol_K=0.0):
        t, r = run(w, case, tol_K=tol_K)
        ref = compute_metrics(r.records, t.water.cp_J_kgK, 50.0, tol_K)
        m = r.metrics
        self.assertEqual(set(m), set(ref))
        for k, v in ref.items():
            if k == "DS_event_by_hour":
                self.assertEqual(set(m[k]), set(v))
                for h in v:
                    self.assertTrue(close(m[k][h], v[h]), (k, h))
            elif isinstance(v, float) and v != v:
                self.assertTrue(m[k] != m[k], k)
            else:
                self.assertTrue(close(m[k], v), (k, m[k], v))
        return m

    def test_matches_compute_metrics_on_sunny_and_cold_weather(self):
        for kw in (dict(), dict(T_amb=5.0, peak=250.0)):
            for case in (None, case46(), case46("k_min", 8.0)):
                self.check(synthetic_block(3, **kw), case)

    def test_nonzero_shortfall_is_exercised(self):
        m = self.check(synthetic_block(3, T_amb=5.0, peak=150.0), case46())
        self.assertGreater(m["E_unmet_kWh"], 0.0)
        self.assertLess(m["DS_event"], 1.0)

    def test_tolerance_argument_passes_through(self):
        w = synthetic_block(3, T_amb=25.0, peak=600.0)                # outlet temperatures straddle target - tol
        res = {tol: self.check(w, case46(), tol_K=tol) for tol in (0.0, 2.0, 5.0, 12.0)}
        self.assertEqual(len({(m["DS_event"], m["DS_mass"]) for m in res.values()}), 4)      # the tolerance changes the result
        self.assertGreater(res[12.0]["DS_event"], res[0.0]["DS_event"])

    def test_no_draw_gives_nan_like_compute_metrics(self):
        from src.demand import from_masses
        w = synthetic_block(1)
        r = integrate_pcm(w, PLAIN, COL5, from_masses({}), dt_s=DT, T_max_C=75.0, T0_C=20.0, full=True)
        self.assertEqual(r.metrics["n_events"], 0)
        self.assertTrue(r.metrics["SF"] != r.metrics["SF"])


class TestLeanVsFull(unittest.TestCase):
    def test_lean_and_full_agree_on_everything(self):
        w = synthetic_block(3)
        for case in (None, case46(), case46("k_min", 8.0)):
            _, a = run(w, case, full=False)
            _, b = run(w, case, full=True)
            self.assertIsNone(a.records)
            self.assertIsNotNone(b.records)
            self.assertEqual(a.T_end_C, b.T_end_C)
            self.assertEqual(vars(a.ledger), vars(b.ledger))
            self.assertEqual(a.metrics, b.metrics)
            self.assertEqual(a.pcm_stats, b.pcm_stats)
            if case is not None:
                self.assertEqual((a.pcm_end.H_J, a.pcm_end.mode, a.pcm_end.latent_charged_J, a.pcm_end.n_complete_cycles),
                                 (b.pcm_end.H_J, b.pcm_end.mode, b.pcm_end.latent_charged_J, b.pcm_end.n_complete_cycles))
            frames_close(a.daily, b.daily, rtol=0, atol=0)

    def test_streamed_daily_equals_record_based_daily(self):
        w = synthetic_block(4)
        for case in (None, case46()):
            t, r = run(w, case, full=True)
            H0, lc0, ld0 = (0.0, 0.0, 0.0) if case is None else (r.pcm_start.H_J, r.pcm_start.latent_charged_J,
                                                                  r.pcm_start.latent_discharged_J)
            d = daily_table_from_records(r.records, t.capacity_J_K, DT, 20.0, H0, lc0, ld0)
            self.assertEqual(len(d), 4)
            num = [c for c in d.columns if c not in ("ist_date", "mode_end")]
            frames_close(r.daily[num], d[num], rtol=1e-11, atol=1e-11)
            self.assertEqual(list(r.daily.mode_end), list(d.mode_end))
            self.assertEqual(list(r.daily.ist_date), list(d.ist_date))

    def test_lean_run_keeps_no_per_substep_record(self):
        _, a = run(synthetic_block(2), case46(), full=False)
        self.assertIsNone(a.records)
        self.assertEqual(len(a.daily), 2)


class TestClosure(unittest.TestCase):
    def test_closure_against_the_node_enthalpy_and_daily_balance(self):
        for w in (synthetic_block(4), synthetic_block(4, T_amb=5.0, peak=250.0)):
            for case in (case46(), case46("k_min", 8.0), case46("k1.00", 1.0)):
                t, r = run(w, case, full=False)
                dH = r.pcm_end.H_J - r.pcm_start.H_J
                c = r.ledger.closure(t.capacity_J_K, 20.0, r.T_end_C, dH)
                self.assertLess(c["residual_rel"], 1e-12)
                self.assertLess(abs(c["pcm_ledger_gap_J"]), 1e-6 * max(1.0, abs(dH)) + 1e-3)
                self.assertLess(r.daily.E_residual_kWh.abs().max(), 1e-9)
                self.assertTrue(close(r.daily.dH_pcm_kWh.sum() * 3.6e6, dH, rel=1e-11, abs_=1e-3))
                self.assertTrue(close(r.pcm_stats["E_pcm_net_kWh"], r.pcm_stats["dH_pcm_kWh"], rel=1e-9, abs_=1e-9))
                st = r.pcm_stats      # latent energy / capacity = equivalent FULL melt cycles (several partial cycles may add up)
                self.assertTrue(close(st["latent_equiv_full_cycles_charged"] * st["latent_capacity_kWh"], st["latent_charged_kWh"]))
                self.assertGreaterEqual(st["latent_equiv_full_cycles_charged"], st["n_complete_cycles"] - 1e-9)

    def test_melting_occurs_and_latent_is_counted_on_a_sunny_run(self):
        _, r = run(synthetic_block(4), case46(), full=False)
        s = r.pcm_stats
        self.assertTrue(s["melted_any"])
        self.assertGreater(s["latent_charged_kWh"], 0.0)
        self.assertTrue(close(sum(s["frac_time_in_mode"].values()), 1.0))
        self.assertGreater(s["E_pcm_in_kWh"], 0.0)

    def test_cold_run_never_melts_and_stays_sensible(self):
        _, r = run(synthetic_block(3, T_amb=5.0, peak=150.0), case46(), full=False)
        self.assertFalse(r.pcm_stats["melted_any"])
        self.assertEqual(r.pcm_stats["latent_charged_kWh"], 0.0)
        self.assertEqual(r.pcm_end.mode, "SOLID")

    def test_latent_counters_of_the_evaluation_exclude_the_spinup(self):
        r = run_with_spinup_pcm(synthetic_block(4), PLAIN, COL5, DEM, case=case46(), start_date="2016-01-02", n_days=3, dt_s=DT,
                                T_max_C=75.0, settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=60), full=True)
        lc0, ld0 = r.spinup.node_final.latent_charged_J, r.spinup.node_final.latent_discharged_J
        self.assertGreater(lc0, 0.0)                                  # the spun-up node carries spin-up counters
        rec = r.records
        self.assertTrue(close(r.pcm_metrics["latent_charged_kWh"] * 3.6e6, rec.latent_charged_cum_J.iloc[-1] - lc0, rel=1e-9, abs_=1e-3))
        self.assertTrue(close(r.pcm_metrics["latent_discharged_kWh"] * 3.6e6, rec.latent_discharged_cum_J.iloc[-1] - ld0, rel=1e-9, abs_=1e-3))
        self.assertTrue(close(r.daily.latent_charged_kWh.sum() * 3.6e6, r.pcm_metrics["latent_charged_kWh"] * 3.6e6, rel=1e-9, abs_=1e-3))

    def test_run_wrapper_closure_uses_node_enthalpy(self):
        w = synthetic_block(4)
        r = run_with_spinup_pcm(w, PLAIN, COL5, DEM, case=case46(), start_date="2016-01-02", n_days=3, dt_s=DT, T_max_C=75.0,
                                settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=40))
        self.assertLess(r.closure["residual_rel"], 1e-12)
        self.assertIn("pcm_ledger_gap_J", r.closure)


class TestSpinup(unittest.TestCase):
    BLK = synthetic_block(1)

    def spin(self, case, T0=20.0, **kw):
        t = PLAIN if case is None else case.displaced_tank(PLAIN)
        node = None if case is None else PCMNode.solid_at(case.props(), T0)
        s = kw.pop("settings", PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=60))
        return t, sp.run_spinup_pcm(self.BLK, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=T0, node0=node,
                                    UA_pcm_W_K=None if case is None else case.UA_W_K, settings=s, **kw)

    def test_settings_validation(self):
        for kw in (dict(block_days=0), dict(max_blocks=1), dict(tol_K=0.0), dict(tol_K=float("nan")), dict(block_days=True),
                   dict(tol_K=True)):
            with self.assertRaises(ValueError):
                PCMSpinupSettings(**kw)
        self.assertEqual(PCMSpinupSettings().tol_K, 0.1)

    def test_plain_tank_history_matches_the_existing_spinup(self):
        t, r = self.spin(None)
        ref = run_spinup(self.BLK, PLAIN, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0,
                         settings=SpinupSettings(block_days=1, tol_K=0.1, max_blocks=60))
        sp_rows = r.history[r.history.kind == "spinup"]
        self.assertEqual(list(sp_rows.T_end_C), list(ref.history.T_end_C))
        self.assertEqual(r.T_final_C, ref.T_final_C)
        self.assertTrue(r.converged and r.periodic_verified)
        self.assertEqual(r.n_passes, ref.n_passes)

    def test_pcm_spinup_converges_with_both_errors_recorded_and_periodic_state_verified(self):
        t, r = self.spin(case46())
        self.assertTrue(r.converged)
        self.assertTrue(r.periodic_verified)
        h = r.history
        for c in ("dT_C", "dH_J", "dH_K", "mode_end", "mode_same", "T_ok", "H_ok"):
            self.assertIn(c, h.columns)
        last = h[h.kind == "spinup"].iloc[-1]
        self.assertTrue(last.T_ok and last.H_ok and last.mode_same)
        self.assertLessEqual(abs(last.dT_C), 0.1)
        self.assertLessEqual(last.dH_K, 0.1)
        v = h[h.kind == "verify"].iloc[0]
        self.assertTrue(v.T_ok and v.H_ok and v.mode_same)
        self.assertLessEqual(r.verify_dT_C, 0.1)
        self.assertLessEqual(r.verify_dH_K, 0.1)
        self.assertEqual(h[h.kind == "spinup"].iloc[0]["pass"], 1)

    def test_converged_state_is_the_periodic_state_of_the_block(self):
        t, r = self.spin(case46())
        again = integrate_pcm(self.BLK, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=r.T_final_C, pcm=r.node_final,
                              UA_pcm_W_K=150.0, daily=False)
        C_w = t.capacity_J_K
        self.assertLessEqual(abs(again.T_end_C - r.T_final_C), 0.1)
        self.assertLessEqual(abs(again.pcm_end.H_J - r.node_final.H_J) / C_w, 0.1)

    def test_water_temperature_alone_does_not_declare_convergence(self):
        """Weak coupling: the water settles quickly while the PCM enthalpy still drifts. The PCM condition must hold the run."""
        c = PCMCase.from_specific_conductance("OM46", 100.0, "k1.10", 0.02, None)           # UA_pcm = 2 W/K
        t, r = self.spin(c, settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=60))
        h = r.history[r.history.kind == "spinup"]
        trap = h[(h["T_ok"]) & (~h["H_ok"])]
        self.assertGreater(len(trap), 0, "test case must have passes where only the water criterion is met")
        self.assertGreater(r.n_passes, int(trap["pass"].min()))
        last = h.iloc[-1]
        self.assertTrue(last.H_ok and last.T_ok)

    def test_nonconvergence_raises_by_default(self):
        with self.assertRaises(SpinupError) as cm:
            self.spin(case46(), settings=PCMSpinupSettings(block_days=1, tol_K=1e-9, max_blocks=3))
        self.assertIn("not converged", str(cm.exception))

    def test_unconverged_result_is_explicit_when_allowed(self):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            t, r = self.spin(case46(), settings=PCMSpinupSettings(block_days=1, tol_K=1e-9, max_blocks=3),
                             require_convergence=False)
        self.assertIs(r.converged, False)
        self.assertTrue(any("not converged" in str(x.message) for x in w))
        self.assertEqual(len(r.warnings), 1)
        self.assertTrue(math.isfinite(r.final_dT_C) and math.isfinite(r.final_dH_K))
        self.assertFalse(r.periodic_verified)

    def test_mode_mismatch_blocks_convergence(self):
        """Equal T and H but a different PCM mode is a different state: no convergence is declared."""
        c = case46()
        t = c.displaced_tank(PLAIN)
        a = PCMNode.solid_at(c.props(), c.props().Tm_C)               # SOLID at Tm ...
        b = PCMNode.melting_at(c.props(), 0.0)                       # ... and MELTING at 0 % liquid: the SAME enthalpy
        self.assertEqual(a.H_J, b.H_J)
        self.assertNotEqual(a.mode, b.mode)
        real, calls = sp.integrate_pcm, []

        def fake(*args, **kw):
            r = real(*args, **kw)
            calls.append(1)
            r.pcm_end = a.copy() if len(calls) % 2 else b.copy()
            r.T_end_C = 20.0
            return r
        with mock.patch.object(sp, "integrate_pcm", fake):
            with self.assertRaisesRegex(SpinupError, "not converged within max_blocks"):
                sp.run_spinup_pcm(self.BLK, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, node0=a, UA_pcm_W_K=150.0,
                                  settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=6))

    def test_verification_failure_is_not_accepted(self):
        c = case46()
        t, clean = self.spin(c)
        N = clean.n_passes
        node = PCMNode.solid_at(c.props(), 20.0)
        real, calls = sp.integrate_pcm, []

        def fake(*a, **kw):
            r = real(*a, **kw)
            calls.append(1)
            if len(calls) == N + 1:                               # exactly the verification block drifts
                r.T_end_C += 5.0
            return r
        with mock.patch.object(sp, "integrate_pcm", fake):
            with self.assertRaises(SpinupError) as cm:
                sp.run_spinup_pcm(self.BLK, t, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, node0=node, UA_pcm_W_K=c.UA_W_K,
                                  settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=60))
        self.assertIn("verification", str(cm.exception))

    def test_start_state_is_solid_and_a_hot_start_is_refused(self):
        w = synthetic_block(4, T_m=55.0)
        with self.assertRaisesRegex(ValueError, "not below Tm"):
            run_with_spinup_pcm(w, PLAIN, COL5, DEM, case=case46(), start_date="2016-01-02", n_days=2, dt_s=DT, T_max_C=75.0,
                                settings=PCMSpinupSettings(block_days=1))
        r = run_with_spinup_pcm(synthetic_block(4), PLAIN, COL5, DEM, case=case46(), start_date="2016-01-02", n_days=2,
                                dt_s=DT, T_max_C=75.0, settings=PCMSpinupSettings(block_days=1, max_blocks=60))
        self.assertEqual(r.T_start_eval_C, r.spinup.T_final_C)
        self.assertEqual(r.integration.pcm_start.H_J, r.spinup.node_final.H_J)
        self.assertEqual(r.integration.pcm_start.mode, r.spinup.node_final.mode)

    def test_window_shorter_than_block_is_refused(self):
        with self.assertRaises(ValueError):
            run_with_spinup_pcm(synthetic_block(4), PLAIN, COL5, DEM, case=None, start_date="2016-01-02", n_days=1, dt_s=DT,
                                T_max_C=75.0, settings=PCMSpinupSettings(block_days=2))


class TestErrorsAndStateSafety(unittest.TestCase):
    def test_coupling_failure_carries_context_and_never_mutates_the_input_node(self):
        w = synthetic_block(2)
        c = case46()
        node = PCMNode.solid_at(c.props(), 20.0)
        H0, mode0 = node.H_J, node.mode
        real, n = sp.step, [0]

        def flaky(*a, **kw):
            n[0] += 1
            if n[0] == 400:
                raise PCMCouplingError("forced")
            return real(*a, **kw)
        with mock.patch.object(sp, "step", flaky):
            with self.assertRaises(PCMRunError) as cm:
                integrate_pcm(w, c.displaced_tank(PLAIN), COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, pcm=node,
                              UA_pcm_W_K=150.0)
        self.assertIn("ist_date=", str(cm.exception))
        self.assertIn("forced", str(cm.exception))
        self.assertEqual((node.H_J, node.mode), (H0, mode0))

    def test_ua_without_a_node_and_missing_ua_are_refused(self):
        w = synthetic_block(1)
        with self.assertRaises(ValueError):
            integrate_pcm(w, PLAIN, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, UA_pcm_W_K=5.0)
        with self.assertRaises(ValueError):
            integrate_pcm(w, PLAIN, COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, pcm=PCMNode.solid_at(case46().props(), 20.0))

    def test_input_node_is_not_mutated_by_a_successful_run(self):
        c = case46()
        node = PCMNode.solid_at(c.props(), 20.0)
        H0 = node.H_J
        integrate_pcm(synthetic_block(2), c.displaced_tank(PLAIN), COL5, DEM, dt_s=DT, T_max_C=75.0, T0_C=20.0, pcm=node,
                      UA_pcm_W_K=150.0)
        self.assertEqual((node.H_J, node.mode, node.latent_charged_J), (H0, "SOLID", 0.0))

    def test_dt_must_divide_an_hour(self):
        with self.assertRaises(ValueError):
            integrate_pcm(synthetic_block(1), PLAIN, COL5, DEM, dt_s=700.0, T_max_C=75.0, T0_C=20.0)

    def test_determinism(self):
        w = synthetic_block(3)
        _, a = run(w, case46(), full=False)
        _, b = run(w, case46(), full=False)
        self.assertEqual((a.T_end_C, vars(a.ledger), a.pcm_end.H_J), (b.T_end_C, vars(b.ledger), b.pcm_end.H_J))


class TestDecomposition(unittest.TestCase):
    KW = dict(start_date="2016-01-02", n_days=3, dt_s=DT, T_max_C=75.0,
              settings=PCMSpinupSettings(block_days=1, tol_K=0.1, max_blocks=80))

    @classmethod
    def setUpClass(cls):
        cls.w = synthetic_block(4)
        cls.d = decompose_baselines(cls.w, PLAIN, COL5, DEM, case46(), **cls.KW)

    def test_components_sum_to_the_net_change(self):
        for name, t in self.d.table.items():
            self.assertTrue(close(t["water_displacement_penalty"] + t["incremental_pcm_latent_benefit"],
                                  t["net_change_vs_plain"], rel=1e-12, abs_=1e-12), name)
            self.assertEqual(t["net_change_vs_plain"], t["active_pcm"] - t["plain"])

    def test_three_runs_use_identical_inputs_and_distinct_tanks(self):
        d = self.d
        self.assertEqual(d.plain.tank.displaced_volume_L, 0.0)
        self.assertEqual(d.inert.tank.displaced_volume_L, d.active.tank.displaced_volume_L)
        self.assertGreater(d.active.tank.displaced_volume_L, 0.0)
        self.assertEqual(d.inert.case.UA_W_K, 0.0)
        self.assertEqual(d.active.case.UA_W_K, 150.0)
        self.assertEqual(d.plain.dt_s, d.active.dt_s)
        self.assertEqual(len(d.plain.daily), len(d.inert.daily), len(d.active.daily))
        self.assertEqual(list(d.plain.daily.ist_date), list(d.active.daily.ist_date))

    def test_plain_baseline_equals_the_existing_runner(self):
        ref = run_with_spinup(self.w, PLAIN, COL5, DEM, start_date="2016-01-02", n_days=3, dt_s=DT, T_max_C=75.0,
                              settings=SpinupSettings(block_days=1, tol_K=0.1, max_blocks=80))
        self.assertEqual(self.d.plain.metrics["SF"], ref.metrics["SF"])
        self.assertEqual(self.d.plain.T_end_C, ref.T_end_C)
        self.assertEqual(self.d.plain.T_start_eval_C, ref.T_start_eval_C)

    def test_inert_control_never_melts_and_matches_displaced_water_only(self):
        i = self.d.inert
        self.assertFalse(i.pcm_metrics["melted_any"])
        self.assertEqual(i.closure["delta_pcm_J"], 0.0)

    def test_every_run_closes(self):
        for r in (self.d.plain, self.d.inert, self.d.active):
            self.assertLess(r.closure["residual_rel"], 1e-12)

    def test_verdict_matches_the_sign_and_negative_results_are_not_hidden(self):
        net = self.d.table["SF"]["net_change_vs_plain"]
        self.assertEqual(self.d.verdict.startswith("NET NEGATIVE"), net < 0)

        class R:
            def __init__(self, sf):
                self.metrics = dict(SF=sf, DS_event=sf, DS_mass=sf, E_unmet_kWh=1 - sf, E_over_kWh=0.0)
        seq = iter([R(0.80), R(0.78), R(0.70)])                     # plain, inert, active: the PCM run is WORSE
        with mock.patch.object(sp, "run_with_spinup_pcm", lambda *a, **k: next(seq)):
            d = decompose_baselines(None, None, None, None, case46(), **self.KW)
        self.assertLess(d.table["SF"]["net_change_vs_plain"], 0)
        self.assertLess(d.table["SF"]["water_displacement_penalty"], 0)
        self.assertLess(d.table["SF"]["incremental_pcm_latent_benefit"], 0)
        self.assertTrue(d.verdict.startswith("NET NEGATIVE"))


if __name__ == "__main__":
    unittest.main()
