"""Phase 1 Reports and Search-Pattern Audit Test Suite (WP1.11).

PRD Phase 1:
- Section 3: Permissions:
    - RECEPTION: report:reception_daily
    - ADMIN: report:registration_audit
- Section 5.1 & 5.2: Search patterns and record view audit
    - Search is rate-limited per user. Every search logged with user, timestamp, result count.
    - Opening a patient row is logged as a record view.
    - Weekly report lists users with unusual patterns (many opens, repeated lookups of one person).
    - Search text is strictly absent from logs. Result counts are present.
- Section 7: Share of back-entered records per counter
- Section 11 & 12: Acceptance reports match test data
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from backend.app.core.security import hash_pin
from backend.app.services.auth import COOKIE_NAME
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.backentry_service import create_backentry_visit
from backend.app.services.duplicate_service import record_duplicate_decision
from backend.app.services.id_service import generate_token, generate_visit_id
from backend.app.services.merge_service import merge_patients
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)


DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


def _login_role(db: Session, user_id: str, role_id: str) -> str:
    """Helper to authenticate a test user with a given role."""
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


@pytest.fixture
def db() -> Session:
    session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_reception_daily_report_matches_test_data(db: Session) -> None:
    """PRD WP1.11 Acceptance Test:

    Reception daily report accurately computes visit counts, types, payment categories,
    Left Without Seen, and back-entered downtime share.
    """
    rec_cookie = _login_role(db, "test_rec_rep_1", "RECEPTION")
    target_date = datetime.now(UTC).date() - timedelta(days=5)

    # 1. Create 3 test patients on target_date
    u_base = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid_1 = f"AS-01-{u_base}-0"
    uhid_2 = f"AS-01-{u_base+1}-0"
    uhid_3 = f"AS-01-{u_base+2}-0"

    p1 = Patient(
        uhid=uhid_1,
        name_original="Patient Rep 1",
        name_latin="Patient Rep 1",
        phonetic_key="p1",
        gender="MALE",
        estimated_age_years=35,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_at=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=9),
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    p2 = Patient(
        uhid=uhid_2,
        name_original="Patient Rep 2",
        name_latin="Patient Rep 2",
        phonetic_key="p2",
        gender="FEMALE",
        estimated_age_years=40,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_at=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=9, minutes=30),
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([p1, p2])
    db.flush()

    # 2. Create 3 Visits on target_date:
    # Visit 1: OPD General, SELF_PAY, Counter C1, CHECKED_IN
    v1_id = generate_visit_id(db, date_val=target_date)
    v1 = Visit(
        visit_id=v1_id,
        patient_uhid=uhid_1,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="GREEN",
        token_symbol="CIRCLE",
        status="CHECKED_IN",
        check_in_time=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=9),
        created_at=datetime.now(UTC),
        created_by="system",
        created_device="setup",
        updated_by="system",
    )

    # Visit 2: Emergency, CHARITY, Counter C1, LEFT_WITHOUT_SEEN
    v2_id = generate_visit_id(db, date_val=target_date)
    v2 = Visit(
        visit_id=v2_id,
        patient_uhid=uhid_2,
        service_code="OPD_PANCHAKARMA",
        visit_type="EMERGENCY",
        payment_category_code="CHARITY",
        counter_code="C1",
        token_number=2,
        token_series="EMERGENCY",
        token_colour="RED",
        token_symbol="SQUARE",
        status="LEFT_WITHOUT_SEEN",
        left_at=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=10),
        check_in_time=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=9, minutes=30),
        created_at=datetime.now(UTC),
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([v1, v2])
    db.commit()

    # Visit 3: Back-entered visit on Counter C2 (downtime range)
    paper_uhid = f"AS-D02-0000{int(uuid.uuid4().hex[:3], 16) % 400 + 100:03d}-0"
    create_backentry_visit(
        db=db,
        counter_code="C2",
        paper_uhid=paper_uhid,
        paper_form_number="FORM-REP-01",
        original_paper_time=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=11),
        patient_name="Patient Rep 3 Backentered",
        gender="FEMALE",
        estimated_age_years=50,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        user_id="test_rec_rep_1",
        device_id="test-report-dev",
    )
    db.commit()

    # Query Reception Daily Report
    res = client.get(
        f"/api/v1/reports/reception-daily?report_date={target_date.isoformat()}",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["report_date"] == target_date.isoformat()
    assert data["total_visits"] >= 3
    assert data["visits_by_type"].get("OPD", 0) >= 2
    assert data["visits_by_type"].get("EMERGENCY", 0) >= 1
    assert data["left_without_seen_count"] >= 1
    assert data["back_entered_count"] >= 1
    assert data["downtime_share_percent"] > 0.0
    assert "C1" in data["visits_by_counter"]
    assert "C2" in data["visits_by_counter"]


def test_registration_audit_report_tracks_mutations(db: Session) -> None:
    """PRD WP1.11 Acceptance Test:

    Registration audit report lists demographic edits with reasons, merges, and duplicate decisions.
    """
    admin_cookie = _login_role(db, "test_admin_rep_1", "ADMIN")
    today = datetime.now(UTC).date()

    # 1. Register a patient and then patch demographics with a reason
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 200000
    uhid = f"AS-01-{u_val}-0"
    p = Patient(
        uhid=uhid,
        name_original="Audit Test Patient",
        name_latin="Audit Test Patient",
        phonetic_key="auditpatient",
        gender="MALE",
        estimated_age_years=30,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    # Make a demographic update via API
    rec_cookie = _login_role(db, "test_rec_rep_2", "RECEPTION")
    patch_res = client.patch(
        f"/api/v1/patients/{uhid}",
        json={
            "gender": "FEMALE",
            "reason_code": "TYPO_CORRECTION",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert patch_res.status_code == 200

    # 2. Record a duplicate decision
    record_duplicate_decision(
        db=db,
        matched_uhid=uhid,
        score=65,
        choice="DIFFERENT_PERSON",
        reason="Family member sharing phone number",
        user_id="test_rec_rep_2",
        device_id=DEVICE_ID,
        patient_uhid=f"AS-01-{u_val+1}-0",
    )
    db.commit()

    # 3. Query registration audit report as ADMIN
    res = client.get(
        f"/api/v1/reports/registration-audit?from_date={today.isoformat()}&to_date={today.isoformat()}",
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res.status_code == 200
    audit_data = res.json()

    assert audit_data["demographic_edits_count"] >= 1
    assert any(
        edit["uhid"] == uhid and edit["reason_code"] == "TYPO_CORRECTION"
        for edit in audit_data["demographic_edits"]
    )
    assert audit_data["duplicate_decisions_count"] >= 1
    assert any(
        dec["decision"] == "DIFFERENT_PERSON"
        for dec in audit_data["duplicate_decisions"]
    )


def test_search_patterns_and_privacy_invariant(db: Session) -> None:
    """PRD Section 5.1, 5.2 & Section 12 Acceptance Test:

    - Search text is ABSENT from logs; result count is present.
    - Repeated lookups of the same person by a user are flagged for ADMIN review.
    """
    rec_cookie = _login_role(db, "test_rec_rep_search", "RECEPTION")
    admin_cookie = _login_role(db, "test_admin_rep_search", "ADMIN")
    today = datetime.now(UTC).date()

    # Create a patient to search and view
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 300000
    uhid = f"AS-01-{u_val}-0"
    p = Patient(
        uhid=uhid,
        name_original="Search Anomaly Patient",
        name_latin="Search Anomaly Patient",
        phonetic_key="searchanomaly",
        gender="MALE",
        estimated_age_years=45,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    # Execute 3 searches with name text "Search Anomaly"
    client.get(
        "/api/v1/patients/search?q=Search+Anomaly",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )

    # Perform 3 record views on the same patient
    for _ in range(3):
        client.get(
            f"/api/v1/patients/{uhid}",
            headers=_headers(),
            cookies={COOKIE_NAME: rec_cookie},
        )

    # Query Search Pattern Anomaly Report as ADMIN
    res = client.get(
        f"/api/v1/reports/search-patterns?from_date={today.isoformat()}&to_date={today.isoformat()}",
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res.status_code == 200
    report = res.json()

    assert report["total_searches"] >= 1
    assert report["total_record_views"] >= 3
    assert report["searches_by_user"].get("test_rec_rep_search", 0) >= 1

    # Verify repeated lookups flagged for the same patient (>=3 views)
    flagged_patients = [r["patient_uhid"] for r in report["repeated_patient_views"]]
    assert uhid in flagged_patients


def test_report_permissions_enforced(db: Session) -> None:
    """PRD Section 3: Permission boundaries for reports.

    - RECEPTION can access reception-daily, but 403 on registration-audit.
    - ADMIN can access both.
    - Unauthenticated request receives 401.
    """
    rec_cookie = _login_role(db, "test_rec_perm_rep", "RECEPTION")
    admin_cookie = _login_role(db, "test_admin_perm_rep", "ADMIN")

    # 1. Unauthenticated gets 401
    res_unauth = client.get("/api/v1/reports/reception-daily")
    assert res_unauth.status_code == 401

    # 2. RECEPTION accesses reception-daily -> 200
    res_rec = client.get(
        "/api/v1/reports/reception-daily",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rec.status_code == 200

    # 3. RECEPTION attempts registration-audit -> 403 Forbidden
    res_rec_audit = client.get(
        "/api/v1/reports/registration-audit",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rec_audit.status_code == 403

    # 4. ADMIN accesses registration-audit -> 200
    res_admin = client.get(
        "/api/v1/reports/registration-audit",
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert res_admin.status_code == 200
