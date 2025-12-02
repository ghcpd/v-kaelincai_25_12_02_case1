from __future__ import annotations

import uuid
import logging
from typing import Dict, Optional

from .model import Appointment, AppointmentStatus

logger = logging.getLogger("appointment.service")


class BookingService:
    def __init__(self, store, outbox_processor):
        self.store = store
        self.outbox = outbox_processor

    def _new_id(self) -> str:
        return str(uuid.uuid4())

    def book(self, request_id: str, user_id: str, slot: str) -> Appointment:
        # Idempotency check
        existing = self.store.get_appointment_by_request(request_id)
        if existing:
            logger.info("Idempotent request, returning existing appointment", extra={"request_id": request_id, "appointment_id": existing.id})
            return existing

        appointment_id = self._new_id()
        ap = Appointment(id=appointment_id, user_id=user_id, slot=slot, status=AppointmentStatus.PENDING, request_id=request_id)
        self.store.save_appointment(ap)

        # Add to outbox for delivery to external systems
        self.store.enqueue_outbox({"type": "calendar.create", "appointment": {"id": ap.id, "user_id": ap.user_id, "slot": ap.slot}, "attempt": 0})

        # Optionally try immediate deliver
        self.outbox.process_one()

        # Return current state (could be pending or confirmed)
        return self.store.get_appointment_by_id(ap.id)
