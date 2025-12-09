Appointment Replacement - Greenfield Design and Test Harness

This replacement demonstrates core resilience patterns for an appointment scheduling service:
- Idempotency keys
- Transactional outbox
- Retry with exponential backoff
- Circuit breaker with open window
- Compensation (simple saga pattern)

How to run:
- Create virtualenv and install dev deps:
  python -m venv .venv
  .\.venv\Scripts\activate
  pip install -r requirements.txt
- Run tests:
  pytest
- One-click runner (runs pytest and aggregates metrics):
  run_tests.bat (Windows) or run_tests.sh (UNIX)

Outputs:
- results/*.json: per-test metrics
- logs/*.txt: sample logs
