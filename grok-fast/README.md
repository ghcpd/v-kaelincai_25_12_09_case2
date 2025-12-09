# Appointment Scheduler Greenfield Replacement

## Overview
This project provides a greenfield replacement for the legacy logistics routing system, reimagined as an appointment scheduling service. The legacy system suffered from incorrect handling of negative weights in shortest path calculations, analogous to suboptimal appointment slot selection due to algorithmic flaws.

## Legacy Issues Mapped to Appointment Context
- **Negative Weights**: In routing, negative edges represent cost reductions (e.g., discounts). In appointments, this maps to preferred slots with bonuses or penalties.
- **Algorithm Bugs**: Premature node finalization led to suboptimal paths, similar to selecting non-optimal appointment times.
- **Missing Validation**: No checks for invalid inputs, leading to failures.

## New System Features
- Proper handling of constraints (negative preferences).
- Idempotent booking with request IDs.
- Retry with exponential backoff.
- Circuit breaker for external dependencies.
- Saga pattern for compensation.
- Unified state machine for appointment lifecycle.

## Architecture
- **API Service**: RESTful API for booking appointments.
- **Scheduler Service**: Handles slot optimization and booking logic.
- **Database**: Stores appointments and slots.
- **Event Bus**: For async processing and compensation.

## How to Run
1. Setup: `./setup.sh`
2. Run tests: `./run_tests.sh`
3. Compare with legacy: `./run_all.sh`

## Limits and Rollout Strategy
- Assumes single-region deployment.
- Rollout: Blue-green with shadow traffic monitoring.
- Rollback: Feature flags to revert to legacy API.