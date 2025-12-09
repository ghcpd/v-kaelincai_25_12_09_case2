import json
import os
import time

from appointment_service.core import AppointmentService, InMemoryAppointmentStore, CircuitBreaker
from mocks.calendar import MockCalendarClient
from mocks.notification import MockNotificationClient


DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "test_data.json")


def load_cases():
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_healthy_path(tmp_path):
    cases = load_cases()
    c = next(x for x in cases if x["id"] == "case_success")

    store = InMemoryAppointmentStore()
    cal = MockCalendarClient()
    note = MockNotificationClient()
    svc = AppointmentService(cal, note, store)

    appt = svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})

    assert appt.status == "CONFIRMED"
    assert appt.request_id in cal._created
    assert appt.request_id in note.sent


def test_idempotent_duplicate(tmp_path):
    cases = load_cases()
    c = next(x for x in cases if x["id"] == "case_idempotent_duplicate")

    store = InMemoryAppointmentStore()
    cal = MockCalendarClient()
    note = MockNotificationClient()
    svc = AppointmentService(cal, note, store)

    appt1 = svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})
    appt2 = svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})

    assert appt1.request_id == appt2.request_id
    # Calendar should only have one created appointment
    assert len(cal._created) == 1


def test_calendar_transient_failure():
    cases = load_cases()
    c = next(x for x in cases if x["id"] == "case_calendar_transient_failure")

    store = InMemoryAppointmentStore()
    # configure calendar to fail on first request for this idempotency
    cal = MockCalendarClient({c["idempotency_key"]: {"action": "fail_first_then_ok"}})
    note = MockNotificationClient()
    svc = AppointmentService(cal, note, store)

    appt = svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})
    assert appt.status == "CONFIRMED"


def test_notification_failure_compensates():
    cases = load_cases()
    c = next(x for x in cases if x["id"] == "case_notification_failure_compensate")

    store = InMemoryAppointmentStore()
    cal = MockCalendarClient()
    note = MockNotificationClient({c["idempotency_key"]: {"action": "always_fail"}})
    svc = AppointmentService(cal, note, store)

    try:
        svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})
        assert False, "expected notification failure to raise"
    except Exception:
        # booking should be cancelled as part of compensation
        appt = store.get_by_key(c["idempotency_key"])
        assert appt is not None
        assert appt.status == "CANCELLED"


def test_circuit_breaker_trips():
    cases = load_cases()
    c = next(x for x in cases if x["id"] == "case_circuit_breaker_trips")

    store = InMemoryAppointmentStore()
    cal = MockCalendarClient({c["idempotency_key"]: {"action": "always_fail"}})
    note = MockNotificationClient()
    # smaller threshold to trip quickly in test
    circ = CircuitBreaker(threshold=2, window_sec=5.0)
    svc = AppointmentService(cal, note, store, circuit=circ)

    # two attempts should record failures and trip the circuit
    for i in range(2):
        try:
            svc.create_appointment(c["user_id"], c["start"], c["end"], f"{c["idempotency_key"]}-{i}", {})
        except Exception:
            pass

    # new request after failures should see circuit open
    try:
        svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})
        assert False, "expected circuit open"
    except RuntimeError as e:
        assert "circuit open" in str(e)
