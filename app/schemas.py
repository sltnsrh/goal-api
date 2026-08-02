from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class AnalysisStatus(str, Enum):
    not_analyzed = "not_analyzed"
    analyzed = "analyzed"


class ApiErrorCode(str, Enum):
    database_unavailable = "DATABASE_UNAVAILABLE"
    rate_limit_exceeded = "RATE_LIMIT_EXCEEDED"
    goal_not_found = "GOAL_NOT_FOUND"
    goal_plan_not_found = "GOAL_PLAN_NOT_FOUND"
    goal_plan_not_ready = "GOAL_PLAN_NOT_READY"
    goal_plan_task_not_found = "GOAL_PLAN_TASK_NOT_FOUND"
    ai_provider_error = "AI_PROVIDER_ERROR"


class ApiErrorDetail(BaseModel):
    code: ApiErrorCode
    message: str


class ApiErrorResponse(BaseModel):
    detail: ApiErrorDetail


class Milestone(BaseModel):
    title: str
    start_date: date
    end_date: date
    total_hours: int


class GoalCreateRequest(BaseModel):
    goal: str = Field(min_length=5, max_length=500)
    deadline_months: int = Field(gt=0, le=120)
    weekly_hours: int = Field(gt=0, le=168)
    current_level: str = Field(min_length=3, max_length=500)

class GoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal: str
    deadline_months: int
    weekly_hours: int
    current_level: str


class GoalListResponse(BaseModel):
    items: list[GoalResponse]
    total: int
    limit: int
    offset: int

class GoalAnalyzeRequest(BaseModel):
    goal: str = Field(min_length=5, max_length=500)
    deadline_months: int = Field(gt=0, le=120)
    weekly_hours: int = Field(gt=0, le=168)
    current_level: str = Field(min_length=3, max_length=500)


class GoalAnalyzeResponse(BaseModel):
    clarified_goal: str
    feasible: bool
    risk_level: RiskLevel
    main_risks: list[str]
    missing_inputs: list[str]
    recommendation: str
    first_action: str


class GoalDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal: str
    deadline_months: int
    weekly_hours: int
    current_level: str
    analysis_status: AnalysisStatus
    analysis_updated_at: datetime | None = None
    analysis: GoalAnalyzeResponse | None = None


class GoalPlanRequest(BaseModel):
    goal: str = Field(min_length=5, max_length=500)
    deadline_months: int = Field(gt=0, le=120)
    weekly_hours: int = Field(gt=0, le=168)
    current_level: str = Field(min_length=3, max_length=500)
    analysis: GoalAnalyzeResponse | None = None


class GoalPlanResponse(BaseModel):
    current_phase: str
    milestones: list[Milestone]
    next_week_tasks: list[str]


class PlanTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    position: int
    is_done: bool
    completed_at: datetime | None = None


class PlanTaskUpdateRequest(BaseModel):
    is_done: bool


class GoalPlanDetailResponse(BaseModel):
    id: str
    goal_id: str
    current_phase: str
    milestones: list[Milestone]
    tasks: list[PlanTaskResponse]
    created_at: datetime


class GoalPlanListResponse(BaseModel):
    items: list[GoalPlanDetailResponse]
    total: int
    limit: int
    offset: int


class GoalReviewRequest(BaseModel):
    plan_id: str = Field(min_length=1)
    note: str | None = Field(default=None, max_length=1000)


class GoalReviewResult(BaseModel):
    progress_summary: str
    main_risk: str
    next_week_focus: str
    recommended_weekly_hours: int = Field(ge=1, le=168)


class GoalReviewResponse(BaseModel):
    id: str
    goal_id: str
    plan_id: str
    note: str | None = None
    progress_summary: str
    main_risk: str
    next_week_focus: str
    recommended_weekly_hours: int
    created_at: datetime


class GoalReviewListResponse(BaseModel):
    items: list[GoalReviewResponse]
    total: int
    limit: int
    offset: int


class GoalUpdateRequest(BaseModel):
    goal: str | None = Field(default=None, min_length=5, max_length=500)
    deadline_months: int | None = Field(default=None, gt=0, le=120)
    weekly_hours: int | None = Field(default=None, gt=0, le=168)
    current_level: str | None = Field(default=None, min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_update_payload(self) -> "GoalUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")

        return self
