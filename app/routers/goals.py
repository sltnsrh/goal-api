from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas import (
    ApiErrorCode,
    ApiErrorDetail,
    ApiErrorResponse,
    GoalAnalyzeResponse,
    GoalCreateRequest,
    GoalDetailResponse,
    GoalListResponse,
    GoalPlanDetailResponse,
    GoalPlanListResponse,
    GoalResponse,
    GoalReviewListResponse,
    GoalReviewRequest,
    GoalReviewResponse,
    GoalUpdateRequest,
    PlanTaskResponse,
    PlanTaskUpdateRequest,
)
from app.services import goal_service

router = APIRouter(prefix="/goals", tags=["goals"])


def _api_error(code: ApiErrorCode, message: str) -> dict[str, str]:
    return ApiErrorDetail(code=code, message=message).model_dump(mode="json")


_NOT_FOUND = _api_error(ApiErrorCode.goal_not_found, "Goal not found")
_PLAN_NOT_FOUND = _api_error(ApiErrorCode.goal_plan_not_found, "Goal plan not found")
_PLAN_NOT_READY = _api_error(
    ApiErrorCode.goal_plan_not_ready,
    "Goal must be analyzed and feasible before planning",
)
_PLAN_TASK_NOT_FOUND = _api_error(
    ApiErrorCode.goal_plan_task_not_found,
    "Goal plan task not found",
)

_NOT_FOUND_RESPONSE = {404: {"model": ApiErrorResponse, "description": "Resource not found"}}
_PLAN_NOT_READY_RESPONSE = {409: {"model": ApiErrorResponse, "description": "Goal plan is not ready"}}
_AI_PROVIDER_ERROR_RESPONSE = {502: {"model": ApiErrorResponse, "description": "AI provider error"}}
_RATE_LIMIT_RESPONSE = {429: {"model": ApiErrorResponse, "description": "AI rate limit exceeded"}}


@router.post("", response_model=GoalResponse, status_code=201)
def create_goal(
    request: GoalCreateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> GoalResponse:
    entity = goal_service.create_new_goal(db, request)
    response.headers["Location"] = f"/goals/{entity.id}"
    return GoalResponse.model_validate(entity)


@router.get("", response_model=GoalListResponse)
def list_goals(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GoalListResponse:
    items, total = goal_service.list_goals_with_pagination(db, limit, offset)
    return GoalListResponse(
        items=[GoalResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{goal_id}", response_model=GoalDetailResponse, responses=_NOT_FOUND_RESPONSE)
def get_goal(goal_id: str, db: Annotated[Session, Depends(get_db)]) -> GoalDetailResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return goal_service.build_goal_detail_response(entity)


@router.post(
    "/{goal_id}/analyze",
    response_model=GoalAnalyzeResponse,
    responses={**_NOT_FOUND_RESPONSE, **_AI_PROVIDER_ERROR_RESPONSE, **_RATE_LIMIT_RESPONSE},
)
def analyze_goal(goal_id: str, db: Annotated[Session, Depends(get_db)]) -> GoalAnalyzeResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    try:
        return goal_service.analyze_saved_goal(db, entity)
    except goal_service.GoalAnalysisGenerationError as e:
        raise HTTPException(
            status_code=502,
            detail=_api_error(ApiErrorCode.ai_provider_error, str(e)),
        ) from e


@router.post(
    "/{goal_id}/plan",
    response_model=GoalPlanDetailResponse,
    responses={
        **_NOT_FOUND_RESPONSE,
        **_PLAN_NOT_READY_RESPONSE,
        **_AI_PROVIDER_ERROR_RESPONSE,
        **_RATE_LIMIT_RESPONSE,
    },
)
def plan_goal(goal_id: str, db: Annotated[Session, Depends(get_db)]) -> GoalPlanDetailResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    try:
        return goal_service.generate_goal_plan(db, entity)
    except goal_service.GoalPlanNotReadyError as e:
        raise HTTPException(
            status_code=409,
            detail=_api_error(ApiErrorCode.goal_plan_not_ready, str(e)),
        ) from e
    except goal_service.GoalPlanGenerationError as e:
        raise HTTPException(
            status_code=502,
            detail=_api_error(ApiErrorCode.ai_provider_error, str(e)),
        ) from e


@router.get("/{goal_id}/plans", response_model=GoalPlanListResponse, responses=_NOT_FOUND_RESPONSE)
def list_goal_plans(
    goal_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GoalPlanListResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return goal_service.list_goal_plans(db, goal_id, limit, offset)


@router.get(
    "/{goal_id}/plans/{plan_id}",
    response_model=GoalPlanDetailResponse,
    responses=_NOT_FOUND_RESPONSE,
)
def get_goal_plan(
    goal_id: str,
    plan_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> GoalPlanDetailResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    plan = goal_service.get_goal_plan(db, goal_id, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail=_PLAN_NOT_FOUND)
    return plan


@router.patch(
    "/{goal_id}/plans/{plan_id}/tasks/{task_id}",
    response_model=PlanTaskResponse,
    responses=_NOT_FOUND_RESPONSE,
)
def update_plan_task(
    goal_id: str,
    plan_id: str,
    task_id: str,
    request: PlanTaskUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> PlanTaskResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    if not goal_service.goal_plan_exists(db, goal_id, plan_id):
        raise HTTPException(status_code=404, detail=_PLAN_NOT_FOUND)

    task = goal_service.update_plan_task(db, plan_id, task_id, request)
    if task is None:
        raise HTTPException(status_code=404, detail=_PLAN_TASK_NOT_FOUND)
    return task


@router.post(
    "/{goal_id}/reviews",
    response_model=GoalReviewResponse,
    responses={**_NOT_FOUND_RESPONSE, **_AI_PROVIDER_ERROR_RESPONSE, **_RATE_LIMIT_RESPONSE},
)
def create_goal_review(
    goal_id: str,
    request: GoalReviewRequest,
    db: Annotated[Session, Depends(get_db)],
) -> GoalReviewResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    try:
        review = goal_service.create_goal_review(db, entity, request)
    except goal_service.GoalReviewGenerationError as exc:
        raise HTTPException(
            status_code=502,
            detail=_api_error(ApiErrorCode.ai_provider_error, str(exc)),
        ) from exc

    if review is None:
        raise HTTPException(status_code=404, detail=_PLAN_NOT_FOUND)
    return review


@router.get(
    "/{goal_id}/reviews",
    response_model=GoalReviewListResponse,
    responses=_NOT_FOUND_RESPONSE,
)
def list_goal_reviews(
    goal_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> GoalReviewListResponse:
    entity = goal_service.get_goal(db, goal_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return goal_service.list_goal_reviews(db, goal_id, limit, offset)


@router.patch("/{goal_id}", response_model=GoalResponse, responses=_NOT_FOUND_RESPONSE)
def update_goal(
    goal_id: str,
    request: GoalUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> GoalResponse:
    entity = goal_service.update_goal(db, goal_id, request)
    if entity is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return GoalResponse.model_validate(entity)
