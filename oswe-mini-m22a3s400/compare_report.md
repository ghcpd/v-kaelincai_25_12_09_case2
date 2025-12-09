Compare Report Template

This will be used to capture correctness diff and performance metrics between legacy and new system.

Metrics to populate post-run:
- p50 latency (legacy vs new)
- p95 latency
- error/retry counts
- idempotency correctness
- rollout guidance

Commands in this repo will produce results_pre.json and results_post.json in results/ and an aggregated_metrics.json file.
