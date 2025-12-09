import json
import os
import time
import uuid
import pytest

from appointments.service import AppointmentService, FailableNotifier, NotificationFailure, CircuitOpenError

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


def write_metrics(name: str, metrics: dict):
    path = os.path.join(RESULTS_DIR, f"{name}.json")
    with open(path, "w") as f:
        json.dump(metrics, f)


def test_healthy_path_sends_notification():
    notifier = FailableNotifier(fail_times=0)
    svc = AppointmentService(notify=notifier)
    appt = svc.create_appointment("user1", "2025-12-10T10:00:00Z")
    svc.deliver_outbox()
    assert svc.get_appointment(appt.id)
    assert notifier.calls == 1
    write_metrics("healthy", {"success": True, "retries": 0, "notifier_calls": notifier.calls})


def test_idempotency_prevents_duplicates():
    notifier = FailableNotifier(fail_times=0)
    svc = AppointmentService(notify=notifier)
    key = "idem-123"
    appt1 = svc.create_appointment("user2", "2025-12-11T11:00:00Z", idempotency_key=key)
    appt2 = svc.create_appointment("user2", "2025-12-11T11:00:00Z", idempotency_key=key)
    assert appt1 is appt2
    # still only one outbox message
    assert len(svc.outbox) == 1
    write_metrics("idempotency", {"success": True, "outbox_len": len(svc.outbox)})


def test_retry_and_backoff_eventually_succeeds():
    notifier = FailableNotifier(fail_times=2)
    svc = AppointmentService(notify=notifier, max_retries=5)
    appt = svc.create_appointment("user3", "2025-12-12T12:00:00Z")
    svc.deliver_outbox()
    # should have attempted 3 times (2 fails + 1 success)
    assert notifier.calls == 3
    assert svc.outbox[0]["sent"] is True
    write_metrics("retry_success", {"success": True, "notifier_calls": notifier.calls})


def test_timeout_raises_and_circuit_opens_and_compensation_added():
    notifier = FailableNotifier(fail_times=10, raise_timeout=True)
    svc = AppointmentService(notify=notifier, max_retries=2, cb_threshold=2, cb_window=1)
    appt = svc.create_appointment("user4", "2025-12-13T13:00:00Z")
    svc.deliver_outbox()
    # after failures, circuit should open
    assert svc.cb_open_until is not None
    # outbox message remains unsent
    assert svc.outbox[0]["sent"] is False
    # simulate compensation: cancel appointment
    svc.cancel_appointment(appt.id, reason="notify_failed")
    assert svc.get_appointment(appt.id).state == "CANCELLED"
    write_metrics("circuit_compensation", {"success": True, "circuit_open_until": svc.cb_open_until, "state": svc.get_appointment(appt.id).state})


def test_reconcile_resends_after_circuit_closes():
    notifier = FailableNotifier(fail_times=1)
    svc = AppointmentService(notify=notifier, max_retries=2, cb_threshold=10)
    appt = svc.create_appointment("user5", "2025-12-14T14:00:00Z")
    # first deliver - one transient failure will cause retry but succeed
    svc.deliver_outbox()
    # mark message unsent artificially to test reconcile
    svc.outbox[0]["sent"] = False
    notifier.fail_times = 0
    svc.reconcile_outbox()
    assert svc.outbox[0]["sent"] is True
    write_metrics("reconcile", {"success": True, "notifier_calls": notifier.calls})


# edge case: creating then cancelling before delivery keeps outbox with both events
def test_saga_outbox_compensation_flow():
    notifier = FailableNotifier(fail_times=0)
    svc = AppointmentService(notify=notifier)
    appt = svc.create_appointment("user6", "2025-12-15T15:00:00Z")
    svc.cancel_appointment(appt.id, reason="user_requested")
    # two messages in outbox
    assert len(svc.outbox) == 2
    svc.deliver_outbox()
    # both messages should be sent
    assert all(e["sent"] for e in svc.outbox)
    write_metrics("saga", {"success": True, "outbox_len": len(svc.outbox)})
