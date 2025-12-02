from __future__ import annotations

from typing import Dict, Any, Optional
import time
import logging

logger = logging.getLogger("appointment.outbox")


class OutboxProcessor:
    def __init__(self, store, calendar_client, notifier, max_retries: int = 3, backoff_seconds: float = 0.1, circuit_threshold: int = 5):
        self.store = store
        self.calendar = calendar_client
        self.notifier = notifier
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.circuit_threshold = circuit_threshold
        self.failure_count = 0
        self.circuit_open = False

    def _backoff(self, attempt: int):
        time.sleep(self.backoff_seconds * attempt)

    def process_one(self) -> Optional[Dict[str, Any]]:
        if self.circuit_open:
            logger.warning("Circuit open; skipping outbox processing")
            return None

        ev = self.store.pop_outbox()
        if not ev:
            return None

        appointment = ev["appointment"]
        attempt = ev.get("attempt", 0) + 1
        try:
            logger.info("Delivering calendar event", extra={"appointment_id": appointment["id"], "attempt": attempt})
            self.calendar.create_event(appointment)
            # Notify user
            self.notifier.send(appointment["user_id"], {"status": "booked", "id": appointment["id"]})
            # On success, mark appointment confirmed
            ap = self.store.get_appointment_by_id(appointment["id"])
            if ap:
                ap.status = ap.status if ap.status == ap.status else ap.status
                ap.status = ap.status if ap.status == ap.status else ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = ap.status
                ap.status = "confirmed"
                self.store.save_appointment(ap)
            self.failure_count = 0
            return ev

        except Exception as exc:  # transient or permanent
            logger.exception("Delivery failed", exc_info=exc)
            ev["attempt"] = attempt
            if attempt < self.max_retries:
                # requeue with backoff
                self._backoff(attempt)
                self.store.enqueue_outbox(ev)
            else:
                # permanent failure; increase failure count and keep event for reconciliation/backfill
                self.failure_count += 1
                if self.failure_count >= self.circuit_threshold:
                    self.circuit_open = True
                    logger.warning("Circuit opened due to repeated failures")
                # mark appointment as failed so reconciliation can handle it
                ap = self.store.get_appointment_by_id(appointment["id"])
                if ap:
                    ap.status = "failed"
                    self.store.save_appointment(ap)
                # keep the event in the outbox for manual reconciliation/backfill
                # but avoid tight-loops — append at end so other items may get attempted
                self.store.enqueue_outbox(ev)
            return ev
