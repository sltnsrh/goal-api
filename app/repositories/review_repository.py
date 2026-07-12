from sqlalchemy.orm import Session

from app.db.models import ReviewEntity


def create_review(db: Session, entity: ReviewEntity) -> ReviewEntity:
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


def list_reviews_by_goal(
    db: Session,
    goal_id: str,
    limit: int,
    offset: int,
) -> tuple[list[ReviewEntity], int]:
    query = db.query(ReviewEntity).filter(ReviewEntity.goal_id == goal_id)
    total = query.count()
    items = (
        query.order_by(ReviewEntity.created_at.desc(), ReviewEntity.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total


def list_recent_reviews(db: Session, goal_id: str, limit: int) -> list[ReviewEntity]:
    return (
        db.query(ReviewEntity)
        .filter(ReviewEntity.goal_id == goal_id)
        .order_by(ReviewEntity.created_at.desc(), ReviewEntity.id.desc())
        .limit(limit)
        .all()
    )
