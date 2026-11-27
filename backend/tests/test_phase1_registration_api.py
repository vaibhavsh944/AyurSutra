"""Integration Tests for Phase 1 Registration, Consents, Visits, and Live Queue API (WP1.8).

PRD Phase 1:
- Section 4.1: Returning-patient flow (<30s target)
- Section 4.2: New-patient flow (<3min target)
- Section 4.3: Identity fields and under-18 attendant mandatory rule
- Section 4.5: Consents (4 types, versions, withdrawal)
- Section 5.2: Privacy (audit log without raw search text, masked phone for non-reception)
- Section 5.3: Duplicate gate (score >= 80 blocks saving unless decision recorded)
- Section 6.2: Thermal slip 80mm with zero-PII QR and reprint logging
- Section 6.3: Live queue sorting (EMERGENCY -> VIP -> PRIORITY -> OPD) and Left Without Seen
- Section 12: Acceptance tests for registration & visits
"""

import uuid
from collections.abc import Generator

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.patient import DuplicateDecision, Patient, PatientContact
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.consent_service import get_active_consent_forms
from fastapi.testclient import TestClient
from sqlalchemy import desc, select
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


def test_patient_search_and_privacy_logging(db: Session) -> None:
    """Verify patient search returns matches and event_log does NOT store raw search text (PRD Section 5.2)."""
    rec_cookie = _login_role(db, "test_rec_search", "RECEPTION")

    # Perform search
    query = "Basavaraj"
    res = client.get(
        f"/api/v1/patients/search?q={query}&limit=5",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)

    # Verify event_log entry does NOT contain raw search text (PRD Section 5.2)
    log_entry = db.scalars(
        select(EventLog)
        .where(EventLog.action == "PATIENT_SEARCH")
        .order_by(desc(EventLog.server_time))
    ).first()
    assert log_entry is not None
    assert log_entry.new_value is not None
    # Ensure raw search string "Basavaraj" is not present in new_value or entity_id
    assert query not in str(log_entry.new_value)
    assert query not in str(log_entry.entity_id)


