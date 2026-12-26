"""A simple in-memory limit on failed logins, per client address and username.

It lives in process memory, so a restart clears it. That is acceptable for Phase 1, where the
API runs as a single process; Phase 2 can move it to a shared store if it scales out.
"""

import threading
import time
from collections import deque
from collections.abc import Callable


class LoginLimiter:
    def __init__(
        self,
        max_failures: int,
        window_seconds: float,
        lockout_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self.lockout = lockout_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def key(client: str, username: str) -> str:
        return f"{client}|{username.strip().lower()}"

    def retry_after(self, key: str) -> int:
        """Seconds until the key may try again; 0 when it is not locked out."""
        with self._lock:
            until = self._locked_until.get(key, 0)
            remaining = until - self._clock()
            if remaining <= 0:
                self._locked_until.pop(key, None)
                return 0
            return int(remaining) + 1

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            failures = self._failures.setdefault(key, deque())
            failures.append(now)
            while failures and failures[0] <= now - self.window:
                failures.popleft()
            if len(failures) >= self.max_failures:
                self._locked_until[key] = now + self.lockout
                failures.clear()

    def record_success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()
