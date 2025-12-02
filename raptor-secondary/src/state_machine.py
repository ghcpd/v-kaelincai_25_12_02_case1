from __future__ import annotations

from enum import Enum
from typing import List, Tuple


class AppointmentState(str, Enum):
    INIT = "init"
    IN_PROGRESS = "in_progress"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"


class InvalidTransition(Exception):
    pass


_ALLOWED_TRANSITIONS = {
    AppointmentState.INIT: {AppointmentState.IN_PROGRESS, AppointmentState.FAILED},
    AppointmentState.IN_PROGRESS: {AppointmentState.CONFIRMED, AppointmentState.FAILED, AppointmentState.COMPENSATING},
    AppointmentState.CONFIRMED: set(),
    AppointmentState.FAILED: {AppointmentState.COMPENSATING, AppointmentState.FAILED},
    AppointmentState.COMPENSATING: {AppointmentState.COMPENSATED, AppointmentState.FAILED},
    AppointmentState.COMPENSATED: set(),
}


class AppointmentLifecycle:
    """Simple lifecycle tracker with validation and history."""

    def __init__(self, initial_state: AppointmentState = AppointmentState.INIT):
        self.state: AppointmentState = initial_state
        self.history: List[Tuple[AppointmentState, str]] = [(initial_state, "created")]

    def transition(self, new_state: AppointmentState, reason: str) -> None:
        if new_state not in _ALLOWED_TRANSITIONS[self.state]:
            raise InvalidTransition(f"Cannot transition from {self.state} to {new_state}")
        self.state = new_state
        self.history.append((new_state, reason))

    def snapshot(self) -> dict:
        return {
            "state": self.state.value,
            "history": [(s.value, r) for s, r in self.history],
        }
