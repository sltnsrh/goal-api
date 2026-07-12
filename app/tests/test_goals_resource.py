import json
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient
from openai import OpenAIError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import models  # noqa: F401
from app.db.database import Base, get_db
from app.main import app
from app.schemas import (
    GoalAnalyzeResponse,
    GoalPlanResponse,
    GoalReviewResult,
    Milestone,
    RiskLevel,
)

_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSession = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


def _get_test_db():
    db = _TestSession()
    try:
        yield db
    finally:
        db.close()


Base.metadata.create_all(bind=_engine)
app.dependency_overrides[get_db] = _get_test_db
client = TestClient(app)

_VALID_PAYLOAD = {
    "goal": "Run a half marathon",
    "deadline_months": 6,
    "weekly_hours": 5,
    "current_level": "Can run 5km comfortably",
}

_MOCK_ANALYSIS = GoalAnalyzeResponse(
    clarified_goal="Complete a half marathon in 6 months",
    feasible=True,
    risk_level=RiskLevel.medium,
    main_risks=["Injury risk", "Inconsistent training"],
    missing_inputs=[],
    recommendation="Follow a structured training plan",
    first_action="Register for a local race",
)

_MOCK_UNFEASIBLE_ANALYSIS = GoalAnalyzeResponse(
    clarified_goal="Complete a half marathon in 1 month",
    feasible=False,
    risk_level=RiskLevel.high,
    main_risks=["Insufficient time", "Injury risk"],
    missing_inputs=[],
    recommendation="Extend the deadline or reduce scope",
    first_action="Reassess the timeline",
)

_MOCK_PLAN = GoalPlanResponse(
    current_phase="Foundations",
    milestones=[
        Milestone(
            title="Ship first API",
            start_date=date(2026, 6, 22),
            end_date=date(2026, 8, 22),
            total_hours=64,
        )
    ],
    next_week_tasks=[
        "Set up project repo",
        "Define API schema",
        "Write first endpoint",
    ],
)

_MOCK_REVIEW = GoalReviewResult(
    progress_summary="Good progress on backend foundations",
    main_risk="Limited available time",
    next_week_focus="Complete the weekly review workflow",
    recommended_weekly_hours=5,
)


def test_openapi_documents_error_responses():
    schema = app.openapi()
    responses = schema["paths"]["/goals/{goal_id}/plan"]["post"]["responses"]

    for status_code in ("404", "409", "502"):
        error_schema = responses[status_code]["content"]["application/json"]["schema"]
        assert error_schema == {"$ref": "#/components/schemas/ApiErrorResponse"}

    error_codes = schema["components"]["schemas"]["ApiErrorCode"]["enum"]
    assert error_codes == [
        "GOAL_NOT_FOUND",
        "GOAL_PLAN_NOT_FOUND",
        "GOAL_PLAN_NOT_READY",
        "GOAL_PLAN_TASK_NOT_FOUND",
        "AI_PROVIDER_ERROR",
    ]


# ============================================================================
# POST /goals
# ============================================================================

def test_create_goal_returns_201():
    response = client.post("/goals", json=_VALID_PAYLOAD)
    assert response.status_code == 201


def test_create_goal_returns_id_and_location_header():
    response = client.post("/goals", json=_VALID_PAYLOAD)
    data = response.json()
    assert "id" in data
    assert response.headers["location"] == f"/goals/{data['id']}"


def test_create_goal_returns_correct_fields():
    response = client.post("/goals", json=_VALID_PAYLOAD)
    data = response.json()
    assert data["goal"] == _VALID_PAYLOAD["goal"]
    assert data["deadline_months"] == _VALID_PAYLOAD["deadline_months"]
    assert data["weekly_hours"] == _VALID_PAYLOAD["weekly_hours"]
    assert data["current_level"] == _VALID_PAYLOAD["current_level"]


def test_create_goal_validation_fails_on_short_goal():
    response = client.post("/goals", json={**_VALID_PAYLOAD, "goal": "ab"})
    assert response.status_code == 422


# ============================================================================
# GET /goals
# ============================================================================

def test_list_goals_returns_paginated_items():
    client.post("/goals", json=_VALID_PAYLOAD)
    client.post(
        "/goals",
        json={**_VALID_PAYLOAD, "goal": "Learn FastAPI deeply"},
    )

    response = client.get("/goals", params={"limit": 1, "offset": 0})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert len(data["items"]) == 1
    assert "id" in data["items"][0]
    assert "goal" in data["items"][0]


def test_list_goals_returns_next_page():
    client.post("/goals", json=_VALID_PAYLOAD)
    client.post(
        "/goals",
        json={**_VALID_PAYLOAD, "goal": "Learn FastAPI deeply"},
    )

    response = client.get("/goals", params={"limit": 1, "offset": 1})

    assert response.status_code == 200
    data = response.json()
    assert data["limit"] == 1
    assert data["offset"] == 1
    assert len(data["items"]) == 1


