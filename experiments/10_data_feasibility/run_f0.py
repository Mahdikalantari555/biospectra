"""F0 data inventory and feasibility screening for BioSpectra proposal v0.3.

Only standard-library modules are used. Raw downloads stay outside Git.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("manifest.json")
ZENODO_API = "https://zenodo.org/api/records/14293472"
CMR_ROOT = "https://cmr.earthdata.nasa.gov/search"
STAC_SEARCH = "https://stac.dataspace.copernicus.eu/v1/search"
TIMEOUT = 90

ALIASES = {
    "date": ("date", "measurement_date", "sample_date", "acquisition_date", "datetime", "date_utc"),
    "site": ("site", "site_id", "site_name", "site_code", "siteid", "plot_id", "field_id"),
    "class": ("igbp", "land_cover", "landcover", "vegetation_type", "site_type", "class", "cover_type"),
    "lat": ("lat", "latitude", "center_lat", "latitude_deg"),
    "lon": ("lon", "longitude", "center_lon", "longitude_deg"),
    "lai": ("lai", "lai_total", "leaf_area_index", "lai_m2_m2"),
    "fapar": ("fapar", "fapar_total"),
    "fcover": ("fcover", "fractional_cover", "fcover_total"),
    "vwc": ("vwc", "vegetation_water_content", "vegetation_water_content_kg_m2"),
}


class F0Error(RuntimeError):
    pass


def request_bytes(url: str, *, token: str | None = None, payload: bytes | None = None,
                  content_type: str | None = None) -> bytes:
    headers = {"User-Agent": "BioSpectra-F0/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=payload, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read(500).decode("utf-8", errors="replace")
        raise F0Error(f"HTTP {exc.code} for {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise F0Error(f"Network error for {url}: {exc}") from exc


def get_json(url: str, *, token: str | None = None) -> dict[str, Any]:
    return json.loads(request_bytes(url, token=token).decode("utf-8"))


def stream_download(url: str, destination: Path, *, token: str | None = None,
                    expected_md5: str | None = None) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    headers = {"User-Agent": "BioSpectra-F0/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    digest = hashlib.md5()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response, temporary.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        actual = digest.hexdigest()
        if expected_md5 and actual.lower() != expected_md5.lower():
            temporary.unlink(missing_ok=True)
            raise F0Error(f"MD5 mismatch for {url}: expected {expected_md5}, got {actual}")
        temporary.replace(destination)
        return {"url": url, "path": str(destination), "bytes": size, "md5": actual}
    except urllib.error.HTTPError as exc:
        temporary.unlink(missing_ok=True)
        body = exc.read(500).decode("utf-8", errors="replace")
        raise F0Error(f"HTTP {exc.code} downloading {url}: {body}") from exc
    except urllib.error.URLError as exc:
        temporary.unlink(missing_ok=True)
        raise F0Error(f"Network error downloading {url}: {exc}") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def download_grounded(out_dir: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    record = get_json(ZENODO_API)
    files = {item["key"]: item for item in record.get("files", [])}
    grounded = next(d for d in manifest["datasets"] if d["id"] == "grounded_eo")
    expected = {item["name"]: item.get("md5") for item in grounded["files"]}
    required = ("all_fiducial_reference_measurements.csv", "s2_l2a_matchups.csv")
    results = []
    for name in required:
        if name not in files:
            raise F0Error(f"Zenodo record is missing expected file: {name}")
        item = files[name]
        links = item.get("links", {})
        url = links.get("download") or links.get("self")
        if not url:
            raise F0Error(f"Zenodo file has no download URL: {name}")
        api_md5 = item.get("checksum", "").removeprefix("md5:") or None
        manifest_md5 = expected.get(name)
        if api_md5 and manifest_md5 and api_md5.lower() != manifest_md5.lower():
            raise F0Error(f"Zenodo API checksum disagrees with the pinned manifest for {name}")
        results.append(stream_download(
            url, out_dir / "downloads" / "grounded_eo" / name,
            expected_md5=manifest_md5 or api_md5,
        ))
    return results


def cmr_collection(doi: str, token: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"doi": doi, "page_size": 20})
    data = get_json(f"{CMR_ROOT}/collections.json?{query}", token=token)
    entries = data.get("feed", {}).get("entry", [])
    if not entries:
        raise F0Error(f"CMR has no collection for DOI {doi}")
    return entries[0]


def download_nsidc(manifest: dict[str, Any], out_dir: Path, token: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    selected = [d for d in manifest["datasets"] if d.get("short_name")]
    for dataset in selected:
        collection = cmr_collection(dataset["doi"], token)
        concept_id = collection["id"]
        page = 1
        while True:
            query = urllib.parse.urlencode({
                "collection_concept_id": concept_id, "page_size": 200, "page_num": page,
            })
            response = get_json(f"{CMR_ROOT}/granules.json?{query}", token=token)
            entries = response.get("feed", {}).get("entry", [])
            if not entries:
                break
            for entry in entries:
                links = entry.get("links", [])
                data_links = [link for link in links
                              if "data#" in link.get("rel", "") and link.get("href")]
                for link in data_links:
                    url = link["href"]
                    name = Path(urllib.parse.urlparse(url).path).name
                    if not name or name.endswith("/"):
                        continue
                    target = out_dir / "downloads" / "nsidc" / dataset["id"] / name
                    if target.exists():
                        continue
                    try:
                        results.append(stream_download(url, target, token=token))
                    except F0Error as exc:
                        results.append({"url": url, "dataset": dataset["id"], "status": "download_failed",
                                        "error": str(exc)})
            page += 1
            if page > 100:
                raise F0Error(f"CMR pagination safety limit reached for {dataset['id']}")
    return results


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise F0Error(f"CSV has no header: {path}")
        return list(reader.fieldnames), list(reader)


def resolve_column(headers: list[str], key: str) -> str | None:
    normalized = {re.sub(r"[^a-z0-9]+", "", h.lower()): h for h in headers}
    for alias in ALIASES[key]:
        match = normalized.get(re.sub(r"[^a-z0-9]+", "", alias.lower()))
        if match:
            return match
    return None


def parse_day(value: str) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    value = value.replace("Z", "+00:00")
    for parser in (date.fromisoformat,):
        try:
            return parser(value[:10])
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def grounded_screen(path: Path) -> dict[str, Any]:
    headers, rows = read_csv(path)
    mapping = {key: resolve_column(headers, key) for key in ("date", "site", "class", "lai", "fapar", "fcover")}
    result: dict[str, Any] = {
        "path": str(path), "rows": len(rows), "columns": headers, "column_mapping": mapping,
        "status": "schema_incomplete",
    }
    missing = [key for key in ("date", "site", "class") if mapping[key] is None]
    if missing:
        result["missing_required_fields"] = missing
        return result
    groups: dict[tuple[str, str, str], set[date]] = defaultdict(set)
    class_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        kind = (row.get(mapping["class"]) or "").strip().upper()
        if kind not in {"CRO", "GRA"}:
            continue
        day = parse_day(row.get(mapping["date"], ""))
        site = (row.get(mapping["site"]) or "").strip()
        if not day or not site:
            continue
        groups[(kind, site, str(day.year))].add(day)
        class_counts[kind] += 1
    eligible = [
        {"class": kind, "site": site, "year": year, "unique_dates": len(days),
         "first_date": min(days).isoformat(), "last_date": max(days).isoformat()}
        for (kind, site, year), days in sorted(groups.items()) if len(days) > 3
    ]
    result.update({
        "status": "screened",
        "screening_group": "site x calendar year (proxy; crop-season boundaries not inferred)",
        "cro_gra_rows_with_date": dict(class_counts),
        "eligible_site_years_gt3_dates": eligible,
        "eligible_site_year_count": len(eligible),
        "unique_sites": len({site for _, site, _ in groups}),
    })
    return result


def extract_csv_archives(root: Path) -> list[Path]:
    """Extract only CSV members from NSIDC ZIPs, rejecting path traversal."""
    extracted: list[Path] = []
    for archive in sorted(root.rglob("*.zip")):
        try:
            with zipfile.ZipFile(archive) as bundle:
                for member in bundle.infolist():
                    name = Path(member.filename)
                    if member.is_dir() or name.suffix.lower() != ".csv":
                        continue
                    if name.is_absolute() or ".." in name.parts:
                        raise F0Error(f"Unsafe ZIP member path in {archive}: {member.filename}")
                    target = root / "extracted" / archive.stem / name.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(member) as source, target.open("wb") as destination:
                        while chunk := source.read(1024 * 1024):
                            destination.write(chunk)
                    extracted.append(target)
        except zipfile.BadZipFile as exc:
            raise F0Error(f"Invalid NSIDC ZIP archive {archive}: {exc}") from exc
    return extracted


def discover_smap_samples(paths: list[Path]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    samples: list[dict[str, Any]] = []
    inventories: list[dict[str, Any]] = []
    for path in paths:
        if path.suffix.lower() != ".csv":
            continue
        try:
            headers, rows = read_csv(path)
        except (OSError, F0Error, UnicodeDecodeError):
            continue
        mapping = {key: resolve_column(headers, key) for key in ("date", "lat", "lon", "vwc", "lai")}
        inventories.append({"path": str(path), "rows": len(rows), "columns": headers,
                            "column_mapping": mapping})
        if not all(mapping[k] for k in ("date", "lat", "lon")):
            continue
        for row_index, row in enumerate(rows, start=1):
            day = parse_day(row.get(mapping["date"], ""))
            try:
                lat, lon = float(row[mapping["lat"]]), float(row[mapping["lon"]])
            except (TypeError, ValueError):
                continue
            if day and -90 <= lat <= 90 and -180 <= lon <= 180:
                samples.append({"date": day.isoformat(), "lat": lat, "lon": lon,
                                "source": str(path), "row_index": row_index,
                                "vwc_field": mapping["vwc"], "lai_field": mapping["lai"]})
    return samples, inventories


def point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Ray-casting point-in-ring test for GeoJSON linear rings."""
    inside = False
    if len(ring) < 4:
        return False
    previous = ring[-1]
    for current in ring:
        x1, y1 = float(previous[0]), float(previous[1])
        x2, y2 = float(current[0]), float(current[1])
        if (y1 > lat) != (y2 > lat):
            crossing_x = (x2 - x1) * (lat - y1) / (y2 - y1) + x1
            if lon < crossing_x:
                inside = not inside
        previous = current
    return inside


