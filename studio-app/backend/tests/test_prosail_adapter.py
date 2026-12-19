import sys
from types import SimpleNamespace

import numpy as np
import pytest

from biospectra.core.errors import ValidationError
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY


def test_adapter_calls_upstream_as_prospect_d(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_prosail(**kwargs: object) -> np.ndarray:
        captured.update(kwargs)
        return np.full(2101, 0.25, dtype=np.float64)

    monkeypatch.setitem(sys.modules, "prosail", SimpleNamespace(__version__="2.0.5", run_prosail=fake_run_prosail))
    spectrum = ProsailForwardModel().run(REGISTRY.defaults())
    assert spectrum.wavelength_nm[0] == 400
    assert spectrum.wavelength_nm[-1] == 2500
    assert spectrum.reflectance.mean() == pytest.approx(0.25)
    assert captured["prospect_version"] == "D"
    assert captured["cw"] == pytest.approx(0.015)
    assert captured["factor"] == "SDR"


def test_adapter_rejects_invalid_reflectance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        sys.modules,
        "prosail",
        SimpleNamespace(__version__="2.0.5", run_prosail=lambda **kwargs: np.full(2101, 1.2)),
    )
    with pytest.raises(ValidationError, match="outside physical interval"):
        ProsailForwardModel().run(REGISTRY.defaults())
