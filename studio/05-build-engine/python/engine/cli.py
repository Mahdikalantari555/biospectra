"""JSON command bridge between the Next.js backend and the scientific engine.

Usage:  echo '{"cmd": "simulate", "payload": {...}}' | python3 cli.py
Writes one JSON document to stdout. Errors are reported as {"error": "..."} on
stdout with exit code 1 so the caller can surface them to the UI.

Designed for future Tauri packaging: the same CLI can be invoked as a sidecar
binary (PyInstaller) without any change to the scientific code.
"""

from __future__ import annotations

import json
import math
import os
import sys
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import science as sc  # noqa: E402
import geo as gio  # noqa: E402
import satellite as sat  # noqa: E402

DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(HERE, "..", "..", "data")))
CACHE_DIR = os.path.join(DATA_DIR, "cache")
RESULTS_DIR = os.path.join(DATA_DIR, "results")
SCENES_DIR = os.path.join(DATA_DIR, "scenes")


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def dispatch(cmd: str, p: dict):
    if cmd == "simulate":
        return sc.simulate(p)
    if cmd == "sensitivity":
        return sc.sensitivity(p)
    if cmd == "synthetic":
        p.setdefault("cacheDir", CACHE_DIR)
        return sc.synthetic_run(p)
    if cmd == "optimize":
        return sc.optimize(p)
    if cmd == "inspect":
        return gio.inspect(p["file"])
    if cmd == "make_demo":
        return {"scenes": gio.make_demo(SCENES_DIR, seed=int(p.get("seed", 2025)))}
    if cmd == "satellite":
        p.setdefault("cacheDir", CACHE_DIR)
        p.setdefault("resultsDir", RESULTS_DIR)
        return sat.run_scene_list(p)
    if cmd == "preview":
        return sat.preview(p)
    if cmd == "health":
        return {"ok": True, "engine": sc.ENGINE_VERSION, "numpy": np.__version__}
    raise ValueError(f"Unknown command '{cmd}'")


def main():
    raw = sys.stdin.read()
    try:
        req = json.loads(raw) if raw.strip() else {}
        cmd = req.get("cmd", "")
        payload = req.get("payload", {}) or {}
        result = dispatch(cmd, payload)
        sys.stdout.write(json.dumps(clean(result), allow_nan=False))
        sys.stdout.write("\n")
        return 0
    except Exception as exc:  # noqa: BLE001
        sys.stdout.write(json.dumps({"error": str(exc), "trace": traceback.format_exc(limit=4)}))
        sys.stdout.write("\n")
        return 1


def serve():
    """Persistent worker: reads one JSON request per line, writes one JSON reply per line.

    Lets the Next.js backend keep the NumPy/SciPy runtime warm, so interactive
    sliders get sub-100 ms responses instead of paying interpreter start-up each time.
    """
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            result = dispatch(req.get("cmd", ""), req.get("payload", {}) or {})
            reply = {"id": rid, "result": clean(result)}
        except Exception as exc:  # noqa: BLE001
            reply = {"id": rid, "error": str(exc), "trace": traceback.format_exc(limit=4)}
        sys.stdout.write(json.dumps(reply, allow_nan=False, default=str) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        sys.exit(serve())
    sys.exit(main())
