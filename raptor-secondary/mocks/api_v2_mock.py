from __future__ import annotations

import time
from typing import Dict, Any


class MockBookingProvider:
    def __init__(self, mode: str = "immediate", fail_times: int = 0, sleep_sec: float = 0.0):
        self.mode = mode
        self.fail_times = fail_times
        self._calls = 0
        self.sleep_sec = sleep_sec

    def create_appointment(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._calls += 1
        if self.sleep_sec:
            time.sleep(self.sleep_sec)

        if self.mode == "immediate":
            return {"appointment_id": f"appt-{self._calls}"}
        if self.mode == "pending_then_success":
            if self._calls == 1:
                raise RuntimeError("pending")
            return {"appointment_id": f"appt-{self._calls}"}
        if self.mode == "transient_fail_then_success":
            if self._calls <= self.fail_times:
                raise RuntimeError("transient_error")
            return {"appointment_id": f"appt-{self._calls}"}
        if self.mode == "timeout":
            # Simulate long processing; sleep handled above based on sleep_sec
            return {"appointment_id": f"appt-{self._calls}"}
        if self.mode == "permanent_fail":
            raise RuntimeError("permanent_fail")
        raise ValueError(f"Unknown mode {self.mode}")

    def compensate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"compensated": True, "slot_id": payload.get("slot_id")}

    @property
    def calls(self) -> int:
        return self._calls
