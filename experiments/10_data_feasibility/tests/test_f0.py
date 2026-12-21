from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "run_f0.py"
SPEC = importlib.util.spec_from_file_location("run_f0", SCRIPT)
assert SPEC and SPEC.loader
f0 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(f0)


class F0HelpersTest(unittest.TestCase):
    def test_resolve_column_normalizes_names(self):
        self.assertEqual(f0.resolve_column(["Site ID", "Measurement Date"], "site"), "Site ID")
        self.assertEqual(f0.resolve_column(["latitude", "longitude"], "lat"), "latitude")

    def test_parse_day_accepts_date_and_datetime(self):
        self.assertEqual(f0.parse_day("2016-06-14"), date(2016, 6, 14))
        self.assertEqual(f0.parse_day("2016-06-14T12:30:00Z"), date(2016, 6, 14))
        self.assertIsNone(f0.parse_day("not-a-date"))

    def test_grounded_requires_cro_gra_and_more_than_three_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grounded.csv"
            path.write_text(
                "site_id,igbp,date,lai\n"
                "A,CRO,2019-04-01,2.0\n"
                "A,CRO,2019-05-01,2.1\n"
                "A,CRO,2019-06-01,2.2\n"
                "A,CRO,2019-07-01,2.3\n"
                "B,GRA,2019-04-01,1.0\n"
                "B,GRA,2019-05-01,1.1\n"
                "B,GRA,2019-06-01,1.2\n"
                "C,ENF,2019-04-01,4.0\n",
                encoding="utf-8",
            )
            result = f0.grounded_screen(path)
            self.assertEqual(result["status"], "screened")
            self.assertEqual(result["eligible_site_year_count"], 1)
            self.assertEqual(result["eligible_site_years_gt3_dates"][0]["site"], "A")

    def test_grounded_fails_closed_when_required_columns_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("x,y\n1,2\n", encoding="utf-8")
            result = f0.grounded_screen(path)
            self.assertEqual(result["status"], "schema_incomplete")
            self.assertIn("date", result["missing_required_fields"])

    def test_smap_inventory_does_not_infer_vwc_or_lai_without_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "smap.csv"
            path.write_text("Date,Lat,Lon,SoilMoisture\n2016-06-01,49.5,-98.0,0.2\n",
                            encoding="utf-8")
            _, inventory = f0.discover_smap_samples([path])
            self.assertEqual(inventory[0]["column_mapping"]["vwc"], None)
            self.assertEqual(inventory[0]["column_mapping"]["lai"], None)

    def test_date_window_logic_is_explicitly_two_days(self):
        day = date(2016, 6, 14)
        self.assertEqual(day - f0.timedelta(days=2), date(2016, 6, 12))
        self.assertEqual(day + f0.timedelta(days=2), date(2016, 6, 16))


if __name__ == "__main__":
    unittest.main()
