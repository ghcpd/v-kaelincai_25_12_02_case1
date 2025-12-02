from __future__ import annotations

import time
from typing import Optional


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_time: float = 5.0):
        self.failure_threshold = failure_threshold
        self.recovery_time = recovery_time
        self.state = "closed"  # closed, open, half-open
        self.failures = 0
        self.opened_at: Optional[float] = None

    def allow(self) -> bool:
        if self.state == "open":
            assert self.opened_at is not None
            if time.monotonic() - self.opened_at >= self.recovery_time:
                self.state = "half-open"
                return True
            return False
        return True

    def record_success(self):
        self.failures = 0
        self.state = "closed"
        self.opened_at = None

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = time.monotonic()
