#!/usr/bin/env python3
"""PROSAIL Inversion Studio — Python scientific engine.

JSON stdin/stdout bridge used by the Next.js API layer. Uses the reference
`prosail` package (PROSPECT-D + FourSAILh) with scipy least-squares inversion.

Protocol: read one JSON object from stdin, write one JSON object to stdout.
Actions: forward | invert | sensitivity | crosscheck | health
"""
import json
import sys

import numpy as np

try:
    import prosail
    HAS_PROSAIL = True
except Exception:
    HAS_PROSAIL = False

PARAM_ORDER = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "Ant", "LAI", "lidfa",
               "hspot", "tts", "tto", "psi", "rsoil", "psoil"]

DEFAULTS = dict(N=1.5, Cab=40.0, Car=8.0, Cbrown=0.0, Cw=0.02, Cm=0.01, Ant=0.0,
                LAI=3.0, lidfa=60.0, hspot=0.1, tts=30.0, tto=0.0, psi=0.0,
                rsoil=0.5, psoil=0.5)

BOUNDS = dict(N=(1.0, 3.0), Cab=(0.0, 100.0), Car=(0.0, 30.0), Cbrown=(0.0, 1.0),
              Cw=(0.0, 0.5), Cm=(0.0, 0.2), Ant=(0.0, 10.0), LAI=(0.0, 8.0),
              lidfa=(10.0, 80.0), hspot=(0.0, 1.0), tts=(0.0, 75.0), tto=(0.0, 60.0),
              psi=(0.0, 180.0), rsoil=(0.0, 1.5), psoil=(0.0, 1.0))


def forward(p, wavelengths):
    """Run PROSAIL (PROSPECT-D) and interpolate to requested wavelengths."""
    if not HAS_PROSAIL:
        raise RuntimeError("prosail package not available")
    r = prosail.run_prosail(
        p["N"], p["Cab"], p["Car"], p["Cbrown"], p["Cw"], p["Cm"],
        p["LAI"], p["lidfa"], p["hspot"], p["tts"], p["tto"], p["psi"],
        ant=p["Ant"], rsoil=p["rsoil"], psoil=p["psoil"], prospect_version="D",
    )
    full_wl = np.arange(400, 2501)
    return np.interp(wavelengths, full_wl, np.asarray(r))


def action_forward(req):
    p = {**DEFAULTS, **req.get("params", {})}
    wl = np.array(req.get("wavelengths", list(range(400, 2501, 10))), dtype=float)
    spec = forward(p, wl)
    return {"wavelengths": wl.tolist(), "reflectance": spec.tolist(),
            "engine": "python/prosail (PROSPECT-D + FourSAILh)"}


def action_invert(req):
    from scipy.optimize import least_squares
    obs = np.array(req["observed"], dtype=float)
    wl = np.array(req["wavelengths"], dtype=float)
    free = req.get("freeParams", ["Cab", "LAI", "Cw", "Cm"])
    fixed = {**DEFAULTS, **req.get("fixed", {})}
    init = req.get("init", {})
    x0 = np.array([init.get(k, fixed[k]) for k in free], dtype=float)
    lo = np.array([BOUNDS[k][0] for k in free])
    hi = np.array([BOUNDS[k][1] for k in free])

    def resid(x):
        p = dict(fixed)
        for k, v in zip(free, x):
            p[k] = float(v)
        return forward(p, wl) - obs

    sol = least_squares(resid, x0, bounds=(lo, hi), method="trf",
                        xtol=1e-10, ftol=1e-10, max_nfev=req.get("maxIter", 200))
    p = dict(fixed)
    for k, v in zip(free, sol.x):
        p[k] = float(v)
    modeled = forward(p, wl)
    rmse = float(np.sqrt(np.mean((modeled - obs) ** 2)))
    return {"params": p, "modeled": modeled.tolist(), "rmse": rmse,
            "nfev": int(sol.nfev), "status": int(sol.status),
            "engine": "scipy least_squares (TRF) + prosail"}


def action_sensitivity(req):
    p = {**DEFAULTS, **req.get("params", {})}
    wl = np.array(req.get("wavelengths", list(range(400, 2501, 10))), dtype=float)
    ref = forward(p, wl)
    out = {}
    for k in req.get("freeParams", ["Cab", "LAI", "Cw", "Cm"]):
        lo, hi = BOUNDS[k]
        vals = np.linspace(lo, hi, 9)
        rms = []
        for v in vals:
            q = dict(p); q[k] = float(v)
            rms.append(float(np.sqrt(np.mean((forward(q, wl) - ref) ** 2))))
        out[k] = {"values": vals.tolist(), "rmse": rms}
    return {"sensitivity": out, "engine": "python/prosail OAT"}


def action_crosscheck(req):
    """Compare Python reference against supplied TS spectrum."""
    p = {**DEFAULTS, **req.get("params", {})}
    wl = np.array(req["wavelengths"], dtype=float)
    py = forward(p, wl)
    ts = np.array(req["tsSpectrum"], dtype=float)
    diff = py - ts
    return {"rmse": float(np.sqrt(np.mean(diff ** 2))),
            "maxAbs": float(np.max(np.abs(diff))),
            "meanBias": float(np.mean(diff)),
            "python": py.tolist()}


def action_health(req):
    info = {"hasProsail": HAS_PROSAIL, "python": sys.version.split()[0]}
    try:
        import scipy
        info["scipy"] = scipy.__version__
    except Exception:
        info["scipy"] = None
    try:
        import numpy
        info["numpy"] = numpy.__version__
    except Exception:
        info["numpy"] = None
    return info


def main():
    req = json.load(sys.stdin)
    action = req.get("action", "health")
    handlers = {"forward": action_forward, "invert": action_invert,
                "sensitivity": action_sensitivity, "crosscheck": action_crosscheck,
                "health": action_health}
    try:
        result = handlers[action](req)
        result["ok"] = True
    except Exception as e:  # noqa: BLE001
        result = {"ok": False, "error": str(e)}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
