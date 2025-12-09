"""
Mock calendar client used by tests to simulate downstream system behavior.
Behaviors can be configured per request_id using the failures dict.
"""
import time


class MockCalendarClient:
    def __init__(self, behavior_map=None, default_delay=0.0):
        # behavior_map: {request_id: {"fail_times": int, "delay": float, "raise": Exception}} 
        self.behavior_map = behavior_map or {}
        self.invocations = {}
        self.default_delay = default_delay

    def create_event(self, request_id, payload):
        self.invocations[request_id] = self.invocations.get(request_id, 0) + 1
        behavior = self.behavior_map.get(request_id, {})
        delay = behavior.get("delay", self.default_delay)
        if delay:
            time.sleep(delay)
        if "raise" in behavior:
            raise behavior["raise"]
        fail_times = behavior.get("fail_times", 0)
        if self.invocations[request_id] <= fail_times:
            raise RuntimeError("simulated transient failure")
        # else success
        return {"calendar_event_id": f"evt-{request_id}"}