def geometry_contains_point(geometry: dict[str, Any] | None, lon: float, lat: float) -> bool:
    if not geometry:
        return False
    kind, coordinates = geometry.get("type"), geometry.get("coordinates", [])
    polygons = [coordinates] if kind == "Polygon" else coordinates if kind == "MultiPolygon" else []
    for polygon in polygons:
        if not polygon or not point_in_ring(lon, lat, polygon[0]):
            continue
        if not any(point_in_ring(lon, lat, hole) for hole in polygon[1:]):
            return True
    return False


def stac_screen(samples: list[dict[str, Any]]) -> dict[str, Any]:
    if not samples:
        return {"status": "not_run", "reason": "No downloaded SMAPVEX CSV with date/lat/lon columns.",
                "match_rows": []}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sample in samples:
        groups[sample["date"]].append(sample)
    results, match_rows = [], []
    for day_text, day_samples in sorted(groups.items()):
        day = date.fromisoformat(day_text)
        bbox = [
            min(s["lon"] for s in day_samples) - 0.02,
            min(s["lat"] for s in day_samples) - 0.02,
            max(s["lon"] for s in day_samples) + 0.02,
            max(s["lat"] for s in day_samples) + 0.02,
        ]
        payload = json.dumps({
            "collections": ["sentinel-2-l2a"], "bbox": bbox,
            "datetime": f"{day - timedelta(days=2)}T00:00:00Z/{day + timedelta(days=2)}T23:59:59Z",
            "limit": 100,
        }).encode("utf-8")
        try:
            body = json.loads(request_bytes(STAC_SEARCH, payload=payload,
                                            content_type="application/json").decode("utf-8"))
            features = body.get("features", [])
            matched_points = set()
            scl_items = 0
            for feature in features:
                properties = feature.get("properties", {})
                acquisition_day = parse_day(properties.get("datetime", ""))
                if not acquisition_day or abs((acquisition_day - day).days) > 2:
                    continue
                assets = feature.get("assets", {})
                has_scl = any(key.lower().startswith("scl") for key in assets)
                scl_items += int(has_scl)
                for sample in day_samples:
                    if not geometry_contains_point(feature.get("geometry"), sample["lon"], sample["lat"]):
                        continue
                    sample_id = f"{sample['source']}#row={sample.get('row_index', 0)}"
                    matched_points.add(sample_id)
                    match_rows.append({
                        "sample_id": sample_id, "ground_date": day_text,
                        "latitude": sample["lat"], "longitude": sample["lon"],
                        "scene_id": feature.get("id"), "scene_datetime": properties.get("datetime"),
                        "delta_days": (acquisition_day - day).days,
                        "platform": properties.get("platform"),
                        "processing_baseline": properties.get("s2:processing_baseline")
                            or properties.get("processing:version")
                            or properties.get("processing_baseline"),
                        "cloud_cover_percent": properties.get("eo:cloud_cover"),
                        "scl_asset_present": has_scl,
                        "status": "scene_footprint_candidate_pixel_scl_not_checked",
                    })
            results.append({
                "ground_date": day_text, "ground_sample_rows": len(day_samples),
                "candidate_items": len(features), "items_with_scl_asset": scl_items,
                "sample_points_with_scene_footprint_match": len(matched_points),
                "status": "candidate_only_not_pixel_qa",
            })
        except (F0Error, json.JSONDecodeError) as exc:
            results.append({"ground_date": day_text, "status": "query_failed", "error": str(exc)})
        time.sleep(0.1)
    return {"status": "screened", "method": "CDSE STAC bbox search, point-in-scene-footprint and +/-2 days; pixel SCL not checked",
            "unique_ground_dates": len(groups), "date_results": results, "match_rows": match_rows}


