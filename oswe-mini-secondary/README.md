# oswe-mini-secondary — Appointment Service (Greenfield Replacement)

This repository is a greenfield replacement design and minimal implementation for an appointment-driven integration runtime that demonstrates correctness, reliability, and testability.

Structure:

- src/ - core runtime code (appointment service, idempotency, retry, timeouts, saga/outbox)
- mocks/ - simulated downstream systems (calendar, notifications)
- data/ - canonical test inputs
- tests/ - integration tests covering crash points and risky flows
- logs/ - generated logs for test runs
- results/ - aggregated test results and metrics
- setup.sh, run_tests.sh, run_all.sh - helper scripts

Run tests:

    # UNIX / PowerShell (git-bash / powershell)
    ./run_tests.sh

See `tests/` and `data/test_data.json` for the canonical scenarios covered.
