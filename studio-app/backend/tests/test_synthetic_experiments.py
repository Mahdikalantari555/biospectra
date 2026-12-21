import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

def test_experiments_12_to_14_emit_valid_synthetic_reports(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for experiment in ("12_twin_identifiability", "13_kalman_smoother", "14_abstention", "15_unknown_irrigation"):
        script = ROOT / "experiments" / experiment / "run_synthetic.py"
        runpy.run_path(str(script), run_name="__main__")
        report = tmp_path / "experiments" / experiment / "outputs" / "synthetic" / "summary.json"
        payload = json.loads(report.read_text(encoding="utf-8"))
        assert payload["experiment"] == experiment
        assert payload["evidence"].startswith("synthetic")
        assert payload["seed"] == 42
        assert payload["limitations"]
        if experiment == "15_unknown_irrigation":
            assert payload["local_sensitivity"]["full_column_rank"]

def test_experiment_14_no_acceptance_is_serializable():
    from biospectra.temporal import apply_abstention, calibrate_abstention
    result = calibrate_abstention([.1, .2], [1., 1.], maximum_empirical_risk=.01, minimum_accepted=1)
    assert result["threshold"] is None
    assert not apply_abstention([.1, .2], result["threshold"]).any()
    json.dumps(result, allow_nan=False)
