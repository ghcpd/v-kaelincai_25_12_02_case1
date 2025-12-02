import json
import os
import time
import logging
from pathlib import Path

import pytest

from src.routing import Graph, shortest_path
from src.service import AppointmentService, AppointmentRequest
from src.outbox import Outbox
from src.logging_utils import LOG_PATH, reset_logger
from mocks.api_v2_mock import MockBookingProvider

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data"
TEST_DATA = json.loads((DATA_PATH / "test_data.json").read_text())
EXPECTED = json.loads((DATA_PATH / "expected_postchange.json").read_text())
LEGACY_GRAPH_PATH = Path(__file__).resolve().parents[2] / "issue_project" / "data" / "graph_negative_weight.json"


@pytest.fixture(autouse=True)
def clear_logs(tmp_path):
    reset_logger()
    if LOG_PATH.exists():
        try:
            LOG_PATH.unlink()
        except PermissionError:
            LOG_PATH.write_text("")
    yield


@pytest.fixture(scope="module")
def routing_graph():
    return Graph.from_json_file(str(LEGACY_GRAPH_PATH))


def _make_service(provider_mode: str, fail_times: int = 0, sleep_sec: float = 0.0, routing_graph=None):
    provider = MockBookingProvider(mode=provider_mode, fail_times=fail_times, sleep_sec=sleep_sec)
    return AppointmentService(provider=provider, outbox=Outbox(), routing_graph=routing_graph), provider


def test_healthy_immediate(routing_graph):
    svc, provider = _make_service("immediate", routing_graph=routing_graph)
    case = next(c for c in TEST_DATA if c["id"] == "healthy_immediate")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    resp = svc.book_appointment(req, idempotency_key=case["idempotency_key"])

    exp = EXPECTED[case["id"]]
    assert resp["state"] == exp["state"]
    assert resp["attempts"] == exp["attempts"]
    assert resp["route"]["path"] == exp["route"]["path"]
    assert resp["route"]["cost"] == pytest.approx(exp["route"]["cost"])
    assert provider.calls == 1


def test_pending_then_success(routing_graph):
    svc, provider = _make_service("pending_then_success", routing_graph=routing_graph)
    case = next(c for c in TEST_DATA if c["id"] == "pending_then_success")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    resp = svc.book_appointment(req, idempotency_key=case["idempotency_key"], backoff_base=0.01)
    exp = EXPECTED[case["id"]]
    assert resp["state"] == exp["state"]
    assert resp["attempts"] == exp["attempts"]
    assert provider.calls == 2


def test_transient_retry_with_backoff(routing_graph):
    svc, provider = _make_service("transient_fail_then_success", fail_times=2, routing_graph=routing_graph)
    case = next(c for c in TEST_DATA if c["id"] == "transient_retry_with_backoff")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    start = time.time()
    resp = svc.book_appointment(req, idempotency_key=case["idempotency_key"], backoff_base=0.01)
    elapsed = time.time() - start
    exp = EXPECTED[case["id"]]
    assert resp["state"] == exp["state"]
    assert resp["attempts"] == exp["attempts"]
    # backoff: 0.01 + 0.02 ~0.03 (allow some tolerance)
    assert elapsed >= 0.02
    assert provider.calls == 3


def test_circuit_open_on_repeated_failures(routing_graph):
    # set circuit breaker low to show opening
    svc, provider = _make_service("permanent_fail", routing_graph=routing_graph)
    # Override circuit breaker threshold to 2 for faster open
    svc.circuit_breaker.failure_threshold = 2
    case = next(c for c in TEST_DATA if c["id"] == "circuit_open_on_repeated_failures")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    resp = svc.book_appointment(req, idempotency_key=case["idempotency_key"], backoff_base=0.01, max_retries=3)
    assert resp["state"] in {"compensated", "failed"}
    assert provider.calls >= 2
    # Next call should hit idempotency cache
    resp2 = svc.book_appointment(req, idempotency_key=case["idempotency_key"], backoff_base=0.01)
    assert resp2 == resp


def test_negative_weight_routing_uses_bellman_ford(routing_graph):
    case = next(c for c in TEST_DATA if c["id"] == "negative_weight_routing")
    svc, provider = _make_service("immediate", routing_graph=routing_graph)
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    resp = svc.book_appointment(req, idempotency_key=case["idempotency_key"])
    exp_route = EXPECTED[case["id"]]["route"]
    assert resp["route"]["path"] == exp_route["path"]
    assert resp["route"]["cost"] == pytest.approx(exp_route["cost"])


def test_idempotency_cache(routing_graph):
    svc, provider = _make_service("immediate", routing_graph=routing_graph)
    case = next(c for c in TEST_DATA if c["id"] == "healthy_immediate")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    resp1 = svc.book_appointment(req, idempotency_key=case["idempotency_key"])
    resp2 = svc.book_appointment(req, idempotency_key=case["idempotency_key"])
    assert resp1 == resp2
    assert provider.calls == 1


def test_structured_logging_contains_request_id(routing_graph):
    svc, provider = _make_service("immediate", routing_graph=routing_graph)
    case = next(c for c in TEST_DATA if c["id"] == "healthy_immediate")
    req = AppointmentRequest(customer_name=case["customer_name"], slot_id=case["slot_id"], route_start=case["route_start"], route_end=case["route_end"])
    svc.book_appointment(req, idempotency_key="log-test")
    logging.shutdown()
    assert LOG_PATH.exists()
    lines = [ln for ln in LOG_PATH.read_text().splitlines() if ln.strip().startswith('{')]
    events = [json.loads(l) for l in lines]
    assert any("request_id" in e for e in events)
