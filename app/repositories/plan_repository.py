from sqlalchemy.orm import Session, selectinload

from app.db.models import PlanEntity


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
