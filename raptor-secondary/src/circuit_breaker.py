from __future__ import annotations

import time
from typing import Callable, Type, Any, Tuple


class CircuitOpenError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 5.0,
        expected_exception: Tuple[Type[BaseException], ...] = (Exception,),
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout_sec = recovery_timeout_sec
        self.expected_exception = expected_exception
        self.failures = 0
        self.state = "closed"  # closed, open, half-open
        self.open_since: float = 0.0

    def _transition_to_open(self):
        self.state = "open"
        self.open_since = time.time()

    def _maybe_half_open(self):
        if self.state == "open" and (time.time() - self.open_since) >= self.recovery_timeout_sec:
            self.state = "half-open"

    def call(self, func: Callable[..., Any], *args, **kwargs) -> Any:
        self._maybe_half_open()
        if self.state == "open":
            raise CircuitOpenError("Circuit is open" )

        try:
            result = func(*args, **kwargs)
        except self.expected_exception:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self._transition_to_open()
            raise
        else:
            # success path
            if self.state == "half-open":
                # reset on first success in half-open
                self.state = "closed"
                self.failures = 0
            return result
