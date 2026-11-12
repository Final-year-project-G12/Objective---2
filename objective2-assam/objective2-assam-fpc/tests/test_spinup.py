"""Phase 4 / Task 2: configurable spin-up with convergence checked on successive 14-day blocks."""
import math
import unittest

import numpy as np
import pandas as pd

from src.collector_fpc import collector_from_config
from src.demand import load_demand
from src.io_weather import fingerprint, load_regime_weather
from src.simulate import (SpinupError, SpinupSettings, initial_temperature_C, run_spinup, run_with_spinup,
                          select_days, spinup_settings_from_config)
from src.tank_mixed import tank_from_config
from tests.common import BASE_COLLECTOR as C, CFG, tank

DEM = load_demand(CFG)


def synthetic_block(days=14, T_amb=25.0, T_m=20.0, peak=800.0):
    """Perfectly periodic daily weather in the real frame layout (IST hour labels)."""
    ts = pd.date_range("2016-01-01 18:00", periods=24 * days, freq="h", tz="UTC")
    hist = np.array([(h + 6) % 24 for h in ts.hour])
    G = np.where((hist >= 6) & (hist <= 17), peak * np.sin(np.pi * (hist - 6 + 0.5) / 12.0), 0.0)
    d = (ts + pd.Timedelta(hours=6)).strftime("%Y-%m-%d")
    return pd.DataFrame({"timestamp_utc": ts, "ist_date": d, "hour_ist": hist, "GHI_Wm2": G, "T_amb_C": T_amb, "T_mains_C": T_m})


class TestSettings(unittest.TestCase):
    def test_config_values_and_status(self):
        s = spinup_settings_from_config(CFG)
        self.assertEqual((s.mode, s.block_days, s.tol_K, s.max_blocks), ("converge", 14, 0.1, 10))
        self.assertEqual(CFG.status("simulation.spinup.block_days"), "USER_SPECIFIED")
        self.assertEqual(CFG.status("simulation.spinup.tolerance_K"), "PROVISIONAL_ASSUMPTION")
        self.assertIn("simulation.spinup.tolerance_K", CFG.provisional())
        self.assertEqual(CFG.get("numerics.theta"), 1.0)                       # specified scheme stays the default

    def test_invalid_settings_rejected(self):
        for kw in (dict(mode="x"), dict(block_days=0), dict(tol_K=0.0), dict(max_blocks=1), dict(fixed_blocks=0)):
            with self.assertRaises(ValueError):
                SpinupSettings(**kw)

    def test_initial_state_is_first_day_mains(self):
        w = synthetic_block(2, T_m=17.3)
        self.assertEqual(initial_temperature_C(w.head(24), "first_day_mains"), 17.3)


class TestConvergenceCriterion(unittest.TestCase):
    """Criterion logic is block-length independent. A 1-day block is used here because the tank's e-folding time
    (a few days) means a 14-day block absorbs any transient in a single pass (see the test at the end)."""

    def setUp(self):
        self.blk, self.tk, self.s = synthetic_block(days=1), tank(500.0), SpinupSettings()

    def spin(self, T0, settings=None, theta=1.0):
        return run_spinup(self.blk, self.tk, C, DEM, dt_s=300.0, T_max_C=75.0, T0_C=T0, settings=settings or self.s, theta=theta)

    def test_converged_state_is_independent_of_initial_temperature(self):
        a, b = self.spin(15.0), self.spin(70.0)
        self.assertTrue(a.converged and b.converged)
        self.assertLess(abs(a.T_final_C - b.T_final_C), 2 * self.s.tol_K)
        self.assertGreaterEqual(min(a.n_passes, b.n_passes), 2)

    def test_criterion_is_met_exactly_at_the_last_pass_and_not_before(self):
        h = self.spin(70.0).history
        d = h.dT_end_vs_previous_C.abs().to_numpy()
        self.assertTrue(math.isnan(h.dT_end_vs_previous_C.iloc[0]))            # first pass has nothing to compare with
        self.assertLessEqual(d[-1], self.s.tol_K)
        self.assertTrue(all(x > self.s.tol_K for x in d[1:-1]))
        self.assertGreater(len(h), 3)                                          # a 55 K transient, 1-day passes: several passes

    def test_transient_contracts_between_blocks(self):
        d = self.spin(70.0).history.dT_end_vs_previous_C.abs().to_numpy()[1:]
        self.assertTrue(all(d[i + 1] < d[i] for i in range(len(d) - 1)))
        r = self.spin(70.0)
        self.assertTrue(r.est_remaining_error_K < self.s.tol_K)

    def test_tighter_tolerance_gives_state_closer_to_the_fixed_point(self):
        loose = self.spin(70.0)
        tight = self.spin(70.0, SpinupSettings(tol_K=1e-3, max_blocks=60))
        ref = self.spin(15.0, SpinupSettings(tol_K=1e-5, max_blocks=60))
        self.assertTrue(loose.converged and tight.converged and ref.converged)
        self.assertLessEqual(abs(tight.T_final_C - ref.T_final_C), abs(loose.T_final_C - ref.T_final_C) + 1e-12)
        self.assertLess(abs(tight.T_final_C - ref.T_final_C), 5e-3)
        self.assertLess(abs(loose.T_final_C - ref.T_final_C), 2 * self.s.tol_K)    # 0.1 K criterion => error within ~0.2 K

    def test_non_convergence_is_reported_and_fails_loudly(self):
        s = SpinupSettings(tol_K=1e-12, max_blocks=3)
        r = self.spin(70.0, s)
        self.assertFalse(r.converged)
        self.assertEqual(r.n_passes, 3)
        w = synthetic_block(20)
        with self.assertRaises(SpinupError):
            run_with_spinup(w, self.tk, C, DEM, start_date="2016-01-02", n_days=20, dt_s=300.0, T_max_C=75.0, settings=s)
        ok = run_with_spinup(w, self.tk, C, DEM, start_date="2016-01-02", n_days=20, dt_s=300.0, T_max_C=75.0,
                             settings=s, require_convergence=False)
        self.assertFalse(ok.spinup.converged)

    def test_modes_none_and_fixed(self):
        none = self.spin(33.0, SpinupSettings(mode="none"))
        self.assertEqual((none.T_final_C, none.n_passes, none.converged), (33.0, 0, None))
        fixed = self.spin(33.0, SpinupSettings(mode="fixed", fixed_blocks=3))
        self.assertEqual((fixed.n_passes, fixed.converged), (3, None))

    def test_both_schemes_reach_nearly_the_same_state(self):
        a, b = self.spin(40.0, theta=1.0), self.spin(40.0, theta=0.5)
        self.assertLess(abs(a.T_final_C - b.T_final_C), 0.5)

    def test_fourteen_day_block_absorbs_the_transient_in_two_passes(self):
        # tank e-folding time ~ days << 14 days: pass 1 removes the transient, pass 2 only confirms it
        r = run_spinup(synthetic_block(14), self.tk, C, DEM, dt_s=300.0, T_max_C=75.0, T0_C=70.0, settings=self.s)
        self.assertTrue(r.converged)
        self.assertEqual(r.n_passes, 2)
        self.assertLess(abs(r.history.dT_end_vs_previous_C.iloc[-1]), self.s.tol_K)
        self.assertGreater(abs(r.history.T_end_C.iloc[0] - 70.0), 10.0)             # pass 1 really moved the state


