from fastapi.testclient import TestClient

from app.core.rate_limit import FixedWindowRateLimiter
from app.main import app


def test_ai_endpoints_share_a_rate_limit() -> None:
    client = TestClient(app, client=("203.0.113.1", 50000))

    for _ in range(9):
        response = client.post("/goals/missing-goal/analyze")
        assert response.status_code == 404

    response = client.post("/goals/missing-goal/plan")
    assert response.status_code == 404

    response = client.post("/goals/missing-goal/reviews", json={"plan_id": "missing-plan"})

    assert response.status_code == 429
    assert response.json() == {
        "detail": {
            "code": "RATE_LIMIT_EXCEEDED",
            "message": "Too many AI requests",
        }
    }
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.headers["X-Request-Id"]


def test_rate_limit_is_scoped_to_client_ip() -> None:
    first_client = TestClient(app, client=("203.0.113.2", 50000))

    for _ in range(10):
        assert first_client.post("/goals/missing-goal/analyze").status_code == 404

    second_client = TestClient(app, client=("198.51.100.10", 50000))
    response = second_client.post("/goals/missing-goal/analyze")

    assert response.status_code == 404


def test_read_endpoints_are_not_rate_limited() -> None:
    client = TestClient(app, client=("203.0.113.3", 50000))

    for _ in range(10):
        assert client.post("/goals/missing-goal/analyze").status_code == 404

    response = client.get("/goals")

    assert response.status_code == 200


def test_openapi_documents_rate_limit_response() -> None:
    schema = app.openapi()

    for path in (
        "/goals/{goal_id}/analyze",
        "/goals/{goal_id}/plan",
        "/goals/{goal_id}/reviews",
    ):
        response_schema = schema["paths"][path]["post"]["responses"]["429"]
        assert response_schema["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ApiErrorResponse"
        }


def test_client_can_retry_after_window_expires(monkeypatch) -> None:
    fake_now = 1_000.0
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: fake_now)
    rate_limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=60, max_clients=10)

    for _ in range(2):
        assert rate_limiter.check("203.0.113.4") is None
    assert rate_limiter.check("203.0.113.4") is not None

    fake_now += 60
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: fake_now)

    assert rate_limiter.check("203.0.113.4") is None


def test_rate_limiter_evicts_least_recently_used_client_at_capacity() -> None:
    rate_limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=60, max_clients=2)

    assert rate_limiter.check("203.0.113.4") is None
    assert rate_limiter.check("203.0.113.5") is None
    assert rate_limiter.check("203.0.113.4") is None
    assert rate_limiter.check("203.0.113.6") is None

    assert list(rate_limiter._windows) == ["203.0.113.4", "203.0.113.6"]
