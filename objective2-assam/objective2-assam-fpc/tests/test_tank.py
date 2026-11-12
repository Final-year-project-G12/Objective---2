import math
import unittest

from src.energy_balance import EnergyLedger
from src.tank_mixed import step, tank_geometry
from tests.common import BASE_COLLECTOR as C, tank

CP = 4186.0
DT = 300.0
NO_SUN = dict(G_Wm2=0.0)


def run_const(T0, n, tk, *, G=0.0, T_amb=15.0, T_m=20.0, mdot=0.0, col=C, T_max=75.0, T_env=None):
    led, T, out = EnergyLedger(), T0, []
    for _ in range(n):
        r = step(T, G, T_amb, T_m, mdot, DT, tk, col, T_max, T_env)
        led.add_step(r, DT)
        T = r.T_new_C
        out.append(r)
    return T, led, out


class TestGeometry(unittest.TestCase):
    def test_500L_hd2_hand_values(self):
        g = tank_geometry(500.0, 2.0)
        d = (2.0 * 0.5 / math.pi) ** (1 / 3)                    # V = pi/2 * D^3 for H = 2D
        self.assertAlmostEqual(g.diameter_m, d, places=12)
        self.assertAlmostEqual(g.diameter_m, 0.68278, places=5)
        self.assertAlmostEqual(g.height_m, 2 * d, places=12)
        self.assertAlmostEqual(g.area_total_m2, 2.5 * math.pi * d * d, places=12)   # 2*pi*D^2 side + 0.5*pi*D^2 caps
        self.assertAlmostEqual(g.area_total_m2, 3.6616, places=3)
        self.assertAlmostEqual(g.area_side_m2 + g.area_caps_m2, g.area_total_m2, places=12)
        self.assertAlmostEqual(math.pi / 4 * g.diameter_m ** 2 * g.height_m, 0.5, places=12)

    def test_other_aspect_ratio(self):
        g = tank_geometry(1000.0, 1.0)                           # V = pi/4*D^3, A = 1.5*pi*D^2
        d = (4.0 * 1.0 / math.pi) ** (1 / 3)
        self.assertAlmostEqual(g.diameter_m, d, places=12)
        self.assertAlmostEqual(g.area_total_m2, 1.5 * math.pi * d * d, places=12)

    def test_mass_capacity_UA(self):
        t = tank(500.0)
        self.assertAlmostEqual(t.mass_kg, 500.0, places=9)
        self.assertAlmostEqual(t.capacity_J_K, 500.0 * CP, places=6)           # 2.093e6 J/K
        self.assertAlmostEqual(t.UA_W_K, 0.8 * t.geometry.area_total_m2, places=12)
        self.assertAlmostEqual(t.UA_W_K, 2.929, places=3)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): tank_geometry(0.0, 2.0)
        with self.assertRaises(ValueError): tank_geometry(500.0, 0.0)


class TestHeatLoss(unittest.TestCase):
    def test_single_step_closed_form(self):
        t = tank()
        K = t.capacity_J_K / DT
        r = step(60.0, 0.0, 15.0, 20.0, 0.0, DT, t, C, 75.0)
        T_exp = (K * 60.0 + t.UA_W_K * 15.0) / (K + t.UA_W_K)
        self.assertAlmostEqual(r.T_new_C, T_exp, places=12)
        self.assertAlmostEqual(r.Q_loss_W, t.UA_W_K * (T_exp - 15.0), places=9)
        self.assertEqual(r.Q_u_W, 0.0)
        self.assertEqual(r.Q_load_W, 0.0)
        self.assertLess(r.T_new_C, 60.0)
        self.assertAlmostEqual(r.residual_W, 0.0, places=9)

    def test_overnight_decay_matches_analytic_exponential(self):
        t = tank()
        T, _, _ = run_const(60.0, 132, t, T_amb=15.0)            # 11 h standby
        analytic = 15.0 + 45.0 * math.exp(-t.UA_W_K * 132 * DT / t.capacity_J_K)
        self.assertAlmostEqual(T, analytic, delta=5e-3)
        self.assertLess(T, 60.0)
        self.assertGreater(T, 15.0)

    def test_loss_is_zero_when_tank_at_environment(self):
        t = tank()
        r = step(15.0, 0.0, 15.0, 20.0, 0.0, DT, t, C, 75.0)
        self.assertAlmostEqual(r.T_new_C, 15.0, places=12)
        self.assertAlmostEqual(r.Q_loss_W, 0.0, places=9)

    def test_fixed_environment_overrides_ambient(self):
        t = tank()
        r_amb = step(60.0, 0.0, 5.0, 20.0, 0.0, DT, t, C, 75.0)
        r_fix = step(60.0, 0.0, 5.0, 20.0, 0.0, DT, t, C, 75.0, T_env_C=25.0)
        self.assertLess(r_amb.T_new_C, r_fix.T_new_C)


