#!/usr/bin/env python3
"""Selective, checksum-aware data intake for Experiment 05."""
from __future__ import annotations
import argparse, hashlib, json, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data_manifest.json"
UA = "BioSpectra-Experiment05/1.0 (research data intake)"


def get_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)


def safe_name(name: str) -> str:
    name = Path(name).name
    if not name or name in {".", ".."}:
        raise ValueError(f"Unsafe filename: {name!r}")
    return name


def hash_file(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checksum_spec(value: str | None):
    if not value or ":" not in value:
        return None
    algorithm, expected = value.split(":", 1)
    if algorithm.lower() not in hashlib.algorithms_available:
        return None
    return algorithm.lower(), expected.lower()


def download(url: str, dest: Path, size: int | None, checksum: str | None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    spec = checksum_spec(checksum)
    if dest.exists():
        valid_size = size is None or dest.stat().st_size == size
        valid_hash = spec is None or hash_file(dest, spec[0]) == spec[1]
        if valid_size and valid_hash:
            return {"path": str(dest), "status": "already_valid", "bytes": dest.stat().st_size}
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=90) as response, part.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    actual_size = part.stat().st_size
    if size is not None and actual_size != size:
        part.unlink(missing_ok=True)
        raise ValueError(f"Size mismatch: expected {size}, got {actual_size}")
    if spec and hash_file(part, spec[0]) != spec[1]:
        part.unlink(missing_ok=True)
        raise ValueError(f"{spec[0]} checksum mismatch for {dest.name}")
    part.replace(dest)
    return {"path": str(dest), "status": "downloaded", "bytes": actual_size}


def select_zenodo_files(files, include_simulated: bool):
    wanted = {"SAIHANBA_canopy_ref_EWT.csv"}
    if include_simulated:
        wanted.update({
            "PROSAIL_Simulated_Data_5w-LHS+PPF.csv",
            "PROSAIL_Simulated_Data_5w-LHS+PPF_log.csv",
            "PROSCALE_Simulated_Data_5w-LHS+PPF.csv",
            "PROSCALE_Simulated_Data_5w-LHS+PPF_log.csv",
            "Resampled_Simulated_Data_Quality_Report.txt",
        })
    return [f for f in files if safe_name(f.get("key", "")) in wanted]


def acquire_zenodo(include_simulated: bool):
    record = get_json("https://zenodo.org/api/records/20118175")
    files = record.get("files", [])
    selected = select_zenodo_files(files, include_simulated)
    if not selected:
        raise RuntimeError("No expected files matched live Zenodo inventory; review record contents.")
    downloaded = []
    for item in selected:
        name = safe_name(item["key"])
        url = item.get("links", {}).get("content") or item.get("links", {}).get("self")
        if not url:
            raise RuntimeError(f"No public download URL for {name}")
        downloaded.append(download(url, RAW / "zenodo_20118175" / name,
                                   item.get("size"), item.get("checksum")))
    inventory = [{"key": f.get("key"), "size": f.get("size"), "checksum": f.get("checksum")} for f in files]
    return {"source": "zenodo_20118175", "title": record.get("metadata", {}).get("title"),
            "doi": record.get("metadata", {}).get("doi"), "live_file_inventory": inventory,
            "downloaded": downloaded, "retrieved_at_unix": int(time.time())}


def acquire_dryad(include_archive: bool):
    doi = "10.5061/dryad.4qrfj6qr3"
    encoded = urllib.parse.quote("doi:" + doi, safe="")
    api = f"https://datadryad.org/api/v2/datasets/{encoded}"
    metadata = get_json(api)
    result = {"source": "dryad_4qrfj6qr3", "metadata": metadata, "metadata_url": api,
              "downloaded": [], "retrieved_at_unix": int(time.time())}
    if not include_archive:
        result["download_status"] = "metadata_only; pass --include-dryad-archive for explicit ~1.47 GB download attempt"
        return result
    url = f"https://datadryad.org/api/v2/datasets/{encoded}/download"
    try:
        item = download(url, RAW / "dryad_4qrfj6qr3" / "Tracking_plant_condition_Dryad.zip", None, None)
        result["downloaded"].append(item)
        result["download_status"] = "downloaded; inspect before scientific use"
    except urllib.error.HTTPError as exc:
        result["download_status"] = (f"authorization_required_http_{exc.code}" if exc.code in (401, 403)
                                     else f"http_error_{exc.code}: {exc.reason}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("zenodo", "dryad", "all"), default="zenodo")
    parser.add_argument("--include-simulated", action="store_true",
                        help="Opt in to the two ~2.1 GB simulation CSVs and companion files.")
    parser.add_argument("--include-dryad-archive", action="store_true",
                        help="Opt in to the ~1.47 GB Dryad ZIP download attempt.")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    RAW.mkdir(parents=True, exist_ok=True)
    sources = ("zenodo", "dryad") if args.source == "all" else (args.source,)
    results = []
    for source in sources:
        try:
            results.append(acquire_zenodo(args.include_simulated) if source == "zenodo"
                           else acquire_dryad(args.include_dryad_archive))
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError) as exc:
            results.append({"source": source, "error": str(exc)})
            print(f"[ERROR] {source}: {exc}", file=sys.stderr)
    report = {"experiment": manifest["experiment"], "results": results}
    (RAW / "acquisition_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return int(any("error" in result for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
