import importlib.util
from pathlib import Path
import numpy as np, pandas as pd

SRC = Path(__file__).parents[1] / "src/run_cycle1.py"
spec = importlib.util.spec_from_file_location("c1", SRC)
c1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(c1)

P = pd.DataFrame(dict(
    N=[2.0], Cab=[50.], Car=[10.], Cbrown=[0.1], Cw=[0.02], Cm=[0.01],
    LAI=[3.], lidfa=[55.], hspot=[0.15], psoil=[0.6], rsoil=[0.7],
    f_green=[0.5], f_soil=[0.3], f_trash=[0.1], f_stem=[0.1],
    wet_soil=[True], dust=[False], tts=[30.], tto=[4.], psi=[130.],
    platform=["Sentinel-2B"], month=[8], stage=["peak"]))


def test_feature_shapes_and_names():
    Xo, no = c1.features(P, "old13")
    Xf, nf = c1.features(P, "full")
    Xc, nc = c1.features(P, "fullctx")
    assert Xo.shape == (1, 13) and len(no) == 13
    assert Xf.shape == (1, 21) and len(nf) == 21
    assert Xc.shape == (1, 28) and len(nc) == 28
    # full state must contain the params Exp26 omitted
    for missing in ["Car", "hspot", "psoil", "f_trash", "f_stem"]:
        assert missing in nf and missing not in no


def test_fractions_and_platform_encoding():
    Xf, nf = c1.features(P, "full")
    d = dict(zip(nf, Xf[0]))
    assert abs(d["f_green"] + d["f_soil"] + d["f_trash"] + d["f_stem"] - 1) < 1e-9
    assert d["platform_B"] == 1.0 and d["wet_soil_prosail"] == 1.0
    assert d["dust"] == 0.0
