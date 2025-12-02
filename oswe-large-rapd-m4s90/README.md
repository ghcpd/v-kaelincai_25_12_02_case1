# Greenfield Appointment Service (oswe-large-rapd-m4s90)

## Overview
- Domain: Appointment booking with idempotency, retries, circuit breaker, saga compensation, and structured logging.
- Purpose: Replacement for legacy routing demo; illustrates resilient patterns.

## Structure
```
src/       # Domain models, services, adapters
mocks/     # /api/v2 mock scenarios (immediate/pending/delayed/retry/failure)
data/      # test_data.json, expected_postchange.json
logs/      # log_post.txt (JSONL)
results/   # results_post.json (pytest JSON report)
Shared/    # cross-project artifacts, run_all.sh, compare_report.md
```

## Setup (Windows PowerShell)
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
```

## Run tests
```powershell
python -m pytest --json-report --json-report-file=results/results_post.json
python tests/generate_report.py
```
Or use scripts:
```powershell
./run_tests.ps1
```

## Run all (legacy + greenfield)
```bash
./Shared/run_all.sh
```

## Notes
- Structured logs: JSON lines with `event`, `appointment_id`, `request_id`, sensitive fields omitted.
- Metrics written to `Shared/results/aggregated_metrics.json`.
- Outbox available via `services.outbox.Outbox` (in-memory).
- Circuit breaker: threshold=3 (configurable), recovery_time=0.1s for tests.

## Rollout Strategy
1. Shadow traffic + idempotency keys.
2. Dual-write with outbox + reconciliation.
3. Gradual percentage-based cutover with circuit breaker telemetry.
4. Rollback: flip traffic, drain outbox, reconcile deltas.

## Limits
- In-memory stores; replace with durable DB/Redis in production.
- Mock calendar client; integrate with real provider using same interface/schemas.
- Tests focus on integration flows, not load/perf.
