from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import experiment as s
def test_scenario_labels_are_not_empirical_priors():
    assert "dense_canopy_stress" in s.SCENARIOS
    assert "positive_cw_lai_stress" in s.SCENARIOS
def test_import_experiment06_contract():
    assert s.e.cwc_kg_m2(.01,2)==.2
