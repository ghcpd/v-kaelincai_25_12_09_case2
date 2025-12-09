import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Any, List

logger = logging.getLogger("appointment_service")
handler = logging.StreamHandler()
formatter = logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.DEBUG)


class NotificationFailure(Exception):
    pass


class CircuitOpenError(Exception):
    pass


@dataclass
class Appointment:
    id: str
    user_id: str
    time_slot: str
    state: str = "INIT"
    metadata: Dict[str, Any] = field(default_factory=dict)


class AppointmentService:
    """In-memory appointment service demonstrating idempotency, outbox, retry, and circuit breaker.

    - db: stores appointments by id
    - outbox: list of messages to be delivered to external systems
    - notify: injected NotificationClient (callable)
    """

    def __init__(self, notify: Callable[[Dict[str, Any]], None], max_retries: int = 3, cb_threshold: int = 3, cb_window: int = 60):
        self.db: Dict[str, Appointment] = {}
        self.outbox: List[Dict[str, Any]] = []
        self.notify = notify
        self.max_retries = max_retries
        # simple circuit breaker state
        self.failure_count = 0
        self.cb_threshold = cb_threshold
        self.cb_window = cb_window
        self.cb_open_until: Optional[float] = None

    def _log(self, message: str, request_id: str, **kwargs):
        extra = {"request_id": request_id}
        logger.info(message + " | " + str(kwargs), extra=extra)

    def create_appointment(self, user_id: str, time_slot: str, idempotency_key: Optional[str] = None) -> Appointment:
        request_id = str(uuid.uuid4())
        if idempotency_key and idempotency_key in self.db:
            self._log("Idempotent create hit", request_id, idempotency_key=idempotency_key)
            return self.db[idempotency_key]

        appt_id = idempotency_key or str(uuid.uuid4())
        appt = Appointment(id=appt_id, user_id=user_id, time_slot=time_slot, state="CREATED")
        self.db[appt_id] = appt
        self._log("Appointment created", request_id, appt_id=appt_id)
        # write to outbox (transactional outbox pattern simulation)
        msg = {"type": "appointment.created", "appointment_id": appt_id, "user_id": user_id, "time_slot": time_slot}
        self.outbox.append({"message": msg, "sent": False, "retries": 0})
        self._log("Outbox appended", request_id, appointment_id=appt_id, outbox_len=len(self.outbox))
        return appt

    def deliver_outbox(self, request_id: Optional[str] = None):
        request_id = request_id or str(uuid.uuid4())
        now = time.time()
        if self.cb_open_until and now < self.cb_open_until:
            raise CircuitOpenError("circuit is open")

        for entry in list(self.outbox):
            if entry["sent"]:
                continue
            try:
                self._log("Delivering outbox", request_id, appointment_id=entry["message"]["appointment_id"], retries=entry["retries"])
                self._send_with_retries(entry)
                entry["sent"] = True
                self._log("Outbox message sent", request_id, appointment_id=entry["message"]["appointment_id"])
                # reset failures on success
                self.failure_count = 0
            except NotificationFailure as e:
                # The failure represents max_retries attempts; account for them
                entry["retries"] += 1
                self.failure_count += self.max_retries
                self._log("Notification failure", request_id, err=str(e), retries=entry["retries"])
                if self.failure_count >= self.cb_threshold:
                    self.cb_open_until = now + self.cb_window
                    self._log("Circuit opened", request_id, until=self.cb_open_until)
                # leave message in outbox for later

    def _send_with_retries(self, entry: Dict[str, Any]):
        msg = entry["message"]
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                self.notify(msg)
                return
            except Exception as e:
                last_err = e
                backoff = 0.1 * (2 ** (attempt - 1))
                time.sleep(backoff)
        raise NotificationFailure(f"failed after {self.max_retries} attempts: {last_err}")

    def reconcile_outbox(self):
        """Attempt to resend unsent outbox messages until success or CB opens."""
        try:
            self.deliver_outbox()
        except CircuitOpenError:
            # schedule later — for tests we just log
            self._log("Reconcile deferred due circuit open", str(uuid.uuid4()))

    def cancel_appointment(self, appt_id: str, reason: Optional[str] = None):
        request_id = str(uuid.uuid4())
        appt = self.db.get(appt_id)
        if not appt:
            self._log("Cancel called for missing appointment", request_id, appt_id=appt_id)
            return
        appt.state = "CANCELLED"
        self._log("Appointment cancelled", request_id, appt_id=appt_id, reason=reason)
        # create compensation event in outbox
        msg = {"type": "appointment.cancelled", "appointment_id": appt_id, "reason": reason}
        self.outbox.append({"message": msg, "sent": False, "retries": 0})

    def get_appointment(self, appt_id: str) -> Optional[Appointment]:
        return self.db.get(appt_id)


# Utility for tests to build a notifier that fails deterministically
class FailableNotifier:
    def __init__(self, fail_times: int = 0, raise_timeout: bool = False):
        self.fail_times = fail_times
        self.calls = 0
        self.raise_timeout = raise_timeout

    def __call__(self, message: Dict[str, Any]):
        self.calls += 1
        if self.calls <= self.fail_times:
            if self.raise_timeout:
                raise TimeoutError("timeout")
            raise Exception("transient error")
        # emulate successful send
        return True
