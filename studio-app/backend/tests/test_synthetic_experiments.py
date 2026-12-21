import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_experiments_12_to_14_emit_valid_synthetic_reports(tmp_path):
    for experiment in (
        "12_twin_identifiability",
        "13_kalman_smoother",
        "14_abstention",
        "15_unknown_irrigation",
    ):
        script = ROOT / "experiments" / experiment / "run_synthetic.py"
        report = tmp_path / "experiments" / experiment / "outputs" / "synthetic" / "summary.json"
        command = [sys.executable, str(script)]
        if experiment == "12_twin_identifiability":
            # F2 is a CLI runner with an explicit output directory; keep its
            # six-scenario integration smoke isolated from repository outputs.
            command += ["--quick", "--seed", "42", "--out-dir", str(report.parent)]
        result = subprocess.run(
            command,
            cwd=tmp_path,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, (
            f"{experiment} failed with exit {result.returncode}\\n"
            f"stdout:\\n{result.stdout[-6000:]}\\nstderr:\\n{result.stderr[-6000:]}"
        )
        payload = json.loads(report.read_text(encoding="utf-8"))
        assert payload["experiment"] == experiment
        assert payload["evidence"].startswith("synthetic")
        assert payload.get("seed", payload.get("seed_master")) == 42
        assert payload["limitations"]
        if experiment == "12_twin_identifiability":
            assert Path(payload["retrieval_model"]["path"]).is_file()
        if experiment == "15_unknown_irrigation":
            assert payload["local_sensitivity"]["full_column_rank"]


def test_experiment_14_no_acceptance_is_serializable():
    from biospectra.temporal import apply_abstention, calibrate_abstention

    result = calibrate_abstention(
        [0.1, 0.2], [1.0, 1.0], maximum_empirical_risk=0.01, minimum_accepted=1
    )
    assert result["threshold"] is None
    assert not apply_abstention([0.1, 0.2], result["threshold"]).any()
    json.dumps(result, allow_nan=False)
