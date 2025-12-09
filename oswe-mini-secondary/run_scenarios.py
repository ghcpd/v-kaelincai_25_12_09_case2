import json
import os
import sys

# make local src/ importable when running this script directly
ROOT = os.path.dirname(__file__)
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from appointment_service.core import AppointmentService, InMemoryAppointmentStore, CircuitBreaker
from mocks.calendar import MockCalendarClient
from mocks.notification import MockNotificationClient

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "test_data.json")
OUT_PATH = os.path.join(os.path.dirname(__file__), "results")


def run():
    os.makedirs(OUT_PATH, exist_ok=True)
    cases = json.load(open(DATA_PATH, "r", encoding="utf-8"))

    metrics = {"cases": [], "summary": {"total": 0, "success": 0, "failed": 0}}

    for c in cases:
        # configure mock behaviors by idempotency_key
        cal_beh = {}
        notif_beh = {}
        if c.get("calendar", {}).get("action"):
            if c["calendar"]["action"] == "always_fail":
                cal_beh[c["idempotency_key"]] = {"action": "always_fail"}
            elif c["calendar"]["action"] == "fail_first_then_ok":
                cal_beh[c["idempotency_key"]] = {"action": "fail_first_then_ok"}

        if c.get("notification", {}).get("action") == "always_fail":
            notif_beh[c["idempotency_key"]] = {"action": "always_fail"}

        store = InMemoryAppointmentStore()
        cal = MockCalendarClient(cal_beh)
        note = MockNotificationClient(notif_beh)
        circ = CircuitBreaker(threshold=2, window_sec=5.0)
        svc = AppointmentService(cal, note, store, circuit=circ)

        outcome = {"case": c["id"], "idempotency_key": c["idempotency_key"]}
        try:
            appt = svc.create_appointment(c["user_id"], c["start"], c["end"], c["idempotency_key"], {})
            outcome["status"] = appt.status
            outcome["request_id"] = appt.request_id
            outcome["calendar_created_attempts"] = cal._attempts.get(appt.request_id, 0)
            outcome["notification_attempts"] = note._attempts.get(appt.request_id, 0)
            metrics["summary"]["success"] += 1
        except Exception as e:
            outcome["status"] = "FAILED"
            outcome["error"] = str(e)
            # if a reservation exists, find the appt id
            appt = store.get_by_key(c["idempotency_key"])
            if appt:
                outcome["request_id"] = appt.request_id
                outcome["appointment_status"] = appt.status
                outcome["calendar_attempts"] = cal._attempts.get(appt.request_id, 0)
                outcome["notification_attempts"] = note._attempts.get(appt.request_id, 0)
            metrics["summary"]["failed"] += 1

        metrics["cases"].append(outcome)
        metrics["summary"]["total"] += 1

    with open(os.path.join(OUT_PATH, "results_post.json"), "w", encoding="utf-8") as out:
        json.dump(metrics, out, indent=2)

    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    run()
