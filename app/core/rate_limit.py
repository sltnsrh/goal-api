import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass


@dataclass
class _RateLimitWindow:
    started_at: float
    request_count: int


class FixedWindowRateLimiter:
    """Track a fixed number of requests per client in a fixed time window."""

    def __init__(self, max_requests: int, window_seconds: float, max_clients: int) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_clients = max_clients
        self._windows: OrderedDict[str, _RateLimitWindow] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, client_key: str) -> int | None:
        """Return retry-after seconds when limited, otherwise record the request."""
        now = time.monotonic()

        with self._lock:
            window = self._windows.get(client_key)
            if window is None:
                if len(self._windows) >= self._max_clients:
                    self._windows.popitem(last=False)
                self._windows[client_key] = _RateLimitWindow(started_at=now, request_count=1)
                return None

            self._windows.move_to_end(client_key)
            if now - window.started_at >= self._window_seconds:
                self._windows[client_key] = _RateLimitWindow(started_at=now, request_count=1)
                return None

            if window.request_count >= self._max_requests:
                remaining_seconds = self._window_seconds - (now - window.started_at)
                return max(1, math.ceil(remaining_seconds))

            window.request_count += 1
            return None

    def reset(self) -> None:
        """Clear all rate-limit state, primarily for isolated tests."""
        with self._lock:
            self._windows.clear()
