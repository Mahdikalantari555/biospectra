from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment08",p)
d=importlib.util.module_from_spec(spec); spec.loader.exec_module(d)

def test_hard_invalid_flags_nonfinite_and_out_of_range():
    x=np.ones((3,10))*.2; x[1,0]=np.nan; x[2,0]=1.3
    assert d.hard_invalid(x).tolist()==[False,True,True]

def test_latent_oracle_uses_declared_support_not_empirical_sample_extrema():
    train=pd.DataFrame({"cw":[.01,.02,.03],"lai":[1.,2.,3.]})
    challenge=pd.DataFrame({"cw":[.049,.06],"lai":[7.9,9.]})
    score,flags,names=d.latent_domain(train,challenge)
    assert names==["cw","lai"]
    # Near the declared upper bounds is still in-domain even though the
    # finite training sample did not contain those endpoint values.
    assert flags[0].tolist()==[False,False]
    assert score[0]==0
    assert flags[1].tolist()==[True,True]
    assert score[1]>0

def test_feature_schema_is_frozen_and_finite_for_valid_reflectance():
    x=np.full((4,10),.2)
    f=d.features(x)
    assert f.shape==(4,len(d.FEATURE_NAMES))
    assert np.isfinite(f).all()