class TestDrawMixing(unittest.TestCase):
    def setUp(self):
        self.t0 = tank(500.0, u=0.0)                             # no loss: isolates mixing
        self.mdot = 100.0 / 3600.0                               # 100 kg over one hour

    def test_one_hour_draw_matches_discrete_closed_form(self):
        x = self.mdot * DT / self.t0.mass_kg
        T, _, recs = run_const(70.0, 12, self.t0, mdot=self.mdot, T_m=20.0)
        self.assertAlmostEqual(T, 20.0 + 50.0 / (1 + x) ** 12, places=9)
        # compare with the continuous solution T_m + (T0 - T_m) exp(-m/M): first-order scheme, <0.1 K here
        self.assertAlmostEqual(T, 20.0 + 50.0 * math.exp(-100.0 / 500.0), delta=0.1)
        self.assertTrue(all(r.pump_on is False for r in recs))

    def test_first_order_convergence_in_dt(self):
        exact = 20.0 + 50.0 * math.exp(-100.0 / 500.0)
        errs = []
        for dt in (300.0, 150.0, 75.0):
            n, T = int(3600 / dt), 70.0
            for _ in range(n):
                T = step(T, 0.0, 15.0, 20.0, self.mdot, dt, self.t0, C, 75.0).T_new_C
            errs.append(abs(T - exact))
        self.assertLess(errs[1], 0.6 * errs[0])
        self.assertLess(errs[2], 0.6 * errs[1])

    def test_draw_with_loss_matches_exact_linear_solution(self):
        t = tank(500.0, u=0.8)
        a, b = self.mdot / t.mass_kg, t.UA_W_K / t.capacity_J_K
        Teq = (a * 20.0 + b * 15.0) / (a + b)
        T, _, _ = run_const(70.0, 12, t, T_amb=15.0, T_m=20.0, mdot=self.mdot)
        self.assertAlmostEqual(T, Teq + (70.0 - Teq) * math.exp(-(a + b) * 3600.0), delta=0.1)

    def test_outlet_is_tank_temperature_and_load_energy(self):
        r = step(70.0, 0.0, 15.0, 20.0, self.mdot, DT, self.t0, C, 75.0)
        self.assertAlmostEqual(r.Q_load_W, self.mdot * CP * (r.T_new_C - 20.0), places=9)
        self.assertLess(r.T_new_C, 70.0)
        self.assertGreater(r.T_new_C, 20.0)

    def test_larger_tank_cools_less(self):
        small = step(70.0, 0.0, 15.0, 20.0, self.mdot, DT, tank(200.0, u=0.0), C, 75.0).T_new_C
        large = step(70.0, 0.0, 15.0, 20.0, self.mdot, DT, tank(500.0, u=0.0), C, 75.0).T_new_C
        self.assertGreater(large, small)


class TestPumpOffResolve(unittest.TestCase):
    def test_negative_implicit_gain_triggers_pump_off_resolve(self):
        # Controller sees G=20 > G_c(33,30)=18 and > 10, so it tries the pump. Mains (60 C) pulls the new tank
        # temperature above the stagnation temperature a/b = 33.33 C -> implicit Q_u < 0 -> pump-off re-solve.
        t, mdot = tank(), 100.0 / 3600.0
        K, ml, ua = t.capacity_J_K / DT, mdot * CP, t.UA_W_K
        denom0, rhs0 = K + ml + ua, K * 33.0 + ml * 60.0 + ua * 30.0
        a, b = 2 * (0.75 * 20.0 + 4.5 * 30.0), 9.0
        self.assertLess(a - b * (rhs0 + a) / (denom0 + b), 0.0)                     # the pump-on solve would be negative
        r = step(33.0, 20.0, 30.0, 60.0, mdot, DT, t, C, 75.0)
        self.assertFalse(r.pump_on)
        self.assertEqual(r.Q_u_W, 0.0)
        self.assertEqual(r.Q_avail_W, 0.0)
        self.assertAlmostEqual(r.T_new_C, rhs0 / denom0, places=12)
        self.assertAlmostEqual(r.residual_W, 0.0, places=9)

    def test_pump_on_solution_is_consistent_with_hwb_at_new_temperature(self):
        t = tank()
        r = step(40.0, 800.0, 30.0, 20.0, 0.0, DT, t, C, 75.0)
        self.assertTrue(r.pump_on)
        self.assertGreater(r.Q_u_W, 0.0)
        self.assertAlmostEqual(r.Q_u_W, 2 * (0.75 * 800.0 - 4.5 * (r.T_new_C - 30.0)), places=9)
        self.assertGreater(r.T_new_C, 40.0)
        self.assertAlmostEqual(r.residual_W, 0.0, places=9)

    def test_no_gain_below_minimum_irradiance(self):
        r = step(40.0, 10.0, 30.0, 20.0, 0.0, DT, tank(), C, 75.0)
        self.assertFalse(r.pump_on)
        self.assertEqual(r.Q_u_W, 0.0)


