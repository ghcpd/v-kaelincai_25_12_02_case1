from __future__ import annotations

from typing import Any, Dict

from domain.models import Appointment, AppointmentStatus
from domain.events import (
    EVENT_APPOINTMENT_CREATED,
    EVENT_APPOINTMENT_CONFIRMED,
    EVENT_APPOINTMENT_FAILED,
    EVENT_APPOINTMENT_CANCELED,
    EVENT_COMPENSATION_TRIGGERED,
    EVENT_RETRY,
    EVENT_CIRCUIT_OPENED,
    make_event,
)
from domain.state_machine import transition
from services.idempotency import IdempotencyStore
from services.retry import RetryPolicy
from services.circuit_breaker import CircuitBreaker
from services.outbox import Outbox
from services.saga import SagaOrchestrator


class RetryableError(Exception):
    pass


class PermanentError(Exception):
    pass


class AppointmentService:
    def __init__(
        self,
        repository,
        external_client,
        idempotency_store: IdempotencyStore,
        circuit_breaker: CircuitBreaker,
        retry_policy: RetryPolicy,
        outbox: Outbox,
        logger,
    ):
        self.repo = repository
        self.external = external_client
        self.idempotency_store = idempotency_store
        self.circuit_breaker = circuit_breaker
        self.retry_policy = retry_policy
        self.outbox = outbox
        self.log = logger
        self.metrics: Dict[str, int] = {"success": 0, "failure": 0, "retries": 0, "breaker_open": 0}

    def create(self, req: Dict[str, Any]) -> Dict[str, Any]:
        idem_key = req["idempotency_key"]
        cached = self.idempotency_store.get(idem_key)
        if cached:
            self.log("idempotency.hit", **cached)
            return cached

        if not self.circuit_breaker.allow():
            self.metrics["breaker_open"] += 1
            record = {"status": "failed", "reason": "circuit_open", "idempotency_key": idem_key}
            self.log("circuit.open", **record)
            self.outbox.append(make_event(EVENT_CIRCUIT_OPENED, Appointment(**req), record))
            return record

        appt = Appointment(
            appointment_id=req["appointment_id"],
            request_id=req["request_id"],
            idempotency_key=idem_key,
            user_id=req["user_id"],
            resource_id=req["resource_id"],
            start_time=req["start_time"],
            end_time=req["end_time"],
        )
        self.repo.save(appt)
        self.outbox.append(make_event(EVENT_APPOINTMENT_CREATED, appt, {}))
        self.log("appointment.created", appointment_id=appt.appointment_id, request_id=appt.request_id)

        def reserve():
            transition(appt, AppointmentStatus.PENDING, reason="reserve")
            self.repo.save(appt)

        def confirm():
            response = self.external.create(req)
            status = response.get("status")
            if status in {"confirmed", "success", "immediate"}:
                appt.external_id = response.get("external_id")
                transition(appt, AppointmentStatus.CONFIRMED, reason=status)
                self.repo.save(appt)
                self.outbox.append(make_event(EVENT_APPOINTMENT_CONFIRMED, appt, {"external_id": appt.external_id}))
                self.circuit_breaker.record_success()
                return appt
            if status in {"pending", "delayed"}:
                transition(appt, AppointmentStatus.PENDING, reason=status)
                self.repo.save(appt)
                self.circuit_breaker.record_success()
                return appt
            if status == "error":
                if response.get("retryable", False):
                    self.metrics["retries"] += 1
                    self.outbox.append(make_event(EVENT_RETRY, appt, {"attempt": response.get("attempt")}))
                    raise RetryableError("retryable error")
                raise PermanentError(response.get("reason", "permanent error"))
            raise PermanentError(f"unknown status {status}")

        def compensate():
            if appt.status != AppointmentStatus.CONFIRMED:
                transition(appt, AppointmentStatus.CANCELED, reason="compensation")
                self.repo.save(appt)
                self.outbox.append(make_event(EVENT_APPOINTMENT_CANCELED, appt, {}))
                self.log("compensation.triggered", appointment_id=appt.appointment_id)

        saga = SagaOrchestrator(reserve=reserve, confirm=lambda: self.retry_policy.run(confirm), compensate=compensate)

        try:
            saga.run()
            self.metrics["success"] += 1
            result = {
                "status": appt.status,
                "appointment_id": appt.appointment_id,
                "external_id": appt.external_id,
                "version": appt.version,
                "idempotency_key": idem_key,
            }
            self.idempotency_store.set(idem_key, result)
            return result
        except RetryableError as exc:
            # Exhausted retries
            if appt.status not in (AppointmentStatus.FAILED, AppointmentStatus.CANCELED):
                transition(appt, AppointmentStatus.FAILED, reason="retries_exhausted")
                self.repo.save(appt)
            self.outbox.append(make_event(EVENT_APPOINTMENT_FAILED, appt, {"reason": str(exc)}))
            self.metrics["failure"] += 1
            self.circuit_breaker.record_failure()
            result = {"status": appt.status, "appointment_id": appt.appointment_id, "reason": str(exc)}
            self.idempotency_store.set(idem_key, result)
            return result
        except PermanentError as exc:
            if appt.status not in (AppointmentStatus.FAILED, AppointmentStatus.CANCELED):
                transition(appt, AppointmentStatus.FAILED, reason="permanent_error")
                self.repo.save(appt)
            self.outbox.append(make_event(EVENT_APPOINTMENT_FAILED, appt, {"reason": str(exc)}))
            self.metrics["failure"] += 1
            self.circuit_breaker.record_failure()
            result = {"status": appt.status, "appointment_id": appt.appointment_id, "reason": str(exc)}
            self.idempotency_store.set(idem_key, result)
            return result
        except Exception as exc:
            if appt.status not in (AppointmentStatus.FAILED, AppointmentStatus.CANCELED):
                transition(appt, AppointmentStatus.FAILED, reason="unknown_error")
                self.repo.save(appt)
            self.outbox.append(make_event(EVENT_APPOINTMENT_FAILED, appt, {"reason": str(exc)}))
            self.metrics["failure"] += 1
            self.circuit_breaker.record_failure()
            result = {"status": appt.status, "appointment_id": appt.appointment_id, "reason": str(exc)}
            self.idempotency_store.set(idem_key, result)
            return result
