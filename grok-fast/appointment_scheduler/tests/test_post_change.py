import pytest
import json
import sys
import os
from pathlib import Path
from flask import Flask

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from app import app as flask_app

TEST_DATA_PATH = Path(__file__).parent.parent / "data" / "test_data.json"
EXPECTED_PATH = Path(__file__).parent.parent / "data" / "expected_postchange.json"

@pytest.fixture
def client():
    flask_app.config['TESTING'] = True
    with flask_app.test_client() as client:
        yield client

def test_appointment_booking(client):
    with open(TEST_DATA_PATH) as f:
        test_cases = json.load(f)

    for case in test_cases:
        response = client.post("/api/v2/appointments", json=case)
        assert response.status_code == 200
        data = response.get_json()
        assert data["request_id"] == case["request_id"]
        if "expected_status" in case:
            assert data["status"] == case["expected_status"]

def test_idempotency(client):
    case = {
        "request_id": "idempotent-test",
        "user_id": "user1",
        "preferred_slots": ["09:00"]
    }
    resp1 = client.post("/api/v2/appointments", json=case)
    resp2 = client.post("/api/v2/appointments", json=case)
    assert resp1.get_json() == resp2.get_json()

def test_get_status(client):
    case = {
        "request_id": "status-test",
        "user_id": "user1",
        "preferred_slots": ["09:00"]
    }
    client.post("/api/v2/appointments", json=case)
    response = client.get(f"/api/v2/appointments/{case['request_id']}")
    assert response.status_code == 200
    data = response.get_json()
    assert data["request_id"] == case["request_id"]