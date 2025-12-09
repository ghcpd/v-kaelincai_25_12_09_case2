from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional, Callable, Any


def structured_log(level: str, msg: str, **kwargs: Any) -> None:
    # Minimal structured logging for tests — fields contain masked sensitive keys
    masked = {k: (v if k != "sensitive" else "<masked>") for k, v in kwargs.items()}
    print(f"{level.upper()}|{msg}|{masked}")


@dataclass
class Appointment:
    request_id: str
    user_id: str
    start: str
    end: str
    payload: Dict[str, Any]
    status: str = "PENDING"


class InMemoryAppointmentStore:
    """Simple in-memory store with idempotency key support."""

    def __init__(self) -> None:
        # idempotency_key -> Appointment
        self._by_key: Dict[str, Appointment] = {}
        # appointment id -> appointment
        self._by_id: Dict[str, Appointment] = {}

    def reserve(self, idempotency_key: str, appt: Appointment) -> Appointment:
        if idempotency_key in self._by_key:
            structured_log("info", "idempotent hit on reserve", idempotency_key=idempotency_key, request_id=appt.request_id)
            return self._by_key[idempotency_key]

        appt_id = str(uuid.uuid4())
        appt.request_id = appt_id
        self._by_key[idempotency_key] = appt
        self._by_id[appt_id] = appt
        structured_log("info", "reserved appointment", idempotency_key=idempotency_key, appointment_id=appt_id)
        return appt

    def finalize(self, appointment_id: str) -> None:
        appt = self._by_id.get(appointment_id)
        if not appt:
            raise KeyError("appointment not found")
        appt.status = "CONFIRMED"
        structured_log("info", "finalized appointment", appointment_id=appointment_id)

    def cancel(self, appointment_id: str) -> None:
        appt = self._by_id.get(appointment_id)
        if not appt:
            return
        appt.status = "CANCELLED"
        structured_log("warning", "cancelled appointment", appointment_id=appointment_id)

    def get_by_key(self, key: str) -> Optional[Appointment]:
        return self._by_key.get(key)


class CircuitBreaker:
    def __init__(self, threshold: int = 3, window_sec: float = 5.0) -> None:
        self.threshold = threshold
        self.window_sec = window_sec
        self._failures = []  # timestamps

    def record_failure(self) -> None:
        now = time.time()
        self._failures.append(now)
        # prune older
        self._failures = [t for t in self._failures if now - t <= self.window_sec]

    def ok(self) -> bool:
        return len(self._failures) < self.threshold


def retry_with_backoff(fn: Callable[..., Any], retries: int = 3, base_delay: float = 0.05, allowed_exceptions: tuple = (Exception,), timeout: float = 2.0):
    start = time.time()
    attempt = 0
    while True:
        try:
            return fn()
        except allowed_exceptions as e:
            attempt += 1
            elapsed = time.time() - start
            if attempt > retries or elapsed >= timeout:
                raise
            sleep = base_delay * (2 ** (attempt - 1))
            time.sleep(sleep)


class AppointmentService:
    """Orchestrates appointment creation with idempotency, retries, timeouts, circuit-breaker and a compensation path.

    The service is intentionally synchronous for easier testing.
    """

    def __init__(self, calendar_client, notification_client, store: InMemoryAppointmentStore, circuit: CircuitBreaker | None = None):
        self.calendar = calendar_client
        self.notifications = notification_client
        self.store = store
        self.circuit = circuit or CircuitBreaker()

    def create_appointment(self, user_id: str, start: str, end: str, idempotency_key: str, payload: Optional[Dict] = None) -> Appointment:
        request_id = str(uuid.uuid4())
        structured_log("info", "received create_appointment", request_id=request_id, idempotency_key=idempotency_key)

        # Idempotency: reserve or return existing
        appt = Appointment(request_id=request_id, user_id=user_id, start=start, end=end, payload=payload or {})
        appt = self.store.reserve(idempotency_key, appt)

        # If already confirmed, return immediately
        if appt.status == "CONFIRMED":
            structured_log("info", "idempotent confirm-return", appointment_id=appt.request_id)
            return appt

        if not self.circuit.ok():
            structured_log("error", "circuit open - rejecting create", request_id=request_id)
            raise RuntimeError("External system unavailable (circuit open)")

        try:
            # include idempotency key in payload so mocks can base behavior on it
            payload_with_key = dict(payload or {})
            payload_with_key["idempotency_key"] = idempotency_key

            def call_calendar():
                return self.calendar.create(appt.request_id, user_id, start, end, payload_with_key)

            # Use retry/backoff and a deadline
            resp = retry_with_backoff(call_calendar, retries=3, base_delay=0.01, timeout=1.5)
            structured_log("info", "calendar response", appointment_id=appt.request_id, calendar_result=resp)
        except Exception as e:
            structured_log("error", "calendar failed", appointment_id=appt.request_id, error=str(e))
            self.circuit.record_failure()
            raise

        # Mark confirmed
        self.store.finalize(appt.request_id)

        # Deliver outbound event via outbox: retry notification and if it fails, compensate
        try:
            def send_notification():
                return self.notifications.send(appt.request_id, user_id, payload_with_key)

            retry_with_backoff(send_notification, retries=2, base_delay=0.01, timeout=1.0)
            structured_log("info", "notification delivered", appointment_id=appt.request_id)
        except Exception as e:
            structured_log("error", "notification failed - compensating booking", appointment_id=appt.request_id, error=str(e))
            # Compensation: cancel appointment
            self.store.cancel(appt.request_id)
            # Try to cancel at calendar too (best effort)
            try:
                self.calendar.cancel(appt.request_id)
            except Exception:
                structured_log("warning", "calendar cancel best-effort failed", appointment_id=appt.request_id)
            raise

        return appt
