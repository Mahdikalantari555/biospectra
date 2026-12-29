import pandas as pd
from pathlib import Path
EXP=Path(__file__).resolve().parents[1]
def test_clusters_and_retrieval():
    c=pd.read_csv(EXP/"outputs/clusters.csv"); r=pd.read_csv(EXP/"outputs/retrieval_by_candidate.csv")
    assert len(c)==7 and c.n_blocks.sum()>5000
    assert ((r.flag_good+r.flag_caution+r.flag_uncertain)-1).abs().max()<1e-6
    assert (r.cwc_med>=0).all()
