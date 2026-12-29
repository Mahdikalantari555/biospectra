import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src" / "run_temporal.py"
spec = importlib.util.spec_from_file_location("run_temporal", SRC)
rt = importlib.util.module_from_spec(spec); spec.loader.exec_module(rt)

def test_phenology_timing():
    doy = np.arange(15, 366, 15)
    ndvi = 0.15 + 0.55 / (1 + np.exp(-(doy - 150) / 25)) \
        - 0.35 / (1 + np.exp(-(doy - 330) / 15))
    pm = rt.phenology_metrics(doy, ndvi)
    assert 120 < pm["sos_doy"] < 180
    assert pm["peak_ndvi"] > 0.6
    assert pm["amplitude"] > 0.4

def test_parameter_trajectory_correlated():
    rng = np.random.default_rng(0)
    doy = np.arange(15, 366, 18, dtype=float)
    par = rt.farm_parameters(rng, doy)
    assert par["LAI"].max() > 3.0
    # soil fraction falls as canopy closes
    assert np.corrcoef(par["LAI"], par["soil_frac"])[0, 1] < -0.5
    # chlorophyll tracks growth
    assert np.corrcoef(par["LAI"], par["Cab"])[0, 1] > 0.3

def test_anomaly_score_flags_dip():
    dates = pd.date_range("2020-07-01", periods=12, freq="10D")
    df = pd.DataFrame(dict(farm="A", date=dates,
                           cwc=[0.7] * 5 + [0.4, 0.42] + [0.7] * 5,
                           rmse_hat=[0.1] * 12))
    scored = rt.anomaly_scores(df)
    assert scored.score_weighted.iloc[5] > scored.score_weighted.iloc[0]
