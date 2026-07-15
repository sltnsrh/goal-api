from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from app.core.config import settings
from app.core.logging import configure_logging
from app.core.middleware import RequestLoggingMiddleware
from app.db.database import init_db
from app.routers.goals import router as goals_router

configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Goal OS API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestLoggingMiddleware)
app.include_router(goals_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
    """Return a 500 response that still carries the request's correlation ID.

    RequestLoggingMiddleware already logs the exception; this handler exists
    only so X-Request-Id is present even on an unhandled application error,
    not just on normal responses.
    """
    response = PlainTextResponse("Internal Server Error", status_code=500)
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers["X-Request-Id"] = request_id
    return response


@app.get("/health")
def health() -> dict[str, str]:
    """Check API health status.

    Returns:
        Dictionary with status key indicating service is operational.
    """
    return {"status": "ok"}
