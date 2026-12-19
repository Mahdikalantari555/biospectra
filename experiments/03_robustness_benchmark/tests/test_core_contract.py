from pathlib import Path
import sys
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"shared"))
from retrieval_core import cwc_kg_m2, load_srf, sample_truths, BOUNDS

def test_cwc_conversion_and_units():
    assert cwc_kg_m2(0.015,3.0)==pytest.approx(0.45,rel=1e-12)

def test_lhs_is_reproducible_and_bounded():
    from retrieval_core import sample_truths
    a=sample_truths(12,17); b=sample_truths(12,17)
    assert a==b
    for row in a:
        for key,(lo,hi) in BOUNDS.items(): assert lo<=row[key]<=hi

def test_official_srf_has_ten_bands():
    root=Path(__file__).resolve().parents[3]
    srf=load_srf(root/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    assert len(srf)==10
    for wave,response in srf.values():
        assert len(wave)>1 and np.trapezoid(response,wave)>0
