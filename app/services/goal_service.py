import json
import uuid

from sqlalchemy.orm import Session

from app.db.models import GoalEntity, PlanEntity, PlanTaskEntity
from app.repositories import goal_repository, plan_repository
from app.schemas import (
    AnalysisStatus,
    GoalAnalyzeRequest,
    GoalAnalyzeResponse,
    GoalCreateRequest,
    GoalDetailResponse,
    GoalPlanDetailResponse,
    GoalPlanListResponse,
    GoalPlanRequest,
    GoalUpdateRequest,
    Milestone,
    PlanTaskResponse,
    PlanTaskUpdateRequest,
)
from app.services import goal_analyzer, goal_planner


class GoalPlanNotReadyError(ValueError):
    pass


class GoalPlanGenerationError(ValueError):
    pass


def create_new_goal(db: Session, request: GoalCreateRequest) -> GoalEntity:
    entity = GoalEntity(
        id=str(uuid.uuid4()),
        goal=request.goal,
        deadline_months=request.deadline_months,
        weekly_hours=request.weekly_hours,
        current_level=request.current_level,
        analysis_status=AnalysisStatus.not_analyzed.value,
        analysis_updated_at=None,
    )
    return goal_repository.create_goal(db, entity)


def get_goal(db: Session, goal_id: str) -> GoalEntity | None:
    return goal_repository.get_goal_by_id(db, goal_id)


def list_goals_with_pagination(db: Session, limit: int, offset: int) -> tuple[list[GoalEntity], int]:
    return goal_repository.list_goals(db, limit, offset)


def build_goal_detail_response(goal: GoalEntity) -> GoalDetailResponse:
    analysis = None
    analysis_status = AnalysisStatus(goal.analysis_status or AnalysisStatus.not_analyzed.value)

    if goal.analysis_json:
        try:
            analysis = GoalAnalyzeResponse.model_validate_json(goal.analysis_json)
            analysis_status = AnalysisStatus.analyzed
        except Exception as exc:  # pragma: no cover - defensive guard for corrupted storage
            raise ValueError("Stored goal analysis is invalid") from exc
    elif analysis_status == AnalysisStatus.analyzed:
        raise ValueError("Stored goal analysis status is inconsistent with analysis payload")

    return GoalDetailResponse(
        id=goal.id,
        goal=goal.goal,
        deadline_months=goal.deadline_months,
        weekly_hours=goal.weekly_hours,
        current_level=goal.current_level,
        analysis_status=analysis_status,
        analysis_updated_at=goal.analysis_updated_at,
        analysis=analysis,
    )


def analyze_saved_goal(db: Session, goal: GoalEntity) -> GoalAnalyzeResponse:
    request = GoalAnalyzeRequest(
        goal=goal.goal,
        deadline_months=goal.deadline_months,
        weekly_hours=goal.weekly_hours,
        current_level=goal.current_level,
    )

    analysis = goal_analyzer.analyze_goal(request)
    goal_repository.save_analysis(db, goal, analysis.model_dump_json())
    return analysis


def update_goal(db: Session, goal_id: str, request: GoalUpdateRequest) -> GoalEntity | None:
    update_data = request.model_dump(exclude_unset=True)
    return goal_repository.update_goal(db, goal_id, update_data)


def _build_goal_plan_request(goal: GoalEntity) -> GoalPlanRequest:
    if goal.analysis_status != AnalysisStatus.analyzed.value or not goal.analysis_json:
        raise GoalPlanNotReadyError("Goal must be analyzed before planning")

    analysis = GoalAnalyzeResponse.model_validate_json(goal.analysis_json)
    if not analysis.feasible:
        raise GoalPlanNotReadyError("Goal analysis indicates the goal is not feasible")

    return GoalPlanRequest(
        goal=goal.goal,
        deadline_months=goal.deadline_months,
        weekly_hours=goal.weekly_hours,
        current_level=goal.current_level,
        analysis=analysis,
    )


def _build_plan_input_snapshot(goal: GoalEntity, analysis: GoalAnalyzeResponse) -> str:
    return json.dumps(
        {
            "goal": goal.goal,
            "deadline_months": goal.deadline_months,
            "weekly_hours": goal.weekly_hours,
            "current_level": goal.current_level,
            "analysis": analysis.model_dump(mode="json"),
        }
    )


def _serialize_milestones(milestones: list[Milestone]) -> str:
    return json.dumps([milestone.model_dump(mode="json") for milestone in milestones])


def _deserialize_milestones(milestones_json: str) -> list[Milestone]:
    return [Milestone.model_validate(item) for item in json.loads(milestones_json)]


def build_plan_detail_response(plan: PlanEntity) -> GoalPlanDetailResponse:
    return GoalPlanDetailResponse(
        id=plan.id,
        goal_id=plan.goal_id,
        current_phase=plan.current_phase,
        milestones=_deserialize_milestones(plan.milestones_json),
        tasks=[PlanTaskResponse.model_validate(task) for task in plan.tasks],
        created_at=plan.created_at,
    )


def generate_goal_plan(db: Session, goal: GoalEntity) -> GoalPlanDetailResponse:
    request = _build_goal_plan_request(goal)
    if request.analysis is None:  # pragma: no cover - guarded by _build_goal_plan_request
        raise GoalPlanNotReadyError("Goal must be analyzed before planning")

    try:
        generated_plan = goal_planner.generate_plan(request)
    except ValueError as exc:
        raise GoalPlanGenerationError("Failed to parse generated plan response") from exc

    plan_entity = PlanEntity(
        id=str(uuid.uuid4()),
        goal_id=goal.id,
        current_phase=generated_plan.current_phase,
        milestones_json=_serialize_milestones(generated_plan.milestones),
        input_snapshot_json=_build_plan_input_snapshot(goal, request.analysis),
        tasks=[
            PlanTaskEntity(
                id=str(uuid.uuid4()),
                title=task_title,
                position=position,
                is_done=False,
            )
            for position, task_title in enumerate(generated_plan.next_week_tasks, start=1)
        ],
    )
    persisted_plan = plan_repository.create_plan(db, plan_entity)
    return build_plan_detail_response(persisted_plan)


def list_goal_plans(
    db: Session,
    goal_id: str,
    limit: int,
    offset: int,
) -> GoalPlanListResponse:
    items, total = plan_repository.list_plans_by_goal(db, goal_id, limit, offset)
    return GoalPlanListResponse(
        items=[build_plan_detail_response(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_goal_plan(db: Session, goal_id: str, plan_id: str) -> GoalPlanDetailResponse | None:
    plan = plan_repository.get_plan_for_goal(db, goal_id, plan_id)
    if plan is None:
        return None
    return build_plan_detail_response(plan)


def goal_plan_exists(db: Session, goal_id: str, plan_id: str) -> bool:
    return plan_repository.plan_exists_for_goal(db, goal_id, plan_id)


def update_plan_task(
    db: Session,
    plan_id: str,
    task_id: str,
    request: PlanTaskUpdateRequest,
) -> PlanTaskResponse | None:
    task = plan_repository.update_plan_task(db, plan_id, task_id, request.is_done)
    if task is None:
        return None
    return PlanTaskResponse.model_validate(task)
