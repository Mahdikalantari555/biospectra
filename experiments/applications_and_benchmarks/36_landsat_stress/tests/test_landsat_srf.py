import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from landsat_stress import parse_rsr, srf_stats, convolve, SRF_DIR, L_BANDS

def test_rsr_bands_and_centroids():
    for fn in ["L8_OLI_RSR.xlsx", "L9_OLI2_RSR.xlsx"]:
        df = parse_rsr(SRF_DIR / fn)
        st = srf_stats(df).set_index("band")
        for b in L_BANDS:
            assert b in st.index
            assert 0.9 < st.loc[b, "peak"] <= 1.01
        assert 850 < st.loc["B5", "centroid_nm"] < 880
        assert 1580 < st.loc["B6", "centroid_nm"] < 1640
        assert 2180 < st.loc["B7", "centroid_nm"] < 2230

def test_convolve_constant_spectrum():
    df = parse_rsr(SRF_DIR / "L8_OLI_RSR.xlsx")
    wl = np.arange(400, 2501)
    out = convolve(wl, np.full((3, len(wl)), 0.3), df, L_BANDS)
    assert np.allclose(out, 0.3, atol=1e-9)
