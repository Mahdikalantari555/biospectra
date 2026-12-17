#!/usr/bin/env python3
"""
PROSAIL Inversion Engine — CLI bridge
=====================================
Reads JSON commands from stdin, writes JSON to stdout.
Each invocation is stateless (no server needed).

Commands:
  forward       : Run PROSAIL forward model
  invert        : Invert a single reflectance spectrum
  build-lut     : Build (or retrieve cached) LUT
  sensitivity   : Sensitivity analysis
  evaluate      : Algorithm benchmark
  batch-invert  : Batch inversion for multiple pixels
  health        : Ping
"""

import sys
import json
import numpy as np
import time as t
import traceback


class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.float32, np.float64)):
            return float(obj)
        if isinstance(obj, (np.int32, np.int64)):
            return int(obj)
        return super().default(obj)


def _resp_ok(result, **extra):
    out = {"ok": True, "result": result}
    out.update(extra)
    return out


def _resp_err(msg):
    return {"ok": False, "error": str(msg)}


def cmd_forward(args):
    import prosail
    params = args.get("params", {})
    res = prosail.run_prosail(params)
    return _resp_ok({
        "wavelengths": res["wavelengths"],
        "reflectance": res["reflectance"],
        "rho_leaf": res["rho_leaf"],
        "tau_leaf": res["tau_leaf"],
        "s2_reflectance": res["s2_reflectance"],
        "s2_bands": list(res["s2_bands"]),
        "params": res["params"],
    })


def cmd_invert(args):
    import inversion as inv
    y_obs = np.array(args["y_obs"], dtype=np.float64)
    method = args.get("method", "lut")
    kwargs = args.get("kwargs", {})
    t0 = t.time()
    if method == "lut":
        k = kwargs.get("k", 30)
        res = inv.invert_lut(y_obs, k=k)
    elif method == "optim":
        max_iter = kwargs.get("max_iter", 100)
        res = inv.invert_optim(y_obs, max_iter=max_iter)
    elif method == "rf":
        res = inv.invert_rf(y_obs)
    elif method == "hybrid":
        res = inv.invert_hybrid(y_obs)
    else:
        raise ValueError(f"Unknown method {method}")
    elapsed = t.time() - t0
    result = {}
    for k, v in res.items():
        if isinstance(v, np.ndarray):
            result[k] = v.tolist()
        else:
            result[k] = v
    result["elapsed"] = elapsed
    return _resp_ok(result, method=method)


def cmd_batch_invert(args):
    import inversion as inv
    pixels = np.array(args["pixels"], dtype=np.float64)
    method = args.get("method", "lut")
    kwargs = args.get("kwargs", {})
    t0 = t.time()
    if method == "lut":
        res = inv.invert_pixels_lut(pixels, k=kwargs.get("k", 20))
    elif method == "rf":
        res = inv.invert_pixels_rf(pixels)
    else:
        raise ValueError(f"Method {method} not supported for batch (use lut or rf)")
    elapsed = t.time() - t0
    out = {k: (v.tolist() if isinstance(v, np.ndarray) else v)
           for k, v in res.items()}
    out["elapsed"] = elapsed
    out["n_pixels"] = int(pixels.shape[0])
    return _resp_ok(out, method=method)


def cmd_build_lut(args):
    import inversion as inv
    n = int(args.get("n_samples", 4000))
    t0 = t.time()
    lut = inv.build_lut(n_samples=n)
    elapsed = t.time() - t0
    return _resp_ok({
        "n_samples": int(lut["X"].shape[0]),
        "n_params": int(lut["X"].shape[1]),
        "n_bands": int(lut["y"].shape[1]),
        "param_names": lut["param_names"],
        "param_ranges": {p: list(inv.PARAM_RANGES[p][:2]) for p in inv.PARAM_RANGES},
        "elapsed": elapsed,
    })


def cmd_sensitivity(args):
    import inversion as inv
    n = int(args.get("n_samples", 2000))
    sa = inv.sensitivity_analysis(n_samples=n)
    return _resp_ok({
        "per_band": sa["per_band"],
        "total": sa["total"],
        "param_names": sa["param_names"],
        "bands": sa["bands"],
    })


def cmd_evaluate(args):
    import inversion as inv
    method = args.get("method", "lut")
    n = int(args.get("n_samples", 50))
    kwargs = args.get("kwargs", {})
    fn_map = {
        "lut": lambda y: inv.invert_lut(y, k=kwargs.get("k", 30)),
        "optim": lambda y: inv.invert_optim(y, max_iter=kwargs.get("max_iter", 80)),
        "rf": lambda y: inv.invert_rf(y),
    }
    eval_res = inv.evaluate_algorithm(fn_map[method], n_samples=n)
    result = {
        "metrics": eval_res["metrics"],
        "mean_rmse_spectral": eval_res["mean_rmse_spectral"],
        "X_true": eval_res["X_true"],
        "X_est": eval_res["X_est"],
        "param_names": eval_res["param_names"],
    }
    return _resp_ok(result, method=method, n_samples=n)


def cmd_health(args):
    import prosail
    res = prosail.run_prosail({})
    return _resp_ok({
        "status": "ok",
        "s2_check": [float(x) for x in res["s2_reflectance"][:3]],
    })


COMMANDS = {
    "forward": cmd_forward,
    "invert": cmd_invert,
    "batch-invert": cmd_batch_invert,
    "build-lut": cmd_build_lut,
    "sensitivity": cmd_sensitivity,
    "evaluate": cmd_evaluate,
    "health": cmd_health,
}


def handle(line: str) -> str:
    try:
        req = json.loads(line)
        cmd = req.get("command", "")
        args = req.get("args", {})
        if cmd not in COMMANDS:
            return json.dumps(_resp_err(f"Unknown command: {cmd}"))
        resp = COMMANDS[cmd](args)
        resp["command"] = cmd
        return json.dumps(resp, cls=NumpyEncoder)
    except Exception as e:
        tb = traceback.format_exc()
        return json.dumps(_resp_err(f"{e}\n{tb}"))


def main():
    # Read one JSON object per line from stdin
    # Allows batch of commands separated by newlines
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        print(handle(line), flush=True)


if __name__ == "__main__":
    main()
