import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"shared"))
from retrieval_core import cwc_kg_m2

def test_leaf_cwc_formula():
    assert abs(cwc_kg_m2(.02,2.5)-.5)<1e-12
