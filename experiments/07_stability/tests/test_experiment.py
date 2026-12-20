from pathlib import Path
import importlib.util
import pandas as pd
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment07",p)
s=importlib.util.module_from_spec(spec); spec.loader.exec_module(s)

def test_panel_c_scenarios_are_distinct_and_explicit():
    assert set(s.SCENARIOS)=={
        "reference_uniform","alternative_cw_lai_support",
        "weak_positive_cw_lai_dependence","moderate_positive_cw_lai_dependence",
        "dense_canopy_stress"}
    assert s.SCENARIOS["weak_positive_cw_lai_dependence"]["rank_rho"]==0.3
    assert s.SCENARIOS["moderate_positive_cw_lai_dependence"]["rank_rho"]==0.6
    assert s.SCENARIOS["alternative_cw_lai_support"]["ranges"]!=s.SCENARIOS["reference_uniform"]["ranges"]

def test_coefficient_summary_reports_inclusion_denominator_and_sign(tmp_path):
    coeff=[{"panel":"A","term":"x","standardized_coefficient":2.0},
           {"panel":"A","term":"x","standardized_coefficient":1.0},
           {"panel":"A","term":"y","standardized_coefficient":-1.0}]
    terms=[{"panel":"A","term":"x"},{"panel":"A","term":"x"},{"panel":"A","term":"y"}]
    s.coefficient_summaries(coeff,terms,{"A":4},tmp_path)
    inc=pd.read_csv(tmp_path/"term_inclusion.csv").set_index("term")
    stats=pd.read_csv(tmp_path/"coefficient_stability.csv").set_index("term")
    assert inc.loc["x","denominator"]==4
    assert inc.loc["x","inclusion_frequency"]==0.5
    assert stats.loc["x","sign_consistency"]==1.0

def test_cwc_unit_contract():
    assert s.e.cwc_kg_m2(.01,2)==.2
