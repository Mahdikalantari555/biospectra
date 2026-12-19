"""Experiment 04: fast, vectorized Sentinel-2 leaf-canopy water retrieval."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from surrogate import calculate_indices, feature_matrix, load_surrogate, predict_ensemble

BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
OUTPUT_BANDS = ("CWC_kg_m2_leaf", "CWC_ensemble_SD_kg_m2", "NDII", "MSI", "NDVI")
NODATA = -9999.0
SMOKE_PIXELS = 12


def valid_mask(cube: np.ndarray, nodata: float | None) -> np.ndarray:
    valid = np.all(np.isfinite(cube), axis=0)
    if nodata is not None:
        valid &= np.all(cube != nodata, axis=0)
    valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)
    return valid


def _reservoir_sample(src, seed: int, limit: int = SMOKE_PIXELS):
    """Uniformly sample valid pixel coordinates without storing the whole mask."""
    rng = np.random.default_rng(seed)
    reservoir, seen = [], 0
    for _, window in src.block_windows(1):
        cube = src.read(window=window, out_dtype="float32")
        rows, cols = np.where(valid_mask(cube, src.nodata))
        for row, col in zip(rows.tolist(), cols.tolist()):
            seen += 1
            point = (int(window.row_off + row), int(window.col_off + col))
            if len(reservoir) < limit:
                reservoir.append(point)
            else:
                slot = int(rng.integers(0, seen))
                if slot < limit:
                    reservoir[slot] = point
    return sorted(reservoir), seen


def _prediction_row(reflectance: np.ndarray, geometry: dict, model: dict) -> np.ndarray:
    pixel = reflectance.reshape(1, 10)
    features = feature_matrix(pixel, geometry)
    mean, spread = predict_ensemble(model, features)
    ndii, msi, ndvi = calculate_indices(pixel)[0]
    return np.asarray([mean[0], spread[0], ndii, msi, ndvi], dtype=np.float32)


def _write_quicklooks(path: Path, out: Path):
    titles = ("Leaf CWC (kg m-2)", "Ensemble spread (kg m-2)", "NDII", "MSI", "NDVI")
    with rasterio.open(path) as src:
        scale = min(1.0, 1200.0 / max(src.width, src.height))
        height, width = max(1, int(src.height * scale)), max(1, int(src.width * scale))
        data = src.read(out_shape=(len(OUTPUT_BANDS), height, width),
                        resampling=Resampling.average, masked=True)
    for index, title in enumerate(titles):
        fig, ax = plt.subplots(figsize=(7, 5))
        image = ax.imshow(data[index], interpolation="nearest")
        ax.set_title(title)
        ax.set_axis_off()
        fig.colorbar(image, ax=ax, shrink=0.75)
        fig.tight_layout()
        fig.savefig(out / f"{index + 1}_{OUTPUT_BANDS[index].lower()}.png", dpi=140)
        plt.close(fig)


def run(args):
    geometry = json.loads(args.geometry.read_text(encoding="utf-8"))
    required = ("tts", "tto", "psi")
    if any(k not in geometry for k in required):
        raise ValueError(f"geometry JSON must define {required}; missing angles are never set to zero")
    geometry = {k: float(geometry[k]) for k in required}
    if not all(np.isfinite(v) for v in geometry.values()):
        raise ValueError("All geometry angles must be finite")
    model = load_surrogate(args.model)
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    started, completed, total_valid = time.monotonic(), 0, 0

    with rasterio.open(args.reflectance) as src:
        if src.count != len(BANDS):
            raise ValueError(f"Expected ten bands {BANDS}; got {src.count}")
        if tuple(src.descriptions) != BANDS:
            raise ValueError(f"Band descriptions must be exactly {BANDS}; got {src.descriptions}")
        profile = src.profile.copy()
        profile.update(count=len(OUTPUT_BANDS), dtype="float32", nodata=NODATA,
                       compress="deflate", predictor=3)
        output_path = out / "cwc_retrieval.tif"
        with rasterio.open(output_path, "w", **profile) as dst:
            for index, name in enumerate(OUTPUT_BANDS, start=1):
                dst.set_band_description(index, name)
            dst.update_tags(
                experiment="04_real_sentinel2",
                method="PROSAIL-D synthetic training + 12-member MLP ensemble",
                target="leaf canopy water content", target_units="kg m-2",
                input="Sentinel-2 L2A BOA reflectance",
                geometry=json.dumps(geometry, sort_keys=True),
                masking="No SCL exclusion; finite, nodata and reflectance-range checks only",
                validation="Synthetic holdout is not independent field validation",
            )

            if args.mode == "smoke":
                points, total_valid = _reservoir_sample(src, args.seed)
                if not points:
                    raise ValueError("Smoke mode found no valid pixels")
                for _, window in src.block_windows(1):
                    h, w = int(window.height), int(window.width)
                    dst.write(np.full((len(OUTPUT_BANDS), h, w), NODATA, dtype=np.float32),
                              window=window)
                for row, col in points:
                    window = Window(col, row, 1, 1)
                    pixel = src.read(window=window, out_dtype="float32")[:, 0, 0]
                    values = _prediction_row(pixel, geometry, model)
                    dst.write(values.reshape(len(OUTPUT_BANDS), 1, 1), window=window)
                    completed += 1
                print(f"Smoke: {completed}/{SMOKE_PIXELS} sampled pixels; "
                      f"valid pixels in scene: {total_valid:,}", flush=True)
            else:
                for _, window in src.block_windows(1):
                    cube = src.read(window=window, out_dtype="float32")
                    valid = valid_mask(cube, src.nodata)
                    h, w = valid.shape
                    block_out = np.full((len(OUTPUT_BANDS), h, w), NODATA, dtype=np.float32)
                    count = int(valid.sum())
                    if count:
                        reflectance = cube[:, valid].T
                        features = feature_matrix(reflectance, geometry)
                        mean, spread = predict_ensemble(model, features)
                        indices = calculate_indices(reflectance)
                        block_out[:, valid] = np.column_stack((mean, spread, indices)).T
                    dst.write(block_out, window=window)
                    completed += count
                    total_valid += count
                    if completed and completed % args.progress_every < count:
                        elapsed = max(time.monotonic() - started, 1e-9)
                        print(f"Progress: {completed:,} pixels | {completed / elapsed:.0f} px/s | "
                              f"elapsed {elapsed:.0f}s", flush=True)

    _write_quicklooks(out / "cwc_retrieval.tif", out)
    elapsed = time.monotonic() - started
    metadata = {
        "experiment": "04_real_sentinel2", "mode": args.mode,
        "input": str(args.reflectance), "model": str(args.model),
        "model_training": model.get("metadata", {}), "geometry_deg": geometry,
        "pixels_written": int(completed), "valid_pixels_in_scene": int(total_valid),
        "elapsed_seconds": round(elapsed, 3), "output_bands": list(OUTPUT_BANDS),
        "outputs": ["cwc_retrieval.tif", "five quick-look PNGs", "run_metadata.json"],
        "uncertainty": "Ensemble standard deviation; not a calibrated prediction interval",
        "scientific_limitations": [
            "The target is foliage leaf-canopy water content; stem and sheath water are excluded.",
            "The surrogate approximates PROSAIL-D within its synthetic parameter domain.",
            "Synthetic holdout metrics do not establish real Sentinel-2 retrieval accuracy.",
            "No independent field EWT/CWC validation is included in this experiment.",
            "Scene-mean geometry is assumed constant over the image.",
        ],
    }
    (out / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    with rasterio.open(out / "cwc_retrieval.tif") as check:
        if check.count != len(OUTPUT_BANDS) or tuple(check.descriptions) != OUTPUT_BANDS:
            raise RuntimeError("Output GeoTIFF validation failed")
        if check.crs != profile.get("crs") or check.transform != profile.get("transform"):
            raise RuntimeError("Output grid changed unexpectedly")
    expected = [out / "cwc_retrieval.tif", out / "run_metadata.json"] + [
        out / f"{i + 1}_{name.lower()}.png" for i, name in enumerate(OUTPUT_BANDS)
    ]
    missing = [str(p) for p in expected if not p.is_file() or p.stat().st_size == 0]
    if missing:
        raise RuntimeError(f"Output validation failed: {missing}")
    print(json.dumps(metadata, indent=2), flush=True)
    print(f"{args.mode.upper()} PASSED", flush=True)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("smoke", "full"), required=True)
    p.add_argument("--reflectance", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True, help="trained .joblib surrogate")
    p.add_argument("--geometry", type=Path, required=True, help="JSON with tts, tto, psi in degrees")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--progress-every", type=int, default=10000)
    args = p.parse_args()
    if args.progress_every < 1:
        p.error("--progress-every must be >= 1")
    return args


if __name__ == "__main__":
    run(parser().parse_args())
