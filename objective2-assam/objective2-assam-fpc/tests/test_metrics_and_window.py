import math
import unittest

import pandas as pd

from src.collector_fpc import collector_from_config
from src.demand import load_demand
from src.io_weather import load_regime_weather
from src.metrics import compute_metrics
from src.simulate import initial_temperature_C, run_window
from src.tank_mixed import tank_from_config
from tests.common import CFG

CP = 4186.0


def recs(events):
    """events: list of (ist_date, hour_ist, T_out, T_mains, mass_kg) -> one sub-step record each."""
    return pd.DataFrame([dict(ist_date=d, hour_ist=h, draw_kg=m, T_out_C=T, T_mains_C=Tm) for d, h, T, Tm, m in events])


class TestSeparateMetrics(unittest.TestCase):
    def test_delivery_fails_while_solar_fraction_high(self):
        m = compute_metrics(recs([("d1", 7, 49.0, 20.0, 100.0), ("d1", 19, 49.0, 20.0, 100.0)]), CP)
        self.assertEqual(m["DS_event"], 0.0)
        self.assertEqual(m["DS_mass"], 0.0)
        self.assertAlmostEqual(m["SF"], 1.0 - 1.0 / 30.0, places=12)          # (50-49)/(50-20)
        self.assertEqual(m["E_over_kWh"], 0.0)

    def test_overheated_delivery_caps_solar_fraction_and_reports_excess(self):
        m = compute_metrics(recs([("d1", 7, 70.0, 20.0, 100.0), ("d1", 19, 70.0, 20.0, 100.0)]), CP)
        self.assertEqual((m["DS_event"], m["DS_mass"], m["SF"]), (1.0, 1.0, 1.0))
        self.assertAlmostEqual(m["E_over_frac_of_ideal"], 20.0 / 30.0, places=12)
        self.assertAlmostEqual(m["E_over_kWh"], 200.0 * CP * 20.0 / 3.6e6, places=9)

    def test_threshold_is_inclusive(self):
        m = compute_metrics(recs([("d1", 7, 50.0, 20.0, 10.0)]), CP)
        self.assertEqual((m["DS_event"], m["DS_mass"]), (1.0, 1.0))

    def test_event_vs_mass_definitions_differ(self):
        # one event: half the mass at 55 C, half at 46 C -> mean 50.5 C (event OK), but only 50% of mass >= 50 C
        m = compute_metrics(recs([("d1", 7, 55.0, 20.0, 50.0), ("d1", 7, 46.0, 20.0, 50.0)]), CP)
        self.assertEqual(m["DS_event"], 1.0)
        self.assertAlmostEqual(m["DS_mass"], 0.5, places=12)
        self.assertEqual(m["n_events"], 1)
        # energy: unmet = 50 kg*(50-46), over = 50 kg*(55-50)
        self.assertAlmostEqual(m["E_unmet_kWh"], 50.0 * CP * 4.0 / 3.6e6, places=9)
        self.assertAlmostEqual(m["E_over_kWh"], 50.0 * CP * 5.0 / 3.6e6, places=9)

    def test_events_counted_per_date_and_hour_with_hour_breakdown(self):
        m = compute_metrics(recs([("d1", 7, 52.0, 20.0, 100.0), ("d1", 19, 48.0, 20.0, 100.0),
                                  ("d2", 7, 51.0, 20.0, 100.0), ("d2", 19, 53.0, 20.0, 100.0)]), CP)
        self.assertEqual(m["n_events"], 4)
        self.assertAlmostEqual(m["DS_event"], 0.75, places=12)
        self.assertEqual(m["DS_event_by_hour"], {7: 1.0, 19: 0.5})

    def test_no_draws_gives_nan(self):
        m = compute_metrics(recs([("d1", 3, 40.0, 20.0, 0.0)]), CP)
        self.assertTrue(math.isnan(m["DS_event"]) and math.isnan(m["SF"]))


class TestRealWeatherWindows(unittest.TestCase):
    """Short windows (3 IST days) on the real frozen weather: foundation checks only, not performance results."""

    @classmethod
    def setUpClass(cls):
        cls.col, cls.tank, cls.dem = collector_from_config(CFG), tank_from_config(CFG), load_demand(CFG)
        cls.weather = {c: load_regime_weather(c, CFG).data for c in (0, 1, 2)}
        cls.dt, cls.tmax = float(CFG.get("numerics.timestep_s")), float(CFG.get("tank.max_water_temp_C"))

    def window(self, cid, start):
        w = self.weather[cid]
        T0 = initial_temperature_C(w[w.ist_date >= start].head(24), CFG.get("simulation.initial_temperature_mode"))
        rec, led, T_end = run_window(w, self.tank, self.col, self.dem, dt_s=self.dt, T_max_C=self.tmax, T0_C=T0,
                                     start_date=start, n_days=3)
        return rec, led, T0, T_end

    def test_energy_closure_all_regimes_winter_and_summer(self):
        for cid in (0, 1, 2):
            for start in ("2016-01-10", "2016-06-10"):
                rec, led, T0, T_end = self.window(cid, start)
                cl = led.closure(self.tank.capacity_J_K, T0, T_end)
                self.assertEqual(len(rec), 3 * 24 * 12)
                self.assertLess(cl["residual_rel"], 1e-9, (cid, start, cl))
                self.assertLess(cl["max_step_residual_W"], 1e-6, (cid, start))
                self.assertAlmostEqual(cl["avail_identity_gap_J"], 0.0, places=2)
                self.assertFalse(rec.isna().any().any())
                self.assertLessEqual(rec.T_out_C.max(), self.tmax + 1e-9)

    def test_draw_mass_and_ist_rows(self):
        rec, _, _, _ = self.window(0, "2016-01-10")
        self.assertAlmostEqual(rec.draw_kg.sum(), 600.0, places=9)                 # 3 days x 200 kg
        self.assertEqual(sorted(rec.loc[rec.draw_kg > 0, "hour_ist"].unique()), [7, 19])
        self.assertEqual(sorted(rec.loc[rec.draw_kg > 0, "timestamp_utc"].dt.hour.unique()), [1, 13])

    def test_no_collector_gain_without_sun(self):
        rec, _, _, _ = self.window(1, "2016-06-10")
        dark = rec[rec.GHI_Wm2 <= 10.0]
        self.assertGreater(len(dark), 0)
        self.assertTrue((dark.Q_u_W == 0.0).all())
        self.assertFalse(dark.pump_on.any())
        self.assertTrue((rec.Q_u_W >= 0.0).all())

    def test_metrics_run_on_window_and_are_well_formed(self):
        rec, _, _, _ = self.window(2, "2016-01-10")
        m = compute_metrics(rec, self.tank.water.cp_J_kgK, float(CFG.get("delivery.target_temp_C")))
        self.assertEqual(m["n_events"], 6)
        for k in ("DS_event", "DS_mass"):
            self.assertTrue(0.0 <= m[k] <= 1.0)
        self.assertTrue(math.isfinite(m["SF"]) and m["SF"] <= 1.0)
        self.assertGreaterEqual(m["E_over_kWh"], 0.0)

    def test_initial_temperature_modes(self):
        w = self.weather[0].head(24)
        self.assertEqual(initial_temperature_C(w, "first_day_mains"), float(w.T_mains_C.iloc[0]))
        with self.assertRaises(ValueError):
            initial_temperature_C(w, "fixed_30C")


if __name__ == "__main__":
    unittest.main()
