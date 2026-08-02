from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.repositories import health_repository
from app.schemas import ApiErrorCode, ApiErrorDetail, ApiErrorResponse

router = APIRouter(tags=["health"])


@router.get("/health/live")
def health_live() -> dict[str, str]:
    """Report that the API process is running."""
    return {"status": "ok"}


@router.get(
    "/health/ready",
    responses={503: {"model": ApiErrorResponse, "description": "Database is unavailable"}},
)
def health_ready(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Report whether the API can serve database-backed requests."""
    try:
        health_repository.ping(db)
    except (OSError, SQLAlchemyError) as exc:
        # OSError covers raw driver connection failures that may bypass SQLAlchemy wrapping.
        detail = ApiErrorDetail(
            code=ApiErrorCode.database_unavailable,
            message="Database is unavailable",
        ).model_dump(mode="json")
        raise HTTPException(status_code=503, detail=detail) from exc

    return {"status": "ok"}
