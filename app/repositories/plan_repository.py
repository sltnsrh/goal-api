from datetime import UTC, datetime

from sqlalchemy.orm import Session, selectinload

from app.db.models import PlanEntity, PlanTaskEntity


def create_plan(db: Session, entity: PlanEntity) -> PlanEntity:
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


def list_plans_by_goal(
    db: Session,
    goal_id: str,
    limit: int,
    offset: int,
) -> tuple[list[PlanEntity], int]:
    query = (
        db.query(PlanEntity)
        .options(selectinload(PlanEntity.tasks))
        .filter(PlanEntity.goal_id == goal_id)
    )
    total = query.count()
    items = (
        query.order_by(PlanEntity.created_at.desc(), PlanEntity.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total


def get_plan_for_goal(db: Session, goal_id: str, plan_id: str) -> PlanEntity | None:
    return (
        db.query(PlanEntity)
        .options(selectinload(PlanEntity.tasks))
        .filter(PlanEntity.goal_id == goal_id, PlanEntity.id == plan_id)
        .first()
    )


def plan_exists_for_goal(db: Session, goal_id: str, plan_id: str) -> bool:
    return (
        db.query(PlanEntity.id)
        .filter(PlanEntity.goal_id == goal_id, PlanEntity.id == plan_id)
        .first()
        is not None
    )


def update_plan_task(
    db: Session,
    plan_id: str,
    task_id: str,
    is_done: bool,
) -> PlanTaskEntity | None:
    task = (
        db.query(PlanTaskEntity)
        .filter(PlanTaskEntity.plan_id == plan_id, PlanTaskEntity.id == task_id)
        .first()
    )
    if task is None:
        return None

    task.is_done = is_done
    task.completed_at = datetime.now(UTC).replace(tzinfo=None) if is_done else None
    db.commit()
    db.refresh(task)
    return task
