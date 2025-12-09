Greenfield appointment service reference implementation and test harness.

How to run

1) Install dependencies:
   ./setup.sh

2) Run tests:
   ./run_tests.sh

What is included
- src/: core AppointmentService demonstrating idempotency, outbox, retry
- mocks/: mock calendar for deterministic behavior in tests
- tests/: integration tests derived from crash points/risk
- ANALYSIS.md: full analysis, root-cause and greenfield design

Logs & results will be written under logs/ and results/ when tests execute.
