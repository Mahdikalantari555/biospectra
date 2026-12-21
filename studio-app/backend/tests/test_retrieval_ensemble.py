import numpy as np
import pytest
from biospectra.retrieval import FEATURE_NAMES, MLPEnsemble, build_features

def _synthetic(n=80):
    rng=np.random.default_rng(7)
    reflectance=rng.uniform(.05,.6,(n,10))
    geometry=np.column_stack((rng.uniform(10,55,n),rng.uniform(0,15,n),rng.uniform(0,180,n)))
    features=build_features(reflectance,geometry)
    targets=np.column_stack((.5+6*reflectance[:,7],.002+.03*reflectance[:,8]))
    return features,targets

def test_feature_builder_contract():
    features=build_features(np.full((2,10),.2),[[30,5,120],[40,3,90]])
    assert features.shape==(2,len(FEATURE_NAMES)) and np.isfinite(features).all()
    with pytest.raises(ValueError,match="shape"): build_features(np.ones((2,10)),[30,5,120])
    with pytest.raises(ValueError,match="supported range"): build_features(np.full((1,10),2.),[[30,5,120]])

def test_ensemble_training_prediction_and_artifact_roundtrip():
    features,targets=_synthetic()
    model=MLPEnsemble.fit(features,targets,n_models=3,hidden_neurons=5,seed=13,max_iter=500)
    prediction=model.predict(features[:5])
    assert prediction["mean"].shape==(5,2)
    assert prediction["ensemble_sd"].shape==(5,2)
    assert prediction["cwc_green_mean_kg_m2"].shape==(5,)
    restored=MLPEnsemble.from_artifact(model.to_artifact())
    np.testing.assert_allclose(restored.predict(features[:5])["mean"],prediction["mean"])

def test_ensemble_rejects_invalid_training_and_artifact():
    with pytest.raises(ValueError,match="at least 30"):
        MLPEnsemble.fit(np.ones((10,len(FEATURE_NAMES))),np.ones((10,2)))
    with pytest.raises(ValueError,match="strictly positive"):
        MLPEnsemble.fit(np.ones((30,len(FEATURE_NAMES))),np.column_stack((np.ones(30),np.zeros(30))))
    with pytest.raises(ValueError,match="schema"):
        MLPEnsemble.from_artifact({"schema":"wrong"})
