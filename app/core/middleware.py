import logging
import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import new_request_id, request_id_var

logger = logging.getLogger(__name__)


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
