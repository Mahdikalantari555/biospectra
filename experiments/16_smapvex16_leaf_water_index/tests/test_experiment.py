from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
import run_experiment as exp

def sample_frame(n=30):
    rng=np.random.default_rng(7)
    d=pd.DataFrame({
      "sample_id":[f"s{i}" for i in range(n)],
      "field_id":[f"field{i//3}" for i in range(n)],
      "sample_date":[f"2016-06-{13+i%8:02d}" for i in range(n)],
      "crop":np.asarray(["Soybean","Canola","Corn"])[np.arange(n)%3],
      "PLANT_TYPE":["Leaves"]*n,
      "BBCH":[50]*n,
      "PLANT_WATER_CONTENT_AREA":rng.uniform(.02,.8,n),
      "SCL_CLASS":[4]*n,
      "delta_days":[0]*n,
    })
    for b in exp.BANDS: d[b]=rng.uniform(.03,.6,n)
    return d

def test_load_data_keeps_leaf_target_and_groups(tmp_path):
    d=sample_frame()
    d.loc[0,"PLANT_TYPE"]="Stems"
    d.loc[1,"PLANT_WATER_CONTENT_AREA"]=np.nan
    p=tmp_path/"input.csv"; d.to_csv(p,index=False)
    clean,audit=exp.load_data(p)
    assert len(clean)==28
    assert audit["unit"]=="kg m-2"
    assert clean.field_group.nunique()==10
    assert (clean.target_kg_m2>0).all()

def test_load_data_excludes_canola_flowering_and_bad_sites(tmp_path):
    d=sample_frame()
    d.loc[0,"crop"]="Canola"; d.loc[0,"BBCH"]=65
    d.loc[1,"sample_id"]="202r-3"; d.loc[1,"field_id"]="202r-3"
    p=tmp_path/"input.csv"; d.to_csv(p,index=False)
    clean,_=exp.load_data(p)
    assert "202r-3" not in set(clean.field_group.astype(str))
    assert not ((clean.crop_group=="Canola") & (pd.to_numeric(clean.BBCH,errors="coerce").between(60,69))).any()

def test_reflectance_dn_scale_is_applied(tmp_path):
    d=sample_frame()
    for b in exp.BANDS: d[b]=d[b]*10000
    p=tmp_path/"input.csv"; d.to_csv(p,index=False)
    clean,_=exp.load_data(p)
    assert clean.R_B11.max()<=1.2

def test_feature_formulas_and_protected_division():
    d=sample_frame()
    clean=d.copy()
    for b in exp.BANDS: clean[f"R_{b}"]=clean[b]
    base,discover=exp.features(clean)
    expected=(clean.R_B8A-clean.R_B11)/(clean.R_B8A+clean.R_B11)
    assert np.allclose(base.NDMI_B8A_B11,expected)
    assert np.isfinite(discover.to_numpy()).all()
    assert discover.shape[1]>base.shape[1]

def test_group_splits_are_disjoint():
    groups=np.array([f"g{i//3}" for i in range(30)])
    for tr,te in exp.splits(groups,5):
        assert not set(groups[tr]) & set(groups[te])

def test_metrics_report_physical_units_and_rank():
    y=np.array([.1,.2,.3,.4])
    m=exp.score(y,y+0.01)
    assert m["rmse"]==pytest.approx(.01)
    assert m["spearman"]==pytest.approx(1.0)

def test_target_definition_is_not_renamed_to_ewt_or_rwc():
    d=sample_frame()
    p=Path("unused.csv")
    assert "PLANT_WATER_CONTENT_AREA" in exp.TARGETS
    assert "EWT" not in exp.EXPOSED