class TestEnergyConservation(unittest.TestCase):
    def test_single_step_residual_zero_over_mixed_conditions(self):
        t = tank()
        cases = [(30.0, 700.0, 28.0, 22.0, 100 / 3600), (55.0, 0.0, 12.0, 14.0, 100 / 3600),
                 (74.0, 950.0, 33.0, 25.0, 0.0), (20.0, 30.0, 18.0, 12.0, 0.0), (60.0, 15.0, 10.0, 9.0, 50 / 3600)]
        for T_old, G, Ta, Tm, md in cases:
            r = step(T_old, G, Ta, Tm, md, DT, t, C, 75.0)
            self.assertAlmostEqual(r.residual_W, 0.0, places=6, msg=str((T_old, G, Ta, Tm, md)))

    def test_multi_step_ledger_closure_with_sun_draw_and_loss(self):
        t = tank()
        led, T, T0 = EnergyLedger(), 25.0, 25.0
        for i in range(288):                                       # 24 h, synthetic bell-shaped sun, 2 draws
            hr = i * DT / 3600.0
            G = max(0.0, 900.0 * math.sin(math.pi * (hr - 6.0) / 12.0)) if 6.0 <= hr <= 18.0 else 0.0
            md = 100.0 / 3600.0 if (6.5 <= hr < 7.5 or 18.5 <= hr < 19.5) else 0.0
            r = step(T, G, 30.0, 22.0, md, DT, t, C, 75.0)
            led.add_step(r, DT)
            T = r.T_new_C
        cl = led.closure(t.capacity_J_K, T0, T)
        self.assertLess(cl["residual_rel"], 1e-12)
        self.assertAlmostEqual(cl["avail_identity_gap_J"], 0.0, places=3)
        self.assertLess(cl["max_step_residual_W"], 1e-6)
        self.assertGreater(cl["E_collector_kWh"], 0.0)
        self.assertGreater(cl["E_load_kWh"], 0.0)
        self.assertGreater(cl["E_loss_kWh"], 0.0)


class TestHighLimit(unittest.TestCase):
    def test_single_step_hold_at_limit(self):
        t = tank()
        T_old, G, Ta = 74.9, 900.0, 30.0
        r = step(T_old, G, Ta, 20.0, 0.0, DT, t, C, 75.0)
        K, ua = t.capacity_J_K / DT, t.UA_W_K
        a, b = 2 * (0.75 * G + 4.5 * Ta), 9.0
        self.assertTrue(r.limited_by_Tmax)
        self.assertEqual(r.T_new_C, 75.0)
        q_hold = K * (75.0 - T_old) + ua * (75.0 - Ta)
        self.assertAlmostEqual(r.Q_u_W, q_hold, places=6)
        self.assertAlmostEqual(r.Q_avail_W, a - b * 75.0, places=9)
        self.assertAlmostEqual(r.Q_curtailed_W, (a - b * 75.0) - q_hold, places=6)
        self.assertGreater(r.Q_curtailed_W, 0.0)
        self.assertAlmostEqual(r.pump_on_frac, q_hold / (a - b * 75.0), places=9)
        self.assertTrue(0.0 < r.pump_on_frac < 1.0)
        self.assertAlmostEqual(r.residual_W, 0.0, places=6)

    def test_never_exceeds_limit_even_with_huge_collector(self):
        big = type(C)(area_m2=200.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
        r = step(74.99, 1000.0, 30.0, 20.0, 0.0, DT, tank(50.0), big, 75.0)
        self.assertLessEqual(r.T_new_C, 75.0 + 1e-12)
        self.assertTrue(r.limited_by_Tmax)

    def test_long_run_reaches_and_holds_limit_with_curtailment_accounted(self):
        t = tank(100.0)
        col = type(C)(area_m2=6.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
        led, T, Ts = EnergyLedger(), 20.0, []
        for _ in range(288):                                       # 24 h of constant strong sun, no draw
            r = step(T, 900.0, 30.0, 20.0, 0.0, DT, t, col, 75.0)
            led.add_step(r, DT)
            T = r.T_new_C
            Ts.append(T)
        self.assertLessEqual(max(Ts), 75.0 + 1e-9)
        self.assertAlmostEqual(max(Ts), 75.0, places=9)
        first = next(i for i, x in enumerate(Ts) if x >= 75.0 - 1e-9)
        self.assertTrue(all(abs(x - 75.0) < 1e-9 for x in Ts[first:]))     # holds at the limit afterwards
        cl = led.closure(t.capacity_J_K, 20.0, T)
        self.assertLess(cl["residual_rel"], 1e-12)
        self.assertGreater(cl["E_curtailed_kWh"], 0.0)
        self.assertAlmostEqual(cl["avail_identity_gap_J"], 0.0, places=3)

    def test_initial_temperature_above_limit_rejected(self):
        with self.assertRaises(ValueError):
            step(76.0, 800.0, 30.0, 20.0, 0.0, DT, tank(), C, 75.0)

    def test_draw_below_limit_after_hold_recovers_energy(self):
        t = tank(100.0)
        col = type(C)(area_m2=6.0, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
        r_hold = step(75.0, 900.0, 30.0, 20.0, 0.0, DT, t, col, 75.0)
        r_draw = step(75.0, 900.0, 30.0, 20.0, 100.0 / 3600.0, DT, t, col, 75.0)
        self.assertGreater(r_draw.Q_u_W, r_hold.Q_u_W)             # drawing water lets the collector deliver more


if __name__ == "__main__":
    unittest.main()
