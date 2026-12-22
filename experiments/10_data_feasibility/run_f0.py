"""F0 data inventory and feasibility screening for BioSpectra proposal v0.3.

Only standard-library modules are used. Raw downloads stay outside Git.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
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
    "network": ("network", "network_id", "network_name"),
    "plot": ("plot", "plot_id", "site_plot", "measurement_plot"),
    "class": ("igbp", "land_cover", "landcover", "nlcd", "vegetation_type", "site_type", "class", "cover_type"),
    "lat": ("lat", "latitude", "center_lat", "latitude_deg"),
    "lon": ("lon", "longitude", "center_lon", "longitude_deg"),
    "lai": ("lai", "lai_total", "leaf_area_index", "lai_m2_m2", "lai_up", "laie"),
    "fapar": ("fapar", "fapar_total"),
    "fcover": ("fcover", "fractional_cover", "fcover_total"),
    "vwc": ("vwc", "vegetation_water_content", "vegetation_water_content_kg_m2"),
    "scl": ("scl", "solar_spectral_covariate", "sentinel2_class"),
}

# GROUNDED EO publishes NLCD land-cover names. The proposal's CRO/GRA classes map
# to these explicit NLCD categories; all other classes are excluded, never guessed.
NLCD_CRO_CLASSES = frozenset({"cultivatedcrops"})
NLCD_GRA_CLASSES = frozenset({
    "grasslandherbaceous", "pasturehay", "sedgeherbaceous",
    "emergentherbaceouswetlands", "dwarfscrub",
})
NLCD_OTHER_CLASSES = frozenset({
    "evergreenforest", "deciduousforest", "mixedforest", "shrubscrub", "woodywetlands",
})

# GROUNDED EO dates are DD/MM/YYYY (both files); the matchup file appends " 00:00".
GROUNDED_DATE_FORMAT = "%d/%m/%Y"
ISO_DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ")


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
                    expected_md5: str | None = None, attempts: int = 3) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    for attempt in range(1, max(1, attempts) + 1):
        temporary = destination.with_suffix(destination.suffix + f".part{attempt}")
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
            # 4xx is deterministic; do not retry it.
            if 400 <= exc.code < 500:
                raise F0Error(f"HTTP {exc.code} for {url}: {body}") from exc
            last_error = F0Error(f"HTTP {exc.code} for {url}: {body}")
        except Exception as exc:  # network drops, timeouts, truncated reads
            temporary.unlink(missing_ok=True)
            last_error = F0Error(f"Network/IO error downloading {url} (attempt {attempt}): {exc}")
        if attempt < attempts:
            time.sleep(2.0 * attempt)
    raise F0Error(f"Failed to download {url} after {attempts} attempts: {last_error}")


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


def download_nsidc(manifest: dict[str, Any], out_dir: Path, token: str,
                  max_granules: int = 0) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    selected = [d for d in manifest["datasets"] if d.get("short_name")]
    downloaded = 0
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
                data_links = [
                    link for link in links
                    if link.get("rel", "").endswith("/data#")
                    and not link.get("inherited")
                    and str(link.get("href", "")).startswith(("https://", "http://"))
                    and not str(link.get("href", "")).rstrip("/").endswith("s3credentials")
                ]
                for link in data_links:
                    url = link["href"]
                    name = Path(urllib.parse.urlparse(url).path).name
                    if not name or name.endswith("/"):
                        continue
                    target = out_dir / "downloads" / "nsidc" / dataset["id"] / name
                    if target.exists():
                        continue
                    if max_granules and downloaded >= max_granules:
                        return results
                    try:
                        results.append(stream_download(url, target, token=token))
                        downloaded += 1
                    except Exception as exc:  # one bad granule must not abort the dataset
                        results.append({"url": url, "dataset": dataset["id"],
                                        "status": "download_failed", "error": str(exc)})
            page += 1
            if page > 100:
                raise F0Error(f"CMR pagination safety limit reached for {dataset['id']}")
            if max_granules and downloaded >= max_granules:
                return results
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


def parse_day_with_format(value: str, fmt: str) -> date | None:
    """Parse an explicit date format, including a trailing time component."""
    value = (value or "").strip()
    if not value:
        return None
    candidate = value.split(" ")[0].replace("Z", "")
    for candidate_format in (fmt, "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
        try:
            return datetime.strptime(candidate, candidate_format).date()
        except ValueError:
            continue
    return parse_day(candidate)


def infer_day_first_over_twelve(values: list[str]) -> str | None:
    """Infer DD/MM vs MM/DD from values whose first component exceeds 12."""
    saw_second_over_twelve = False
    for value in values:
        text = (value or "").strip().split(" ")[0]
        parts = text.split("/")
        if len(parts) != 3:
            continue
        try:
            first, second = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if first > 12 and second <= 12:
            return "%d/%m/%Y"
        if second > 12 and first <= 12:
            saw_second_over_twelve = True
    return None if saw_second_over_twelve else "%m/%d/%Y"


def class_category(nlcd: str | None) -> str:
    """Map an NLCD land-cover label (or explicit CRO/GRA) to a proposal class."""
    key = re.sub(r"[^a-z0-9]+", "", (nlcd or "").lower())
    if key in {"cro", "crop"} or key in NLCD_CRO_CLASSES:
        return "CRO"
    if key in {"gra", "grass"} or key in NLCD_GRA_CLASSES:
        return "GRA"
    return "other"


def _nonempty(row: dict[str, str], column: str | None) -> str:
    return (row.get(column) or "").strip() if column else ""


def _detect_ground_date_format(values: list[str]) -> str:
    """Detect ISO vs slash dates; slash data defaults to GROUNDED EO's DD/MM/YYYY."""
    sample = [v for v in values if (v or "").strip()][:2000]
    if any(re.match(r"^\d{4}-\d{1,2}-\d{1,2}", (v or "").strip()) for v in sample):
        return "%Y-%m-%d"
    inferred = infer_day_first_over_twelve(sample)
    if inferred == "%d/%m/%Y":
        return "%d/%m/%Y"
    if inferred == "%m/%d/%Y":
        return "%m/%d/%Y"
    return GROUNDED_DATE_FORMAT


