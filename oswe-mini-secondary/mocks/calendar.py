from __future__ import annotations

import time
from typing import Dict, Any


class MockCalendarClient:
    """A configurable mock calendar client used by tests.

    Behavior is provided in the `behavior` mapping which maps request_id -> dict(action, delay, fail)
    - action: 'ok' or 'fail' or 'timeout'
    - delay: seconds to delay before responding
    - fail: if True, raise an exception on create
    """

    def __init__(self, behavior: Dict[str, Dict[str, Any]] | None = None):
        # behavior keyed by idempotency_key or request_id
        self.behavior = behavior or {}
        self._created = set()
        self._attempts: Dict[str, int] = {}

    def create(self, request_id: str, user_id: str, start: str, end: str, payload: Dict) -> Dict:
        # behavior can be keyed by request_id or payload idempotency_key
        key = request_id
        ik = payload.get("idempotency_key") if isinstance(payload, dict) else None
        spec = {}
        # try exact matches
        if key and key in self.behavior:
            spec = self.behavior[key]
        elif ik and ik in self.behavior:
            spec = self.behavior[ik]
        elif ik:
            # support prefix matches so tests can use suffixed idempotency keys
            for cfg_key, cfg_val in self.behavior.items():
                if isinstance(cfg_key, str) and ik.startswith(cfg_key):
                    spec = cfg_val
                    break
        self._attempts.setdefault(key, 0)
        self._attempts[key] += 1
        delay = spec.get("delay", 0)
        if delay:
            time.sleep(delay)
        action = spec.get("action")
        if action == "always_fail" or spec.get("fail"):
            raise RuntimeError("calendar error")
        if action == "fail_first_then_ok":
            if self._attempts.get(key, 0) == 1:
                raise RuntimeError("transient calendar error")
        # default success
        self._created.add(request_id)
        return {"ok": True, "id": request_id}

    def cancel(self, request_id: str) -> None:
        if request_id in self._created:
            self._created.remove(request_id)

