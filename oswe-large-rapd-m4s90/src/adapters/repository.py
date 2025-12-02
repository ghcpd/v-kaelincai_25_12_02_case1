from __future__ import annotations

from typing import Dict, Optional

from domain.models import Appointment


class InMemoryAppointmentRepository:
    def __init__(self):
        self._store: Dict[str, Appointment] = {}

    def save(self, appt: Appointment):
        self._store[appt.appointment_id] = appt
        return appt

    def get(self, appointment_id: str) -> Optional[Appointment]:
        return self._store.get(appointment_id)

    def all(self):
        return list(self._store.values())

    def clear(self):
        self._store.clear()
