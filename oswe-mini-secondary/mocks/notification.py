from __future__ import annotations

import time
from typing import Dict, Any


class MockNotificationClient:
    def __init__(self, behavior: Dict[str, Dict[str, Any]] | None = None):
        # behavior keyed by idempotency_key or request_id
        self.behavior = behavior or {}
        self.sent = set()
        self._attempts: Dict[str, int] = {}

    def send(self, request_id: str, user_id: str, payload: Dict) -> Dict:
        key = request_id
        ik = payload.get("idempotency_key") if isinstance(payload, dict) else None
        spec = self.behavior.get(key) or (self.behavior.get(ik) if ik else {}) or {}
        self._attempts.setdefault(key, 0)
        self._attempts[key] += 1
        delay = spec.get("delay", 0)
        if delay:
            time.sleep(delay)
        if spec.get("action") in ("always_fail", "fail") or spec.get("fail"):
            raise RuntimeError("notification error")
            raise RuntimeError("notification error")
        self.sent.add(request_id)
        return {"ok": True}
