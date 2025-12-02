from __future__ import annotations

from typing import Dict, List, Optional
from .model import Appointment


class InMemoryStore:
    def __init__(self):
        self.appointments: Dict[str, Appointment] = {}
        # maps request_id -> appointment_id for idempotency
        self.requests: Dict[str, str] = {}
        self.outbox: List[Dict] = []

    def save_appointment(self, appointment: Appointment):
        self.appointments[appointment.id] = appointment
        if appointment.request_id:
            self.requests[appointment.request_id] = appointment.id

    def get_appointment_by_id(self, appointment_id: str) -> Optional[Appointment]:
        return self.appointments.get(appointment_id)

    def get_appointment_by_request(self, request_id: str) -> Optional[Appointment]:
        appointment_id = self.requests.get(request_id)
        if appointment_id:
            return self.appointments.get(appointment_id)
        return None

    def enqueue_outbox(self, event: Dict):
        self.outbox.append(event)

    def pop_outbox(self) -> Optional[Dict]:
        if not self.outbox:
            return None
        return self.outbox.pop(0)

    def list_outbox(self) -> List[Dict]:
        return list(self.outbox)
