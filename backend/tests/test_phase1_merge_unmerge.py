"""Unit and Integration Tests for Patient Merge, Unmerge, Temporary Records, and Duplicate Review (WP1.9).

PRD Phase 1:
- Section 4.7: Emergency registration & temporary records (> 24 hours review)
- Section 5.5: Duplicate Resolution & Patient Merges
    - Survivor UHID kept, retiring UHID stored as alias.
    - All visits, contacts, attendants, consents, addresses re-pointed in one atomic transaction.
    - Moved row IDs recorded for exact reversible unmerge.
    - Unmerge permitted within 30-day window.
- Section 3: ADMIN permissions: patient:merge, patient:unmerge, duplicate:review
- Section 12: Acceptance Tests - Merge and Unmerge Reversal Test
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.patient import (
    Attendant,
    DuplicateDecision,
    Patient,
    PatientAlias,
    PatientContact,
    PatientMergeLog,
)
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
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


def _login_admin(db: Session) -> str:
    user_id = "admin"
    pin = "Admin@123"
    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _login_reception(db: Session) -> str:
    user_id = "test_rec_merge"
    pin = "Rec@12345"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name="Reception Staff",
            role_id="RECEPTION",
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
    assert res.status_code == 200, f"Reception login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def _create_patient(db: Session, name: str, status: str = "ACTIVE") -> Patient:
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-260101-{suffix[:4]}-0"
    p = Patient(
        uhid=uhid,
        name_original=name,
        name_latin=name,
        phonetic_key="TSTPNT",
        gender="MALE",
        estimated_age_years=42,
        status=status,
        language="kn",
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    db.add(p)
    db.commit()
    return p


def test_merge_and_exact_unmerge_reversal(db: Session) -> None:
    """PRD Section 5.5 & Section 12 Acceptance Test:

    A merge re-points all records, keeps the alias, and an unmerge restores the exact earlier state.
    """
    admin_cookie = _login_admin(db)

    # 1. Create Patient A (Survivor) and Patient B (Retiring)
    survivor = _create_patient(db, "Basavaraj Survivor Patil")
    retiring = _create_patient(db, "Basavaraja Retiring Patil")

    # Add child records to Retiring Patient B
    c_retiring = PatientContact(
        patient_uhid=retiring.uhid,
        phone="+919876543210",
        whose_phone="SELF",
        is_primary=True,
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    a_retiring = Attendant(
        patient_uhid=retiring.uhid,
        name="Patil Attendant",
        relation="BROTHER",
        phone="+919876543211",
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    v_retiring = Visit(
        visit_id=f"V-{uuid.uuid4().hex[:6]}",
        patient_uhid=retiring.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=10,
        token_series="MAIN",
        token_colour="Red",
        token_symbol="Lotus",
        check_in_time=datetime.now(UTC),
        status="CHECKED_IN",
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    db.add(c_retiring)
    db.add(a_retiring)
    db.add(v_retiring)
    db.commit()

    # 2. Perform Merge via API (POST /api/v1/admin/merges)
    merge_payload = {
        "survivor_uhid": survivor.uhid,
        "retiring_uhid": retiring.uhid,
        "reason": "Duplicate registration confirmed at counter 1 and counter 2",
    }
    merge_res = client.post(
        "/api/v1/admin/merges",
        json=merge_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert merge_res.status_code == 200
    merge_data = merge_res.json()
    merge_id = merge_data["merge_id"]
    assert merge_data["is_undone"] is False

    # Verify Patient B is marked MERGED
    db.refresh(retiring)
    assert retiring.status == "MERGED"
    assert retiring.merged_into_uhid == survivor.uhid
    assert retiring.merged_at is not None

    # Verify PatientAlias created
    alias = db.scalars(
        select(PatientAlias).where(PatientAlias.alias_uhid == retiring.uhid)
    ).first()
    assert alias is not None
    assert alias.patient_uhid == survivor.uhid

    # Verify child records re-pointed to Survivor
    db.refresh(c_retiring)
    db.refresh(a_retiring)
    db.refresh(v_retiring)
    assert c_retiring.patient_uhid == survivor.uhid
    assert a_retiring.patient_uhid == survivor.uhid
    assert v_retiring.patient_uhid == survivor.uhid

    # Verify audit event in event_log
    merge_event = db.scalars(
        select(EventLog).where(
            EventLog.action == "PATIENT_MERGE",
            EventLog.entity_id == merge_id,
        )
    ).first()
    assert merge_event is not None
    assert merge_event.new_value["survivor_uhid"] == survivor.uhid

    # 3. Perform Unmerge Reversal via API (POST /api/v1/admin/merges/{id}/undo)
    unmerge_payload = {
        "reason": "Unmerging because these are two brothers with same initial",
    }
    unmerge_res = client.post(
        f"/api/v1/admin/merges/{merge_id}/undo",
        json=unmerge_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert unmerge_res.status_code == 200
    unmerge_data = unmerge_res.json()
    assert unmerge_data["is_undone"] is True

    # Verify Patient B status restored to ACTIVE
    db.refresh(retiring)
    assert retiring.status == "ACTIVE"
    assert retiring.merged_into_uhid is None
    assert retiring.merged_at is None

    # Verify alias removed
    alias_after = db.scalars(
        select(PatientAlias).where(PatientAlias.alias_uhid == retiring.uhid)
    ).first()
    assert alias_after is None

    # Verify child records restored back to Retiring Patient B
    db.refresh(c_retiring)
    db.refresh(a_retiring)
    db.refresh(v_retiring)
    assert c_retiring.patient_uhid == retiring.uhid
    assert a_retiring.patient_uhid == retiring.uhid
    assert v_retiring.patient_uhid == retiring.uhid

    # Verify unmerge event logged
    unmerge_event = db.scalars(
        select(EventLog).where(
            EventLog.action == "PATIENT_UNMERGE",
            EventLog.entity_id == merge_id,
        )
    ).first()
    assert unmerge_event is not None


def test_merge_validation_errors(db: Session) -> None:
    """Test validation constraints on patient merges."""
    admin_cookie = _login_admin(db)

    p1 = _create_patient(db, "Patient Valid 1")
    p2 = _create_patient(db, "Patient Valid 2")

    # Error 1: Cannot merge patient into themselves
    res_self = client.post(
        "/api/v1/admin/merges",
        json={
            "survivor_uhid": p1.uhid,
            "retiring_uhid": p1.uhid,
            "reason": "Invalid self merge",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res_self.status_code == 400
    assert "Cannot merge a patient into themselves" in res_self.json()["detail"]

    # Error 2: Non-existent UHID
    res_nonexist = client.post(
        "/api/v1/admin/merges",
        json={
            "survivor_uhid": p1.uhid,
            "retiring_uhid": "AS-999999-9999-0",
            "reason": "Non-existent",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res_nonexist.status_code == 400

    # Error 3: Empty reason
    res_no_reason = client.post(
        "/api/v1/admin/merges",
        json={
            "survivor_uhid": p1.uhid,
            "retiring_uhid": p2.uhid,
            "reason": "",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res_no_reason.status_code in (400, 422)


def test_unmerge_30_day_window_expiry(db: Session) -> None:
    """PRD Section 5.5: Unmerge is permitted only within 30-day window."""
    admin_cookie = _login_admin(db)

    p1 = _create_patient(db, "Patient Window 1")
    p2 = _create_patient(db, "Patient Window 2")

    # Create merge record created 35 days ago
    old_time = datetime.now(UTC) - timedelta(days=35)
    merge_log = PatientMergeLog(
        survivor_uhid=p1.uhid,
        retiring_uhid=p2.uhid,
        reason="Old merge 35 days ago",
        moved_record_ids={},
        is_undone=False,
        created_at=old_time,
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    p2.status = "MERGED"
    p2.merged_into_uhid = p1.uhid
    db.add(merge_log)
    db.commit()

    # Attempt unmerge -> Expect 400 window expired
    res = client.post(
        f"/api/v1/admin/merges/{merge_log.id}/undo",
        json={"reason": "Attempting late undo"},
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res.status_code == 400
    assert "Unmerge window of 30 days has expired" in res.json()["detail"]


def test_temporary_emergency_patients_list_older_than_24h(db: Session) -> None:
    """PRD Section 4.7: Emergency temporary records older than 24 hours appear on admin list."""
    admin_cookie = _login_admin(db)

    # 1. Create a recent temporary patient (created 2 hours ago -> should NOT appear)
    p_recent = _create_patient(db, "Unknown male recent", status="TEMPORARY")
    p_recent.created_at = datetime.now(UTC) - timedelta(hours=2)

    # 2. Create an old temporary patient (created 30 hours ago -> MUST appear)
    p_old = _create_patient(db, "Unknown female old", status="TEMPORARY")
    p_old.created_at = datetime.now(UTC) - timedelta(hours=30)
    c = PatientContact(
        patient_uhid=p_old.uhid,
        phone="+919876543210",
        whose_phone="SELF",
        is_primary=True,
        created_by="setup",
        created_device="setup",
        updated_by="setup",
    )
    db.add(c)
    db.commit()

    # Call /api/v1/admin/temporary-patients
    res = client.get(
        "/api/v1/admin/temporary-patients",
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res.status_code == 200
    data = res.json()
    uhids = [item["uhid"] for item in data]

    assert p_old.uhid in uhids
    assert p_recent.uhid not in uhids

    # Verify phone masked to last 4 digits (PRD Section 3 & Section 4.7)
    old_item = next(item for item in data if item["uhid"] == p_old.uhid)
    assert "3210" in old_item["masked_phone"]
    assert old_item["masked_phone"] != "+919876543210"


def test_duplicate_review_list_endpoint(db: Session) -> None:
    """PRD Section 5.3: Duplicate decisions list for ADMIN review."""
    admin_cookie = _login_admin(db)

    # Create sample duplicate decision
    p1 = _create_patient(db, "Decision Patient 1")
    p2 = _create_patient(db, "Decision Patient 2")

    dec = DuplicateDecision(
        patient_uhid=p1.uhid,
        matched_uhid=p2.uhid,
        score=85,
        choice="DIFFERENT_PERSON",
        reason="TWINS",
        user_id="reception_1",
        device_id="DEV-C1",
        created_by="reception_1",
        created_device="DEV-C1",
        updated_by="reception_1",
    )
    db.add(dec)
    db.commit()

    res = client.get(
        "/api/v1/admin/duplicates/review",
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res.status_code == 200
    data = res.json()
    assert any(d["patient_uhid"] == p1.uhid and d["matched_uhid"] == p2.uhid for d in data)


def test_reception_cannot_invoke_merge(db: Session) -> None:
    """PRD Section 3: Only ADMIN can merge patients. RECEPTION gets 403."""
    rec_cookie = _login_reception(db)
    p1 = _create_patient(db, "Perm P1")
    p2 = _create_patient(db, "Perm P2")

    res = client.post(
        "/api/v1/admin/merges",
        json={
            "survivor_uhid": p1.uhid,
            "retiring_uhid": p2.uhid,
            "reason": "Unauthorized attempt",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "FORBIDDEN"