class TestRunWithSpinupOnRealWeather(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = load_regime_weather(0, CFG).data
        cls.col, cls.tk = collector_from_config(CFG), tank_from_config(CFG)
        cls.s = spinup_settings_from_config(CFG)
        cls.paths = [CFG.weather_dir / CFG.regime(0)[k] for k in ("hourly_file", "mains_file")]

    def run_(self, **kw):
        return run_with_spinup(self.w, self.tk, self.col, DEM, start_date="2016-01-02", n_days=30, dt_s=300.0,
                               T_max_C=75.0, settings=self.s, **kw)

    def test_converges_within_the_cap_from_first_day_mains(self):
        r = self.run_()
        w0 = float(self.w.T_mains_C.iloc[0])
        self.assertEqual(r.spinup.T_initial_C, w0)
        self.assertTrue(r.spinup.converged)
        self.assertLessEqual(r.spinup.n_passes, self.s.max_blocks)
        self.assertLessEqual(abs(r.spinup.history.dT_end_vs_previous_C.iloc[-1]), self.s.tol_K)
        self.assertEqual(r.T_start_eval_C, r.spinup.T_final_C)
        self.assertGreater(abs(r.T_start_eval_C - w0), 1.0)                    # the transient really was removed

    def test_no_weather_day_is_discarded_or_altered(self):
        before = self.w.copy()
        fp = [fingerprint(p) for p in self.paths]
        r = self.run_()
        self.assertTrue(self.w.equals(before))                                  # frame untouched
        self.assertEqual(fp, [fingerprint(p) for p in self.paths])              # files untouched
        self.assertEqual(r.records.ist_date.nunique(), 30)                      # evaluation covers all 30 days
        self.assertEqual(r.records.ist_date.iloc[0], "2016-01-02")
        self.assertEqual(r.records.ist_date.iloc[-1], "2016-01-31")
        self.assertEqual(len(r.records), 30 * 24 * 12)
        self.assertAlmostEqual(r.records.draw_kg.sum(), 30 * 200.0, places=6)

    def test_evaluation_closes_from_the_spun_up_state(self):
        r = self.run_()
        self.assertLess(r.closure["residual_rel"], 1e-9)
        self.assertLess(r.closure["max_step_residual_W"], 1e-6)
        self.assertEqual(r.records.T_w_C.iloc[0] != r.T_start_eval_C, True)     # state evolves from the spun-up value
        self.assertLessEqual(r.records.T_w_C.max(), 75.0)

    def test_first_day_state_differs_with_and_without_spinup(self):
        with_sp = self.run_()
        without = run_with_spinup(self.w, self.tk, self.col, DEM, start_date="2016-01-02", n_days=30, dt_s=300.0,
                                  T_max_C=75.0, settings=SpinupSettings(mode="none"))
        self.assertNotEqual(with_sp.T_start_eval_C, without.T_start_eval_C)
        self.assertEqual(without.T_start_eval_C, float(self.w.T_mains_C.iloc[0]))

    def test_window_shorter_than_block_or_nonconsecutive_start_rejected(self):
        with self.assertRaises(ValueError):
            run_with_spinup(self.w, self.tk, self.col, DEM, start_date="2016-01-02", n_days=10, dt_s=300.0,
                            T_max_C=75.0, settings=self.s)
        with self.assertRaises(ValueError):
            select_days(self.w, "2016-01-01", 5)                                # day not in the trimmed weather
        with self.assertRaises(ValueError):
            select_days(self.w, "2025-12-30", 5)                                # runs past the end


if __name__ == "__main__":
    unittest.main()