MATCHUP_BAND_COLUMNS = ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B9", "B11", "B12")
RETRIEVAL_BAND_COLUMNS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
REFLECTANCE_MIN, REFLECTANCE_MAX = 0.0, 1.0


def _to_float(value: str) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def grounded_matchup_screen(path: Path, *, coordinates_path: Path | None = None,
                           date_format: str | None = None) -> dict[str, Any]:
    """Validate the GROUNDED EO S2 matchup table before any retrieval evaluation.

    The provider ships SCL and view/sun angles with each matchup. This function
    checks that the bands are physical reflectance, that geometry is finite and
    consistent, that SCL is a valid class, and that duplicate matchups are
    exposed. It does not invent pixel QA: SCL is used as supplied and audited.
    """
    headers, rows = read_csv(path)
    mapping = {key: resolve_column(headers, key) for key in (
        "date", "network", "plot", "class", "lai", "fapar", "fcover", "scl",
    )}
    for key, aliases in (("sza", ("sza", "sun_zenith")), ("vza", ("vza", "view_zenith")),
                        ("saa", ("saa", "sun_azimuth")), ("vaa", ("vaa", "view_azimuth"))):
        mapping[key] = next((h for h in headers
                            if re.sub(r"[^a-z0-9]+", "", h.lower()) in
                            {re.sub(r"[^a-z0-9]+", "", a) for a in aliases}), None)
    band_columns = [b for b in MATCHUP_BAND_COLUMNS if b in headers]
    missing = [key for key in ("date", "scl", "sza", "vza", "saa", "vaa") if mapping[key] is None]
    missing += [b for b in RETRIEVAL_BAND_COLUMNS if b not in band_columns]
    if mapping["lai"] is None or mapping["fapar"] is None or mapping["fcover"] is None:
        missing.append("lai_fapar_fcover")
    if missing:
        return {"path": str(path), "rows": len(rows), "columns": headers,
                "status": "schema_incomplete", "missing_required_fields": missing}

    detected = date_format or _detect_ground_date_format(
        [row.get(mapping["date"], "") for row in rows]
    )
    records: list[dict[str, Any]] = []
    reason_counts: dict[str, int] = defaultdict(int)
    scl_counts: dict[str, int] = defaultdict(int)
    category_counts: dict[str, int] = defaultdict(int)
    band_values: dict[str, list[float]] = {b: [] for b in band_columns}
    geometry_ok = 0
    for row in rows:
        reasons: list[str] = []
        day = parse_day_with_format(row.get(mapping["date"], ""), detected)
        if day is None:
            reasons.append("unparsed_date")
        category = class_category(_nonempty(row, mapping["class"]))
        category_counts[category] += 1
        scl_raw = _to_float(row.get(mapping["scl"], ""))
        if scl_raw is None or not float(scl_raw).is_integer():
            reasons.append("scl_not_integer")
        else:
            scl_value = int(scl_raw)
            scl_counts[str(scl_value)] += 1
            if not 0 <= scl_value <= 11:
                reasons.append("scl_out_of_range")
        for name in ("lai", "fapar", "fcover"):
            value = _to_float(row.get(mapping[name], ""))
            if value is None or value < 0:
                reasons.append(f"{name}_invalid")
        for band in band_columns:
            value = _to_float(row.get(band, ""))
            if value is None:
                reasons.append(f"{band}_invalid")
                continue
            band_values[band].append(value)
            if not (REFLECTANCE_MIN <= value <= REFLECTANCE_MAX):
                reasons.append(f"{band}_out_of_range")
        angles: dict[str, float] = {}
        for name in ("sza", "vza", "saa", "vaa"):
            value = _to_float(row.get(mapping[name], ""))
            if value is None:
                reasons.append(f"{name}_missing")
            else:
                angles[name] = value
        if len(angles) == 4:
            if not (0 <= angles["sza"] <= 90 and 0 <= angles["vza"] <= 90):
                reasons.append("zenith_out_of_range")
            if not (0 <= angles["saa"] < 360 and 0 <= angles["vaa"] < 360):
                reasons.append("azimuth_out_of_range")
            expected = abs((angles["saa"] - angles["vaa"] + 180.0) % 360.0 - 180.0)
            if math.isfinite(expected):
                geometry_ok += 1
        # If the provider ships cosine columns, verify them rather than assume.
        if len(angles) == 4:
            for label, angle_key, column in (
                ("sza", "sza", "cos(SZA)"), ("vza", "vza", "cos(VZA)"),
                ("raa", None, "cos(RAA)"),
            ):
                if column not in headers:
                    continue
                cos_value = _to_float(row.get(column, ""))
                if cos_value is None:
                    reasons.append(f"{column}_invalid")
                    continue
                if angle_key is not None:
                    expected_cos = math.cos(math.radians(angles[angle_key]))
                else:
                    expected_cos = math.cos(math.radians(
                        abs((angles["saa"] - angles["vaa"] + 180.0) % 360.0 - 180.0)
                    ))
                if abs(cos_value - expected_cos) > 1e-6:
                    reasons.append(f"{column}_inconsistent")
        records.append({
            "date": day.isoformat() if day else "",
            "network": _nonempty(row, mapping["network"]),
            "plot": _nonempty(row, mapping["plot"]),
            "category": category,
            "scl": int(scl_raw) if scl_raw is not None and float(scl_raw).is_integer() else None,
            "lai": _to_float(row.get(mapping["lai"], "")),
            "fapar": _to_float(row.get(mapping["fapar"], "")),
            "fcover": _to_float(row.get(mapping["fcover"], "")),
            "angles": angles,
            "bands": {b: _to_float(row.get(b, "")) for b in band_columns},
            "qa_valid": not reasons,
            "reason_codes": ";".join(dict.fromkeys(reasons)),
        })
    for record in records:
        for reason in record["reason_codes"].split(";"):
            if reason:
                reason_counts[reason] += 1
    # Duplicate (network, plot, date) records are flagged on every occurrence.
    seen: dict[tuple[str, str, str], int] = defaultdict(int)
    for record in records:
        key = (record["network"], record["plot"], record["date"])
        seen[key] += 1
        if seen[key] > 1:
            record["qa_valid"] = False
            record["reason_codes"] = ";".join(
                dict.fromkeys([*record["reason_codes"].split(";"), "duplicate_matchup"])
            )
            reason_counts["duplicate_matchup"] += 1
    coordinate_join = {"available": False, "matched_rows": 0, "unmatched_rows": 0}
    if coordinates_path is not None and coordinates_path.is_file():
        coord_headers, coord_rows = read_csv(coordinates_path)
        coord_mapping = {key: resolve_column(coord_headers, key)
                        for key in ("network", "plot", "site", "lat", "lon")}
        lookup: dict[tuple[str, str], tuple[float, float]] = {}
        for row in coord_rows:
            network = _nonempty(row, coord_mapping["network"]) or "unknown"
            plot = _nonempty(row, coord_mapping["plot"]) or _nonempty(row, coord_mapping["site"])
            lat, lon = _to_float(row.get(coord_mapping["lat"], "")), _to_float(row.get(coord_mapping["lon"], ""))
            if lat is not None and lon is not None:
                lookup[(network, plot)] = (lat, lon)
        matched = 0
        for record in records:
            point = lookup.get((record["network"], record["plot"]))
            if point is not None:
                record["latitude"], record["longitude"] = point
                matched += 1
        coordinate_join = {"available": True, "matched_rows": matched,
                          "unmatched_rows": len(records) - matched,
                          "unique_plots": len({key[1] for key in lookup})}
    return {
        "path": str(path), "rows": len(records), "status": "screened",
        "date_format": detected, "qa_valid_rows": sum(r["qa_valid"] for r in records),
        "qa_failed_rows": sum(not r["qa_valid"] for r in records),
        "reason_counts": dict(reason_counts), "scl_counts": dict(scl_counts),
        "category_counts": dict(category_counts), "geometry_consistent_rows": geometry_ok,
        "band_min": {b: (min(v) if v else None) for b, v in band_values.items()},
        "band_max": {b: (max(v) if v else None) for b, v in band_values.items()},
        "coordinate_join": coordinate_join,
        "records": records,
    }


