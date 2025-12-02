import json
import time
import sys
from pathlib import Path

# ensure src is on path when running from scripts/
HERE = Path(__file__).resolve().parents[1]
SRC = str(HERE / "src")
sys.path.insert(0, SRC)

from appointment_service.storage import InMemoryStore
from appointment_service.outbox import OutboxProcessor
from appointment_service.external import MockCalendarAPI, MockNotifier
from appointment_service.service import BookingService


def run_case(conf):
    store = InMemoryStore()
    mode = conf.get("calendar_mode", "succeed")
    fail_times = conf.get("fail_times", 0)
    timeout_seconds = conf.get("timeout_seconds", 0.0)

    cal = MockCalendarAPI(mode=mode, fail_times=fail_times, timeout_seconds=timeout_seconds)
    notifier = MockNotifier()
    # Keep circuit threshold high so reconciliation remains possible here
    processor = OutboxProcessor(store, cal, notifier, max_retries=3, backoff_seconds=0.01, circuit_threshold=100)
    svc = BookingService(store, processor)

    start = time.time()
    ap = svc.book(conf["request_id"], conf["user_id"], conf["slot"])

    # keep processing until outbox empty or small limit
    attempts = 0
    while attempts < 20:
        ev = processor.process_one()
        if not ev:
            break
        attempts += 1

    final = store.get_appointment_by_id(ap.id)

    # Idempotency check (call again)
    ap2 = svc.book(conf["request_id"], conf["user_id"], conf["slot"])

    return {
        "case": conf["case"],
        "request_id": conf["request_id"],
        "initial_status": ap.status.value if hasattr(ap.status, 'value') else str(ap.status),
        "final_status": final.status,
        "attempts": attempts,
        "idempotent_ok": ap.id == ap2.id,
        "duration_seconds": time.time() - start,
    }


def main():
    data = json.load(open(Path(__file__).parent.parent / "data" / "test_data.json", "r"))
    results = []
    for conf in data:
        out = run_case(conf)
        results.append(out)

    out_dir = Path(__file__).parent.parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results_post.json").write_text(json.dumps(results, indent=2))

    # aggregate metrics
    succ = sum(1 for r in results if r["final_status"] == "confirmed")
    total = len(results)
    aggregated = {
        "total_cases": total,
        "success": succ,
        "success_rate": succ / total if total else 0.0,
        "results": results,
    }
    (out_dir / "aggregated_metrics.json").write_text(json.dumps(aggregated, indent=2))
    print("Wrote results to results/results_post.json and results/aggregated_metrics.json")


if __name__ == "__main__":
    main()
