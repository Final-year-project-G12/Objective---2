import copy
import tempfile
import unittest
from pathlib import Path

import yaml

from src.collector_fpc import collector_from_config
from src.config_loader import ConfigError, load_config
from src.tank_mixed import tank_from_config
from tests.common import CFG


class TestBaselineConfig(unittest.TestCase):
    def test_baseline_values_match_brief(self):
        g = CFG.get
        self.assertEqual(g("collector.type"), "flat_plate")
        self.assertEqual(g("collector.model"), "hottel_whillier_bliss")
        self.assertEqual(g("design_baseline.collector_area_m2"), 2.0)
        self.assertEqual(g("collector.fr_tau_alpha"), 0.75)
        self.assertEqual(g("collector.fr_ul_W_m2K"), 4.5)
        self.assertEqual(g("collector.min_irradiance_cutoff_Wm2"), 10.0)
        self.assertEqual(g("tank.model"), "single_fully_mixed_node")
        self.assertEqual(g("design_baseline.tank_volume_L"), 500.0)
        self.assertEqual(g("tank.height_to_diameter_ratio"), 2.0)
        self.assertEqual(g("tank.U_tank_W_m2K"), 0.8)
        self.assertEqual(g("tank.max_water_temp_C"), 75.0)
        self.assertEqual(g("delivery.target_temp_C"), 50.0)
        self.assertEqual(g("demand.scenario_L_per_day"), 200)
        self.assertEqual(g("demand.draw_hours_ist"), [7, 19])
        self.assertEqual(g("demand.draw_mass_kg"), 100.0)
        self.assertEqual(g("water.cp_J_kgK"), 4186.0)
        self.assertEqual(g("water.density_kg_m3"), 1000.0)
        self.assertEqual(g("numerics.timestep_s"), 300)

    def test_provisional_parameters_are_labelled(self):
        prov = CFG.provisional()
        for p in ("collector.fr_tau_alpha", "collector.fr_ul_W_m2K", "collector.min_irradiance_cutoff_Wm2",
                  "tank.U_tank_W_m2K", "tank.environment_temperature_mode", "simulation.initial_temperature_mode"):
            self.assertIn(p, prov)
        self.assertIn("NOT a measured", CFG.entry("collector.fr_tau_alpha")["source"])
        self.assertIn("NOT measured", CFG.entry("collector.fr_ul_W_m2K")["source"])

    def test_every_parameter_has_status_and_source(self):
        params = CFG.parameters()
        self.assertGreater(len(params), 30)
        for path, e in params:
            self.assertTrue(str(e.get("source", "")).strip(), path)
            self.assertIn(e["status"], {"USER_SPECIFIED", "PROVISIONAL_ASSUMPTION", "PHYSICAL_CONSTANT",
                                        "FIRST_TEST_VALUE", "UPSTREAM_CONTRACT"}, path)

    def test_missing_provenance_is_rejected(self):
        raw = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs" / "system_assam_fpc.yaml").read_text(encoding="utf-8"))
        bad = copy.deepcopy(raw)
        del bad["collector"]["fr_ul_W_m2K"]["source"]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.yaml"
            p.write_text(yaml.safe_dump(bad), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(system_file=p)

    def test_objects_built_from_config(self):
        c, t = collector_from_config(CFG), tank_from_config(CFG)
        self.assertEqual((c.area_m2, c.fr_tau_alpha, c.fr_ul_W_m2K, c.g_min_Wm2), (2.0, 0.75, 4.5, 10.0))
        self.assertEqual((t.volume_L, t.h_over_d, t.u_W_m2K), (500.0, 2.0, 0.8))

    def test_inputs_are_read_only_external_paths(self):
        self.assertEqual(CFG.weather_dir.name, "objective2-assam-nasapower")
        self.assertTrue(CFG.weather_dir.is_dir())
        self.assertNotIn(CFG.weather_dir, CFG.root.parents)
        self.assertEqual(len(CFG.regimes), 3)
        self.assertEqual([r["point_id"] for r in CFG.regimes], ["ASP_0003", "ASP_0036", "ASP_0080"])


if __name__ == "__main__":
    unittest.main()
