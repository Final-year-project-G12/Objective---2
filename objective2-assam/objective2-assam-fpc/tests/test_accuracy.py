"""Phase 4 / Task 1: outlet-temperature accuracy, analytical comparison, convergence, metric lineage."""
import math
import unittest

import numpy as np
import pandas as pd

from src.collector_fpc import collector_from_config
from src.demand import from_masses, load_demand
from src.io_weather import load_regime_weather
from src.metrics import compute_metrics, event_table
from src.simulate import run_window
from src.tank_mixed import step, tank_from_config
from tests.common import BASE_COLLECTOR as C, CFG, tank

CP = 4186.0
MDOT = 100.0 / 3600.0


def mean_outlet_one_draw(tk, dt, theta, T0=70.0, T_amb=15.0, T_m=20.0):
    n, T, s = int(round(3600 / dt)), T0, 0.0
    for _ in range(n):
        r = step(T, 0.0, T_amb, T_m, MDOT, dt, tk, C, 75.0, theta=theta)
        s += r.T_mean_C
        T = r.T_new_C
    return s / n, T


def exact_draw(tk, T0, T_amb=15.0, T_m=20.0, tau=3600.0):
    """Exact solution of M cp dT/dt = -mdot cp (T-Tm) - UA (T-Tenv): (mean outlet, final temperature)."""
    a, b = MDOT / tk.mass_kg, tk.UA_W_K / tk.capacity_J_K
    k = a + b
    Teq = (a * T_m + b * T_amb) / k
    return Teq + (T0 - Teq) * (1 - math.exp(-k * tau)) / (k * tau), Teq + (T0 - Teq) * math.exp(-k * tau)


class TestAnalyticMeanOutlet(unittest.TestCase):
    def test_no_loss_hand_formula(self):
        # mean outlet = T_m + (T0-T_m) * (M/m) * (1 - exp(-m/M)) = 20 + 50*5*(1-e^-0.2)
        tk = tank(500.0, u=0.0)
        exact = 20.0 + 50.0 * 5.0 * (1.0 - math.exp(-0.2))
        self.assertAlmostEqual(exact, 65.31731, places=5)
        self.assertAlmostEqual(exact_draw(tk, 70.0)[0], exact, places=9)       # helper agrees with the hand formula

    def test_backward_euler_is_first_order_and_biased_low(self):
        tk = tank(500.0, u=0.0)
        exact = exact_draw(tk, 70.0)[0]
        e = {dt: mean_outlet_one_draw(tk, dt, 1.0)[0] - exact for dt in (300.0, 150.0, 60.0)}
        self.assertTrue(all(v < 0 for v in e.values()))                         # always LOW (conservative for DS)
        self.assertAlmostEqual(e[300.0], -0.3377, delta=0.005)
        self.assertAlmostEqual(e[300.0] / e[150.0], 2.0, delta=0.1)             # first order: halving dt halves error
        self.assertAlmostEqual(e[150.0] / e[60.0], 2.5, delta=0.2)              # and 2.5x finer -> 2.5x smaller

    def test_time_centred_scheme_is_second_order(self):
        tk = tank(500.0, u=0.0)
        exact = exact_draw(tk, 70.0)[0]
        e = {dt: mean_outlet_one_draw(tk, dt, 0.5)[0] - exact for dt in (300.0, 150.0, 60.0)}
        self.assertLess(abs(e[300.0]), 2e-3)
        self.assertAlmostEqual(e[300.0] / e[150.0], 4.0, delta=0.4)             # second order: halving dt -> 1/4
        self.assertAlmostEqual(e[150.0] / e[60.0], 6.25, delta=0.7)

    def test_with_heat_loss(self):
        tk = tank(500.0, u=0.8)
        exact_mean, exact_end = exact_draw(tk, 70.0)
        for dt in (300.0, 150.0, 60.0):
            m1, T1 = mean_outlet_one_draw(tk, dt, 1.0)
            m5, T5 = mean_outlet_one_draw(tk, dt, 0.5)
            self.assertLess(abs(m5 - exact_mean), abs(m1 - exact_mean))
            self.assertLess(abs(m5 - exact_mean), 2e-3)
            self.assertLess(abs(T5 - exact_end), 1e-3)
        self.assertLess(mean_outlet_one_draw(tk, 300.0, 1.0)[0], exact_mean)

    def test_end_of_step_value_is_not_the_mean_outlet(self):
        # the quantity the old code reported (end-of-step) vs the sub-step mean, 1st sub-step of a draw
        r = step(70.0, 0.0, 15.0, 20.0, MDOT, 300.0, tank(500.0, u=0.0), C, 75.0, theta=0.5)
        self.assertAlmostEqual(r.T_mean_C, 0.5 * (70.0 + r.T_new_C), places=12)
        self.assertGreater(r.T_mean_C, r.T_new_C)

    def test_energy_closure_for_both_schemes(self):
        for th in (1.0, 0.5):
            for args in [(30.0, 700.0, 28.0, 22.0, MDOT), (55.0, 0.0, 12.0, 14.0, MDOT), (74.0, 950.0, 33.0, 25.0, 0.0)]:
                r = step(*args[:4], args[4], 300.0, tank(), C, 75.0, theta=th)
                self.assertAlmostEqual(r.residual_W, 0.0, places=6, msg=(th, args))

    def test_invalid_theta_and_stiff_step_rejected(self):
        with self.assertRaises(ValueError): step(50.0, 0.0, 15.0, 20.0, 0.0, 300.0, tank(), C, 75.0, theta=0.4)
        with self.assertRaises(ValueError): step(50.0, 0.0, 15.0, 20.0, 0.0, 300.0, tank(), C, 75.0, theta=1.1)
        huge = type(C)(area_m2=5000.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)   # b*dt/(M cp) >> 2
        with self.assertRaises(ValueError): step(20.0, 800.0, 25.0, 20.0, 0.0, 300.0, tank(10.0), huge, 75.0, theta=0.5)


