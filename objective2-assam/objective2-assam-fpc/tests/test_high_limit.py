"""Phase 4 / Task 3: the 75 C high limit -- energy conservation, curtailed-energy definition, no overshoot."""
import unittest

import numpy as np

from src.collector_fpc import CollectorParams, useful_gain_unclipped_W
from src.demand import load_demand
from src.energy_balance import EnergyLedger
from src.io_weather import load_regime_weather
from src.simulate import run_window
from src.tank_mixed import step
from tests.common import BASE_COLLECTOR as C, CFG, tank

DT, TMAX = 300.0, 75.0


def col(area):
    return CollectorParams(area_m2=area, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)


class TestHoldClosedForms(unittest.TestCase):
    def test_single_step_hold_for_both_schemes(self):
        t, T_old, G, Ta, Tm = tank(), 74.9, 900.0, 30.0, 20.0
        K, ua = t.capacity_J_K / DT, t.UA_W_K
        a, b = 2 * (0.75 * G + 4.5 * Ta), 9.0
        for th in (1.0, 0.5):
            r = step(T_old, G, Ta, Tm, 0.0, DT, t, C, TMAX, theta=th)
            Tmh = th * TMAX + (1 - th) * T_old
            q_hold = K * (TMAX - T_old) + ua * (Tmh - Ta)
            self.assertTrue(r.limited_by_Tmax, th)
            self.assertEqual(r.T_new_C, TMAX)
            self.assertAlmostEqual(r.T_mean_C, Tmh, places=12)
            self.assertAlmostEqual(r.Q_u_W, q_hold, places=6)
            self.assertAlmostEqual(r.Q_avail_W, a - b * Tmh, places=9)
            self.assertAlmostEqual(r.Q_curtailed_W, a - b * Tmh - q_hold, places=6)
            self.assertAlmostEqual(r.residual_W, 0.0, places=6)

    def test_available_output_is_the_HWB_gain_at_the_actual_inlet_temperature(self):
        # independent of linear_coeffs(): evaluate the HWB equation directly at the operating temperature
        t = tank()
        for th in (1.0, 0.5):
            for T_old, G, Ta in [(74.9, 900.0, 30.0), (74.0, 1000.0, 20.0), (74.99, 700.0, 35.0)]:
                r = step(T_old, G, Ta, 20.0, 0.0, DT, t, C, TMAX, theta=th)
                if r.limited_by_Tmax:
                    self.assertAlmostEqual(r.Q_avail_W, useful_gain_unclipped_W(G, r.T_mean_C, Ta, C), places=9)
                    self.assertGreater(r.Q_avail_W, r.Q_u_W)
                    self.assertAlmostEqual(r.Q_curtailed_W, r.Q_avail_W - r.Q_u_W, places=9)

    def test_no_curtailment_when_the_limit_is_not_reached(self):
        r = step(40.0, 800.0, 30.0, 20.0, 0.0, DT, tank(), C, TMAX)
        self.assertFalse(r.limited_by_Tmax)
        self.assertEqual(r.Q_curtailed_W, 0.0)
        self.assertEqual(r.pump_on_frac, 1.0)

    def test_lower_limit_curtails_more(self):
        col6, t = col(6.0), tank(100.0)
        out = {}
        for tmax in (60.0, 75.0, 90.0, 400.0):
            led, T = EnergyLedger(), 20.0
            for _ in range(288):
                r = step(T, 900.0, 30.0, 20.0, 0.0, DT, t, col6, tmax)
                led.add_step(r, DT)
                T = r.T_new_C
            out[tmax] = led.E_curtailed_J
        self.assertGreater(out[60.0], out[75.0])
        self.assertGreater(out[75.0], out[90.0])
        self.assertGreater(out[90.0], 0.0)
        self.assertEqual(out[400.0], 0.0)                                       # limit above stagnation: never active


class TestPropertiesOverManyRandomSteps(unittest.TestCase):
    def test_invariants(self):
        rng = np.random.default_rng(12345)
        n_lim = 0
        for th in (1.0, 0.5):
            for _ in range(4000):
                near = rng.random() < 0.5                                       # half the samples are pushed to the limit
                t = tank(float(rng.uniform(50, 300 if near else 600)))
                cc = col(float(rng.uniform(3 if near else 1, 10)))
                T_old = float(rng.uniform(73.0, TMAX)) if near else float(rng.uniform(5, TMAX))
                G = float(rng.uniform(500, 1100)) if near else float(rng.uniform(0, 1100))
                Ta, Tm = float(rng.uniform(5, 40)), float(rng.uniform(5, 30))
                md = float(rng.choice([0.0, 50 / 3600, 100 / 3600]))
                r = step(T_old, G, Ta, Tm, md, DT, t, cc, TMAX, theta=th)
                ctx = (th, T_old, G, Ta, Tm, md)
                self.assertLessEqual(r.T_new_C, TMAX + 1e-9, ctx)
                self.assertLessEqual(r.T_mean_C, TMAX + 1e-9, ctx)
                self.assertLess(abs(r.residual_W), 1e-6, ctx)
                self.assertGreaterEqual(r.Q_u_W, 0.0, ctx)
                self.assertGreaterEqual(r.Q_curtailed_W, 0.0, ctx)
                self.assertGreaterEqual(r.Q_avail_W + 1e-9, r.Q_u_W, ctx)
                self.assertAlmostEqual(r.Q_avail_W, r.Q_u_W + r.Q_curtailed_W, places=6, msg=ctx)
                self.assertTrue(0.0 <= r.pump_on_frac <= 1.0 + 1e-12, ctx)
                if r.limited_by_Tmax:
                    n_lim += 1
                    self.assertEqual(r.T_new_C, TMAX)
                    self.assertGreater(r.Q_curtailed_W, 0.0, ctx)
                else:
                    self.assertEqual(r.Q_curtailed_W, 0.0, ctx)
        self.assertGreater(n_lim, 500)                                          # measured: 767 limited steps of 8000


