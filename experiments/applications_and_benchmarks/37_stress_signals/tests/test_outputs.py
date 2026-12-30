import json, pathlib
EXP = pathlib.Path(__file__).resolve().parents[1]
def test_summary_ranking():
    s = json.load(open(EXP/"outputs/summary.json"))
    assert s["ranking"][0]["method"] == "combined_temporal"
    assert s["ranking"][0]["auc"] > 0.85
    assert abs(sum(s["flag_shares"].values()) - 1) < 0.01
