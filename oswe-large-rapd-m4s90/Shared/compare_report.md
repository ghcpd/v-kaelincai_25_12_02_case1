# Compare Report

| Metric                | Pre (legacy) | Post (greenfield) | Notes                          |
|-----------------------|--------------|-------------------|---------------------------------|
| Correctness           | Fails negative edges | Passes idempotency & saga | Different domains; illustrative |
| p50 latency (ms)      | N/A          | TBD (tests)        | Use real traffic to measure     |
| p95 latency (ms)      | N/A          | TBD                |                                 |
| Error rate (%)        | N/A          | 0% in tests        |                                 |
| Retries count         | N/A          | See aggregated_metrics.json |                     |
| Circuit breaker opens | N/A          | See aggregated_metrics.json |                     |

## Rollout Guidance
1. Enable shadow traffic with idempotency keys.
2. Validate outbox vs DB reconciliation.
3. Ramp traffic 10% → 50% → 100% with SLOs.
4. If SLO breach: trigger rollback, drain outbox, reconcile.

## Artifacts
- `Shared/results/results_pre.json`
- `Shared/results/results_post.json`
- `Shared/results/aggregated_metrics.json`
