from __future__ import annotations

from typing import Any, Dict, Optional
import time


class MockCalendarAPI:
    """A mock calendar API client with controllable behavior.

    Modes:
    - succeed: always returns success
    - fail_n_then_succeed: will fail N times then succeed
    - fail_always: always fail
    - timeout: simulate slow responses
    """

    def __init__(self, mode: str = "succeed", fail_times: int = 0, timeout_seconds: float = 0.0):
        self.mode = mode
        self.fail_times = fail_times
        self._calls = 0
        self.timeout_seconds = timeout_seconds

    def create_event(self, appointment: Dict[str, Any]) -> Dict[str, Any]:
        self._calls += 1
        if self.timeout_seconds > 0:
            # simulate blocking call
            time.sleep(self.timeout_seconds)

        if self.mode == "succeed":
            return {"status": "ok", "calendar_id": f"cal-{appointment['id']}"}

        if self.mode == "fail_n_then_succeed":
            if self._calls <= self.fail_times:
                raise RuntimeError("temporary failure")
            return {"status": "ok", "calendar_id": f"cal-{appointment['id']}"}

        raise RuntimeError("permanent failure")


class MockNotifier:
    def __init__(self, mode: str = "succeed"):
        self.mode = mode
        self.calls = []

    def send(self, user_id: str, payload: Dict[str, Any]):
        self.calls.append((user_id, payload))
        if self.mode == "succeed":
            return {"status": "ok"}
        raise RuntimeError("notify failed")