class TestEventMeansOverADay(unittest.TestCase):
    """24 IST hours, no sun, standby + two 100 kg draws, compared with the exact piecewise solution."""

    @classmethod
    def setUpClass(cls):
        ts = pd.date_range("2016-01-01 18:00", periods=24, freq="h", tz="UTC")
        cls.w = pd.DataFrame({"timestamp_utc": ts, "ist_date": "2016-01-02", "hour_ist": [(h + 6) % 24 for h in ts.hour],
                              "GHI_Wm2": 0.0, "T_amb_C": 15.0, "T_mains_C": 20.0})
        cls.tk = tank(500.0, u=0.8)
        a, b = MDOT / cls.tk.mass_kg, cls.tk.UA_W_K / cls.tk.capacity_J_K
        T = 70.0
        decay = lambda T, h: 15.0 + (T - 15.0) * math.exp(-b * h * 3600.0)
        T = decay(T, 7)
        m7, T = exact_draw(cls.tk, T)
        T = decay(T, 11)
        m19, T = exact_draw(cls.tk, T)
        cls.exact = {7: m7, 19: m19}

    def events(self, dt, theta):
        rec, _, _ = run_window(self.w, self.tk, C, from_masses({7: 100.0, 19: 100.0}), dt_s=dt, T_max_C=75.0, T0_C=70.0, theta=theta)
        ev = event_table(rec)
        return {int(r.hour_ist): r.T_out_mean_C for r in ev.itertuples()}

    def test_time_centred_matches_exact(self):
        got = self.events(300.0, 0.5)
        for h in (7, 19):
            self.assertAlmostEqual(got[h], self.exact[h], delta=5e-3)

    def test_backward_euler_is_conservative_and_converges(self):
        errs = {}
        for dt in (300.0, 150.0, 60.0):
            got = self.events(dt, 1.0)
            errs[dt] = [got[h] - self.exact[h] for h in (7, 19)]
            self.assertTrue(all(e < 0 for e in errs[dt]), (dt, errs[dt]))
        for i in (0, 1):
            self.assertLess(abs(errs[60.0][i]), abs(errs[150.0][i]))
            self.assertLess(abs(errs[150.0][i]), abs(errs[300.0][i]))
            self.assertLess(abs(errs[300.0][i]), 0.5)


