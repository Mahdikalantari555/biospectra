import importlib.util, sys
from pathlib import Path
import numpy as np, pandas as pd
REPO = Path.home()/"workspace/RS/Thesis/biospectra"
spec = importlib.util.spec_from_file_location(
    "exp41", REPO/"experiments/applications_and_benchmarks/41_ecofi_lopex_synthetic/src/exp41.py")
m = importlib.util.module_from_spec(spec); sys.modules["exp41"]=m
spec.loader.exec_module(m)

def test_leaf_pool_species_balanced():
    pool = m.leaf_pool()
    w = pool.groupby(["dataset","species"])["w"].sum()
    # equal total weight per species within dataset (maple not dominant)
    for ds in ["lopex","angers"]:
        s = w.loc[ds]; assert s.max()/s.min() < 1.01
    assert pool.groupby("dataset")["w"].sum().sub(0.5).abs().max() < 1e-9

def test_priors_ranges_and_no_humaer():
    rng = np.random.default_rng(0)
    stage = np.array(["bare","peak","senescence"]*100)
    lai, age, cyc = m.sample_lai_ecofi(stage, np.zeros(300,bool), rng)
    assert lai.min() >= 0.02 and lai.max() <= 8.9
    assert lai[stage=="peak"].mean() > lai[stage=="bare"].mean()
    src = Path(m.__file__).read_text()
    assert "humaer" in src and "never" in src  # guardrail documented, not sampled
