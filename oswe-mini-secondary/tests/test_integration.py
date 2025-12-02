import json
import logging
import time

from appointment_service.storage import InMemoryStore
from appointment_service.outbox import OutboxProcessor
from appointment_service.external import MockCalendarAPI, MockNotifier
from appointment_service.service import BookingService


logging.basicConfig(level=logging.INFO)


def drain_outbox(processor: OutboxProcessor, limit: int = 50):
    """Process outbox entries until empty or limit reached"""
    i = 0
    while i < limit:
        ev = processor.process_one()
        if ev is None:
            return
        i += 1


def load_test_cases():
    with open("data/test_data.json", "r", encoding="utf-8") as f:
        return json.load(f)


def test_happy_path(tmp_path):
    cases = load_test_cases()
    conf = [c for c in cases if c["case"] == "happy"][0]

    store = InMemoryStore()
    calendar = MockCalendarAPI(mode=conf["calendar_mode"])  # succeed
    notifier = MockNotifier()
    processor = OutboxProcessor(store, calendar, notifier)
    svc = BookingService(store, processor)

    ap = svc.book(conf["request_id"], conf["user_id"], conf["slot"])
    # process any queued events
    drain_outbox(processor)

    # Expect appointment confirmed
    ap2 = store.get_appointment_by_id(ap.id)
    assert ap2 is not None
    assert ap2.status == "confirmed"


def test_retry_then_succeed():
    cases = load_test_cases()
    conf = [c for c in cases if c["case"] == "retry_once"][0]

    store = InMemoryStore()
    calendar = MockCalendarAPI(mode=conf["calendar_mode"], fail_times=conf.get("fail_times", 1))
    notifier = MockNotifier()
    processor = OutboxProcessor(store, calendar, notifier, backoff_seconds=0.01)
    svc = BookingService(store, processor)

    ap = svc.book(conf["request_id"], conf["user_id"], conf["slot"])
    # drain until success
    drain_outbox(processor)

    ap2 = store.get_appointment_by_id(ap.id)
    assert ap2 is not None
    assert ap2.status == "confirmed"


def test_idempotency():
    cases = load_test_cases()
    conf = [c for c in cases if c["case"] == "idempotent"][0]

    store = InMemoryStore()
    calendar = MockCalendarAPI(mode=conf["calendar_mode"])
    notifier = MockNotifier()
    processor = OutboxProcessor(store, calendar, notifier)
    svc = BookingService(store, processor)

    first = svc.book(conf["request_id"], conf["user_id"], conf["slot"])
    # Call again with same request id
    second = svc.book(conf["request_id"], conf["user_id"], conf["slot"])

    assert first.id == second.id


def test_circuit_breaker_opens_on_repeated_failures():
    cases = load_test_cases()
    conf = [c for c in cases if c["case"] == "permanent_fail"][0]

    store = InMemoryStore()
    calendar = MockCalendarAPI(mode=conf["calendar_mode"])  # fail_always
    notifier = MockNotifier()
    # circuit_threshold=1 so one persistent failure opens the circuit
    processor = OutboxProcessor(store, calendar, notifier, max_retries=1, backoff_seconds=0.0, circuit_threshold=1)
    svc = BookingService(store, processor)

    ap = svc.book(conf["request_id"], conf["user_id"], conf["slot"])
    # Process events - will attempt and leave appointment failed and open circuit
    drain_outbox(processor)

    ap2 = store.get_appointment_by_id(ap.id)
    assert ap2 is not None
    assert ap2.status == "failed"
    # Ensure circuit is open
    assert processor.circuit_open is True


def test_timeout_then_reconcile():
    cases = load_test_cases()
    conf = [c for c in cases if c["case"] == "timeout_then_reconcile"][0]

    store = InMemoryStore()
    # initial processor will timeout (fail) so event remains failed/possibly requeued
    calendar_timeout = MockCalendarAPI(mode=conf["calendar_mode"], timeout_seconds=conf.get("timeout_seconds", 0.2))
    notifier = MockNotifier()
    # ensure circuit breaker doesn't open while we simulate timeouts; allow reconciliation
    processor = OutboxProcessor(store, calendar_timeout, notifier, max_retries=1, backoff_seconds=0.01, circuit_threshold=100)
    svc = BookingService(store, processor)

    ap = svc.book(conf["request_id"], conf["user_id"], conf["slot"])
    # process a first attempt (will block and fail)
    drain_outbox(processor, limit=2)

    ap_mid = store.get_appointment_by_id(ap.id)
    # appointment likely failed after attempts
    assert ap_mid is not None

    # Now simulate reconciliation / backfill: set a healthy calendar and process outbox until success
    calendar_ok = MockCalendarAPI(mode="succeed")
    processor.calendar = calendar_ok
    # retry processing outbox until empty
    drain_outbox(processor)

    ap_final = store.get_appointment_by_id(ap.id)
    # After reconciliation we expect it to be confirmed
    assert ap_final is not None
    assert ap_final.status == "confirmed"