class TestMetricLineage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = load_regime_weather(0, CFG).data
        cls.col, cls.tk, cls.dem = collector_from_config(CFG), tank_from_config(CFG), load_demand(CFG)

    def window(self, dt, theta, days=5, T0=20.0):
        return run_window(self.w, self.tk, self.col, self.dem, dt_s=dt, T_max_C=75.0, T0_C=T0,
                          start_date="2016-01-10", n_days=days, theta=theta)

    def test_outlet_used_by_metrics_is_substep_mean_not_end_value(self):
        for th in (1.0, 0.5):
            rec, _, _ = self.window(300.0, th)
            prev = np.concatenate([[20.0], rec.T_w_C.to_numpy()[:-1]])
            self.assertTrue(np.allclose(rec.T_out_C.to_numpy(), th * rec.T_w_C.to_numpy() + (1 - th) * prev, rtol=0, atol=1e-9))

    def test_booked_load_energy_equals_mass_cp_outlet(self):
        for th in (1.0, 0.5):
            rec, _, _ = self.window(300.0, th)
            lhs = rec.Q_load_W.to_numpy() * 300.0
            rhs = rec.draw_kg.to_numpy() * CP * (rec.T_out_C.to_numpy() - rec.T_mains_C.to_numpy())
            self.assertTrue(np.allclose(lhs, rhs, rtol=1e-12, atol=1e-6))          # ledger and metrics see the same energy

    def test_integrated_convergence_over_dt(self):
        out = {}
        for th in (1.0, 0.5):
            vals = []
            for dt in (300.0, 150.0, 60.0):
                rec, led, T_end = self.window(dt, th)
                vals.append((event_table(rec).T_out_mean_C.mean(), led.E_collector_J / 3.6e6, led.E_load_J / 3.6e6))
            out[th] = np.array(vals)
        spread = {th: np.ptp(v, axis=0) for th, v in out.items()}
        for i in range(3):                                                      # CN spread across dt is much smaller
            self.assertLess(spread[0.5][i], 0.5 * spread[1.0][i], (i, spread))
        self.assertLess(abs(out[0.5][0, 1] - out[0.5][2, 1]) / out[0.5][2, 1], 0.002)


class TestEventTableAndSolarFraction(unittest.TestCase):
    @staticmethod
    def recs(rows):
        return pd.DataFrame([dict(ist_date=d, hour_ist=h, draw_kg=m, T_out_C=T, T_w_C=Tw, T_mains_C=Tm)
                             for d, h, T, Tw, Tm, m in rows])

    def test_event_mean_is_mass_weighted(self):
        ev = event_table(self.recs([("d1", 7, 40.0, 0.0, 20.0, 10.0), ("d1", 7, 60.0, 0.0, 20.0, 30.0)]))
        self.assertAlmostEqual(ev.T_out_mean_C.iloc[0], 55.0, places=12)          # not the simple mean 50
        self.assertEqual(ev.mass_kg.iloc[0], 40.0)
        self.assertEqual(ev.T_out_min_C.iloc[0], 40.0)

    def test_ds_uses_T_out_not_T_w(self):
        r = self.recs([("d1", 7, 52.0, 30.0, 20.0, 100.0), ("d1", 19, 48.0, 70.0, 20.0, 100.0)])
        m = compute_metrics(r, CP)
        self.assertEqual(m["DS_event"], 0.5)                                       # follows T_out_C (52 ok, 48 fail)
        self.assertEqual(m["DS_event_by_hour"], {7: 1.0, 19: 0.0})
        self.assertEqual(m["DS_mass"], 0.5)

    def test_sf_credits_only_heating_up_to_target(self):
        m = compute_metrics(self.recs([("d1", 7, 70.0, 0, 20.0, 100.0)]), CP)
        self.assertEqual(m["SF"], 1.0)
        self.assertAlmostEqual(m["E_useful_kWh"], m["E_ideal_kWh"], places=12)    # 20 K above target is NOT credited
        self.assertAlmostEqual(m["E_over_kWh"], 100.0 * CP * 20.0 / 3.6e6, places=9)

    def test_overheat_does_not_offset_a_shortfall(self):
        # equal masses at 70 C and 30 C, mains 20 C: useful = 30 + 10 = 40 K-units of 60 -> SF 2/3 (not 1.0)
        m = compute_metrics(self.recs([("d1", 7, 70.0, 0, 20.0, 100.0), ("d1", 19, 30.0, 0, 20.0, 100.0)]), CP)
        self.assertAlmostEqual(m["SF"], 40.0 / 60.0, places=12)
        self.assertAlmostEqual(m["E_useful_kWh"], 100.0 * CP * (30.0 + 10.0) / 3.6e6, places=9)
        self.assertAlmostEqual(m["E_ideal_kWh"] - m["E_unmet_kWh"], m["E_useful_kWh"], places=12)   # identity
        self.assertGreater(m["E_over_kWh"], 0.0)

    def test_sf_never_exceeds_one_and_missing_columns_rejected(self):
        m = compute_metrics(self.recs([("d1", 7, 120.0, 0, 20.0, 50.0)]), CP)
        self.assertLessEqual(m["SF"], 1.0)
        with self.assertRaises(KeyError):
            compute_metrics(pd.DataFrame({"ist_date": ["d"], "hour_ist": [7], "draw_kg": [1.0]}), CP)


if __name__ == "__main__":
    unittest.main()
