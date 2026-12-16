"""FastAPI behavior and project-route tests with service doubles."""

import uuid

from backend.app.api.routes import projects
from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.models.project import ProjectStatus
from backend.app.schemas.project import ProjectCreate, make_slug


def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["app"] == "QualityOps AI"


def test_root_health_endpoint(client):
    assert client.get("/health").json()["status"] == "ok"


def test_versioned_health_endpoint(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_liveness_endpoint(client):
    assert client.get("/api/v1/health/live").json()["status"] == "alive"


def test_readiness_success(client):
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "redis": "ok"}


def test_readiness_database_failure(client, fake_db):
    fake_db.fail = True
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "unavailable"


def test_readiness_redis_failure(client, fake_redis):
    fake_redis.fail = True
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == "unavailable"


def test_version_endpoint(client):
    assert client.get("/api/v1/version").json()["version"] == "0.1.0"


def test_swagger_available(client):
    assert client.get("/docs").status_code == 200


def test_redoc_available(client):
    assert client.get("/redoc").status_code == 200


def test_openapi_available(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "QualityOps AI"
    assert "/api/v1/projects" in schema["paths"]


def test_request_id_generated(client):
    response = client.get("/")
    assert response.headers["X-Request-ID"]


def test_request_id_echoed_when_valid(client):
    response = client.get("/", headers={"X-Request-ID": "qa-run-17"})
    assert response.headers["X-Request-ID"] == "qa-run-17"


def test_unknown_route_uses_standard_error(client):
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"


def test_invalid_project_body_has_standard_validation_error(client):
    response = client.post("/api/v1/projects", json={"name": "x"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_project_create(client, project_payload):
    response = client.post("/api/v1/projects", json=project_payload)
    assert response.status_code == 201
    assert response.json()["name"] == "Sample Project"
    assert response.json()["slug"] == "sample-project"


def test_project_retrieval(client, project_payload):
    created = client.post("/api/v1/projects", json=project_payload).json()
    response = client.get(f"/api/v1/projects/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_project_listing(client, project_payload):
    client.post("/api/v1/projects", json=project_payload)
    response = client.get("/api/v1/projects")
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_project_update(client, project_payload):
    created = client.post("/api/v1/projects", json=project_payload).json()
    response = client.patch(f"/api/v1/projects/{created['id']}", json={"name": "Renamed Project"})
    assert response.status_code == 200
    assert response.json()["name"] == "Renamed Project"
    assert response.json()["slug"] == "renamed-project"


def test_project_archive(client, project_payload):
    created = client.post("/api/v1/projects", json=project_payload).json()
    response = client.delete(f"/api/v1/projects/{created['id']}")
    assert response.status_code == 200
    assert response.json()["status"] == "archived"


def test_duplicate_project_slug_returns_conflict(client, project_payload):
    client.post("/api/v1/projects", json=project_payload)
    response = client.post("/api/v1/projects", json={"name": "Another", "slug": "sample-project"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "http_error"


def test_invalid_project_name_rejected(client):
    response = client.post("/api/v1/projects", json={"name": "  "})
    assert response.status_code == 422


def test_invalid_uuid_rejected(client):
    assert client.get("/api/v1/projects/not-a-uuid").status_code == 422


def test_missing_project_returns_404(client):
    assert client.get(f"/api/v1/projects/{uuid.uuid4()}").status_code == 404


def test_pagination_applies_limit_and_offset(client):
    for n in range(3):
        client.post("/api/v1/projects", json={"name": f"Project {n}"})
    page = client.get("/api/v1/projects?limit=1&offset=1").json()
    assert len(page["items"]) == 1 and page["total"] == 3


def test_status_filtering(client, project_payload):
    created = client.post("/api/v1/projects", json=project_payload).json()
    client.delete(f"/api/v1/projects/{created['id']}")
    response = client.get("/api/v1/projects?status=archived")
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["status"] == "archived"


def test_search_filtering(client):
    client.post("/api/v1/projects", json={"name": "Payments Suite"})
    client.post("/api/v1/projects", json={"name": "Inventory Suite"})
    result = client.get("/api/v1/projects?search=Payments").json()
    assert result["total"] == 1


def test_cors_rejects_unlisted_origin(client):
    response = client.options(
        "/api/v1/health",
        headers={"Origin": "https://attacker.invalid", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_management_routes_disabled_outside_development(client, service):
    app = create_app(Settings(_env_file=None, APP_ENV="production"))
    app.dependency_overrides[projects.get_project_service] = lambda: service
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, APP_ENV="production")
    from fastapi.testclient import TestClient

    with TestClient(app) as production_client:
        assert (
            production_client.post("/api/v1/projects", json={"name": "Restricted"}).status_code
            == 404
        )
    app.dependency_overrides.clear()


def test_slug_normalization():
    assert make_slug("  Payment API v2  ") == "payment-api-v2"


def test_name_is_trimmed_by_schema():
    assert ProjectCreate(name="  Alpha  ").name == "Alpha"


def test_reserved_status_values_are_enumerated():
    assert {value.value for value in ProjectStatus} == {"active", "archived"}


def test_validation_error_does_not_echo_submitted_value(client):
    secretish = "do-not-echo-this-secret"
    response = client.post("/api/v1/projects", json={"name": "x", "description": secretish})
    assert secretish not in response.text