class TestIndependentReference(unittest.TestCase):
    """Fine-step bang-bang thermostat (collector on below T_max, off at T_max) as an independent reference for the
    modulated model: delivered and curtailed energy must agree."""

    @staticmethod
    def bang_bang(area, vol, G=900.0, Ta=30.0, hours=24, T0=20.0):
        t, c = tank(vol), col(area)
        a, b, M, ua = area * (0.75 * G + 4.5 * Ta), area * 4.5, t.capacity_J_K, t.UA_W_K
        T, Ec, Ecurt, dt = T0, 0.0, 0.0, 1.0
        for _ in range(int(hours * 3600)):
            on = T < TMAX
            q = max(a - b * T, 0.0) if on else 0.0
            Ec += q * dt
            if not on:
                Ecurt += max(a - b * TMAX, 0.0) * dt
            T += dt * (q - ua * (T - Ta)) / M
        return Ec, Ecurt

    def test_modulated_model_matches_bang_bang(self):
        ref_c, ref_x = self.bang_bang(6.0, 100.0)
        t, c = tank(100.0), col(6.0)
        tol = {1.0: 2e-3, 0.5: 5e-4}
        for th in (1.0, 0.5):
            T, E, X = 20.0, 0.0, 0.0
            for _ in range(288):
                r = step(T, 900.0, 30.0, 20.0, 0.0, DT, t, c, TMAX, theta=th)
                E, X, T = E + r.Q_u_W * DT, X + r.Q_curtailed_W * DT, r.T_new_C
            self.assertLess(abs(E - ref_c) / ref_c, tol[th], (th, E, ref_c))
            self.assertLess(abs(X - ref_x) / ref_x, tol[th], (th, X, ref_x))
            self.assertGreater(X, 5 * E)                                        # strongly curtailed regime


class TestRealWeatherAtTheLimit(unittest.TestCase):
    """A deliberately oversized collector on a small tank (NOT a design point): forces the limit on real June weather."""

    @classmethod
    def setUpClass(cls):
        cls.w = load_regime_weather(0, CFG).data
        cls.dem = load_demand(CFG)
        cls.t, cls.c = tank(100.0), col(7.0)

    def run_(self, dt, th):
        rec, led, T_end = run_window(self.w, self.t, self.c, self.dem, dt_s=dt, T_max_C=TMAX, T0_C=30.0,
                                     start_date="2016-06-10", n_days=10, theta=th)
        return rec, led.closure(self.t.capacity_J_K, 30.0, T_end)

    def test_energy_conserved_and_limit_respected_with_draws(self):
        for th in (1.0, 0.5):
            rec, cl = self.run_(300.0, th)
            self.assertLessEqual(rec.T_w_C.max(), TMAX + 1e-9)
            self.assertGreater(int(rec.limited_by_Tmax.sum()), 100, th)
            self.assertLess(cl["residual_rel"], 1e-9, th)
            self.assertLess(cl["max_step_residual_W"], 1e-6, th)
            self.assertGreater(cl["E_curtailed_kWh"], 0.0)
            self.assertAlmostEqual(cl["avail_identity_gap_J"], 0.0, places=2)
            self.assertAlmostEqual(rec.Q_curtailed_W.sum() * 300.0 / 3.6e6, cl["E_curtailed_kWh"], places=9)
            self.assertAlmostEqual(rec.draw_kg.sum(), 2000.0, places=6)         # draws continue while at the limit
            self.assertTrue((rec.Q_u_W >= 0).all() and (rec.Q_curtailed_W >= 0).all())

    def test_limited_steps_hold_exactly_the_limit_and_curtail_only_there(self):
        rec, _ = self.run_(300.0, 0.5)
        lim = rec[rec.limited_by_Tmax]
        self.assertTrue((lim.T_w_C == TMAX).all())
        self.assertTrue((lim.Q_curtailed_W > 0).all())
        self.assertTrue((rec.loc[~rec.limited_by_Tmax, "Q_curtailed_W"] == 0).all())

    def test_curtailed_and_collected_energy_converge_with_dt(self):
        res = {(th, dt): self.run_(dt, th)[1] for th in (1.0, 0.5) for dt in (300.0, 60.0)}
        ref = res[(0.5, 60.0)]
        for key in ("E_collector_kWh", "E_curtailed_kWh"):
            cn = abs(res[(0.5, 300.0)][key] - ref[key]) / ref[key]
            be = abs(res[(1.0, 300.0)][key] - ref[key]) / ref[key]
            self.assertLess(cn, 5e-4, (key, cn))
            self.assertLess(be, 0.015, (key, be))
            self.assertLess(cn, be, key)                                        # time-centred is closer to the fine solution


if __name__ == "__main__":
    unittest.main()
