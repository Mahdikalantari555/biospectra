from fastapi.testclient import TestClient

from biospectra.api.app import app

client = TestClient(app)


def test_health_reports_model_availability_without_crashing() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["model_id"] == "prospect-d-4sail"
    assert isinstance(response.json()["model_available"], bool)


def test_parameter_endpoint_returns_registry() -> None:
    response = client.get("/api/v1/parameters")
    assert response.status_code == 200
    assert len(response.json()["parameters"]) == 15


def test_forward_without_optional_model_returns_actionable_503() -> None:
    response = client.post("/api/v1/forward", json={"parameters": {}})
    assert response.status_code in (200, 503)
    if response.status_code == 503:
        assert "GPLv3" in response.json()["detail"]


def test_forward_rejects_unknown_parameter_before_model_call() -> None:
    response = client.post("/api/v1/forward", json={"parameters": {"not_a_parameter": {"value": 1}}})
    assert response.status_code == 422
