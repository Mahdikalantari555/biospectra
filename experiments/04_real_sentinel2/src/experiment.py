"""Experiment 04: parallel pixel-wise PROSAIL-D retrieval for Sentinel-2."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from retrieval_core import load_srf, invert_hierarchical, cwc_kg_m2, write_json, BANDS

OUTPUT_BANDS = (
    "Cw_cm",
    "LAI",
    "CWC_kg_m2_leaf",
    "Cw_local_SE_cm",
    "Spectral_RMSE",
)
_SMOKE_PIXELS = 12
_WORKER_SRF = None
_WORKER_GEOMETRY = None
_WORKER_OPTIONS = None


def _init_worker(srf_path, geometry, options):
    """Load expensive, read-only worker state once in each process."""
    global _WORKER_SRF, _WORKER_GEOMETRY, _WORKER_OPTIONS
    _WORKER_SRF = load_srf(srf_path)
    _WORKER_GEOMETRY = geometry
    _WORKER_OPTIONS = options


def _retrieve_batch(batch):
    """Retrieve a small batch; each item is (flat_index, observed_reflectance)."""
    results = []
    for flat_index, observed in batch:
        result = invert_hierarchical(
            np.asarray(observed, dtype=float),
            _WORKER_SRF,
            geometry=_WORKER_GEOMETRY,
            noise_sigma=_WORKER_OPTIONS["noise_sigma"],
            n_starts=_WORKER_OPTIONS["starts"],
            seed=_WORKER_OPTIONS["seed"] + int(flat_index),
            prior_scale=_WORKER_OPTIONS["prior_scale"],
        )
        estimates = result["estimates"]
        cw = float(estimates["cw"])
        lai = float(estimates["lai"])
        values = (
            cw,
            lai,
            cwc_kg_m2(cw, lai),
            result["uncertainty_local_se"].get("cw", np.nan),
            result["spectral_rmse"],
        )
        results.append((int(flat_index), values, bool(result["success"])))
    return results


def _format_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _progress(done, total, started, successful):
    elapsed = time.monotonic() - started
    rate = done / elapsed if elapsed > 0 else 0.0
    remaining = (total - done) / rate if rate > 0 else math.inf
    eta = _format_duration(remaining) if math.isfinite(remaining) else "unknown"
    percent = 100.0 * done / max(total, 1)
    print(
        f"Progress: {done:,}/{total:,} ({percent:.1f}%) | "
        f"success: {successful:,} | rate: {rate:.2f} px/s | "
        f"elapsed: {_format_duration(elapsed)} | ETA: {eta}",
        flush=True,
    )


def _make_batches(coords, cube, width, batch_size=8):
    batch = []
    for row, col in coords:
        flat_index = int(row) * width + int(col)
        batch.append((flat_index, cube[:, row, col].astype(float)))
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def run(args):
    geometry = json.loads(args.geometry.read_text(encoding="utf-8"))
    required = ("tts", "tto", "psi")
    if any(key not in geometry for key in required):
        raise ValueError(f"geometry JSON must define {required}")
    geometry = {key: float(geometry[key]) for key in required}

    with rasterio.open(args.reflectance) as src:
        if src.count != len(BANDS):
            raise ValueError(f"Expected {len(BANDS)} bands in order {BANDS}; got {src.count}")
        if any(src.descriptions[i] and src.descriptions[i] != BANDS[i] for i in range(len(BANDS))):
            raise ValueError(f"Input band descriptions do not match required order {BANDS}: {src.descriptions}")
        profile = src.profile.copy()
        height, width = src.height, src.width
        cube = src.read(out_dtype="float32")
        nodata = src.nodata

    # No SCL-based exclusion: retain only basic raster validity / reflectance checks.
    valid = np.all(np.isfinite(cube), axis=0)
    if nodata is not None:
        valid &= np.all(cube != nodata, axis=0)
    valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)
    coords = np.argwhere(valid)

    if args.smoke:
        if len(coords) == 0:
            raise ValueError("Smoke test found no valid pixels.")
        rng = np.random.default_rng(args.seed)
        take = min(_SMOKE_PIXELS, len(coords))
        chosen = np.sort(rng.choice(len(coords), size=take, replace=False))
        coords = coords[chosen]
        run_mode = "smoke"
    else:
        if args.max_pixels > 0 and len(coords) > args.max_pixels:
            rng = np.random.default_rng(args.seed)
            chosen = np.sort(rng.choice(len(coords), size=args.max_pixels, replace=False))
            coords = coords[chosen]
        run_mode = "full" if args.max_pixels == 0 else "capped"

    total = len(coords)
    if total == 0:
        raise ValueError("No valid pixels found after NoData/finite/range checks.")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    output_arrays = np.full((len(OUTPUT_BANDS), height, width), np.nan, dtype=np.float32)
    options = {
        "noise_sigma": args.noise_sigma,
        "starts": args.starts,
        "seed": args.seed,
        "prior_scale": args.prior_scale,
    }

    # Batches keep process-pool overhead low; the parent process owns all raster I/O.
    batch_size = max(1, args.batch_size)
    batches = iter(_make_batches(coords, cube, width, batch_size=batch_size))
    completed = 0
    successful = 0
    started = time.monotonic()
    print(
        f"Starting Experiment 04 ({run_mode}): {total:,} pixels, "
        f"{args.workers} workers, batch size {batch_size}.",
        flush=True,
    )

    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=_init_worker,
        initargs=(str(args.srf), geometry, options),
    ) as executor:
        # Keep only a small bounded queue of batches in flight. The previous
        # implementation materialized every batch and Future up front
        # (tens of thousands of Future objects for a full scene).
        max_in_flight = max(1, args.workers * 2)
        pending = set()

        def submit_next():
            try:
                batch = next(batches)
            except StopIteration:
                return False
            pending.add(executor.submit(_retrieve_batch, batch))
            return True

        for _ in range(max_in_flight):
            if not submit_next():
                break

        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                batch_results = future.result()
                for flat_index, values, ok in batch_results:
                    row, col = divmod(flat_index, width)
                    output_arrays[:, row, col] = values
                    successful += int(ok)
                    completed += 1
                if completed == total or completed % args.progress_every < len(batch_results):
                    _progress(completed, total, started, successful)
                submit_next()

    profile.update(
        count=len(OUTPUT_BANDS),
        dtype="float32",
        nodata=-9999.0,
        compress="deflate",
    )
    output = out / "retrieval_maps.tif"
    with rasterio.open(output, "w", **profile) as dst:
        for index, name in enumerate(OUTPUT_BANDS, start=1):
            arr = output_arrays[index - 1].copy()
            arr[~np.isfinite(arr)] = -9999.0
            dst.write(arr, index)
            dst.set_band_description(index, name)
        dst.update_tags(
            experiment="04_real_sentinel2",
            mode=run_mode,
            target="PROSPECT-D Cw",
            input_reflectance="BOA surface reflectance, unitless; offsets must already be applied once",
            scl_masking="not_used",
            cwc_formula="Cw_cm * LAI * 10; leaf water only; excludes stem/sheath",
        )

    # Quick-look maps contain retrieved pixels only; unprocessed pixels remain transparent/NaN.
    display_names = ("Cw (cm)", "LAI", "CWC (kg m-2)", "Cw local SE (cm)", "Spectral RMSE")
    for index, name in enumerate(display_names):
        fig, ax = plt.subplots(figsize=(7, 5))
        image = ax.imshow(output_arrays[index], interpolation="nearest")
        ax.set_title(name)
        ax.set_axis_off()
        fig.colorbar(image, ax=ax, shrink=0.75)
        fig.tight_layout()
        fig.savefig(out / f"{index + 1}_{name.split()[0].lower()}_map.png", dpi=150)
        plt.close(fig)

    elapsed = time.monotonic() - started
    metadata = {
        "experiment": "04_real_sentinel2",
        "mode": run_mode,
        "input": str(args.reflectance),
        "srf": str(args.srf),
        "bands": list(BANDS),
        "output_bands": list(OUTPUT_BANDS),
        "geometry": geometry,
        "pixels_retrieved": int(total),
        "pixels_total": int(height * width),
        "pixels_successful": int(successful),
        "workers": int(args.workers),
        "batch_size": int(batch_size),
        "elapsed_seconds": round(elapsed, 3),
        "noise_sigma_absolute_reflectance": args.noise_sigma,
        "starts": args.starts,
        "outputs": ["retrieval_maps.tif", "five quick-look PNG maps"],
        "masking": {
            "scl": False,
            "validity_checks": ["finite values", "source nodata", "reflectance range [-0.1, 1.2]"],
        },
        "validation_status": "Engineering smoke checks do not establish scientific accuracy; independent field EWT/CWC references are required.",
        "limitations": [
            "Input stack must be co-registered BOA reflectance in the specified band order.",
            "Scene geometry must follow the PROSAIL relative-azimuth convention.",
            "CWC assumes Cw in cm and one-sided LAI; excludes stems and sheaths.",
            "Local covariance SE is approximate and is not a calibrated posterior interval.",
        ],
    }
    write_json(out / "run_metadata.json", metadata)

    # Smoke output is also checked by reopening the raster and validating all deliverables.
    with rasterio.open(output) as check:
        if check.count != len(OUTPUT_BANDS) or tuple(check.descriptions) != OUTPUT_BANDS:
            raise RuntimeError("Output GeoTIFF validation failed: band count/descriptions mismatch.")
        if check.crs != profile.get("crs") or check.transform != profile.get("transform"):
            raise RuntimeError("Output GeoTIFF validation failed: CRS/transform changed.")
    expected = [output, out / "run_metadata.json"] + [
        out / f"{i + 1}_{name.split()[0].lower()}_map.png" for i, name in enumerate(display_names)
    ]
    missing = [str(path) for path in expected if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise RuntimeError(f"Output validation failed; missing/empty files: {missing}")

    print(json.dumps(metadata, indent=2), flush=True)
    if args.smoke:
        print("SMOKE PASSED: pipeline, parallel workers, GeoTIFF metadata and output files validated.", flush=True)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reflectance", type=Path, required=True, help="10-band co-registered BOA reflectance GeoTIFF")
    p.add_argument("--srf", type=Path, required=True)
    p.add_argument("--geometry", type=Path, required=True, help="JSON with tts,tto,psi in degrees")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--smoke", action="store_true", help="run a small end-to-end check on at most 12 valid pixels")
    p.add_argument("--max-pixels", type=int, default=1000, help="optional deterministic cap; 0 means all valid pixels")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--batch-size", type=int, default=128, help="pixels per submitted worker task; larger batches reduce process-pool scheduling overhead")
    p.add_argument("--starts", type=int, default=2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--noise-sigma", type=float, default=0.001)
    p.add_argument("--prior-scale", type=float, default=0.35)
    p.add_argument("--progress-every", type=int, default=100)
    args = p.parse_args()
    if args.workers < 1 or args.batch_size < 1 or args.starts < 1:
        p.error("--workers, --batch-size and --starts must be >= 1")
    if args.max_pixels < 0 or args.progress_every < 1:
        p.error("--max-pixels must be >= 0 and --progress-every must be >= 1")
    return args


if __name__ == "__main__":
    run(parser())
