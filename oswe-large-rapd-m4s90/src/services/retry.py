from __future__ import annotations

import time
from typing import Callable, Type, Any, Tuple


class RetryPolicy:
    def __init__(self, max_attempts: int = 3, initial_delay: float = 0.05, backoff_factor: float = 2.0, retry_exceptions: Tuple[Type[BaseException], ...] = (Exception,)):
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.backoff_factor = backoff_factor
        self.retry_exceptions = retry_exceptions

    def run(self, fn: Callable, *args, **kwargs) -> Any:
        delay = self.initial_delay
        last_exc = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return fn(*args, **kwargs)
            except self.retry_exceptions as exc:  # type: ignore
                last_exc = exc
                if attempt == self.max_attempts:
                    break
                time.sleep(delay)
                delay *= self.backoff_factor
        if last_exc:
            raise last_exc
