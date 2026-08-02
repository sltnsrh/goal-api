import logging
import re
import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings
from app.core.logging import new_request_id, request_id_var
from app.core.rate_limit import FixedWindowRateLimiter
from app.schemas import ApiErrorCode, ApiErrorDetail

logger = logging.getLogger(__name__)

_AI_ENDPOINT_PATH = re.compile(r"^/goals/[^/]+/(?:analyze|plan|reviews)$")
ai_rate_limiter = FixedWindowRateLimiter(
    max_requests=settings.ai_rate_limit_requests,
    window_seconds=settings.ai_rate_limit_window_seconds,
    max_clients=settings.ai_rate_limit_max_clients,
)


class AiRateLimitMiddleware(BaseHTTPMiddleware):
    """Limit billable AI requests per client IP for this application instance."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Reject AI requests that exceed the configured fixed-window limit."""
        if request.method != "POST" or not _AI_ENDPOINT_PATH.fullmatch(request.url.path):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        retry_after = ai_rate_limiter.check(client_ip)
        if retry_after is None:
            return await call_next(request)

        detail = ApiErrorDetail(
            code=ApiErrorCode.rate_limit_exceeded,
            message="Too many AI requests",
        ).model_dump(mode="json")
        return JSONResponse(
            status_code=429,
            content={"detail": detail},
            headers={"Retry-After": str(retry_after)},
        )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for logging HTTP requests with structured JSON output.

    Sets request_id in the ContextVar and in request.state (read by the
    global exception handler in app.main), times the request, logs duration
    and status code, and adds an X-Request-Id header to the response.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Process request, log it, and return response."""
        req_id = new_request_id()
        token = request_id_var.set(req_id)
        request.state.request_id = req_id

        start_time = time.perf_counter()

        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.info(
                    "http_request",
                    extra={
                        "event": "http_request",
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": 500,
                        "duration_ms": round(duration_ms, 2),
                        "error_type": type(exc).__name__,
                    },
                )
                raise

            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.info(
                "http_request",
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round(duration_ms, 2),
                },
            )
            response.headers["X-Request-Id"] = req_id
            return response
        finally:
            request_id_var.reset(token)
