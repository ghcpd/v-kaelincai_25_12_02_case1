from __future__ import annotations

import time
import threading
from queue import Queue
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol, Tuple

from .state_machine import AppointmentLifecycle, AppointmentState
from .circuit_breaker import CircuitBreaker, CircuitOpenError
from .outbox import Outbox
from .logging_utils import log_event
from .routing import Graph, shortest_path


class BookingProvider(Protocol):
    def create_appointment(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ...

    def compensate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ...


@dataclass
class AppointmentRequest:
    customer_name: str
    slot_id: str
    route_start: Optional[str] = None
    route_end: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    def validate(self) -> None:
        if not self.customer_name:
            raise ValueError("customer_name is required")
        if not self.slot_id:
            raise ValueError("slot_id is required")


class AppointmentService:
    def __init__(
        self,
        provider: BookingProvider,
        outbox: Optional[Outbox] = None,
        circuit_breaker: Optional[Tuple[int, float]] = None,
        routing_graph: Optional[Graph] = None,
    ):
        self.provider = provider
        self.outbox = outbox or Outbox()
        if circuit_breaker:
            self.circuit_breaker = CircuitBreaker(failure_threshold=circuit_breaker[0], recovery_timeout_sec=circuit_breaker[1])
        else:
            self.circuit_breaker = CircuitBreaker()
        self.routing_graph = routing_graph
        self._idempotency_cache: Dict[str, Dict[str, Any]] = {}

    def book_appointment(
        self,
        request: AppointmentRequest,
        idempotency_key: str,
        timeout_sec: float = 1.0,
        max_retries: int = 3,
        backoff_base: float = 0.05,
    ) -> Dict[str, Any]:
        request.validate()

        if idempotency_key in self._idempotency_cache:
            cached = self._idempotency_cache[idempotency_key]
            log_event({
                "event": "idempotency_hit",
                "idempotency_key": idempotency_key,
                "request_id": cached.get("request_id"),
                "appointment_id": cached.get("appointment_id"),
            })
            return cached

        lifecycle = AppointmentLifecycle()
        lifecycle.transition(AppointmentState.IN_PROGRESS, "booking_started")
        request_id = f"req-{int(time.time()*1000)}"

        payload = {
            "customer_name": request.customer_name,
            "slot_id": request.slot_id,
            "metadata": request.metadata or {},
        }

        if self.routing_graph and request.route_start and request.route_end:
            path, cost = shortest_path(self.routing_graph, request.route_start, request.route_end)
            payload["route"] = {"path": path, "cost": cost}

        attempt = 0
        last_error: Optional[Exception] = None

        while attempt < max_retries:
            attempt += 1
            try:
                response = self._call_with_timeout(self.provider.create_appointment, payload, timeout_sec)
                lifecycle.transition(AppointmentState.CONFIRMED, "booking_confirmed")
                result = {
                    "request_id": request_id,
                    "appointment_id": response.get("appointment_id"),
                    "state": lifecycle.state.value,
                    "route": payload.get("route"),
                    "attempts": attempt,
                }
                log_event({
                    "event": "booking_confirmed",
                    "request_id": request_id,
                    "appointment_id": result.get("appointment_id"),
                    "attempt": attempt,
                })
                self.outbox.enqueue({"type": "appointment.confirmed", "payload": result})
                self._idempotency_cache[idempotency_key] = result
                return result
            except CircuitOpenError:
                lifecycle.transition(AppointmentState.FAILED, "circuit_open")
                last_error = CircuitOpenError("Circuit open")
                break
            except Exception as exc:
                last_error = exc
                log_event({
                    "event": "booking_attempt_failed",
                    "request_id": request_id,
                    "attempt": attempt,
                    "error": type(exc).__name__,
                })
                # exponential backoff
                time.sleep(backoff_base * (2 ** (attempt - 1)))
                continue

        # exhausted retries
        try:
            lifecycle.transition(AppointmentState.COMPENSATING, "starting_compensation")
            comp_resp = self.provider.compensate(payload)
            lifecycle.transition(AppointmentState.COMPENSATED, "compensation_complete")
            result = {
                "request_id": request_id,
                "state": lifecycle.state.value,
                "compensation": comp_resp,
            }
            self.outbox.enqueue({"type": "appointment.compensated", "payload": result})
            self._idempotency_cache[idempotency_key] = result
            return result
        except Exception:
            lifecycle.transition(AppointmentState.FAILED, "compensation_failed")
            fail_result = {
                "request_id": request_id,
                "state": lifecycle.state.value,
                "error": str(last_error) if last_error else "unknown",
            }
            self._idempotency_cache[idempotency_key] = fail_result
            return fail_result

    def _call_with_timeout(self, fn, payload, timeout_sec):
        q: Queue = Queue()

        def target():
            try:
                res = self.circuit_breaker.call(fn, payload)
                q.put(("ok", res))
            except Exception as exc:
                q.put(("err", exc))

        t = threading.Thread(target=target)
        t.daemon = True
        t.start()
        t.join(timeout=timeout_sec)
        if t.is_alive():
            # Timeout
            raise TimeoutError(f"Operation timed out after {timeout_sec}s")
        status, value = q.get()
        if status == "err":
            raise value
        return value
