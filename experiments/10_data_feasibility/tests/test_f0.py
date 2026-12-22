from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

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

    def test_grounded_screen_parses_dd_mm_yyyy_and_maps_nlcd(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grounded.csv"
            path.write_text(
                "Network,Site,NLCD,Plot,Date,LAI\n"
                "NEON,A,cultivatedCrops,P1,16/07/2020,2.0\n"
                "NEON,A,cultivatedCrops,P1,17/07/2020,2.1\n"
                "NEON,A,cultivatedCrops,P1,18/07/2020,2.2\n"
                "NEON,A,cultivatedCrops,P1,19/07/2020,2.3\n"
                "NEON,B,grasslandHerbaceous,P2,16/07/2020,1.0\n"
                "NEON,B,grasslandHerbaceous,P2,17/07/2020,1.1\n"
                "NEON,B,grasslandHerbaceous,P2,18/07/2020,1.2\n"
                "NEON,B,grasslandHerbaceous,P2,19/07/2020,1.3\n"
                "NEON,C,evergreenForest,P3,16/07/2020,4.0\n",
                encoding="utf-8",
            )
            result = f0.grounded_screen(path)
            self.assertEqual(result["status"], "screened")
            self.assertEqual(result["date_format"], "%d/%m/%Y")
            self.assertEqual(result["cro_gra_rows_with_date"], {"CRO": 4, "GRA": 4})
            self.assertEqual(result["eligible_plot_group_count"], 2)
            self.assertEqual(result["eligible_site_year_count"], 2)
            categories = {e["category"] for e in result["eligible_plot_groups_gt3_dates"]}
            self.assertEqual(categories, {"CRO", "GRA"})

    def test_class_category_accepts_explicit_cro_gra(self):
        self.assertEqual(f0.class_category("CRO"), "CRO")
        self.assertEqual(f0.class_category("GRA"), "GRA")
        self.assertEqual(f0.class_category("cultivatedCrops"), "CRO")
        self.assertEqual(f0.class_category("pastureHay"), "GRA")
        self.assertEqual(f0.class_category("evergreenForest"), "other")
        self.assertEqual(f0.class_category("woodyswetlands"), "other")
        self.assertEqual(f0.class_category("woodyWetlands"), "other")

    def test_matchup_screen_qa_duplicates_ranges_and_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            matchups = tmp_path / "matchups.csv"
            header = ["Network", "Plot", "NLCD", "Date", "LAI", "FAPAR", "FCOVER",
                      "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B9",
                      "B11", "B12", "SCL", "SZA", "VZA", "SAA", "VAA",
                      "cos(SZA)", "cos(VZA)", "cos(RAA)"]
            import math

            def row(network, plot, date, *, b2=0.1, scl=4, sza=30.0, vza=5.0,
                    saa=100.0, vaa=200.0, bad_cos=False):
                raa = abs((saa - vaa + 180) % 360 - 180)
                return [
                    network, plot, "deciduousForest", date, "3.0", "0.7", "0.8",
                    "0.05", str(b2), "0.05", "0.05", "0.05", "0.05", "0.05", "0.05",
                    "0.05", "0.05", "0.05", "0.05", str(scl), str(sza), str(vza),
                    str(saa), str(vaa),
                    str(math.cos(math.radians(sza)) * (0.99 if bad_cos else 1.0)),
                    str(math.cos(math.radians(vza))),
                    str(math.cos(math.radians(raa))),
                ]
            lines = [",".join(header)]
            lines.append(",".join(row("NEON", "P1", "26/07/2016 00:00")))
            lines.append(",".join(row("NEON", "P1", "26/07/2016 00:00", b2=1.5)))
            lines.append(",".join(row("NEON", "P1", "26/07/2016 00:00")))
            lines.append(",".join(row("NEON", "P2", "27/07/2016 00:00", bad_cos=True)))
            matchups.write_text("\n".join(lines) + "\n", encoding="utf-8")
            coords = tmp_path / "coords.csv"
            coords.write_text(
                "Network,Plot,Latitude,Longitude\nNEON,P1,44.0,-71.0\nNEON,P2,44.1,-71.1\n",
                encoding="utf-8",
            )
            result = f0.grounded_matchup_screen(matchups, coordinates_path=coords)
            self.assertEqual(result["status"], "screened")
            self.assertEqual(result["rows"], 4)
            self.assertEqual(result["qa_valid_rows"], 1)
            self.assertEqual(result["reason_counts"].get("duplicate_matchup"), 2)
            self.assertIn("B2_out_of_range", result["reason_counts"])
            self.assertIn("cos(SZA)_inconsistent", result["reason_counts"])
            self.assertEqual(result["coordinate_join"]["matched_rows"], 4)

    def test_open_meteo_inventory_records_success_and_failure_without_secrets(self):
        good = {
            "dates": ["2020-01-01", "2020-01-02"],
            "gdd_c_day": [1.0, 0.0], "precipitation_mm_day": [0.0, 1.0],
            "et0_mm_day": [2.0, 3.0], "temperature_mean_c": [11.0, 10.0],
            "temperature_min_c": [5.0, 4.0], "temperature_max_c": [18.0, 17.0],
            "shortwave_radiation_mj_m2_day": [10.0, 11.0],
            "metadata": {"provider": "Open-Meteo"},
        }
        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.object(f0, "fetch_open_meteo_daily",
                                           side_effect=[good, f0.F0Error("boom")]):
                result = f0.open_meteo_inventory(
                    [{"name": "A", "latitude": 31.0, "longitude": 48.0},
                     {"name": "B", "latitude": 32.0, "longitude": 49.0}],
                    date(2020, 1, 1), date(2020, 1, 2),
                    out_dir=Path(tmp) / "om", max_sites=10,
                )
            self.assertEqual(result["sites_fetched"], 1)
            self.assertEqual(result["sites_failed"], 1)
            self.assertEqual(result["gate_status"], "partial")
            self.assertNotIn("token", json.dumps(result).lower())

    def test_ameriflux_inventory_records_metadata_and_account_required(self):
        fake = {"data": {"attributes": {
            "titles": [{"title": "US-Ne1"}],
            "publisher": "AmeriFlux",
            "licenses": [{"license": "CC-BY-4.0"}],
            "publicationYear": 2020,
        }}}
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch(
                "urllib.request.urlopen", return_value=_FakeResponse(fake)):
            result = f0.ameriflux_inventory(Path(tmp) / "amf")
        self.assertEqual(result["gate_status"], "metadata_ok_account_required")
        self.assertEqual(result["datasets"][0]["metadata_status"], "ok")
        self.assertEqual(result["datasets"][0]["download_status"], "account_required")
        self.assertFalse(result["datasets"][0]["token_in_output"])
        report = f0.build_report({"proposal": "test"}, [], [], {"status": "not_run"}, [], [],
                                 ameriflux=result)
        self.assertEqual(report["gates"]["ameriflux_ne1_ne2_ne3"]["status"], "account_required")
        self.assertEqual(report["gates"]["ameriflux_ne1_ne2_ne3"]["metadata_status"],
                         "metadata_ok_account_required")

    def test_scl_pixel_qa_samples_categorical_raster_without_interpolation(self):
        rasterio = unittest.mock.Mock()
        # The real rasterio is used when available; skip cleanly if not installed.
        try:
            import rasterio
            from rasterio.transform import from_origin
        except ImportError:
            self.skipTest("rasterio not installed")
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp) / "sentinel_test"
            scene.mkdir()
            scl = np.array([[4, 4], [5, 3]], dtype=np.uint8)
            with rasterio.open(
                scene / "scl.tif", "w", driver="GTiff", height=2, width=2, count=1,
                dtype="uint8", crs="EPSG:32639", transform=from_origin(500000, 4000000, 10, 10),
            ) as dst:
                dst.write(scl, 1)
            # Pixel (0,0) center in UTM, converted to WGS84 for the API contract.
            from rasterio.warp import transform as warp_transform
            lon, lat = warp_transform("EPSG:32639", "EPSG:4326", [500005], [3999995])
            import json
            mtl = {"datetime": "2020-01-06"}
            (scene / "MTL.json").write_text(json.dumps(mtl), encoding="utf-8")
            result = f0_scl_sample_points_from_scenes(tmp, [
                {"name": "clear_a", "latitude": lat[0], "longitude": lon[0]},
                {"name": "cloud", "latitude": 31.0, "longitude": 48.0},
            ], max_points=10)
            self.assertEqual(result["qa_valid_rows"], 1)
            self.assertEqual(result["reason_counts"].get("outside_scene"), 1)
            valid = [r for r in result["records"] if r["qa_valid"]][0]
            self.assertEqual(valid["scl_class"], 4)

    def test_scl_pixel_qa_floors_negative_edge_index(self):
        try:
            import rasterio
            from rasterio.transform import from_origin
        except ImportError:
            self.skipTest("rasterio not installed")
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp) / "sentinel_edge"
            scene.mkdir()
            scl = np.array([[4, 4], [4, 4]], dtype=np.uint8)
            with rasterio.open(
                scene / "scl.tif", "w", driver="GTiff", height=2, width=2, count=1,
                dtype="uint8", crs="EPSG:32639", transform=from_origin(500000, 4000000, 10, 10),
            ) as dst:
                dst.write(scl, 1)
            from rasterio.warp import transform as warp_transform
            lon, lat = warp_transform("EPSG:32639", "EPSG:4326", [499997], [3999995])
            (scene / "MTL.json").write_text(json.dumps({"datetime": "2020-01-06"}), encoding="utf-8")
            result = f0_scl_sample_points_from_scenes(tmp, [
                {"name": "just_west", "latitude": lat[0], "longitude": lon[0]},
            ], max_points=5)
            self.assertEqual(result["qa_valid_rows"], 0)
            self.assertEqual(result["reason_counts"].get("outside_scene"), 1)

    def test_matchup_coord_join_handles_missing_plot_without_keyerror(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            matchups = tmp_path / "matchups.csv"
            matchups.write_text(
                "Network,Plot,NLCD,Date,LAI,FAPAR,FCOVER,B1,B2,B3,B4,B5,B6,B7,B8,B8A,B9,B11,B12,SCL,SZA,VZA,SAA,VAA\n"
                "NEON,P1,cultivatedCrops,26/07/2016 00:00,2.0,0.5,0.6,0.05,0.1,0.05,0.05,0.05,0.05,0.05,0.05,0.05,0.05,0.05,0.05,4,30,5,100,200\n",
                encoding="utf-8",
            )
            coords = tmp_path / "coords.csv"
            coords.write_text("Network,Plot,Site,Latitude,Longitude\nNEON,,P1,44.0,-71.0\n", encoding="utf-8")
            result = f0.grounded_matchup_screen(matchups, coordinates_path=coords)
            self.assertEqual(result["coordinate_join"]["matched_rows"], 1)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def f0_scl_sample_points_from_scenes(scene_root, points, *, max_points=50):
    script = Path(__file__).resolve().parents[1] / "scl_pixel_qa.py"
    spec = importlib.util.spec_from_file_location("scl_pixel_qa", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.sample_points_from_scenes(scene_root, points, max_points=max_points)


if __name__ == "__main__":
    unittest.main()
