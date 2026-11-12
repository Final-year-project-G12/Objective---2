import unittest

import numpy as np
import pandas as pd

from src.collector_fpc import collector_from_config
from src.demand import load_demand
from src.io_weather import load_regime_weather
from src.reporting import daily_table
from src.simulate import run_with_spinup, spinup_settings_from_config
from src.tank_mixed import tank_from_config
from tests.common import CFG


class TestDailyTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = load_regime_weather(0, CFG).data
        cls.tk, cls.col = tank_from_config(CFG), collector_from_config(CFG)
        cls.sim = run_with_spinup(cls.w, cls.tk, cls.col, load_demand(CFG), start_date="2016-01-02", n_days=30, dt_s=300.0,
                                  T_max_C=75.0, settings=spinup_settings_from_config(CFG))
        cls.d = daily_table(cls.sim, cls.tk, 300.0)

    def test_daily_irradiation_matches_independent_weather_daily_file(self):
        p = CFG.weather_dir / "data/weather/processed/weather_regime_assam_cluster0_daily.csv"
        ref = pd.read_csv(p).set_index("ist_date").GHI_daily_kWh.reindex(self.d.ist_date)      # computed from the hourly file elsewhere
        self.assertTrue(np.allclose(self.d.GHI_daily_kWh_m2.to_numpy(), ref.to_numpy(), rtol=0, atol=1e-9))

    def test_thirty_days_and_draw_per_day(self):
        self.assertEqual(len(self.d), 30)
        self.assertTrue(np.allclose(self.d.draw_kg, 200.0))

    def test_daily_energies_sum_to_ledger_totals(self):
        cl = self.sim.closure
        for col, key in (("E_collector_kWh", "E_collector_kWh"), ("E_loss_kWh", "E_loss_kWh"),
                         ("E_draw_kWh", "E_load_kWh"), ("E_curtailed_kWh", "E_curtailed_kWh")):
            self.assertAlmostEqual(self.d[col].sum(), cl[key], places=9, msg=col)
        self.assertAlmostEqual(self.d.dE_stored_kWh.sum(), cl["delta_stored_J"] / 3.6e6, places=9)

    def test_daily_residuals_vanish_and_chain_of_end_temperatures(self):
        self.assertLess(self.d.E_residual_kWh.abs().max(), 1e-9)
        self.assertAlmostEqual(self.d.T_tank_end_C.iloc[-1], self.sim.T_end_C, places=12)
        self.assertTrue((self.d.T_tank_min_C <= self.d.T_tank_mean_C).all() and (self.d.T_tank_mean_C <= self.d.T_tank_max_C).all())

    def test_draw_energy_matches_mass_cp_outlet(self):
        r = self.sim.records
        e = (r.draw_kg * 4186.0 * (r.T_out_C - r.T_mains_C)).groupby(r.ist_date).sum() / 3.6e6
        self.assertTrue(np.allclose(self.d.set_index("ist_date").E_draw_kWh.to_numpy(), e.to_numpy(), rtol=1e-12, atol=1e-9))


if __name__ == "__main__":
    unittest.main()
