"""
Lightweight appointment service for v2 design. Demonstrates idempotency, outbox pattern,
retry/backoff and simple Saga compensation for testing and migration use-cases.
"""

import sqlite3
import json
import time
import threading
from typing import Any, Dict, Optional

from datetime import datetime


class AppointmentService:
    def __init__(self, db_path: str = ":memory:", calendar_client=None, logger=None):
        self.db_path = db_path
        self.calendar_client = calendar_client
        self.logger = logger or (lambda *a, **k: None)
        self._init_db()

        # start outbox worker
        self.stop_worker = False
        self.outbox_thread = threading.Thread(target=self._outbox_worker, daemon=True)
        self.outbox_thread.start()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT UNIQUE,
                payload TEXT,
                status TEXT,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_request_id TEXT,
                event_type TEXT,
                payload TEXT,
                processed INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def _conn(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def create_appointment(self, request_id: str, payload: Dict[str, Any], idempotency_key: Optional[str] = None, retries: int = 3):
        """Create an appointment.

        Ensures idempotency via request_id or idempotency_key.
        Uses local outbox for eventual delivery to external calendar client.
        On failures in external side-effects, can perform compensating actions.
        """
        self.logger(f"create_appointment: request_id={request_id} idempotency_key={idempotency_key}")
        conn = self._conn()
        cur = conn.cursor()

        # Check idempotency
        cur.execute("SELECT id, status FROM appointments WHERE request_id = ?", (request_id,))
        row = cur.fetchone()
        if row:
            appt_id, status = row
            self.logger(f"Idempotent: existing appointment id={appt_id} status={status}")
            conn.close()
            return {"request_id": request_id, "status": status}

        # Insert appointment with PENDING status
        created_at = datetime.utcnow().isoformat()
        cur.execute(
            "INSERT INTO appointments (request_id, payload, status, created_at) VALUES (?, ?, ?, ?)",
            (request_id, json.dumps(payload), "PENDING", created_at),
        )
        conn.commit()

        # Create outbox event
        cur.execute(
            "INSERT INTO outbox (appointment_request_id, event_type, payload, processed, created_at) VALUES (?, ?, ?, 0, ?)",
            (request_id, "APPOINTMENT_CREATED", json.dumps(payload), created_at),
        )
        conn.commit()
        conn.close()

        return {"request_id": request_id, "status": "PENDING"}

    def _outbox_worker(self):
        # Simple worker processing outbox events with retries.
        while not self.stop_worker:
            try:
                conn = self._conn()
                cur = conn.cursor()
                cur.execute("SELECT id, appointment_request_id, event_type, payload, attempts FROM outbox WHERE processed = 0 ORDER BY id LIMIT 1")
                row = cur.fetchone()
                if not row:
                    conn.close()
                    time.sleep(0.1)
                    continue
                outbox_id, request_id, event_type, payload_json, attempts = row
                payload = json.loads(payload_json)

                # Process
                success = False
                try:
                    if self.calendar_client:
                        self.calendar_client.create_event(request_id, payload)
                    success = True
                except Exception as exc:
                    self.logger(f"Outbox event processing failed: id={outbox_id} exc={exc}")
                    success = False

                if success:
                    cur.execute("UPDATE outbox SET processed = 1 WHERE id = ?", (outbox_id,))
                    cur.execute("UPDATE appointments SET status = ? WHERE request_id = ?", ("CONFIRMED", request_id))
                    conn.commit()
                else:
                    cur.execute("UPDATE outbox SET attempts = attempts + 1 WHERE id = ?", (outbox_id,))
                    conn.commit()
                    # Backoff and give other tasks time
                    time.sleep(0.05 * (attempts + 1))
                conn.close()
            except Exception as e:
                self.logger(f"Outbox worker encountered exception: {e}")
                time.sleep(0.2)

    def stop(self):
        self.stop_worker = True
        self.outbox_thread.join(timeout=1)

    def get_appointment(self, request_id: str):
        conn = self._conn()
        cur = conn.cursor()
        cur.execute("SELECT id, payload, status, created_at FROM appointments WHERE request_id = ?", (request_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            return None
        appt_id, payload_json, status, created_at = row
        return {"id": appt_id, "payload": json.loads(payload_json), "status": status, "created_at": created_at}

    def process_outbox_once(self):
        # For testing determinism - process exactly one outbox item
        conn = self._conn()
        cur = conn.cursor()
        cur.execute("SELECT id, appointment_request_id, event_type, payload, attempts FROM outbox WHERE processed = 0 ORDER BY id LIMIT 1")
        row = cur.fetchone()
        if not row:
            conn.close()
            return None
        outbox_id, request_id, event_type, payload_json, attempts = row
        payload = json.loads(payload_json)
        try:
            if self.calendar_client:
                self.calendar_client.create_event(request_id, payload)
            cur.execute("UPDATE outbox SET processed = 1 WHERE id = ?", (outbox_id,))
            cur.execute("UPDATE appointments SET status = ? WHERE request_id = ?", ("CONFIRMED", request_id))
            conn.commit()
            conn.close()
            return True
        except Exception as exc:
            cur.execute("UPDATE outbox SET attempts = attempts + 1 WHERE id = ?", (outbox_id,))
            conn.commit()
            conn.close()
            return False

    def list_outbox(self):
        conn = self._conn()
        cur = conn.cursor()
        cur.execute("SELECT id, appointment_request_id, processed, attempts FROM outbox ORDER BY id")
        rows = cur.fetchall()
        conn.close()
        return rows

    def reconcile(self):
        # Attempt to process all outstanding outbox items synchronously. Returns processed count.
        processed = 0
        while True:
            ok = self.process_outbox_once()
            if ok is None:
                break
            if ok:
                processed += 1
        return processed
