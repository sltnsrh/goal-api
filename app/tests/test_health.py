from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import get_db
from app.main import app


def test_liveness_returns_ok():
    client = TestClient(app)

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_returns_ok_when_database_is_available():
    client = TestClient(app)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "database_error",
    [SQLAlchemyError("Database connection failed"), OSError("Connection timed out")],
)
def test_readiness_returns_503_when_database_is_unavailable(monkeypatch, database_error):
    unavailable_db = Mock()
    unavailable_db.execute.side_effect = database_error

    def get_unavailable_db():
        yield unavailable_db

    monkeypatch.setitem(app.dependency_overrides, get_db, get_unavailable_db)
    client = TestClient(app)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "DATABASE_UNAVAILABLE",
            "message": "Database is unavailable",
        }
    }
    assert response.headers["X-Request-Id"]


def test_readiness_documents_database_unavailable_response():
    schema = app.openapi()
    responses = schema["paths"]["/health/ready"]["get"]["responses"]

    error_schema = responses["503"]["content"]["application/json"]["schema"]
    assert error_schema == {"$ref": "#/components/schemas/ApiErrorResponse"}


def test_openapi_does_not_include_removed_health_alias():
    assert "/health" not in app.openapi()["paths"]
