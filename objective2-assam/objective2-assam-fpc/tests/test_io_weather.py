import unittest

import numpy as np
import pandas as pd

from src.io_weather import (WeatherValidationError, check_upstream_validation, fingerprint, load_all_regimes,
                            validate_frames)
from tests.common import CFG

REGIMES = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}


class TestLoadRealWeather(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = CFG.regimes
        cls.paths = [CFG.weather_dir / x[k] for x in r for k in ("hourly_file", "mains_file")]
        cls.before = {p: fingerprint(p) for p in cls.paths}
        cls.all = load_all_regimes(CFG)
        cls.after = {p: fingerprint(p) for p in cls.paths}

    def test_three_regimes_loaded(self):
        self.assertEqual(sorted(self.all), [0, 1, 2])
        for cid, rw in self.all.items():
            self.assertEqual(rw.point_id, REGIMES[cid])
            self.assertEqual(rw.regime, f"C{cid}")

    def test_row_counts_and_columns(self):
        for rw in self.all.values():
            d = rw.data
            self.assertEqual(len(d), 87648)
            self.assertEqual(d.ist_date.nunique(), 3652)
            self.assertTrue((d.groupby("ist_date").size() == 24).all())
            for c in ("timestamp_utc", "ist_date", "hour_ist", "GHI_Wm2", "T_amb_C", "T_mains_C"):
                self.assertIn(c, d.columns)

    def test_no_missing_values_and_ranges(self):
        for rw in self.all.values():
            d = rw.data
            self.assertFalse(d[["GHI_Wm2", "T_amb_C", "T_mains_C", "RH_pct", "wind_ms", "hour_ist"]].isna().any().any())
            self.assertGreaterEqual(d.GHI_Wm2.min(), 0.0)
            self.assertLessEqual(d.GHI_Wm2.max(), 1400.0)

    def test_timestamps_hourly_utc_and_ist_labels(self):
        for rw in self.all.values():
            ts = rw.data.timestamp_utc
            self.assertEqual(str(ts.dt.tz), "UTC")
            self.assertTrue((ts.diff().dropna() == pd.Timedelta("1h")).all())
            self.assertEqual(str(ts.iloc[0]), "2016-01-01 18:00:00+00:00")
            self.assertEqual(str(ts.iloc[-1]), "2025-12-31 17:00:00+00:00")
            self.assertTrue(((ts.dt.hour + 6) % 24 == rw.data.hour_ist).all())
            self.assertEqual(set(rw.data.loc[ts.dt.hour == 1, "hour_ist"]), {7})
            self.assertEqual(set(rw.data.loc[ts.dt.hour == 13, "hour_ist"]), {19})
            self.assertEqual(rw.data.ist_date.iloc[0], "2016-01-02")
            self.assertEqual(rw.data.ist_date.iloc[-1], "2025-12-31")

    def test_join_on_ist_date_matches_mains_file(self):
        for rw in self.all.values():
            m = pd.read_csv(rw.mains_path).set_index("ist_date").T_mains_C
            j = rw.data.drop_duplicates("ist_date").set_index("ist_date").T_mains_C
            self.assertTrue(np.array_equal(m.reindex(j.index).to_numpy(), j.to_numpy()))
            # constant within each IST day, equal to max(5, 24 h mean T_amb - 6)
            self.assertTrue((rw.data.groupby("ist_date").T_mains_C.nunique() == 1).all())
            exp = np.maximum(5.0, rw.data.groupby("ist_date").T_amb_C.mean() - 6.0)
            self.assertTrue(np.allclose(j.reindex(exp.index).to_numpy(), exp.to_numpy(), rtol=0, atol=1e-9))

    def test_input_files_not_modified_by_loading(self):
        self.assertEqual(self.before, self.after)

    def test_upstream_validation_has_no_failures(self):
        counts = check_upstream_validation(CFG)
        self.assertNotIn("FAIL", counts)
        self.assertGreater(counts.get("PASS", 0), 10)


class TestValidationRejectsBadInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = CFG.regimes[0]
        cls.h = pd.read_csv(CFG.weather_dir / r["hourly_file"])
        cls.m = pd.read_csv(CFG.weather_dir / r["mains_file"])

    def check(self, h, m, needle):
        with self.assertRaises(WeatherValidationError) as cm:
            validate_frames(h, m, CFG, 0, "ASP_0003")
        self.assertIn(needle, str(cm.exception))

    def test_clean_frames_pass(self):
        out = validate_frames(self.h, self.m, CFG, 0, "ASP_0003")
        self.assertEqual(len(out), 87648)

    def test_missing_row(self):
        self.check(self.h.drop(index=1000).reset_index(drop=True), self.m, "rows")

    def test_nan_value_not_filled(self):
        h = self.h.copy(); h.loc[500, "T_amb_C"] = np.nan
        self.check(h, self.m, "missing values")

    def test_duplicate_timestamp(self):
        h = self.h.copy(); h.loc[200, "timestamp_utc"] = h.loc[199, "timestamp_utc"]
        self.check(h, self.m, "duplicate timestamps")

    def test_wrong_hour_ist(self):
        h = self.h.copy(); h.loc[300, "hour_ist"] = (int(h.loc[300, "hour_ist"]) + 1) % 24
        self.check(h, self.m, "hour_ist")

    def test_nonok_qc_flag(self):
        h = self.h.copy(); h.loc[10, "qc_flag"] = "MISSING:T_amb_C"
        self.check(h, self.m, "qc_flag")

    def test_wrong_point_id(self):
        h = self.h.copy(); h["point_id"] = "ASP_0099"
        self.check(h, self.m, "point_id")

    def test_incomplete_mains_day(self):
        m = self.m.copy(); m.loc[5, "day_complete"] = False
        self.check(self.h, m, "incomplete days")

    def test_mains_not_matching_24h_mean(self):
        m = self.m.copy(); m.loc[7, "T_mains_C"] += 0.5
        self.check(self.h, m, "T_mains_C differs")

    def test_missing_column(self):
        self.check(self.h.drop(columns=["hour_ist"]), self.m, "missing columns")

    def test_negative_irradiance(self):
        h = self.h.copy(); h.loc[50, "GHI_Wm2"] = -3.0
        self.check(h, self.m, "GHI")


if __name__ == "__main__":
    unittest.main()
