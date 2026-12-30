import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]/"src"))
import numpy as np
from phenology_cycles import extract_cycles, WEIGHT

def test_harvest_detection():
    t = np.arange(0, 400, 16, dtype=float)
    nd = np.concatenate([np.linspace(.15, .7, 10), np.full(8, .7), np.linspace(.7, .15, 3), np.full(4, .15)])
    harv, ph = extract_cycles(nd, nd.copy(), t)
    assert len(harv) >= 1 and ph[0] == "bare"

def test_summary_gating_helps():
    s = json.load(open(Path(__file__).parents[1]/"outputs/summary.json"))
    assert s["auc_gated"] > s["auc_ungated"]
    assert s["fa_winter_spring_gated"] < s["fa_winter_spring_ungated"]
    assert WEIGHT["bare"] == 0.0
