import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.demand import DemandError, DemandModel, from_masses, load_demand
from src.io_weather import load_regime_weather
from src.simulate import run_window
from tests.common import BASE_COLLECTOR, CFG, tank

MDOT = 100.0 / 3600.0


class TestDemandProfiles(unittest.TestCase):
    def test_baseline_200_draws_at_ist_7_and_19(self):
        d = load_demand(CFG)
        self.assertEqual([h for h in range(24) if d.draw_mass_kg(h) > 0], [7, 19])
        self.assertEqual(d.draw_mass_kg(7), 100.0)
        self.assertEqual(d.draw_mass_kg(19), 100.0)
        self.assertEqual(d.daily_mass_kg, 200.0)
        self.assertAlmostEqual(d.mass_flow_kg_s(7), MDOT, places=15)
        self.assertEqual(d.mass_flow_kg_s(8), 0.0)

    def test_sensitivity_scenarios_load_without_touching_config(self):
        for litres, per in ((100, 50.0), (150, 75.0), (200, 100.0)):
            d = load_demand(CFG, litres)
            self.assertEqual(d.daily_mass_kg, float(litres))
            self.assertEqual((d.draw_mass_kg(7), d.draw_mass_kg(19)), (per, per))
        self.assertEqual(CFG.get("demand.scenario_L_per_day"), 200)       # config unchanged by loading others

    def test_scenarios_are_exact_multiples_of_baseline(self):
        base = load_demand(CFG, 200).draw_mass_kg_by_hour
        for litres, f in ((100, 0.5), (150, 0.75)):
            self.assertEqual(tuple(x * f for x in base), load_demand(CFG, litres).draw_mass_kg_by_hour)

    def test_profile_scheduled_on_utc_hours_is_rejected(self):
        hours = list(range(24))
        mass = [100.0 if h in (1, 13) else 0.0 for h in hours]            # draws placed at UTC-hour rows
        df = pd.DataFrame({"hour": hours, "draw_fraction": [m / 200 for m in mass], "draw_volume_L": mass, "draw_mass_kg": mass})
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "demand.csv"
            df.to_csv(p, index=False)
            with self.assertRaises(DemandError):
                load_demand(CFG, 200, path=p)

    def test_wrong_total_rejected(self):
        hours = list(range(24))
        mass = [90.0 if h in (7, 19) else 0.0 for h in hours]
        df = pd.DataFrame({"hour": hours, "draw_fraction": 0.0, "draw_volume_L": mass, "draw_mass_kg": mass})
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "demand.csv"
            df.to_csv(p, index=False)
            with self.assertRaises(DemandError):
                load_demand(CFG, 200, path=p)

    def test_hour_range_checked(self):
        with self.assertRaises(DemandError):
            load_demand(CFG).draw_mass_kg(24)


class TestISTScheduling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = load_regime_weather(0, CFG).data

    def test_draw_rows_are_ist_7_and_19_which_are_utc_01_and_13(self):
        d = load_demand(CFG)
        w = self.w.iloc[:96].copy()
        w["flow"] = [d.mass_flow_kg_s(int(h)) for h in w.hour_ist]
        on = w[w.flow > 0]
        self.assertEqual(sorted(set(on.hour_ist)), [7, 19])
        self.assertEqual(sorted(set(on.timestamp_utc.dt.hour)), [1, 13])
        # the UTC clock hours 7 and 19 must NOT carry a draw
        utc7_19 = w[w.timestamp_utc.dt.hour.isin([7, 19])]
        self.assertTrue((utc7_19.flow == 0).all())

    def test_run_window_draws_follow_hour_ist_not_utc(self):
        # 24 synthetic rows; hour_ist deliberately offset from UTC by 6 h as in the real data.
        ts = pd.date_range("2016-01-01 18:00", periods=24, freq="h", tz="UTC")
        w = pd.DataFrame({"timestamp_utc": ts, "ist_date": "2016-01-02", "hour_ist": [(h + 6) % 24 for h in ts.hour],
                          "GHI_Wm2": 0.0, "T_amb_C": 20.0, "T_mains_C": 20.0})
        rec, _, _ = run_window(w, tank(500.0, u=0.0), BASE_COLLECTOR, load_demand(CFG), dt_s=300.0, T_max_C=75.0, T0_C=60.0)
        drawn = rec.groupby("hour_ist").draw_kg.sum()
        self.assertEqual(sorted(drawn[drawn > 0].index), [7, 19])
        self.assertAlmostEqual(drawn[7], 100.0, places=9)
        self.assertAlmostEqual(drawn[19], 100.0, places=9)
        self.assertAlmostEqual(rec.draw_kg.sum(), 200.0, places=9)
        utc_of_draw = rec.loc[rec.draw_kg > 0, "timestamp_utc"].dt.hour.unique()
        self.assertEqual(sorted(utc_of_draw), [1, 13])

    def test_custom_profile_moves_with_ist_hour(self):
        d = from_masses({10: 40.0})
        self.assertEqual(d.mass_flow_kg_s(10), 40.0 / 3600.0)
        self.assertEqual(d.mass_flow_kg_s(7), 0.0)
        self.assertIsInstance(d, DemandModel)


if __name__ == "__main__":
    unittest.main()
