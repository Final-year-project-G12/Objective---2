import unittest

from src.collector_fpc import (CollectorParams, critical_irradiance_Wm2, linear_coeffs, pump_enabled,
                               stagnation_temperature_C, useful_gain_unclipped_W, useful_gain_W)
from tests.common import BASE_COLLECTOR as C


class TestHWBGain(unittest.TestCase):
    def test_hand_calculated_gain(self):
        # A*(FRta*G - FRUL*(Tin-Tamb)) = 2*(0.75*800 - 4.5*(40-30)) = 2*(600-45) = 1110 W
        self.assertAlmostEqual(useful_gain_W(800.0, 40.0, 30.0, C), 1110.0, places=9)
        # 2*(0.75*500 - 4.5*(60-25)) = 2*(375-157.5) = 435 W
        self.assertAlmostEqual(useful_gain_W(500.0, 60.0, 25.0, C), 435.0, places=9)
        self.assertAlmostEqual(useful_gain_W(800.0, 40.0, 30.0, C), useful_gain_unclipped_W(800.0, 40.0, 30.0, C), places=12)

    def test_gain_scales_with_area(self):
        c4 = CollectorParams(4.0, 0.75, 4.5, 10.0)
        self.assertAlmostEqual(useful_gain_W(800.0, 40.0, 30.0, c4), 2220.0, places=9)

    def test_unclipped_gain_can_be_negative(self):
        # 2*(0.75*100 - 4.5*(80-20)) = 2*(75-270) = -390 W
        self.assertAlmostEqual(useful_gain_unclipped_W(100.0, 80.0, 20.0, C), -390.0, places=9)


class TestCriticalIrradianceAndPump(unittest.TestCase):
    def test_critical_irradiance(self):
        # 4.5*(60-30)/0.75 = 180 W/m2
        self.assertAlmostEqual(critical_irradiance_Wm2(60.0, 30.0, C), 180.0, places=9)
        self.assertLess(critical_irradiance_Wm2(20.0, 30.0, C), 0.0)       # inlet colder than ambient

    def test_gain_is_zero_at_critical_irradiance(self):
        self.assertAlmostEqual(useful_gain_unclipped_W(180.0, 60.0, 30.0, C), 0.0, places=9)
        self.assertFalse(pump_enabled(180.0, 60.0, 30.0, C))               # strict inequality
        self.assertEqual(useful_gain_W(180.0, 60.0, 30.0, C), 0.0)

    def test_just_above_critical_irradiance(self):
        # 2*(0.75*181 - 4.5*30) = 2*(135.75-135) = 1.5 W
        self.assertTrue(pump_enabled(181.0, 60.0, 30.0, C))
        self.assertAlmostEqual(useful_gain_W(181.0, 60.0, 30.0, C), 1.5, places=9)

    def test_pump_off_below_critical_never_negative(self):
        # G_c(170, 30) = 4.5*140/0.75 = 840 > 800
        self.assertFalse(pump_enabled(800.0, 170.0, 30.0, C))
        self.assertEqual(useful_gain_W(800.0, 170.0, 30.0, C), 0.0)

    def test_pump_off_at_or_below_minimum_irradiance(self):
        self.assertFalse(pump_enabled(10.0, 20.0, 20.0, C))               # equal to cutoff -> off
        self.assertFalse(pump_enabled(9.99, 20.0, 20.0, C))
        self.assertEqual(useful_gain_W(10.0, 20.0, 20.0, C), 0.0)
        self.assertTrue(pump_enabled(10.01, 20.0, 20.0, C))
        self.assertAlmostEqual(useful_gain_W(10.01, 20.0, 20.0, C), 2 * 0.75 * 10.01, places=9)

    def test_night_zero_gain(self):
        self.assertEqual(useful_gain_W(0.0, 10.0, 25.0, C), 0.0)

    def test_stagnation_temperature(self):
        # 30 + 0.75*800/4.5 = 163.333...
        self.assertAlmostEqual(stagnation_temperature_C(800.0, 30.0, C), 30.0 + 600.0 / 4.5, places=9)
        self.assertAlmostEqual(useful_gain_unclipped_W(800.0, stagnation_temperature_C(800.0, 30.0, C), 30.0, C), 0.0, places=9)


class TestLinearForm(unittest.TestCase):
    def test_a_b_hand_values(self):
        a, b = linear_coeffs(800.0, 30.0, C)
        self.assertAlmostEqual(a, 2 * (0.75 * 800 + 4.5 * 30), places=9)     # 1470 W
        self.assertAlmostEqual(b, 9.0, places=12)                            # 2*4.5 W/K

    def test_linear_form_equals_direct_form(self):
        a, b = linear_coeffs(800.0, 30.0, C)
        for T in (20.0, 40.0, 75.0, 120.0):
            self.assertAlmostEqual(a - b * T, useful_gain_unclipped_W(800.0, T, 30.0, C), places=9)

    def test_invalid_parameters_rejected(self):
        with self.assertRaises(ValueError): CollectorParams(0.0, 0.75, 4.5, 10.0)
        with self.assertRaises(ValueError): CollectorParams(2.0, 0.75, -1.0, 10.0)


if __name__ == "__main__":
    unittest.main()
