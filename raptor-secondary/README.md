# Raptor Secondary (Greenfield Appointment Service)

## Structure
```
src/         # Core modules (routing, booking service, state machine, CB, outbox, logging)
mocks/       # Mock provider behaviors (immediate, pending, fail, timeout)
data/        # test_data.json, expected_postchange.json
logs/        # log_post.txt (structured JSON lines)
results/     # results_post.json
tests/       # test_post_change.py (integration coverage)
Shared/      # cross-project scripts, compare_report.md, results_pre/post
```

## Quickstart (Windows PowerShell)
```powershell
# From raptor-secondary/
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
python -m pytest -q
```

## Scripts
- `run_tests.ps1` / `run_tests.sh`: run post-change tests, write `results/results_post.json`.
- `Shared/run_all.ps1` / `Shared/run_all.sh`: run legacy (`issue_project`) and post-change suites; aggregate results under `Shared/results/`.

## Observability
- Structured logs: `logs/log_post.txt` (JSON lines with `request_id`, `appointment_id`, masked PII).
- Outbox: in-memory `Outbox` stub; inspect via tests or extend.

## Notes
- Routing auto-selects Bellman-Ford when negative weights present; guards against negative cycles.
- Appointment lifecycle: `init → in_progress → confirmed|failed → compensating → compensated`.
- Reliability: idempotency cache, retries with backoff, timeout, circuit breaker, compensation.
