from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import experiment as d
def test_hard_invalid_flags_nonfinite_and_out_of_range():
    x=np.ones((3,10))*.2; x[1,0]=np.nan; x[2,0]=1.3
    assert d.hard_invalid(x).tolist()==[False,True,True]