# ============================================================================
# GET /goals/{goal_id}
# ============================================================================

def test_get_goal_returns_200():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.get(f"/goals/{goal_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == goal_id
    assert data["analysis_status"] == "not_analyzed"
    assert data["analysis_updated_at"] is None
    assert data["analysis"] is None


def test_get_goal_returns_404_for_unknown_id():
    response = client.get("/goals/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"


# ============================================================================
# POST /goals/{goal_id}/analyze
# ============================================================================

@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_analyze_saved_goal_returns_200(mock_analyze):
    mock_analyze.return_value = _MOCK_ANALYSIS
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.post(f"/goals/{goal_id}/analyze")
    assert response.status_code == 200
    data = response.json()
    assert data["feasible"] is True
    assert data["risk_level"] == "medium"


@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_analyze_saved_goal_persists_analysis(mock_analyze):
    mock_analyze.return_value = _MOCK_ANALYSIS
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    db = _TestSession()
    entity = db.query(models.GoalEntity).filter(models.GoalEntity.id == goal_id).first()
    db.close()
    assert entity.analysis_json is not None


@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_get_goal_returns_analysis_after_analyze(mock_analyze):
    mock_analyze.return_value = _MOCK_ANALYSIS
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    analyze_response = client.post(f"/goals/{goal_id}/analyze")
    assert analyze_response.status_code == 200

    response = client.get(f"/goals/{goal_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["analysis_status"] == "analyzed"
    assert data["analysis_updated_at"] is not None
    assert data["analysis"]["feasible"] is True
    assert data["analysis"]["risk_level"] == "medium"
    assert data["analysis"]["clarified_goal"] == _MOCK_ANALYSIS.clarified_goal


def test_analyze_goal_returns_404_for_unknown_id():
    response = client.post("/goals/00000000-0000-0000-0000-000000000000/analyze")
    assert response.status_code == 404


@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_analyze_goal_returns_502_on_ai_error(mock_analyze):
    mock_analyze.side_effect = OpenAIError("OpenAI timeout")
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.post(f"/goals/{goal_id}/analyze")
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "AI_PROVIDER_ERROR"


# ============================================================================
# POST /goals/{goal_id}/plan
# ============================================================================


def test_plan_goal_returns_404_for_unknown_id():
    response = client.post("/goals/00000000-0000-0000-0000-000000000000/plan")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"


def test_plan_goal_returns_409_when_not_analyzed():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.post(f"/goals/{goal_id}/plan")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "GOAL_PLAN_NOT_READY"


@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_plan_goal_returns_409_when_goal_is_not_feasible(mock_analyze):
    mock_analyze.return_value = _MOCK_UNFEASIBLE_ANALYSIS
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")

    response = client.post(f"/goals/{goal_id}/plan")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "GOAL_PLAN_NOT_READY"


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_plan_goal_returns_502_on_ai_error(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.side_effect = OpenAIError("OpenAI timeout")
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")

    response = client.post(f"/goals/{goal_id}/plan")

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "AI_PROVIDER_ERROR"


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_plan_goal_returns_200_and_persists_plan(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN

    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")

    response = client.post(f"/goals/{goal_id}/plan")

    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert data["goal_id"] == goal_id
    assert data["current_phase"] == _MOCK_PLAN.current_phase
    assert data["created_at"] is not None
    assert len(data["milestones"]) == 1
    assert data["milestones"][0]["title"] == _MOCK_PLAN.milestones[0].title
    assert [task["title"] for task in data["tasks"]] == _MOCK_PLAN.next_week_tasks
    assert [task["position"] for task in data["tasks"]] == [1, 2, 3]
    assert [task["is_done"] for task in data["tasks"]] == [False, False, False]
    assert [task["completed_at"] for task in data["tasks"]] == [None, None, None]

    db = _TestSession()
    persisted_plan = (
        db.query(models.PlanEntity)
        .filter(models.PlanEntity.id == data["id"], models.PlanEntity.goal_id == goal_id)
        .first()
    )
    db.close()
    assert persisted_plan is not None
    assert json.loads(persisted_plan.input_snapshot_json)["goal"] == _VALID_PAYLOAD["goal"]


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_list_goal_plans_returns_paginated_history(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    client.post(f"/goals/{goal_id}/plan")
    client.post(f"/goals/{goal_id}/plan")

    response = client.get(f"/goals/{goal_id}/plans", params={"limit": 1, "offset": 0})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert len(data["items"]) == 1
    assert data["items"][0]["goal_id"] == goal_id
    assert len(data["items"][0]["tasks"]) == 3


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_get_goal_plan_returns_persisted_plan(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]

    response = client.get(f"/goals/{goal_id}/plans/{plan_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == plan_id
    assert data["goal_id"] == goal_id
    assert data["current_phase"] == _MOCK_PLAN.current_phase
    assert [task["title"] for task in data["tasks"]] == _MOCK_PLAN.next_week_tasks


def test_get_goal_plan_returns_404_for_unknown_plan_id():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    response = client.get(f"/goals/{goal_id}/plans/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_PLAN_NOT_FOUND"


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_plan_task_marks_task_done(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan = client.post(f"/goals/{goal_id}/plan").json()
    task_id = plan["tasks"][0]["id"]

    response = client.patch(
        f"/goals/{goal_id}/plans/{plan['id']}/tasks/{task_id}",
        json={"is_done": True},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == task_id
    assert data["is_done"] is True
    assert data["completed_at"] is not None

    plan_response = client.get(f"/goals/{goal_id}/plans/{plan['id']}")
    assert plan_response.json()["tasks"][0]["is_done"] is True
    assert plan_response.json()["tasks"][0]["completed_at"] is not None


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_plan_task_marks_task_not_done(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan = client.post(f"/goals/{goal_id}/plan").json()
    task_id = plan["tasks"][0]["id"]
    client.patch(
        f"/goals/{goal_id}/plans/{plan['id']}/tasks/{task_id}",
        json={"is_done": True},
    )

    response = client.patch(
        f"/goals/{goal_id}/plans/{plan['id']}/tasks/{task_id}",
        json={"is_done": False},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["is_done"] is False
    assert data["completed_at"] is None


def test_patch_plan_task_returns_404_for_unknown_goal_id():
    response = client.patch(
        "/goals/00000000-0000-0000-0000-000000000000/plans/plan-123/tasks/task-123",
        json={"is_done": True},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"


def test_patch_plan_task_returns_404_for_unknown_plan_id():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    response = client.patch(
        f"/goals/{goal_id}/plans/00000000-0000-0000-0000-000000000000/tasks/task-123",
        json={"is_done": True},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_PLAN_NOT_FOUND"


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_plan_task_returns_404_for_unknown_task_id(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]

    response = client.patch(
        f"/goals/{goal_id}/plans/{plan_id}/tasks/00000000-0000-0000-0000-000000000000",
        json={"is_done": True},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_PLAN_TASK_NOT_FOUND"


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_plan_task_returns_422_for_empty_body(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan = client.post(f"/goals/{goal_id}/plan").json()
    task_id = plan["tasks"][0]["id"]

    response = client.patch(
        f"/goals/{goal_id}/plans/{plan['id']}/tasks/{task_id}",
        json={},
    )

    assert response.status_code == 422


_UPDATE_PAYLOAD = {
    "goal": "Run a full marathon",
    "weekly_hours": 7,
}

def test_patch_goal_returns_200_and_updates_fields():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    response = client.patch(f"/goals/{goal_id}", json=_UPDATE_PAYLOAD)

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == goal_id
    assert data["goal"] == _UPDATE_PAYLOAD["goal"]
    assert data["weekly_hours"] == _UPDATE_PAYLOAD["weekly_hours"]
    assert data["deadline_months"] == _VALID_PAYLOAD["deadline_months"]
    assert data["current_level"] == _VALID_PAYLOAD["current_level"]

def test_patch_goal_returns_404_for_unknown_id():
    response = client.patch("/goals/00000000-0000-0000-0000-000000000000", json=_UPDATE_PAYLOAD)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"

def test_patch_goal_returns_422_for_empty_body():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.patch(f"/goals/{goal_id}", json={})
    assert response.status_code == 422

def test_patch_goal_returns_422_for_invalid_values():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    response = client.patch(f"/goals/{goal_id}", json={"weekly_hours": 0})
    assert response.status_code == 422


@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_goal_clears_previous_analysis(mock_analyze):
    mock_analyze.return_value = _MOCK_ANALYSIS
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")

    response = client.patch(f"/goals/{goal_id}", json=_UPDATE_PAYLOAD)

    assert response.status_code == 200
    get_response = client.get(f"/goals/{goal_id}")
    assert get_response.status_code == 200
    assert get_response.json()["analysis_status"] == "not_analyzed"
    assert get_response.json()["analysis_updated_at"] is None
    assert get_response.json()["analysis"] is None
    db = _TestSession()
    entity = db.query(models.GoalEntity).filter(models.GoalEntity.id == goal_id).first()
    db.close()
    assert entity.analysis_json is None  # type: ignore[assignment] 


@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_patch_goal_keeps_historical_plans(mock_analyze, mock_generate_plan):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]

    patch_response = client.patch(f"/goals/{goal_id}", json=_UPDATE_PAYLOAD)
    plan_response = client.get(f"/goals/{goal_id}/plans/{plan_id}")

    assert patch_response.status_code == 200
    assert plan_response.status_code == 200
    assert plan_response.json()["id"] == plan_id


# ============================================================================
# POST /goals/{goal_id}/reviews
# ============================================================================

@patch("app.services.goal_service.goal_reviewer.generate_review")
@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_create_goal_review_persists_result_and_allows_omitted_note(
    mock_analyze,
    mock_generate_plan,
    mock_generate_review,
):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    mock_generate_review.return_value = _MOCK_REVIEW
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]

    response = client.post(f"/goals/{goal_id}/reviews", json={"plan_id": plan_id})

    assert response.status_code == 200
    data = response.json()
    assert data["goal_id"] == goal_id
    assert data["plan_id"] == plan_id
    assert data["note"] is None
    assert data["progress_summary"] == _MOCK_REVIEW.progress_summary
    assert data["recommended_weekly_hours"] == _MOCK_REVIEW.recommended_weekly_hours
    assert data["created_at"] is not None

    db = _TestSession()
    review = db.query(models.ReviewEntity).filter(models.ReviewEntity.id == data["id"]).first()
    db.close()
    assert review is not None
    assert review.note is None


@patch("app.services.goal_service.goal_reviewer.generate_review")
@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_create_goal_review_context_includes_task_statuses_and_note(
    mock_analyze,
    mock_generate_plan,
    mock_generate_review,
):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    mock_generate_review.return_value = _MOCK_REVIEW
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan = client.post(f"/goals/{goal_id}/plan").json()
    client.patch(
        f"/goals/{goal_id}/plans/{plan['id']}/tasks/{plan['tasks'][0]['id']}",
        json={"is_done": True},
    )

    response = client.post(
        f"/goals/{goal_id}/reviews",
        json={"plan_id": plan["id"], "note": "Limited time after work"},
    )

    assert response.status_code == 200
    context = mock_generate_review.call_args.args[0]
    assert context["note"] == "Limited time after work"
    tasks = context["plan"]["tasks"]
    assert tasks[0]["is_done"] is True
    assert tasks[0]["completed_at"] is not None
    assert tasks[1]["is_done"] is False
    assert tasks[1]["completed_at"] is None


def test_create_goal_review_returns_404_for_unknown_goal_id():
    response = client.post(
        "/goals/00000000-0000-0000-0000-000000000000/reviews",
        json={"plan_id": "plan-123"},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"


def test_create_goal_review_returns_404_for_unknown_plan_id():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    response = client.post(
        f"/goals/{goal_id}/reviews",
        json={"plan_id": "00000000-0000-0000-0000-000000000000"},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_PLAN_NOT_FOUND"


@patch("app.services.goal_service.goal_reviewer.generate_review")
@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_create_goal_review_returns_502_and_does_not_persist_on_ai_error(
    mock_analyze,
    mock_generate_plan,
    mock_generate_review,
):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    mock_generate_review.side_effect = OpenAIError("OpenAI timeout")
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]

    response = client.post(f"/goals/{goal_id}/reviews", json={"plan_id": plan_id})

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "AI_PROVIDER_ERROR"
    db = _TestSession()
    review_count = db.query(models.ReviewEntity).filter(models.ReviewEntity.plan_id == plan_id).count()
    db.close()
    assert review_count == 0


@patch("app.services.goal_service.goal_reviewer.generate_review")
@patch("app.services.goal_service.goal_planner.generate_plan")
@patch("app.services.goal_service.goal_analyzer.analyze_goal")
def test_list_goal_reviews_returns_paginated_history(
    mock_analyze,
    mock_generate_plan,
    mock_generate_review,
):
    mock_analyze.return_value = _MOCK_ANALYSIS
    mock_generate_plan.return_value = _MOCK_PLAN
    mock_generate_review.return_value = _MOCK_REVIEW
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]
    client.post(f"/goals/{goal_id}/analyze")
    plan_id = client.post(f"/goals/{goal_id}/plan").json()["id"]
    client.post(f"/goals/{goal_id}/reviews", json={"plan_id": plan_id})
    client.post(f"/goals/{goal_id}/reviews", json={"plan_id": plan_id, "note": "Second review"})

    response = client.get(f"/goals/{goal_id}/reviews", params={"limit": 1, "offset": 0})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert len(data["items"]) == 1
    assert data["items"][0]["goal_id"] == goal_id


def test_list_goal_reviews_returns_404_for_unknown_goal_id():
    response = client.get("/goals/00000000-0000-0000-0000-000000000000/reviews")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "GOAL_NOT_FOUND"


def test_create_goal_review_returns_422_without_plan_id():
    goal_id = client.post("/goals", json=_VALID_PAYLOAD).json()["id"]

    response = client.post(f"/goals/{goal_id}/reviews", json={})

    assert response.status_code == 422
