from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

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

    def test_zip_extraction_only_extracts_csv_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "sample.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("folder/observations.csv", "date,lat,lon\\n2016-06-01,49,-98\\n")
                bundle.writestr("readme.txt", "not a data table")
            extracted = f0.extract_csv_archives(root)
            self.assertEqual(len(extracted), 1)
            self.assertEqual(extracted[0].name, "observations.csv")
            self.assertIn("2016-06-01", extracted[0].read_text(encoding="utf-8"))

    def test_zip_extraction_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("../outside.csv", "secret\\n")
            with self.assertRaises(f0.F0Error):
                f0.extract_csv_archives(root)

    @patch.object(f0, "stream_download")
    @patch.object(f0, "get_json")
    def test_grounded_download_uses_pinned_manifest_checksums(self, get_json, stream_download):
        manifest = json.loads((SCRIPT.parent / "manifest.json").read_text(encoding="utf-8"))
        names = ("all_fiducial_reference_measurements.csv", "s2_l2a_matchups.csv")
        get_json.return_value = {
            "files": [
                {"key": names[0], "checksum": "md5:f103d80ab11761e0411ab9d8dfd4bbac",
                 "links": {"self": "https://example.test/api/file1", "download": "https://example.test/file1"}},
                {"key": names[1], "checksum": "md5:b206bfd4e70580bf9e7204ddfa22ba9e",
                 "links": {"self": "https://example.test/api/file2", "download": "https://example.test/file2"}},
            ]
        }
        stream_download.side_effect = [{"path": names[0]}, {"path": names[1]}]
        with tempfile.TemporaryDirectory() as tmp:
            f0.download_grounded(Path(tmp), manifest)
        self.assertEqual(stream_download.call_args_list[0].args[0], "https://example.test/file1")
        self.assertEqual(stream_download.call_args_list[0].kwargs["expected_md5"],
                         "f103d80ab11761e0411ab9d8dfd4bbac")

    def test_point_in_polygon_respects_holes(self):
        polygon = {
            "type": "Polygon",
            "coordinates": [
                [[-99, 49], [-97, 49], [-97, 51], [-99, 51], [-99, 49]],
                [[-98.5, 49.5], [-97.5, 49.5], [-97.5, 50.5], [-98.5, 50.5], [-98.5, 49.5]],
            ],
        }
        self.assertTrue(f0.geometry_contains_point(polygon, -98.8, 49.2))
        self.assertFalse(f0.geometry_contains_point(polygon, -98.0, 50.0))
        self.assertFalse(f0.geometry_contains_point(polygon, -96.0, 50.0))

    @patch.object(f0.time, "sleep")
    @patch.object(f0, "request_bytes")
    def test_stac_screen_creates_temporal_footprint_match_rows(self, request_bytes, _sleep):
        feature = {
            "id": "S2_TEST",
            "geometry": {"type": "Polygon", "coordinates": [[
                [-99, 49], [-97, 49], [-97, 51], [-99, 51], [-99, 49]
            ]]},
            "properties": {
                "datetime": "2016-06-15T10:00:00Z", "platform": "sentinel-2a",
                "s2:processing_baseline": "04.00", "eo:cloud_cover": 12.5,
            },
            "assets": {"SCL_20m": {"href": "https://example.test/scl.tif"}},
        }
        request_bytes.return_value = json.dumps({"features": [feature]}).encode("utf-8")
        result = f0.stac_screen([{
            "date": "2016-06-14", "lat": 50.0, "lon": -98.0,
            "source": "smap.csv", "row_index": 3,
        }])
        self.assertEqual(len(result["match_rows"]), 1)
        row = result["match_rows"][0]
        self.assertEqual(row["scene_id"], "S2_TEST")
        self.assertEqual(row["delta_days"], 1)
        self.assertTrue(row["scl_asset_present"])
        self.assertEqual(row["status"], "scene_footprint_candidate_pixel_scl_not_checked")

    def test_f0_report_deduplicates_site_years_across_grounded_files(self):
        entry = {"class": "CRO", "site": "A", "year": "2019", "unique_dates": 4,
                 "first_date": "2019-04-01", "last_date": "2019-07-01"}
        grounded = [
            {"status": "screened", "eligible_site_years_gt3_dates": [entry]},
            {"status": "screened", "eligible_site_years_gt3_dates": [entry]},
        ]
        report = f0.build_report({"proposal": "test"}, grounded, [], {"status": "not_run"}, [], [])
        self.assertEqual(
            report["gates"]["grounded_cro_gra_repeated_dates"]["eligible_site_years_gt3_dates"], 1
        )


if __name__ == "__main__":
    unittest.main()
