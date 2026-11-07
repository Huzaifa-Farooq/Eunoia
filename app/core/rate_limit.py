import threading
import time
from collections import defaultdict

from fastapi import HTTPException, Request


class FailedAttemptLimiter:
    """
    Blocks a client after too many failed attempts within a time window.
    Kept in memory: it resets when the server restarts and is not shared between worker processes.
    """

    def __init__(self, max_failures: int, window_seconds: int):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        recent = [t for t in self._failures[key] if now - t < self.window_seconds]
        self._failures[key] = recent
        return recent

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key, time.monotonic())) >= self.max_failures:
                raise HTTPException(status_code=429, detail="Too many wrong codes. Please wait 15 minutes and try again.")

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._recent(key, now).append(now)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


# 6-digit codes (patient sign-in and caretaker linking): 10 wrong codes per 15 minutes per IP address.
code_attempt_limiter = FailedAttemptLimiter(max_failures=10, window_seconds=15 * 60)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"
