from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment07",p)
s=importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
def test_scenario_labels_are_not_empirical_priors():
    assert "dense_canopy_stress" in s.SCENARIOS
    assert "midrange_support_sensitivity" in s.SCENARIOS
def test_import_experiment06_contract():
    assert s.e.cwc_kg_m2(.01,2)==.2
