"""Calibrate empirical-risk abstention from a labelled validation NPZ only.

Input NPZ must contain one-dimensional arrays named scores and errors.
The output records the selected threshold and the validation-only provenance.
This is empirical calibration, not conformal prediction or a finite-sample
risk guarantee.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from biospectra.temporal.abstention import calibrate_abstention

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validation", type=Path, required=True)
    parser.add_argument("--maximum-risk", type=float, required=True)
    parser.add_argument("--minimum-accepted", type=int, default=30)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out}")
    with np.load(args.validation, allow_pickle=False) as data:
        missing = {"scores", "errors"} - set(data.files)
        if missing:
            raise ValueError(f"Validation NPZ missing arrays: {sorted(missing)}")
        result = calibrate_abstention(
            data["scores"], data["errors"],
            maximum_empirical_risk=args.maximum_risk,
            minimum_accepted=args.minimum_accepted,
        )
    result.update({
        "source": "labelled_validation_only",
        "validation_file": str(args.validation),
        "maximum_empirical_risk": args.maximum_risk,
        "minimum_accepted": args.minimum_accepted,
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