def inventory_local_files(root: Path) -> list[dict[str, Any]]:
    result = []
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.endswith(".part"):
            continue
        digest = hashlib.md5()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        result.append({"path": str(path), "bytes": path.stat().st_size, "md5": digest.hexdigest()})
    return result


def build_report(manifest: dict[str, Any], grounded: list[dict[str, Any]],
                 smap_inventories: list[dict[str, Any]], stac: dict[str, Any],
                 downloads: list[dict[str, Any]], inventory: list[dict[str, Any]]) -> dict[str, Any]:
    eligible_keys = {
        (entry["class"], entry["site"], entry["year"])
        for item in grounded for entry in item.get("eligible_site_years_gt3_dates", [])
    }
    eligible = len(eligible_keys)
    grounded_schema_ok = bool(grounded) and any(g.get("status") == "screened" for g in grounded)
    stac_ok = stac.get("status") == "screened" and any(
        x.get("sample_points_with_scene_footprint_match", 0) > 0
        for x in stac.get("date_results", [])
    )
    return {
        "proposal": manifest["proposal"], "generated_utc": datetime.now(timezone.utc).isoformat(),
        "status": "preliminary_f0_inventory",
        "grounded": grounded, "smapvex_csv_inventory": smap_inventories,
        "sentinel2_stac_screen": stac, "nsidc_download_results": downloads,
        "file_inventory": inventory,
        "gates": {
            "grounded_cro_gra_repeated_dates": {
                "status": "needs_review" if grounded_schema_ok and eligible else "blocked",
                "eligible_site_years_gt3_dates": eligible,
                "note": "Site-year is a screening proxy; final crop-season grouping requires verified season definitions."
            },
            "smapvex_reference_schema_and_units": {
                "status": "needs_review" if smap_inventories else "blocked",
                "note": "Inspect user guides and columns. PALS VWC is not leaf-only CWC."
            },
            "sentinel2_plus_minus_2_day_match": {
                "status": "candidate_available" if stac_ok else "not_verified",
                "note": "STAC scene candidates and SCL asset existence do not establish pixel-level clear observations."
            },
            "ameriflux_ne1_ne2_ne3": {
                "status": "account_download_pending",
                "note": "Requires AmeriFlux account, intended-use declaration and version/license capture."
            },
            "era5_land_site_forcing": {
                "status": "credentials_and_download_pending",
                "note": "Requires CDS API access or a documented ERA5-Land-backed service; record exact variables and units."
            },
            "direct_cwc_reference": {
                "status": "not_established",
                "note": "SMAPVEX VWC may include stems; no field is assumed to be leaf-only CWC without source-document verification."
            }
        }
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# F0 data-feasibility report", "",
        f"- Generated (UTC): {report['generated_utc']}",
        f"- Proposal: `{report['proposal']}`",
        "- Status: preliminary inventory; no model fitting or scientific acceptance.", "",
        "## Gate summary", "",
        "| Gate | Status | Evidence |", "|---|---|---|",
    ]
    for key, gate in report["gates"].items():
        evidence = gate.get("note", "").replace("|", "\\|")
        if "eligible_site_years_gt3_dates" in gate:
            evidence = f"{gate['eligible_site_years_gt3_dates']} site-years with >3 dates. " + evidence
        lines.append(f"| {key} | **{gate['status']}** | {evidence} |")
    lines += ["", "## GROUNDED EO screening", ""]
    for item in report["grounded"]:
        lines += [
            f"- `{item['path']}`: {item['rows']} rows; status={item['status']};",
            f"  eligible CRO/GRA site-years={item.get('eligible_site_year_count', 0)}.",
            f"  column mapping={json.dumps(item.get('column_mapping', {}), ensure_ascii=False)}"
        ]
    lines += ["", "## SMAPVEX16 CSV schema inventory", ""]
    for item in report["smapvex_csv_inventory"]:
        lines.append(f"- `{item['path']}`: {item['rows']} rows; columns={', '.join(item['columns'])}")
    lines += ["", "## Sentinel-2 STAC screen", "",
              f"- Status: {report['sentinel2_stac_screen'].get('status')}",
              f"- Method: {report['sentinel2_stac_screen'].get('method', 'not run')}",
              "- Candidate products are not pixel-level cloud-free matchups.", "",
              "## Interpretation", "",
              "F0 is not passed merely because a dataset downloads. The water-variable definition, temporal/spatial support, S2 pixel QA, and availability of usable references must be reviewed before F1/F2/F3.",
              ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--no-download-grounded", action="store_true")
    parser.add_argument("--download-nsidc", action="store_true")
    parser.add_argument("--stac-screen", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=False)
    downloads: list[dict[str, Any]] = []
    errors: list[str] = []
    if not args.no_download_grounded:
        try:
            downloads.extend(download_grounded(out_dir, manifest))
        except F0Error as exc:
            errors.append(str(exc))

    if args.download_nsidc:
        token = os.environ.get("EARTHDATA_TOKEN")
        if not token:
            errors.append("--download-nsidc requires EARTHDATA_TOKEN in the environment.")
        else:
            try:
                downloads.extend(download_nsidc(manifest, out_dir, token))
            except F0Error as exc:
                errors.append(str(exc))

    grounded_paths = [Path(x["path"]) for x in downloads if "grounded_eo" in x.get("path", "")
                      and x.get("path", "").endswith(".csv")]
    grounded = [grounded_screen(path) for path in grounded_paths]
    nsidc_root = out_dir / "downloads" / "nsidc"
    if nsidc_root.exists():
        try:
            extract_csv_archives(nsidc_root)
        except F0Error as exc:
            errors.append(str(exc))
    nsidc_csvs = list(nsidc_root.rglob("*.csv")) if nsidc_root.exists() else []
    smap_samples, smap_inventory = discover_smap_samples(nsidc_csvs)
    stac = stac_screen(smap_samples) if args.stac_screen else {
        "status": "not_run", "reason": "Pass --stac-screen to query CDSE STAC."
    }
    match_rows = stac.pop("match_rows", [])
    if match_rows:
        match_fields = ["sample_id", "ground_date", "latitude", "longitude", "scene_id",
                        "scene_datetime", "delta_days", "platform", "processing_baseline",
                        "cloud_cover_percent", "scl_asset_present", "status"]
        match_path = out_dir / "s2_match_candidates.csv"
        with match_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=match_fields)
            writer.writeheader()
            writer.writerows(match_rows)
        stac["match_table_path"] = str(match_path)
        stac["match_rows"] = len(match_rows)
    else:
        stac["match_table_path"] = None
        stac["match_rows"] = 0
    inventory = inventory_local_files(out_dir / "downloads")
    report = build_report(manifest, grounded, smap_inventory, stac, downloads, inventory)
    report["execution_errors"] = errors
    (out_dir / "f0_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
    (out_dir / "f0_report.md").write_text(render_markdown(report), encoding="utf-8")
    (out_dir / "source_inventory.json").write_text(json.dumps(inventory, indent=2) + "\n",
                                                    encoding="utf-8")
    print(json.dumps({"report": str(out_dir / "f0_report.md"), "gates": report["gates"],
                      "errors": errors}, indent=2, ensure_ascii=False))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
