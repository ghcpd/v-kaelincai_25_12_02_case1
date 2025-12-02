import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "src"))

from adapters.repository import InMemoryAppointmentRepository
from adapters.mock_calendar_client import MockCalendarClient
from services.idempotency import IdempotencyStore
from services.retry import RetryPolicy
from services.circuit_breaker import CircuitBreaker
from services.outbox import Outbox
from services.logging import get_logger
from services.appointment_service import AppointmentService, RetryableError


def load_cases():
    with (ROOT / "data" / "test_data.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def make_service(scenario: str, failure_threshold: int = 3, retry_exceptions=(Exception,), client=None):
    repo = InMemoryAppointmentRepository()
    idem = IdempotencyStore()
    cb = CircuitBreaker(failure_threshold=failure_threshold, recovery_time=0.1)
    retry = RetryPolicy(max_attempts=2, initial_delay=0.01, backoff_factor=1.5, retry_exceptions=retry_exceptions)
    outbox = Outbox()
    logger = get_logger(str(ROOT / "logs" / "log_post.txt"))
    client = client or MockCalendarClient(scenario=scenario)
    svc = AppointmentService(
        repository=repo,
        external_client=client,
        idempotency_store=idem,
        circuit_breaker=cb,
        retry_policy=retry,
        outbox=outbox,
        logger=logger,
    )
    return svc, repo, outbox, cb


cases = load_cases()


def base_request(case):
    return {
        "appointment_id": case["appointment_id"],
        "request_id": case.get("request_id", f"req-{case['appointment_id']}"),
        "idempotency_key": case["idempotency_key"],
        "user_id": case.get("user_id", "user-123"),
        "resource_id": case.get("resource_id", "res-456"),
        "start_time": case.get("start_time", "2025-12-02T10:00:00Z"),
        "end_time": case.get("end_time", "2025-12-02T10:30:00Z"),
    }


def test_happy_path_immediate():
    case = next(c for c in cases if c["name"] == "happy_path_immediate")
    svc, repo, outbox, cb = make_service(case["scenario"])
    result = svc.create(base_request(case))
    assert result["status"] == "confirmed"
    assert repo.get(case["appointment_id"]).status.value == "confirmed"


def test_idempotent_replay():
    case = next(c for c in cases if c["name"] == "idempotent_replay")
    svc, repo, outbox, cb = make_service(case["scenario"])
    req = base_request(case)
    first = svc.create(req)
    second = svc.create(req)
    assert first == second
    # Outbox should have only creation + confirmed events once
    names = [e.name for e in outbox.events]
    assert names.count("appointment.confirmed") == 1


def test_retry_then_success():
    case = next(c for c in cases if c["name"] == "retry_then_success")
    svc, repo, outbox, cb = make_service(case["scenario"])
    req = base_request(case)
    result = svc.create(req)
    assert result["status"] == "confirmed"
    assert svc.metrics["retries"] >= 1


def test_circuit_breaker_opens():
    case = next(c for c in cases if c["name"] == "circuit_breaker")
    failing_client = MockCalendarClient(script=[{"status": "error", "retryable": False, "reason": "fatal"} for _ in range(5)])
    svc, repo, outbox, cb = make_service(case["scenario"], failure_threshold=2, client=failing_client)
    req = base_request(case)
    req2 = {**req, "idempotency_key": req["idempotency_key"] + "-2", "appointment_id": req["appointment_id"] + "-2"}
    req3 = {**req, "idempotency_key": req["idempotency_key"] + "-3", "appointment_id": req["appointment_id"] + "-3"}
    # First two attempts fail and open circuit
    svc.create(req)
    svc.create(req2)
    # Third attempt should be blocked by circuit breaker
    blocked = svc.create(req3)
    assert blocked["reason"] == "circuit_open"
    assert cb.state == "open"
    assert svc.metrics["breaker_open"] >= 1


def test_compensation_triggers():
    case = next(c for c in cases if c["name"] == "compensation")
    failing_client = MockCalendarClient(script=[{"status": "error", "retryable": False, "reason": "fatal"}])
    svc, repo, outbox, cb = make_service(case["scenario"], retry_exceptions=(RetryableError,), client=failing_client)
    req = base_request(case)
    result = svc.create(req)
    # Expect failure with compensation event present
    assert result["status"] == "canceled"
    names = [e.name for e in outbox.events]
    assert "appointment.canceled" in names


def test_audit_reconciliation():
    case = next(c for c in cases if c["name"] == "audit_reconciliation")
    svc, repo, outbox, cb = make_service(case["scenario"])
    req = base_request(case)
    result = svc.create(req)
    assert result["status"] == "confirmed"
    # Reconcile outbox events with repo state
    appts = {a.appointment_id: a for a in repo.all()}
    for event in outbox.events:
        assert event.appointment_id in appts
    # Ensure outbox has at least creation and confirmation
    names = [e.name for e in outbox.events]
    assert "appointment.created" in names
    assert "appointment.confirmed" in names
