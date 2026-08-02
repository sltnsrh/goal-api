import json
import logging
import re
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter
from app.main import app


class _CollectingHandler(logging.Handler):
    """Test handler that collects formatted log records as JSON strings."""

    def __init__(self):
        super().__init__()
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Format and store the log record."""
        formatted = JsonFormatter().format(record)
        self.records.append(formatted)


@pytest.fixture
def capturing_logs():
    """Fixture that captures all logs emitted on the "app" logger during a test."""
    handler = _CollectingHandler()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    logger.addHandler(handler)

    yield handler

    logger.removeHandler(handler)


def _logs_for_event(handler: _CollectingHandler, event: str) -> list[dict]:
    parsed = [json.loads(r) for r in handler.records]
    return [p for p in parsed if p.get("event") == event]


def test_http_request_logged(capturing_logs):
    """Test that HTTP requests are logged with correct fields."""
    client = TestClient(app)
    response = client.get("/health/live")

    assert response.status_code == 200

    http_logs = _logs_for_event(capturing_logs, "http_request")
    assert len(http_logs) == 1

    log = http_logs[0]
    assert log["method"] == "GET"
    assert log["path"] == "/health/live"
    assert log["status_code"] == 200
    assert log["duration_ms"] >= 0
    assert log["request_id"]


def test_different_requests_have_different_ids(capturing_logs):
    """Test that each request gets a unique request_id."""
    client = TestClient(app)

    response1 = client.get("/health/live")
    response2 = client.get("/health/live")

    http_logs = _logs_for_event(capturing_logs, "http_request")
    assert len(http_logs) == 2

    id1 = http_logs[0]["request_id"]
    id2 = http_logs[1]["request_id"]

    assert id1 != id2
    assert response1.headers["X-Request-Id"] == id1
    assert response2.headers["X-Request-Id"] == id2


def test_unhandled_exception_logs_500_and_returns_request_id(capturing_logs):
    """Test that an unhandled exception logs one http_request line at 500 and
    the response still carries X-Request-Id via the global exception handler."""
    client = TestClient(app, raise_server_exceptions=False)

    with patch(
        "app.routers.goals.goal_service.get_goal", side_effect=RuntimeError("boom")
    ):
        response = client.get("/goals/some-id")

    assert response.status_code == 500
    assert response.headers.get("X-Request-Id")

    http_logs = _logs_for_event(capturing_logs, "http_request")
    assert len(http_logs) == 1

    log = http_logs[0]
    assert log["status_code"] == 500
    assert log["error_type"] == "RuntimeError"
    assert log["request_id"] == response.headers["X-Request-Id"]


def test_rate_limited_request_is_logged_once(capturing_logs):
    """Rate-limit middleware responses still pass through request logging."""
    client = TestClient(app, client=("203.0.113.5", 50000))

    for _ in range(10):
        assert client.post("/goals/missing-goal/analyze").status_code == 404
    response = client.post("/goals/missing-goal/analyze")

    assert response.status_code == 429

    rate_limit_logs = [
        log for log in _logs_for_event(capturing_logs, "http_request") if log["status_code"] == 429
    ]
    assert len(rate_limit_logs) == 1
    assert rate_limit_logs[0]["request_id"] == response.headers["X-Request-Id"]


def test_ai_call_success_logged(capturing_logs):
    """Test that successful AI calls are logged with correct fields."""
    from app.schemas import GoalAnalyzeResponse, RiskLevel

    client = TestClient(app)

    with patch("app.services.goal_analyzer.client.responses.parse") as mock_parse:
        mock_response = type(
            "MockResponse",
            (),
            {
                "output_parsed": GoalAnalyzeResponse(
                    clarified_goal="Learn Python programming",
                    feasible=True,
                    risk_level=RiskLevel.low,
                    main_risks=["Time management"],
                    missing_inputs=[],
                    recommendation="Go ahead with this goal",
                    first_action="Start with Python basics course",
                )
            },
        )()
        mock_parse.return_value = mock_response

        create_response = client.post(
            "/goals",
            json={
                "goal": "Learn Python",
                "deadline_months": 3,
                "weekly_hours": 10,
                "current_level": "beginner",
            },
        )
        goal_id = create_response.json()["id"]

        capturing_logs.records.clear()

        response = client.post(f"/goals/{goal_id}/analyze")
        assert response.status_code == 200

    ai_call_logs = _logs_for_event(capturing_logs, "ai_call")
    assert len(ai_call_logs) == 1

    log = ai_call_logs[0]
    assert log["operation"] == "analyze"
    assert log["model"]
    assert log["duration_ms"] >= 0
    assert log["success"] is True
    assert log["error_type"] is None


def test_ai_call_error_not_leaked(capturing_logs):
    """Test that AI call errors are logged without leaking prompt content."""
    from openai import OpenAIError

    client = TestClient(app)

    with patch("app.services.goal_analyzer.client.responses.parse") as mock_parse:
        mock_parse.side_effect = OpenAIError("fake prompt content here")

        create_response = client.post(
            "/goals",
            json={
                "goal": "Learn Python",
                "deadline_months": 3,
                "weekly_hours": 10,
                "current_level": "beginner",
            },
        )
        goal_id = create_response.json()["id"]
        capturing_logs.records.clear()

        response = client.post(f"/goals/{goal_id}/analyze")
        assert response.status_code == 502

    ai_call_logs = _logs_for_event(capturing_logs, "ai_call")
    assert len(ai_call_logs) == 1

    log = ai_call_logs[0]
    assert log["success"] is False
    assert log["error_type"] == "OpenAIError"

    all_logs_text = " ".join(capturing_logs.records)
    assert "fake prompt content" not in all_logs_text


def test_goal_text_not_logged(capturing_logs):
    """Test that goal text is never logged, protecting user privacy."""
    client = TestClient(app)

    distinctive_goal = "UNIQUE_GOAL_12345_ABCDEF"

    client.post(
        "/goals",
        json={
            "goal": distinctive_goal,
            "deadline_months": 3,
            "weekly_hours": 10,
            "current_level": "beginner",
        },
    )

    all_logs_text = " ".join(capturing_logs.records)
    assert distinctive_goal not in all_logs_text


def test_all_logs_are_valid_json(capturing_logs):
    """Test that every log line is valid JSON."""
    client = TestClient(app)

    client.get("/health/live")
    client.get("/goals?limit=5")

    for log_line in capturing_logs.records:
        try:
            parsed = json.loads(log_line)
            assert "timestamp" in parsed
            assert "level" in parsed
            assert "event" in parsed
            assert re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}\+00:00",
                parsed["timestamp"],
            )
        except json.JSONDecodeError as e:
            pytest.fail(f"Log line is not valid JSON: {log_line}\nError: {e}")
