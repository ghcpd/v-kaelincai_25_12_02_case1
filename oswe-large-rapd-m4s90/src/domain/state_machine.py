from __future__ import annotations

from typing import Optional

from .models import Appointment, AppointmentStatus

# Allowed transitions
ALLOWED = {
    AppointmentStatus.INIT: {AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED, AppointmentStatus.FAILED},
    AppointmentStatus.PENDING: {AppointmentStatus.CONFIRMED, AppointmentStatus.FAILED, AppointmentStatus.CANCELED},
    AppointmentStatus.CONFIRMED: {AppointmentStatus.CANCELED},
    AppointmentStatus.FAILED: set(),
    AppointmentStatus.CANCELED: set(),
}


def can_transition(current: AppointmentStatus, target: AppointmentStatus) -> bool:
    return target in ALLOWED.get(current, set())


def transition(appointment: Appointment, target: AppointmentStatus, reason: Optional[str] = None) -> Appointment:
    if not can_transition(appointment.status, target):
        raise ValueError(f"Invalid transition {appointment.status} -> {target}")
    appointment.status = target
    if reason:
        appointment.metadata.setdefault("transition_reasons", []).append(reason)
    appointment.touch()
    return appointment
