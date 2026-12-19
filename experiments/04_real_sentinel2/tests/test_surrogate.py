from pathlib import Path
import sys
import numpy as np
import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src"))
from surrogate import FEATURE_NAMES, calculate_indices, feature_matrix, predict_ensemble, MODEL_SCHEMA
from experiment import OUTPUT_BANDS, valid_mask


class ConstantModel:
    def __init__(self, value):
        self.value = value

    def predict(self, x):
        return np.full(len(x), self.value, dtype=float)


def test_feature_contract_and_angle_encoding():
    reflectance = np.zeros((1, 10), dtype=float)
    reflectance[0, 2], reflectance[0, 6] = 0.2, 0.5
    reflectance[0, 7], reflectance[0, 8] = 0.6, 0.2
    geometry = {"tts": 60.0, "tto": 0.0, "psi": 180.0}
    features = feature_matrix(reflectance, geometry)
    assert features.shape == (1, len(FEATURE_NAMES))
    np.testing.assert_allclose(features[0, :4], [0.2, 0.6, 0.2, 0.5])
    np.testing.assert_allclose(features[0, 4:], [0.0, 1.0, -1.0], atol=1e-7)


def test_indices_are_computed_from_documented_bands():
    reflectance = np.zeros((1, 10), dtype=float)
    reflectance[0, 2], reflectance[0, 7], reflectance[0, 8] = 0.2, 0.6, 0.2
    ndii, msi, ndvi = calculate_indices(reflectance)[0]
    assert ndii == pytest.approx(0.5)
    assert msi == pytest.approx(1.0 / 3.0)
    assert ndvi == pytest.approx(0.5)


def test_ensemble_mean_and_spread():
    bundle = {"schema": MODEL_SCHEMA, "feature_names": FEATURE_NAMES,
              "models": [ConstantModel(0.2), ConstantModel(0.4), ConstantModel(0.6)]}
    mean, spread = predict_ensemble(bundle, np.zeros((2, len(FEATURE_NAMES))))
    np.testing.assert_allclose(mean, [0.4, 0.4])
    assert np.all(spread > 0)


def test_ensemble_rejects_wrong_feature_schema():
    bundle = {"schema": MODEL_SCHEMA, "feature_names": ("wrong",),
              "models": [ConstantModel(0.2), ConstantModel(0.4)]}
    with pytest.raises(ValueError, match="feature contract"):
        predict_ensemble(bundle, np.zeros((1, len(FEATURE_NAMES))))


def test_valid_mask_rejects_nodata_and_out_of_range():
    cube = np.full((10, 2, 2), 0.2, dtype=np.float32)
    cube[:, 0, 1] = -9999
    cube[0, 1, 0] = 1.3
    np.testing.assert_array_equal(valid_mask(cube, -9999), [[True, False], [False, True]])


def test_output_band_contract_is_cwc_and_proxy_indices():
    assert OUTPUT_BANDS == ("CWC_kg_m2_leaf", "CWC_ensemble_SD_kg_m2", "NDII", "MSI", "NDVI")
