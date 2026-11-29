"""Integration smoke tests for application startup, health routes, and OpenAPI docs."""

from fastapi.testclient import TestClient


def test_root_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Scalar Voice Engine Test"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] == "test"
    assert "timestamp" in payload
    assert "sarvam" not in payload


def test_versioned_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "0.1.0"


def test_openapi_and_swagger_docs_available(client: TestClient) -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    schema_res = client.get("/openapi.json")
    assert schema_res.status_code == 200
    schema = schema_res.json()
    assert schema["info"]["title"] == "Scalar Voice Engine Test"
    assert "/health" in schema["paths"]
    assert "/api/v1/health" in schema["paths"]
