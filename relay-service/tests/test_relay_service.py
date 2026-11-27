import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Ensure relay-service is on path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set test environment
os.environ["RELAY_DB_PATH"] = "file:memdb_relay?mode=memory&cache=shared"
os.environ["RELAY_SYNC_TOKEN"] = "test_sync_token_secret"

from app.main import app, init_db

@pytest.fixture(autouse=True)
def setup_test_db():
    import sqlite3
    keep_alive = sqlite3.connect("file:memdb_relay?mode=memory&cache=shared", uri=True)
    init_db()
    yield
    # Clean tables
    with keep_alive:
        keep_alive.execute("DELETE FROM relay_preregistrations")
    keep_alive.close()

@pytest.fixture
def client():
    return TestClient(app)

def test_relay_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["service"] == "ayursutra-relay"

def test_remote_preregister_and_pull_and_ack_flow(client):
    # 1. Remote patient pre-registers
    payload = {
        "id": "rel-uuid-001",
        "booking_ref": "K9MN4X",
        "phone": "9876543210",
        "payload_ciphertext": "ENCRYPTED_AES256_GCM_CIPHERTEXT_BLOB...",
        "expiry_hours": 24,
    }
    res = client.post("/api/v1/relay/preregister", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["booking_ref"] == "K9MN4X"
    assert data["status"] == "PENDING_SYNC"

    # 2. Hospital sync worker attempts pull without auth -> 401/422
    res_unauth = client.get("/api/v1/relay/sync/pull")
    assert res_unauth.status_code in (401, 422)

    # 3. Hospital sync worker pulls with auth
    res_pull = client.get(
        "/api/v1/relay/sync/pull",
        headers={"X-Relay-Sync-Token": "test_sync_token_secret"}
    )
    assert res_pull.status_code == 200
    items = res_pull.json()
    assert len(items) == 1
    assert items[0]["booking_ref"] == "K9MN4X"
    assert items[0]["payload_ciphertext"] == "ENCRYPTED_AES256_GCM_CIPHERTEXT_BLOB..."
    # Ensure phone number was NOT stored in plain text
    assert "9876543210" not in items[0]["phone_hmac"]
    assert len(items[0]["phone_hmac"]) == 64

    # 4. Hospital acknowledges receipt -> relay purges data
    res_ack = client.post(
        "/api/v1/relay/sync/ack",
        json={"acknowledged_ids": ["rel-uuid-001"]},
        headers={"X-Relay-Sync-Token": "test_sync_token_secret"}
    )
    assert res_ack.status_code == 200
    ack_data = res_ack.json()
    assert ack_data["acknowledged_count"] == 1
    assert ack_data["purged_count"] == 1

    # 5. Subsequent pull yields empty list
    res_pull2 = client.get(
        "/api/v1/relay/sync/pull",
        headers={"X-Relay-Sync-Token": "test_sync_token_secret"}
    )
    assert res_pull2.status_code == 200
    assert len(res_pull2.json()) == 0

    # 6. Status check shows synced
    res_status = client.get("/api/v1/relay/status/K9MN4X")
    assert res_status.status_code == 200
    assert res_status.json()["status"] == "SYNCED_TO_HOSPITAL"
