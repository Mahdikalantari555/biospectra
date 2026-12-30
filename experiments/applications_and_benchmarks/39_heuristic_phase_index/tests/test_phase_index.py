import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from phase_index import classify, norm01

def fake(L, s, ndvi):
    return pd.DataFrame({"L_ndvi": L, "cover": L, "slope_ndvi": s, "slope_cover": s,
                         "cover_prev_max": pd.Series(L).rolling(4, min_periods=1).max(),
                         "lst_anom": 0.0, "ndvi_s": ndvi})

def test_bare_absolute_floor():
    st = classify(fake([0.9]*4, [0.2]*4, [0.12]*4), 3)
    assert (st == "rest").all()

def test_four_states():
    L=[0.1,0.35,0.85,0.45]; s=[0.0,0.15,0.0,-0.2]; nd=[0.15,0.4,0.75,0.4]
    st=classify(fake(L,s,nd),3)
    assert list(st)==["rest","rising","peak","decline"]

def test_norm01_bounds():
    assert norm01(np.array([-1,0.5,2]),0,1).tolist()==[0,0.5,1]
