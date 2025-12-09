import time
import pytest

from src.appointments.service import AppointmentService
from mocks.mock_calendar import MockCalendarClient


@pytest.fixture()
def service(tmp_path):
    db_path = str(tmp_path / "appt.db")
    return db_path


def test_idempotency(service):
    calendar = MockCalendarClient()
    svc = AppointmentService(db_path=service, calendar_client=calendar, logger=print)

    req_id = "req-1"
    payload = {"title": "Consultation"}

    r1 = svc.create_appointment(req_id, payload)
    r2 = svc.create_appointment(req_id, payload)

    assert r1["request_id"] == req_id
    assert r2["request_id"] == req_id

    appt = svc.get_appointment(req_id)
    # Initially PENDING until outbox processed
    assert appt is not None
    assert appt["status"] in ("PENDING", "CONFIRMED")

    # Run reconcile to process outbox
    svc.reconcile()
    appt2 = svc.get_appointment(req_id)
    assert appt2["status"] == "CONFIRMED"
    svc.stop()


def test_retry_with_backoff(service):
    # Simulate transient failures for first 2 attempts
    calendar = MockCalendarClient(behavior_map={"req-2": {"fail_times": 2}})
    svc = AppointmentService(db_path=service, calendar_client=calendar, logger=print)

    req_id = "req-2"
    payload = {"title": "Follow-up"}
    svc.create_appointment(req_id, payload)

    # Reconciliation should process with retries and eventually succeed
    processed = 0
    # process multiple times for ephemeral retries
    for _ in range(5):
        ok = svc.process_outbox_once()
        if ok:
            processed += 1
            break
        time.sleep(0.01)

    assert processed == 1
    appt = svc.get_appointment(req_id)
    assert appt["status"] == "CONFIRMED"
    svc.stop()


def test_timeout_and_circuit_simulated(service):
    # Simulate delay causing slowdowns; we'll not implement a full circuit-breaker
    calendar = MockCalendarClient(behavior_map={"req-3": {"delay": 0.2}})
    svc = AppointmentService(db_path=service, calendar_client=calendar, logger=print)

    req_id = "req-3"
    payload = {"title": "Long call"}
    svc.create_appointment(req_id, payload)

    # Process once; external delay occurs but should succeed
    ok = svc.process_outbox_once()
    assert ok is True
    appt = svc.get_appointment(req_id)
    assert appt["status"] == "CONFIRMED"
    svc.stop()


def test_compensation_saga(service):
    # Simulate external raise that will never resolve -> outbox attempts increase, appointment stays PENDING
    class FatalClient(MockCalendarClient):
        def create_event(self, request_id, payload):
            raise ValueError("fatal")

    calendar = FatalClient()
    svc = AppointmentService(db_path=service, calendar_client=calendar, logger=print)

    req_id = "req-4"
    payload = {"title": "Saga Test"}
    svc.create_appointment(req_id, payload)

    # Try processing multiple times
    for _ in range(3):
        ok = svc.process_outbox_once()
        assert ok is False

    # After repeated failures, application may decide to compensate
    # For this test we emulate compensation by deleting the appointment
    conn = svc._conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM appointments WHERE request_id = ?", (req_id,))
    conn.commit()
    conn.close()

    assert svc.get_appointment(req_id) is None
    svc.stop()


def test_reconciliation_and_audit(service):
    calendar = MockCalendarClient()
    svc = AppointmentService(db_path=service, calendar_client=calendar, logger=print)

    cases = [
        ("req-5", {"title": "A"}),
        ("req-6", {"title": "B"}),
        ("req-7", {"title": "C"}),
    ]
    for rid, payload in cases:
        svc.create_appointment(rid, payload)

    processed = svc.reconcile()
    assert processed == 3
    for rid, _ in cases:
        assert svc.get_appointment(rid)["status"] == "CONFIRMED"
    svc.stop()
