import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[1]
S = json.load(open(EXP / "outputs/summary.json"))


def test_frozen_zero_diff():
    assert S["part_a"]["zero_diff_frozen"] == 0.0


def test_diagnostic_beats_flag_on_dust():
    auc = {r["pair"]: r for r in S["part_a"]["auc"]}
    d = auc["real_dust vs real_nondust"]
    assert d["auc_haze"] > d["auc_rhat"] > 0.5


def test_prior_breaking_ordering():
    a = S["part_b"]["arms"]
    base, perm = a["baseline"], a["permute_all"]
    deg = lambda k, src: perm[f"{k}_{src}_rmse"] / base[f"{k}_{src}_rmse"]
    assert deg("Cab", "pgml") > deg("CWC", "pgml")
    assert deg("CWC", "pgml") < 1.10  # canopy target spectrum-read
