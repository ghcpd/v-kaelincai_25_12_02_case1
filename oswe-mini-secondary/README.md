# Appointment Service — v2 (Greenfield)

This small, self-contained prototype demonstrates a resilient appointment booking service with
fault-tolerant delivery to an external calendar API using an outbox, idempotency keys, retries
with backoff, timeouts, and a simple circuit-breaker. It's designed as a runnable example for
integration testing and migration validation.

Usage (Windows PowerShell):

```powershell
python -m venv .venv; .\.venv\Scripts\activate; pip install -r requirements.txt
./run_tests.sh
```

Project layout (important):

- src/appointment_service/ : core runtime and outbox
- mocks/                  : mock external API server simulation
- data/                   : canonical test payloads
- tests/                  : integration tests (one-click runner)
- scripts                 : run and compare helpers
