from __future__ import annotations

from typing import Dict, Any

from .models import Appointment, Event

EVENT_APPOINTMENT_CREATED = "appointment.created"
EVENT_APPOINTMENT_CONFIRMED = "appointment.confirmed"
EVENT_APPOINTMENT_FAILED = "appointment.failed"
EVENT_APPOINTMENT_CANCELED = "appointment.canceled"
EVENT_COMPENSATION_TRIGGERED = "compensation.triggered"
EVENT_RETRY = "retry.scheduled"
EVENT_CIRCUIT_OPENED = "circuit.opened"
EVENT_CIRCUIT_CLOSED = "circuit.closed"


def make_event(name: str, appt: Appointment, extra: Dict[str, Any]) -> Event:
    payload = {"status": appt.status, "appointment_id": appt.appointment_id, **extra}
    return Event(name=name, appointment_id=appt.appointment_id, request_id=appt.request_id, payload=payload)
