import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, false, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class GoalEntity(Base):
    __tablename__ = "goals"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    goal = Column(String(500), nullable=False)
    deadline_months = Column(Integer, nullable=False)
    weekly_hours = Column(Integer, nullable=False)
    current_level = Column(String(500), nullable=False)
    analysis_json = Column(Text, nullable=True)
    analysis_status = Column(String(20), nullable=False, default="not_analyzed", server_default=text("'not_analyzed'"))
    analysis_updated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class PlanEntity(Base):
    __tablename__ = "plans"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    goal_id = Column(String, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    current_phase = Column(String(500), nullable=False)
    milestones_json = Column(Text, nullable=False)
    input_snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    tasks = relationship(
        "PlanTaskEntity",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanTaskEntity.position",
    )


class PlanTaskEntity(Base):
    __tablename__ = "plan_tasks"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    plan_id = Column(String, ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    position = Column(Integer, nullable=False)
    is_done = Column(Boolean, nullable=False, default=False, server_default=false())
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    plan = relationship("PlanEntity", back_populates="tasks")


class ReviewEntity(Base):
    __tablename__ = "reviews"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    goal_id = Column(String, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id = Column(String, ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True)
    note = Column(Text, nullable=True)
    review_result_json = Column(Text, nullable=False)
    input_snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