def grounded_screen(path: Path, *, date_format: str | None = None) -> dict[str, Any]:
    headers, rows = read_csv(path)
    mapping = {key: resolve_column(headers, key)
               for key in ("date", "site", "network", "plot", "class", "lai", "fapar", "fcover")}
    result: dict[str, Any] = {
        "path": str(path), "rows": len(rows), "columns": headers, "column_mapping": mapping,
        "status": "schema_incomplete",
    }
    missing = [key for key in ("date", "class") if mapping[key] is None]
    if mapping["site"] is None and mapping["plot"] is None:
        missing.append("site_or_plot")
    if missing:
        result["missing_required_fields"] = missing
        return result
    detected = date_format or _detect_ground_date_format(
        [row.get(mapping["date"], "") for row in rows]
    )
    groups: dict[tuple[str, str, str], set[date]] = defaultdict(set)
    plot_groups: dict[tuple[str, str, str, str], set[date]] = defaultdict(set)
    class_counts: dict[str, int] = defaultdict(int)
    unparsed = 0
    for row in rows:
        category = class_category(_nonempty(row, mapping["class"]))
        if category == "other":
            continue
        day = parse_day_with_format(row.get(mapping["date"], ""), detected)
        if day is None:
            unparsed += 1
            continue
        site = _nonempty(row, mapping["site"]) or _nonempty(row, mapping["plot"])
        network = _nonempty(row, mapping["network"]) or "unknown"
        plot = _nonempty(row, mapping["plot"]) or _nonempty(row, mapping["site"]) or site
        if not site:
            continue
        groups[(category, site, str(day.year))].add(day)
        plot_groups[(category, network, plot, str(day.year))].add(day)
        class_counts[category] += 1

    def _site_entries(container: dict[tuple[str, str, str], set[date]]) -> list[dict[str, Any]]:
        return [
            {"category": category, "site": site, "year": year, "unique_dates": len(days),
             "first_date": min(days).isoformat(), "last_date": max(days).isoformat()}
            for (category, site, year), days in sorted(container.items()) if len(days) > 3
        ]

    def _plot_entries(container: dict[tuple[str, str, str, str], set[date]]) -> list[dict[str, Any]]:
        return [
            {"category": category, "network": network, "plot": plot, "year": year,
             "unique_dates": len(days),
             "first_date": min(days).isoformat(), "last_date": max(days).isoformat()}
            for (category, network, plot, year), days in sorted(container.items())
            if len(days) > 3
        ]

    eligible_sites = _site_entries(groups)
    eligible_plots = _plot_entries(plot_groups)
    result.update({
        "status": "screened",
        "date_format": detected,
        "screening_group": "category x site x calendar year; crop-season boundaries not inferred",
        "plot_screening_group": "category x network x plot x calendar year",
        "cro_gra_rows_with_date": dict(class_counts),
        "unparsed_dates": unparsed,
        "eligible_site_years_gt3_dates": eligible_sites,
        "eligible_site_year_count": len(eligible_sites),
        "eligible_plot_groups_gt3_dates": eligible_plots,
        "eligible_plot_group_count": len(eligible_plots),
        "unique_sites": len({site for _, site, _ in groups}),
        "unique_plots": len({plot for _, _, plot, _ in plot_groups}),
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


OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_VARIABLES = {
    "temperature_2m_mean": "°C", "temperature_2m_min": "°C",
    "temperature_2m_max": "°C", "precipitation_sum": "mm",
    "et0_fao_evapotranspiration": "mm", "shortwave_radiation_sum": "MJ/m²",
}
AMERIFLUX_DATASETS = {
    "us_ne1": {"doi": "10.17190/AMF/1246084", "site": "US-Ne1", "role": "wet-season irrigated reference"},
    "us_ne2": {"doi": "10.17190/AMF/1246085", "site": "US-Ne2", "role": "dry-season irrigated reference"},
    "us_ne3": {"doi": "10.17190/AMF/1246086", "site": "US-Ne3", "role": "rainfed reference"},
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_open_meteo_daily(latitude: float, longitude: float, start: date, end: date,
                          *, timeout: float = 60.0) -> dict[str, Any]:
    """Fetch and validate Open-Meteo Archive daily forcing (stdlib client).

    This is the primary forcing source for F0/F3. It returns the same fields as
    the backend meteorology adapter: GDD, precipitation, ET0, temperatures and
    shortwave radiation, plus unit/provenance metadata.
    """
    import urllib.parse
    import urllib.request

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise F0Error("Invalid latitude/longitude")
    if end < start:
        raise F0Error("end date precedes start date")
    params = {
        "latitude": repr(float(latitude)), "longitude": repr(float(longitude)),
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(OPEN_METEO_VARIABLES), "timezone": "UTC",
    }
    request = urllib.request.Request(
        f"{OPEN_METEO_ARCHIVE}?{urllib.parse.urlencode(params)}",
        headers={"User-Agent": "BioSpectra-F0/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise F0Error(f"Open-Meteo network error: {exc}") from exc
    try:
        body = json.loads(payload.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise F0Error(f"Open-Meteo returned invalid JSON: {exc}") from exc
    daily = body.get("daily")
    if not isinstance(daily, dict) or "time" not in daily:
        raise F0Error("Open-Meteo response has no daily time axis")
    missing = set(OPEN_METEO_VARIABLES) - set(daily)
    if missing:
        raise F0Error(f"Open-Meteo response missing variables: {sorted(missing)}")
    expected = (end - start).days + 1
    dates = daily["time"]
    if len(dates) != expected or any(len(daily[k]) != expected for k in OPEN_METEO_VARIABLES):
        raise F0Error(f"Expected {expected} complete daily records")
    wanted_dates = [(start.fromordinal(start.toordinal() + i)).isoformat() for i in range(expected)]
    if dates != wanted_dates:
        raise F0Error("Open-Meteo dates must be contiguous, ordered and inclusive")
    matrix = [[daily[k][i] for k in OPEN_METEO_VARIABLES] for i in range(expected)]
    for row in matrix:
        if not all(isinstance(v, (int, float)) and math.isfinite(float(v)) for v in row):
            raise F0Error("Open-Meteo response contains missing/non-finite values")
    tmean = [float(row[0]) for row in matrix]
    tmin = [float(row[1]) for row in matrix]
    tmax = [float(row[2]) for row in matrix]
    precipitation = [float(row[3]) for row in matrix]
    et0 = [float(row[4]) for row in matrix]
    radiation = [float(row[5]) for row in matrix]
    if any(not (tmin[i] <= tmean[i] <= tmax[i]) for i in range(expected)):
        raise F0Error("Inconsistent daily minimum/mean/maximum temperatures")
    if any(v < 0 for v in precipitation + et0 + radiation):
        raise F0Error("Precipitation, ET0 and radiation must be non-negative")
    units = body.get("daily_units", {})
    for key, unit in OPEN_METEO_VARIABLES.items():
        if units.get(key) != unit:
            raise F0Error(f"Unexpected unit for {key}: {units.get(key)!r}; expected {unit!r}")
    gdd = [max(tmean[i] - 10.0, 0.0) for i in range(expected)]
    return {
        "dates": dates, "gdd_c_day": gdd, "precipitation_mm_day": precipitation,
        "et0_mm_day": et0, "temperature_mean_c": tmean, "temperature_min_c": tmin,
        "temperature_max_c": tmax,
        "shortwave_radiation_mj_m2_day": radiation,
        "metadata": {
            "provider": "Open-Meteo", "endpoint": OPEN_METEO_ARCHIVE,
            "timezone": body.get("timezone"), "latitude": latitude, "longitude": longitude,
            "elevation_m": body.get("elevation"), "units": units,
            "gdd_base_c": 10.0, "gdd_definition": "max(daily mean 2 m temperature - 10 C, 0)",
            "et0_definition": "FAO-56 reference evapotranspiration; mm/day",
            "payload_sha256": _sha256_bytes(payload), "requested_start": start.isoformat(),
            "requested_end": end.isoformat(),
        },
    }


def open_meteo_inventory(sites: list[dict[str, Any]], start: date, end: date, *,
                         out_dir: Path, max_sites: int = 50, timeout: float = 60.0) -> dict[str, Any]:
    """Fetch Open-Meteo forcing for representative sites and record provenance.

    Each site needs name/latitude/longitude. Failures are recorded, never
    silently dropped. Network access is explicit (--open-meteo).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = sites[:max(0, max_sites)]
    results: list[dict[str, Any]] = []
    for index, site in enumerate(selected, start=1):
        name = str(site.get("name") or f"site_{index}")
        try:
            data = fetch_open_meteo_daily(float(site["latitude"]), float(site["longitude"]),
                                         start, end, timeout=timeout)
            record = {"name": name, "latitude": float(site["latitude"]),
                      "longitude": float(site["longitude"]), "status": "ok",
                      "metadata": data["metadata"], "days": len(data["dates"]),
                      "gdd_sum_c_day": float(sum(data["gdd_c_day"])),
                      "precipitation_sum_mm": float(sum(data["precipitation_mm_day"])),
                      "et0_sum_mm": float(sum(data["et0_mm_day"])),
                      "radiation_sum_mj_m2": float(sum(data["shortwave_radiation_mj_m2_day"]))}
            (out_dir / f"{index:03d}_{name}_open_meteo.json").write_text(
                json.dumps({"site": record, "daily": {
                    "time": data["dates"], **{k: v for k, v in data.items()
                                              if k.endswith("_c_day") or k.endswith("_mm_day")
                                              or k.endswith("_mj_m2_day") or k.startswith("temperature_")}},
                }, indent=2, allow_nan=False, default=float) + "\n", encoding="utf-8")
        except (F0Error, KeyError, ValueError, TypeError) as exc:
            record = {"name": name, "latitude": site.get("latitude"),
                      "longitude": site.get("longitude"), "status": "failed",
                      "error": str(exc)}
        results.append(record)
        print(f"Open-Meteo {index}/{len(selected)} {name}: {record['status']}", flush=True)
    return {"provider": "Open-Meteo Archive", "role": "primary forcing inventory",
            "requested_start": start.isoformat(), "requested_end": end.isoformat(),
            "sites_requested": len(sites), "sites_fetched": sum(r["status"] == "ok" for r in results),
            "sites_failed": sum(r["status"] != "ok" for r in results),
            "max_sites": max_sites, "results": results,
            "gate_status": "pass" if results and all(r["status"] == "ok" for r in results)
            else ("partial" if any(r["status"] == "ok" for r in results) else "blocked")}


def ameriflux_inventory(out_dir: Path, *, token: str | None = None) -> dict[str, Any]:
    """Record AmeriFlux US-Ne1/Ne2/Ne3 metadata and access status.

    AmeriFlux downloads require an account and intended-use declaration. This
    function verifies the public DOI metadata when reachable and fail-closes the
    data download unless an explicit credential is supplied by the caller. It
    never writes the token.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    import urllib.error
    import urllib.parse
    import urllib.request

    results = []
    for key, meta in AMERIFLUX_DATASETS.items():
        record = {"id": key, "site": meta["site"], "doi": meta["doi"],
                  "role": meta["role"], "download_status": "account_required",
                  "token_in_output": False}
        try:
            url = ("https://api.datacite.org/dois/" + urllib.parse.quote(meta["doi"]))
            request = urllib.request.Request(url, headers={"User-Agent": "BioSpectra-F0/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
            attributes = (data.get("data") or {}).get("attributes", {})
            record.update({
                "title": attributes.get("titles", [{}])[0].get("title"),
                "publisher": attributes.get("publisher"),
                "license": (attributes.get("licenses") or [{}])[0].get("license"),
                "publication_year": attributes.get("publicationYear"),
                "metadata_status": "ok",
            })
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
            record["metadata_status"] = "unavailable"
            record["error"] = str(exc)
        if token:
            record["download_status"] = "credential_supplied_download_not_implemented"
        results.append(record)
    all_meta_ok = bool(results) and all(r.get("metadata_status") == "ok" for r in results)
    all_downloaded = bool(results) and all(r.get("download_status") == "downloaded" for r in results)
    return {"provider": "AmeriFlux", "role": "H4/H5 functional ET and irrigation-event evidence",
            "note": "Tower ET is not CWC ground truth. Data download requires account/intended-use use.",
            "datasets": results,
            "gate_status": ("pass" if all_downloaded
                            else "metadata_ok_account_required" if all_meta_ok
                            else "partial")}


def build_report(manifest: dict[str, Any], grounded: list[dict[str, Any]],
                 smap_inventories: list[dict[str, Any]], stac: dict[str, Any],
                 downloads: list[dict[str, Any]], inventory: list[dict[str, Any]],
                 *, grounded_matchups: dict[str, Any] | None = None,
                 open_meteo: dict[str, Any] | None = None,
                 ameriflux: dict[str, Any] | None = None,
                 scl_pixel_qa: dict[str, Any] | None = None,
                 errors: list[str] | None = None) -> dict[str, Any]:
    eligible_keys = {
        (entry.get("category") or entry.get("class"), entry.get("site"), entry.get("year"))
        for item in grounded for entry in item.get("eligible_site_years_gt3_dates", [])
    }
    eligible = len(eligible_keys)
    plot_keys = set()
    for item in grounded:
        for entry in item.get("eligible_plot_groups_gt3_dates", []):
            plot_keys.add((entry.get("category") or entry.get("class"),
                           entry.get("network"), entry.get("plot"), entry.get("year")))
    eligible_plots = len(plot_keys)
    grounded_ok = [g for g in grounded if g.get("status") == "screened"]
    stac_ok = stac.get("status") == "screened" and any(
        x.get("sample_points_with_scene_footprint_match", 0) > 0
        for x in stac.get("date_results", [])
    )
    matchup_ok = bool(grounded_matchups) and grounded_matchups.get("status") == "screened"
    matchup_valid = int((grounded_matchups or {}).get("qa_valid_rows", 0))
    coordinate_join = (grounded_matchups or {}).get("coordinate_join", {})
    smap_with_fields = any(
        (item.get("column_mapping") or {}).get("vwc") and (item.get("column_mapping") or {}).get("lai")
        for item in smap_inventories
    )
    scl_ok = bool(scl_pixel_qa) and scl_pixel_qa.get("status") == "screened" \
        and int(scl_pixel_qa.get("qa_valid_rows", 0)) > 0
    open_meteo_ok = bool(open_meteo) and open_meteo.get("gate_status") == "pass"
    ameriflux_ok = bool(ameriflux) and ameriflux.get("gate_status") == "pass"
    h1_testable = bool(smap_with_fields)
    h2_baseline_feasible = bool(matchup_ok and matchup_valid > 0)
    gates = {
        "grounded_cro_gra_repeated_dates": {
            "status": "pass" if (eligible_plots or eligible) else "blocked",
            "eligible_plot_groups_gt3_dates": eligible_plots,
            "eligible_site_years_gt3_dates": eligible,
            "note": "Category x network x plot x calendar year; crop-season boundaries not inferred.",
        },
        "grounded_s2_matchup_qa": {
            "status": "pass" if matchup_ok and matchup_valid > 0 else "blocked",
            "rows": int((grounded_matchups or {}).get("rows", 0)),
            "qa_valid_rows": matchup_valid,
            "qa_failed_rows": int((grounded_matchups or {}).get("qa_failed_rows", 0)),
            "reason_counts": (grounded_matchups or {}).get("reason_counts", {}),
            "coordinate_join": coordinate_join,
            "note": "Provider SCL/angles are audited, not re-invented; duplicates and out-of-range values are flagged.",
        },
        "smapvex_reference_schema_and_units": {
            "status": "pass" if smap_with_fields else "blocked",
            "note": "PALS VWC is not leaf-only CWC; variable semantics require the collection guide.",
        },
        "sentinel2_plus_minus_2_day_match": {
            "status": ("pass" if scl_ok else "candidate_available" if stac_ok else "not_run"),
            "pixel_qa_rows": int((scl_pixel_qa or {}).get("qa_valid_rows", 0)),
            "note": "STAC candidates and SCL asset presence do not establish clear pixels; scene SCL must be sampled.",
        },
        "ameriflux_ne1_ne2_ne3": {
            "status": "pass" if ameriflux_ok else "account_required",
            "metadata_status": (ameriflux or {}).get("gate_status", "not_run"),
            "note": "DOI metadata inventory recorded; data download requires account/intended-use declaration.",
        },
        "open_meteo_forcing_inventory": {
            "status": ("pass" if open_meteo_ok else "partial" if open_meteo else "not_run"),
            "sites_fetched": int((open_meteo or {}).get("sites_fetched", 0)),
            "sites_failed": int((open_meteo or {}).get("sites_failed", 0)),
            "note": "Primary daily forcing; units, timezone, GDD base and checksums are recorded per site.",
        },
        "era5_land_site_forcing": {
            "status": "optional_not_run",
            "note": "ERA5-Land is an optional comparison/fallback, not the primary F0/F3 dependency.",
        },
        "direct_cwc_reference": {
            "status": "not_established",
            "note": "GROUNDED EO provides LAI/FAPAR/FCOVER, not leaf Cw/CWC; SMAPVEX VWC may include stems.",
        },
        "h1_testability": {
            "status": "testable" if h1_testable else "blocked",
            "note": "H1 needs a SMAPVEX16 water variable with documented semantics plus a QA'd S2 matchup.",
        },
        "h2_baseline_feasibility": {
            "status": "feasible" if h2_baseline_feasible else "blocked",
            "note": "GROUNDED EO S2 matchups supply LAI/FAPAR/FCOVER, SCL and geometry for LAI baselines.",
        },
    }
    return {
        "proposal": manifest["proposal"], "generated_utc": datetime.now(timezone.utc).isoformat(),
        "status": "executed_partial" if (eligible_plots or matchup_valid) else "preliminary_f0_inventory",
        "grounded": grounded, "smapvex_csv_inventory": smap_inventories,
        "sentinel2_stac_screen": stac, "nsidc_download_results": downloads,
        "file_inventory": inventory, "grounded_s2_matchups": grounded_matchups,
        "open_meteo_inventory": open_meteo, "ameriflux_inventory": ameriflux,
        "scl_pixel_qa": scl_pixel_qa, "execution_errors": errors or [],
        "gates": gates,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# F0 data-feasibility report", "",
        f"- Generated (UTC): {report['generated_utc']}",
        f"- Proposal: `{report['proposal']}`",
        f"- Status: **{report.get('status', 'unknown')}**; no model fitting or scientific acceptance.",
    ]
    if report.get("execution_errors"):
        lines += ["", "## Execution errors", ""] + [f"- {error}" for error in report["execution_errors"]]
    lines += ["", "## Gate summary", "",
              "| Gate | Status | Numeric evidence |", "|---|---|---|"]
    for key, gate in report["gates"].items():
        evidence_parts = []
        for label in ("eligible_plot_groups_gt3_dates", "eligible_site_years_gt3_dates",
                     "rows", "qa_valid_rows", "qa_failed_rows", "sites_fetched",
                     "sites_failed", "pixel_qa_rows"):
            if label in gate:
                evidence_parts.append(f"{label}={gate[label]}")
        if gate.get("coordinate_join"):
            evidence_parts.append(f"coordinate_join={gate['coordinate_join']}")
        if gate.get("reason_counts"):
            evidence_parts.append(f"reason_counts={gate['reason_counts']}")
        evidence = "; ".join(evidence_parts) or gate.get("note", "")
        safe_evidence = evidence.replace("|", "\\|")
        lines.append(f"| {key} | **{gate['status']}** | {safe_evidence} |")
    lines += ["", "## GROUNDED EO screening", ""]
    for item in report["grounded"]:
        lines += [
            f"- `{item['path']}`: {item['rows']} rows; status={item['status']}; "
            f"date_format={item.get('date_format', 'n/a')}.",
            f"  CRO/GRA rows with date={item.get('cro_gra_rows_with_date', {})}; "
            f"unparsed dates={item.get('unparsed_dates', 'n/a')}.",
            f"  eligible site-years >3 dates={item.get('eligible_site_year_count', 0)}; "
            f"eligible plot groups >3 dates={item.get('eligible_plot_group_count', 0)}.",
            f"  column mapping={json.dumps(item.get('column_mapping', {}), ensure_ascii=False)}",
        ]
    matchups = report.get("grounded_s2_matchups")
    if matchups:
        lines += ["", "## GROUNDED EO S2 matchup QA", "",
                  f"- `{matchups['path']}`: {matchups['rows']} rows; "
                  f"qa_valid={matchups['qa_valid_rows']}, qa_failed={matchups['qa_failed_rows']}.",
                  f"- Date format: {matchups.get('date_format')}; "
                  f"SCL counts={matchups.get('scl_counts')}; "
                  f"categories={matchups.get('category_counts')}.",
                  f"- Reason counts: {matchups.get('reason_counts', {})}.",
                  f"- Coordinate join: {matchups.get('coordinate_join')}.",
                  f"- Band range: {matchups.get('band_min')} to {matchups.get('band_max')}.",
                  "- SCL/angles are provider-supplied and audited; no pixel values were invented.",
                  "- Full matchup rows with QA flags: `grounded_matchup_qa.csv`."]
    om = report.get("open_meteo_inventory")
    if om:
        lines += ["", "## Open-Meteo forcing inventory", "",
                  f"- {om['sites_fetched']} fetched / {om['sites_requested']} requested "
                  f"({om['sites_failed']} failed); gate={om['gate_status']}.",
                  "- Per-site metadata (units, timezone, elevation, payload SHA-256, sums) is in "
                  "`open_meteo_inventory.json` and the per-site JSON files."]
    am = report.get("ameriflux_inventory")
    if am:
        lines += ["", "## AmeriFlux US-Ne1/Ne2/Ne3 inventory", "",
                  f"- Metadata gate={am['gate_status']}; downloads require account/intended-use declaration.",
                  ] + [f"  - {d['site']}: DOI {d['doi']}, metadata={d.get('metadata_status')}, "
                       f"download={d.get('download_status')}." for d in am.get("datasets", [])]
    scl = report.get("scl_pixel_qa")
    if scl:
        lines += ["", "## SCL pixel-level QA", "",
                  f"- {scl.get('qa_valid_rows', 0)} valid / {scl.get('rows', 0)} sampled points; "
                  f"reason counts={scl.get('reason_counts', {})}."]
    lines += ["", "## SMAPVEX16 CSV schema inventory", ""]
    for item in report["smapvex_csv_inventory"]:
        lines.append(f"- `{item['path']}`: {item['rows']} rows; columns={', '.join(item['columns'])}")
    lines += ["", "## Sentinel-2 STAC screen", "",
              f"- Status: {report['sentinel2_stac_screen'].get('status')}",
              f"- Method: {report['sentinel2_stac_screen'].get('method', 'not run')}",
              "- Candidate products are not pixel-level cloud-free matchups.", "",
              "## H1/H2 testability", "",
              f"- H1 (SMAPVEX16 CWC retrieval) **{report['gates']['h1_testability']['status']}**: "
              + report["gates"]["h1_testability"]["note"],
              f"- H2 (GROUNDED EO LAI temporal baseline) **{report['gates']['h2_baseline_feasibility']['status']}**: "
              + report["gates"]["h2_baseline_feasibility"]["note"],
              "", "## Interpretation", "",
              "F0 is not passed merely because a dataset downloads. The water-variable definition, "
              "temporal/spatial support, S2 pixel QA, and availability of usable references must be "
              "reviewed before F1/F2/F3. GROUNDED EO supports LAI/FAPAR/FCOVER baselines; it does not "
              "supply leaf Cw/CWC. SMAPVEX VWC may include stems and is not automatically leaf CWC.",
              ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--no-download-grounded", action="store_true")
    parser.add_argument("--download-nsidc", action="store_true")
    parser.add_argument("--max-granules", type=int, default=0,
                        help="Limit NSIDC granules downloaded (0 = no limit)")
    parser.add_argument("--stac-screen", action="store_true")
    parser.add_argument("--open-meteo", action="store_true",
                        help="Fetch daily Open-Meteo forcing for CRO/GRA GROUNDED EO plots")
    parser.add_argument("--forcing-start", type=date.fromisoformat, default=date(2015, 1, 1))
    parser.add_argument("--forcing-end", type=date.fromisoformat, default=date(2023, 12, 31))
    parser.add_argument("--max-sites", type=int, default=20)
    parser.add_argument("--ameriflux-inventory", action="store_true",
                        help="Record AmeriFlux DOI metadata and access status")
    parser.add_argument("--scl-pixel-qa", action="store_true",
                        help="Sample scene SCL rasters at points (requires rasterio)")
    parser.add_argument("--s2-scene-root", type=Path,
                        help="Scene root containing sentinel_* directories with scl.tif")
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
                downloads.extend(download_nsidc(manifest, out_dir, token,
                                             max_granules=args.max_granules))
            except F0Error as exc:
                errors.append(str(exc))

    grounded_dir = out_dir / "downloads" / "grounded_eo"
    measurements_path = grounded_dir / "all_fiducial_reference_measurements.csv"
    matchups_path = grounded_dir / "s2_l2a_matchups.csv"
    grounded = [grounded_screen(measurements_path)] if measurements_path.is_file() else []
    matchup_result = None
    if matchups_path.is_file():
        matchup_result = grounded_matchup_screen(
            matchups_path,
            coordinates_path=measurements_path if measurements_path.is_file() else None,
        )
        qa_path = out_dir / "grounded_matchup_qa.csv"
        fields = ["date", "network", "plot", "category", "scl", "lai", "fapar", "fcover",
                  "qa_valid", "reason_codes", "latitude", "longitude"]
        with qa_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for record in matchup_result.get("records", []):
                writer.writerow({**record, "qa_valid": bool(record["qa_valid"])})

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

    open_meteo = None
    if args.open_meteo:
        if not measurements_path.is_file():
            errors.append("--open-meteo requires the GROUNDED EO measurements CSV.")
        else:
            headers, rows = read_csv(measurements_path)
            mapping = {key: resolve_column(headers, key)
                       for key in ("network", "plot", "site", "lat", "lon", "class")}
            seen: set[tuple[str, float, float]] = set()
            sites: list[dict[str, Any]] = []
            for row in rows:
                if class_category(_nonempty(row, mapping["class"])) == "other":
                    continue
                lat, lon = _to_float(row.get(mapping["lat"], "")), _to_float(row.get(mapping["lon"], ""))
                if lat is None or lon is None:
                    continue
                network = _nonempty(row, mapping["network"]) or "unknown"
                plot = _nonempty(row, mapping["plot"]) or _nonempty(row, mapping["site"]) or network
                key = (network, round(lat, 6), round(lon, 6))
                if key in seen:
                    continue
                seen.add(key)
                sites.append({"name": f"{network}_{plot}", "latitude": lat, "longitude": lon})
                if len(sites) >= max(1, args.max_sites):
                    break
            open_meteo = open_meteo_inventory(
                sites, args.forcing_start, args.forcing_end,
                out_dir=out_dir / "open_meteo", max_sites=args.max_sites,
            )
            (out_dir / "open_meteo_inventory.json").write_text(
                json.dumps(open_meteo, indent=2, allow_nan=False, default=float) + "\n",
                encoding="utf-8",
            )

    ameriflux = None
    if args.ameriflux_inventory:
        ameriflux = ameriflux_inventory(out_dir / "ameriflux",
                                        token=os.environ.get("AMERIFLUX_TOKEN"))
        (out_dir / "ameriflux_inventory.json").write_text(
            json.dumps(ameriflux, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )

    scl_pixel_qa = None
    if args.scl_pixel_qa:
        try:
            from scl_pixel_qa import sample_points_from_scenes
            points = [
                {"name": f"sample_{i}", "latitude": float(s["lat"]), "longitude": float(s["lon"])}
                for i, s in enumerate(smap_samples)
            ]
            if not points and measurements_path.is_file():
                headers, rows = read_csv(measurements_path)
                mapping = {key: resolve_column(headers, key)
                           for key in ("network", "plot", "site", "lat", "lon", "class")}
                for row in rows:
                    if class_category(_nonempty(row, mapping["class"])) == "other":
                        continue
                    lat, lon = _to_float(row.get(mapping["lat"], "")), _to_float(row.get(mapping["lon"], ""))
                    if lat is not None and lon is not None:
                        points.append({"name": f"plot_{len(points)}", "latitude": lat, "longitude": lon})
            scl_pixel_qa = sample_points_from_scenes(
                args.s2_scene_root, points, max_points=max(1, args.max_sites),
            )
            (out_dir / "scl_pixel_qa.json").write_text(
                json.dumps(scl_pixel_qa, indent=2, allow_nan=False, default=float) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:  # dependency or input problem: fail closed, record it
            errors.append(f"SCL pixel QA failed: {type(exc).__name__}: {exc}")
            scl_pixel_qa = {"status": "failed", "error": str(exc)}

    inventory = inventory_local_files(out_dir / "downloads")
    report = build_report(
        manifest, grounded, smap_inventory, stac, downloads, inventory,
        grounded_matchups=matchup_result, open_meteo=open_meteo, ameriflux=ameriflux,
        scl_pixel_qa=scl_pixel_qa, errors=errors,
    )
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
