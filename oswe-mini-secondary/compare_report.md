# Compare report — pre/post replacement (stub)

This repo contains a greenfield v2 prototype for appointment booking; to compare with the legacy system, run the tests and inspect results in `results/`.

## Summary

Pre-change (legacy `issue_project`):
- total tests: 2
- passed: 0
- failed: 2

Post-change (v2 `oswe-mini-secondary`):
- total scenarios: 5
- success (confirmed): 3
- failed: 2
- success rate: 60%

## Key differences and guidance
- Legacy: single-algorithm function with poor input validation produced incorrect functional behavior when algorithm preconditions (no negative weights) were violated. No retry / reconciliation behavior.
- Greenfield: appointment booking service prototype demonstrates durable write + outbox pattern, idempotency, retries/backoff, circuit-breaker, reconciliation/backfill.

Run the scenario runner to reproduce metrics and artifact files:

```powershell
python scripts/run_scenarios.py
type results\results_post.json
type results\aggregated_metrics.json
```

