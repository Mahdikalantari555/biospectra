from pathlib import Path
import importlib.util
import numpy as np
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment08",p)
d=importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
def test_hard_invalid_flags_nonfinite_and_out_of_range():
    x=np.ones((3,10))*.2; x[1,0]=np.nan; x[2,0]=1.3
    assert d.hard_invalid(x).tolist()==[False,True,True]