def test_get_patient_phone_masking_by_role(db: Session) -> None:
    """Verify reception sees full phone, while non-reception sees masked phone (PRD Section 3)."""
    rec_cookie = _login_role(db, "test_rec_mask", "RECEPTION")
    doc_cookie = _login_role(db, "test_doc_mask", "DOCTOR")

    # Create a patient directly
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-260101-{suffix[:4]}-0"
    p = Patient(
        uhid=uhid,
        name_original=f"Test Phone Patient {suffix}",
        name_latin=f"Test Phone Patient {suffix}",
        phonetic_key="TSTPHNPNT",
        gender="MALE",
        estimated_age_years=35,
        status="ACTIVE",
        language="kn",
        created_by="test",
        created_device="test",
        updated_by="test",
    )
    c = PatientContact(
        patient_uhid=uhid,
        phone="+919876543210",
        whose_phone="SELF",
        is_primary=True,
        created_by="test",
        created_device="test",
        updated_by="test",
    )
    db.add(p)
    db.add(c)
    db.commit()

    # 1. Reception view -> Full phone
    res_rec = client.get(
        f"/api/v1/patients/{uhid}",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rec.status_code == 200
    assert res_rec.json()["phone"] == "+919876543210"

    # 2. Doctor view -> Masked phone (PRD Section 3)
    res_doc = client.get(
        f"/api/v1/patients/{uhid}",
        headers=_headers(),
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert res_doc.status_code == 200
    doc_phone = res_doc.json()["phone"]
    assert "3210" in doc_phone
    assert doc_phone != "+919876543210"
    assert "*" in doc_phone


def test_patient_registration_duplicate_gate_and_under_18(db: Session) -> None:
    """Test duplicate detection gate (score >= 80) and under-18 attendant requirement (PRD Section 4.3 & 5.3)."""
    rec_cookie = _login_role(db, "test_rec_create", "RECEPTION")

    suffix = uuid.uuid4().hex[:6]
    test_name = f"Arun Kumar {suffix}"
    test_phone = f"+9198{int(suffix, 16) % 100000000:08d}"

    # Case 1: Under-18 patient without attendant -> Expect 400 Bad Request
    minor_payload = {
        "name": test_name,
        "gender": "M",
        "estimated_age_years": 12,
        "language": "kn",
        "instruction_format": "AUDIO_ONLY",
        "phone": test_phone,
        "whose_phone": "OTHER_RELATIVE",
    }
    res_minor_fail = client.post(
        "/api/v1/patients",
        json=minor_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_minor_fail.status_code == 400
    assert "Attendant name and relation are mandatory" in res_minor_fail.json()["detail"]

    # Case 2: Under-18 patient WITH attendant -> Expect 200 OK
    minor_payload["attendant_name"] = "Kumar Father"
    minor_payload["attendant_relation"] = "FATHER"
    res_minor_ok = client.post(
        "/api/v1/patients",
        json=minor_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_minor_ok.status_code == 200
    minor_uhid = res_minor_ok.json()["uhid"]

    # Case 3: Duplicate Gate - attempt to register the exact same person
    # Score will be >= 80 (exact name, gender, age, phone) -> Expect 409 Conflict
    dup_payload = {
        "name": test_name,
        "gender": "M",
        "estimated_age_years": 12,
        "language": "kn",
        "phone": test_phone,
        "whose_phone": "OTHER_RELATIVE",
        "attendant_name": "Kumar Father",
        "attendant_relation": "FATHER",
    }
    res_dup_blocked = client.post(
        "/api/v1/patients",
        json=dup_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_dup_blocked.status_code == 409
    err_detail = res_dup_blocked.json()["detail"]
    assert err_detail["code"] == "DUPLICATE_PATIENT_SUSPECTED"
    assert err_detail["is_blocking"] is True
    assert err_detail["matched_uhid"] == minor_uhid

    # Case 4: Override duplicate warning by providing duplicate_choice
    dup_payload["duplicate_choice"] = "DIFFERENT_PERSON"
    dup_payload["matched_uhid"] = minor_uhid
    dup_payload["duplicate_reason"] = "CONFIRMED_DIFFERENT_FAMILY"
    res_dup_override = client.post(
        "/api/v1/patients",
        json=dup_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_dup_override.status_code == 200
    new_uhid = res_dup_override.json()["uhid"]
    assert new_uhid != minor_uhid

    # Verify decision recorded in duplicate_decision table
    decision = db.scalars(
        select(DuplicateDecision).where(DuplicateDecision.patient_uhid == new_uhid)
    ).first()
    assert decision is not None
    assert decision.choice == "DIFFERENT_PERSON"


def test_demographic_update_and_contact_history(db: Session) -> None:
    """Verify demographic updates preserve history and old phones with valid_to (PRD Section 4.8)."""
    rec_cookie = _login_role(db, "test_rec_update", "RECEPTION")

    # Create patient
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "name": f"Pooja Patil {suffix}",
        "gender": "F",
        "estimated_age_years": 28,
        "language": "mr",
        "phone": "+919111122221",
        "whose_phone": "SELF",
    }
    res_create = client.post(
        "/api/v1/patients",
        json=payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_create.status_code == 200
    uhid = res_create.json()["uhid"]

    # 1. Update demographics
    update_payload = {
        "name": f"Pooja Deshmukh {suffix}",
        "reason_code": "MARRIAGE_NAME_CHANGE",
    }
    res_update = client.patch(
        f"/api/v1/patients/{uhid}",
        json=update_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_update.status_code == 200
    assert res_update.json()["name_original"] == f"Pooja Deshmukh {suffix}"

    # 2. Add new phone contact
    new_phone_payload = {
        "phone": "+919999988888",
        "whose_phone": "SELF",
    }
    res_contact = client.post(
        f"/api/v1/patients/{uhid}/contacts",
        json=new_phone_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_contact.status_code == 200

    # 3. Verify contact history in database
    contacts = db.scalars(
        select(PatientContact)
        .where(PatientContact.patient_uhid == uhid)
        .order_by(PatientContact.created_at)
    ).all()
    assert len(contacts) == 2
    # Old phone closed with valid_to
    assert contacts[0].phone == "+919111122221"
    assert contacts[0].valid_to is not None
    assert contacts[0].is_primary is False
    # New phone active
    assert contacts[1].phone == "+919999988888"
    assert contacts[1].valid_to is None
    assert contacts[1].is_primary is True


def test_consent_summary_and_recording(db: Session) -> None:
    """Verify consent summary and recording (PRD Section 4.5)."""
    rec_cookie = _login_role(db, "test_rec_consent", "RECEPTION")

    # Get active forms
    res_forms = client.get(
        "/api/v1/consents/current?language=kn",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_forms.status_code == 200
    forms = res_forms.json()
    assert len(forms) >= 4
    gen_form = next(f for f in forms if f["consent_type"] == "GENERAL_TREATMENT")

    # Create patient
    suffix = uuid.uuid4().hex[:6]
    p = Patient(
        uhid=f"AS-260101-{suffix[:4]}-0",
        name_original=f"Consent Patient {suffix}",
        name_latin=f"Consent Patient {suffix}",
        phonetic_key="CNSNTPTNT",
        gender="FEMALE",
        estimated_age_years=40,
        status="ACTIVE",
        language="kn",
        created_by="test",
        created_device="test",
        updated_by="test",
    )
    db.add(p)
    db.commit()

    # Check summary before consent -> Needs consent
    res_summary1 = client.get(
        f"/api/v1/patients/{p.uhid}/consents/summary",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_summary1.status_code == 200
    assert res_summary1.json()["needs_consent_update"] is True
    assert "GENERAL_TREATMENT" in res_summary1.json()["missing_required"]

    # Record consent
    record_payload = {
        "consent_type": "GENERAL_TREATMENT",
        "form_version_id": gen_form["id"],
        "language": "kn",
        "granted": True,
        "given_by_name": p.name_original,
        "relation": "SELF",
    }
    res_rec = client.post(
        f"/api/v1/patients/{p.uhid}/consents",
        json=record_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rec.status_code == 200
    assert res_rec.json()["status"] == "success"


def test_visit_check_in_gates_slip_and_vip_rule(db: Session) -> None:
    """Verify check-in verbal gate, consent precondition, VIP supervisor rule, and thermal slip (PRD Section 4.1, 4.4, 6.2)."""
    rec_cookie = _login_role(db, "test_rec_visit", "RECEPTION")
    sup_cookie = _login_role(db, "test_sup_visit", "SUPERVISOR")

    # 1. Create patient and record required consents
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-260101-{suffix[:4]}-0"
    p = Patient(
        uhid=uhid,
        name_original=f"Visit Checkin Patient {suffix}",
        name_latin=f"Visit Checkin Patient {suffix}",
        phonetic_key="VSTCKNPNT",
        gender="MALE",
        estimated_age_years=52,
        status="ACTIVE",
        language="kn",
        created_by="test",
        created_device="test",
        updated_by="test",
    )
    db.add(p)
    db.commit()

    # Attempt check in before consent recorded -> Expect 428 Precondition Required
    res_no_consent = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "verbal_identity_confirmed": True,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_no_consent.status_code == 428
    assert res_no_consent.json()["detail"]["code"] == "CONSENT_REQUIRED"

    # Grant required consents
    active_forms = get_active_consent_forms(db, language="kn")
    for f in active_forms:
        if f.consent_type in ("GENERAL_TREATMENT", "DATA_NOTICE"):
            client.post(
                f"/api/v1/patients/{uhid}/consents",
                json={
                    "consent_type": f.consent_type,
                    "form_version_id": str(f.id),
                    "language": "kn",
                    "granted": True,
                    "given_by_name": p.name_original,
                    "relation": "SELF",
                },
                headers=_headers(),
                cookies={COOKIE_NAME: rec_cookie},
            )

    # Attempt check in without verbal identity confirmation -> Expect 400 Bad Request
    res_no_verbal = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "verbal_identity_confirmed": False,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_no_verbal.status_code == 400
    assert "verbal identity confirmation" in res_no_verbal.json()["detail"]

    # Attempt VIP check in as regular RECEPTION -> Expect 403 Forbidden
    res_vip_fail = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "verbal_identity_confirmed": True,
            "visit_type": "VIP",
            "priority_reason_code": "VIP",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_vip_fail.status_code == 403

    # VIP check in as SUPERVISOR -> Succeeds
    res_vip_ok = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "verbal_identity_confirmed": True,
            "visit_type": "VIP",
            "priority_reason_code": "VIP",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert res_vip_ok.status_code == 200
    visit_data = res_vip_ok.json()
    assert visit_data["token_number"] >= 1
    assert visit_data["token_colour"] is not None
    assert visit_data["token_symbol"] is not None
    assert visit_data["slip_pdf_base64"] is not None
    assert "AYUR:" in visit_data["slip_raw_text"]
    visit_id = visit_data["visit_id"]

    # Test Reprint slip endpoint
    res_reprint = client.post(
        f"/api/v1/visits/{visit_id}/reprint",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_reprint.status_code == 200
    assert res_reprint.json()["status"] == "reprinted"
    assert res_reprint.json()["reprint_count"] == 1

    # Test Live Queue endpoint
    res_queue = client.get(
        "/api/v1/queue",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_queue.status_code == 200
    queue = res_queue.json()
    assert any(q["visit_id"] == visit_id for q in queue)

    # Test Mark Left Without Seen endpoint
    res_left = client.post(
        f"/api/v1/visits/{visit_id}/left",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_left.status_code == 200
    assert res_left.json()["status"] == "LEFT_WITHOUT_SEEN"

    # Verify visit status in DB
    v = db.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
    assert v is not None
    assert v.status == "LEFT_WITHOUT_SEEN"
    assert v.left_at is not None
