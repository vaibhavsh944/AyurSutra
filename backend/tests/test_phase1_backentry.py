"""Unit and Integration Tests for Paper Downtime Back-Entry and Reconciliation (WP1.10).

PRD Phase 1:
- Section 7: Downtime and back-entry
    - Pre-numbered paper forms with reserved downtime range per counter.
    - Records saved with source='BACK_ENTERED' and original_paper_time.
    - Reconcile tool: paper forms counted against records created, differences listed.
- Section 3: Permissions:
    - RECEPTION: backentry:create
    - SUPERVISOR / ADMIN: backentry:reconcile
- Section 12: Acceptance Tests - Downtime and Back-Entry
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.user import AppUser
from backend.app.models.visit import DowntimeReconciliation, Visit
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_role(db: Session, user_id: str, role_id: str) -> str:
    pin = "Pass@12345"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role_id} User",
            role_id=role_id,
            language="en",
            pin_hash=hash_pin(pin),
            active=True,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(user)
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Login for {user_id} failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def test_downtime_uhid_range_validation_and_backentry(db: Session) -> None:
    """PRD Section 7 & Section 12 Acceptance Test:

    Downtime UHID must be within counter's reserved range, saved with source=BACK_ENTERED.
    """
    rec_cookie = _login_role(db, "test_rec_backentry", "RECEPTION")

    # Counter C1 has range AS-D01-0000001-0 to AS-D01-0001000-0
    paper_time = datetime.now(UTC) - timedelta(hours=5)

    # 1. Invalid UHID outside range -> Expect 400 Bad Request
    invalid_payload = {
        "counter_code": "C1",
        "paper_uhid": "AS-D01-0005000-0",  # Outside range
        "paper_form_number": "FORM-D01-0001",
        "original_paper_time": paper_time.isoformat(),
        "patient_name": "Out of Range Patient",
        "gender": "MALE",
        "estimated_age_years": 38,
        "service_code": "OPD_GENERAL",
    }
    res_invalid = client.post(
        "/api/v1/backentry/visits",
        json=invalid_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_invalid.status_code == 400
    assert "outside Counter C1's reserved downtime range" in res_invalid.json()["detail"]

    # 2. Valid UHID inside C1 range -> Expect 200 OK
    suffix = int(uuid.uuid4().hex[:4], 16) % 800 + 100
    valid_uhid = f"AS-D01-0000{suffix:03d}-0"
    valid_payload = {
        "counter_code": "C1",
        "paper_uhid": valid_uhid,
        "paper_form_number": f"FORM-D01-{suffix}",
        "original_paper_time": paper_time.isoformat(),
        "patient_name": f"Downtime Patient {suffix}",
        "gender": "FEMALE",
        "estimated_age_years": 45,
        "service_code": "OPD_GENERAL",
        "phone": "+919876543210",
    }
    res_valid = client.post(
        "/api/v1/backentry/visits",
        json=valid_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_valid.status_code == 200
    data = res_valid.json()
    assert data["patient_uhid"] == valid_uhid
    assert data["source"] == "BACK_ENTERED"
    assert data["paper_form_number"] == f"FORM-D01-{suffix}"
    assert data["token_number"] >= 1

    # Verify visit in database
    v = db.scalars(select(Visit).where(Visit.visit_id == data["visit_id"])).first()
    assert v is not None
    assert v.source == "BACK_ENTERED"
    assert v.paper_form_number == f"FORM-D01-{suffix}"
    assert v.original_paper_time is not None

    # Verify audit event in event_log
    log_entry = db.scalars(
        select(EventLog).where(
            EventLog.action == "BACKENTRY_VISIT",
            EventLog.entity_id == v.visit_id,
        )
    ).first()
    assert log_entry is not None
    assert log_entry.new_value["source"] == "BACK_ENTERED"


def test_reconcile_tool_detects_counts_and_discrepancies(db: Session) -> None:
    """PRD Section 7 & Section 12 Acceptance Test:

    Reconcile lists difference between paper forms counted and records created.
    """
    rec_cookie = _login_role(db, "test_rec_be_rec", "RECEPTION")
    sup_cookie = _login_role(db, "test_sup_be_rec", "SUPERVISOR")

    # Set up dedicated counter test date
    session_date = datetime.now(UTC).date() - timedelta(days=2)
    session_time1 = datetime.combine(session_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=10)
    session_time2 = datetime.combine(session_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=11)

    # Back-enter 2 visits on Counter C2 (range AS-D02-0000001-0 to AS-D02-0001000-0)
    uhid_1 = f"AS-D02-0000{int(uuid.uuid4().hex[:3], 16) % 400 + 100:03d}-0"
    uhid_2 = f"AS-D02-0000{int(uuid.uuid4().hex[:3], 16) % 400 + 500:03d}-0"

    client.post(
        "/api/v1/backentry/visits",
        json={
            "counter_code": "C2",
            "paper_uhid": uhid_1,
            "paper_form_number": "FORM-D02-0010",
            "original_paper_time": session_time1.isoformat(),
            "patient_name": "Reconcile Patient One",
            "gender": "MALE",
            "service_code": "OPD_GENERAL",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )

    client.post(
        "/api/v1/backentry/visits",
        json={
            "counter_code": "C2",
            "paper_uhid": uhid_2,
            "paper_form_number": "FORM-D02-0011",
            "original_paper_time": session_time2.isoformat(),
            "patient_name": "Reconcile Patient Two",
            "gender": "FEMALE",
            "service_code": "OPD_GENERAL",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )

    # Case 1: Reconcile exact match (counted 2 forms, 2 digital records exist)
    res_match = client.post(
        "/api/v1/backentry/reconcile",
        json={
            "counter_code": "C2",
            "session_date": session_date.isoformat(),
            "paper_forms_counted": 2,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert res_match.status_code == 200
    match_data = res_match.json()
    assert match_data["digital_records_count"] == 2
    assert match_data["paper_forms_counted"] == 2
    assert match_data["difference"] == 0
    assert match_data["status"] == "MATCHED"
    assert len(match_data["recorded_visits"]) == 2

    # Case 2: Reconcile discrepancy (counted 3 physical forms, but only 2 digital records)
    res_disc = client.post(
        "/api/v1/backentry/reconcile",
        json={
            "counter_code": "C2",
            "session_date": session_date.isoformat(),
            "paper_forms_counted": 3,
            "reason_for_difference": "One form missing in digital system, staff looking for it",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert res_disc.status_code == 200
    disc_data = res_disc.json()
    assert disc_data["digital_records_count"] == 2
    assert disc_data["paper_forms_counted"] == 3
    assert disc_data["difference"] == -1
    assert disc_data["status"] == "DISCREPANCY"
    assert disc_data["reason_for_difference"] is not None

    # Verify reconciliation recorded in DB
    rec_obj = db.scalars(
        select(DowntimeReconciliation).where(
            DowntimeReconciliation.id == disc_data["reconciliation_id"]
        )
    ).first()
    assert rec_obj is not None
    assert rec_obj.difference == -1


def test_backentry_role_permissions(db: Session) -> None:
    """PRD Section 3: Reception can create back-entries, but only Supervisor/Admin can reconcile."""
    rec_cookie = _login_role(db, "test_rec_perm", "RECEPTION")

    # Reception cannot reconcile -> 403 Forbidden
    res = client.post(
        "/api/v1/backentry/reconcile",
        json={
            "counter_code": "C1",
            "session_date": datetime.now(UTC).date().isoformat(),
            "paper_forms_counted": 5,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "FORBIDDEN"
