"""Automated Acceptance Test Suite for AyurSutra V2-WP3: Patient Application & Kiosk Intake.

PRD References:
- Section 8: Patient application, mobile OTP, family profiles, DPDP 4-choice consent, and minor flow.
- Section 8.2: Zero-PII QR pass, 6-character booking reference, banned fields prevention.
- Section 12.3: Database models (patient_preregistration, patient_family_account, patient_family_member, dpdp_rights_request).
- Section 14 (Gates): Gate G6 (Zero-inbound & privacy: no personal identifier in QR code or logs).
"""

from datetime import UTC, date, datetime, timedelta
import json
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.patient_app import (
    DpdpRightsRequest,
    PatientFamilyAccount,
    PatientFamilyMember,
    PatientPreregistration,
)
from backend.app.services.id_service import BOOKING_REF_REGEX
from backend.app.services.transliteration import transliterate_to_english

client = TestClient(app)
settings = get_settings()


@pytest.fixture
def db():
    session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _get_authenticated_patient_headers(phone: str = "9876543210") -> dict[str, str]:
    """Helper to request and verify OTP, returning Bearer auth headers."""
    # 1. Request OTP
    r_otp = client.post("/api/v1/patient-app/auth/otp-request", json={"mobile_phone": phone})
    assert r_otp.status_code == 200, r_otp.text
    data = r_otp.json()
    demo_otp = data.get("demo_otp") or "123456"

    # 2. Verify OTP
    r_verify = client.post("/api/v1/patient-app/auth/otp-verify", json={"mobile_phone": phone, "otp": demo_otp})
    assert r_verify.status_code == 200, r_verify.text
    token = r_verify.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Test 1: Banned Demographic Fields Hard Stop (PRD Section 8.2 & Gate G6)
# ---------------------------------------------------------------------------

def test_g6_banned_fields_rejection_at_api_and_db(db: Session):
    """PRD 8.2: Strictly verify that Aadhaar, caste, or religion fields are rejected."""
    headers = _get_authenticated_patient_headers("9876500001")

    # A: API rejection on payload containing Aadhaar
    bad_payload = {
        "payload": {
            "name": "Test Patient",
            "age_years": 35,
            "gender": "MALE",
            "aadhaar_number": "1234-5678-9012",  # BANNED!
        },
        "consent_snapshot": {
            "general_treatment": True,
            "health_data_processing": True,
        },
    }
    r = client.post("/api/v1/patient-app/preregistrations", json=bad_payload, headers=headers)
    assert r.status_code == 422, f"Expected 422 for Aadhaar, got {r.status_code}: {r.text}"
    detail = r.json()["detail"]
    assert detail["code"] == "BANNED_FIELD_DETECTED"

    # B: API rejection on payload containing caste or religion
    bad_caste_payload = {
        "payload": {
            "name": "Test Patient",
            "age_years": 30,
            "gender": "FEMALE",
            "caste": "General",  # BANNED!
        },
        "consent_snapshot": {
            "general_treatment": True,
            "health_data_processing": True,
        },
    }
    r2 = client.post("/api/v1/patient-app/preregistrations", json=bad_caste_payload, headers=headers)
    assert r2.status_code == 422
    assert r2.json()["detail"]["code"] == "BANNED_FIELD_DETECTED"

    # C: DB check constraint chk_prereg_no_banned_fields rejection
    with pytest.raises(Exception) as exc_info:
        db.execute(
            text("""
                INSERT INTO patient_preregistration (
                    id, booking_ref, source_channel, mobile_phone, payload_jsonb,
                    consent_snapshot_jsonb, requested_date, status, created_by, updated_by
                ) VALUES (
                    gen_random_uuid(), 'ACD234', 'LAN_KIOSK', '9876500001',
                    '{"name": "Direct DB Insert", "religion": "Hindu"}',
                    '{"general_treatment": true, "health_data_processing": true}',
                    CURRENT_DATE, 'SUBMITTED', 'test', 'test'
                )
            """)
        )
        db.commit()
    db.rollback()
    assert "chk_prereg_no_banned_fields" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Test 2: Zero-PII QR Code Verification (PRD Section 8.2 & Gate G6)
# ---------------------------------------------------------------------------

def test_g6_zero_pii_qr_code_contains_no_demographic_data(db: Session):
    """PRD 8.2 & Gate G6: QR holds only {prereg_id, booking_ref, checksum}."""
    headers = _get_authenticated_patient_headers("9876500002")

    valid_intake = {
        "payload": {
            "name": "Secret Patient Name",
            "age_years": 42,
            "gender": "FEMALE",
            "village": "Udupi",
            "district": "Udupi",
            "state": "Karnataka",
        },
        "consent_snapshot": {
            "general_treatment": True,
            "health_data_processing": True,
            "appointment_reminders": True,
            "research_ai": False,
        },
        "requested_date": date.today().isoformat(),
    }
    r = client.post("/api/v1/patient-app/preregistrations", json=valid_intake, headers=headers)
    assert r.status_code == 200, r.text
    resp = r.json()

    qr_str = resp["qr_payload"]
    qr_data = json.loads(qr_str)

    # 1. Must contain ONLY prereg_id, booking_ref, checksum
    allowed_keys = {"prereg_id", "booking_ref", "checksum"}
    assert set(qr_data.keys()) == allowed_keys, f"QR contains unexpected keys: {qr_data.keys()}"

    # 2. Must NOT contain name, phone, age, gender, or diagnosis anywhere in the serialized QR string
    assert "name" not in qr_data
    assert "phone" not in qr_data
    assert "age" not in qr_data
    assert "gender" not in qr_data
    assert "Secret Patient Name" not in qr_str
    assert "9876500002" not in qr_str
    assert "Udupi" not in qr_str
    assert "FEMALE" not in qr_str

    # 3. Booking reference format matches 6 chars
    assert BOOKING_REF_REGEX.match(resp["booking_ref"]), f"Invalid booking ref: {resp['booking_ref']}"


# ---------------------------------------------------------------------------
# Test 3: DPDP Mandatory vs Optional Consent (PRD Section 8.2)
# ---------------------------------------------------------------------------

def test_dpdp_mandatory_consent_blocking_and_optional_non_blocking():
    """PRD 8.2: Mandatory consent blocks submit; optional consent declining never blocks care."""
    headers = _get_authenticated_patient_headers("9876500003")

    base_payload = {
        "payload": {"name": "Consent Test", "age_years": 25, "gender": "MALE"},
    }

    # Case A: Declining General Treatment blocks submit
    base_payload["consent_snapshot"] = {
        "general_treatment": False,  # DECLINED
        "health_data_processing": True,
    }
    r1 = client.post("/api/v1/patient-app/preregistrations", json=base_payload, headers=headers)
    assert r1.status_code == 422
    assert r1.json()["detail"]["code"] == "MANDATORY_CONSENT_DECLINED"

    # Case B: Declining Health Data Processing blocks submit
    base_payload["consent_snapshot"] = {
        "general_treatment": True,
        "health_data_processing": False,  # DECLINED
    }
    r2 = client.post("/api/v1/patient-app/preregistrations", json=base_payload, headers=headers)
    assert r2.status_code == 422
    assert r2.json()["detail"]["code"] == "MANDATORY_CONSENT_DECLINED"

    # Case C: Saying NO to optional SMS and NO to research/AI succeeds!
    base_payload["consent_snapshot"] = {
        "general_treatment": True,
        "health_data_processing": True,
        "appointment_reminders": False,  # NO
        "research_ai": False,  # NO ("Saying No does not affect your care")
    }
    r3 = client.post("/api/v1/patient-app/preregistrations", json=base_payload, headers=headers)
    assert r3.status_code == 200, f"Expected 200 when optional consent is declined: {r3.text}"
    assert r3.json()["status"] == "SUBMITTED"


# ---------------------------------------------------------------------------
# Test 4: Minor Registration Guardian Flow (PRD Section 8.2)
# ---------------------------------------------------------------------------

def test_minor_registration_requires_guardian_details_and_confirmation():
    """PRD 8.2: For patients under 18, guardian name and guardian confirmation are mandatory."""
    headers = _get_authenticated_patient_headers("9876500004")

    # Case A: Minor (age 10) without guardian confirmation -> blocked
    minor_intake_unconfirmed = {
        "payload": {
            "name": "Master Arnav",
            "age_years": 10,
            "gender": "MALE",
        },
        "consent_snapshot": {
            "general_treatment": True,
            "health_data_processing": True,
            "is_minor": True,
            "guardian_name": "Ramesh Kumar",
            "guardian_relation": "FATHER",
            "guardian_confirm": False,  # NOT CONFIRMED
        },
    }
    r1 = client.post("/api/v1/patient-app/preregistrations", json=minor_intake_unconfirmed, headers=headers)
    assert r1.status_code == 422
    assert r1.json()["detail"]["code"] == "GUARDIAN_CONSENT_REQUIRED"

    # Case B: Minor with confirmed guardian -> succeeds
    minor_intake_confirmed = {
        "payload": {
            "name": "Master Arnav",
            "age_years": 10,
            "gender": "MALE",
        },
        "consent_snapshot": {
            "general_treatment": True,
            "health_data_processing": True,
            "is_minor": True,
            "guardian_name": "Ramesh Kumar",
            "guardian_relation": "FATHER",
            "guardian_confirm": True,  # CONFIRMED
        },
    }
    r2 = client.post("/api/v1/patient-app/preregistrations", json=minor_intake_confirmed, headers=headers)
    assert r2.status_code == 200, r2.text
    assert r2.json()["status"] == "SUBMITTED"


# ---------------------------------------------------------------------------
# Test 5: Name Transliteration (PRD Section 8.2 & Gate G3)
# ---------------------------------------------------------------------------

def test_indic_name_transliteration_to_english():
    """PRD 8.2 & Gate G3: Name in Kannada / Devanagari transliterated on server."""
    # Kannada: ಬಸವರಾಜ -> Basavaraja
    kannada_name = "ಬಸವರಾಜ"
    t_kn = transliterate_to_english(kannada_name)
    assert "Basav" in t_kn, f"Expected Basav in '{t_kn}'"

    # Devanagari: सुरेश -> Suresh
    hindi_name = "सुरेश"
    t_hi = transliterate_to_english(hindi_name)
    assert "Suresh" in t_hi or "Sur" in t_hi, f"Expected Suresh in '{t_hi}'"

    # Latin English preserved
    english_name = "Ananya Rao"
    t_en = transliterate_to_english(english_name)
    assert t_en == "Ananya Rao"


# ---------------------------------------------------------------------------
# Test 6: Family Profile Isolation & Management (PRD Section 8.2)
# ---------------------------------------------------------------------------

def test_family_profile_creation_and_member_isolation():
    """PRD 8.2: One phone manages multiple members; unverified phone cannot see members."""
    # 1. Without auth, listing members is blocked
    r_unauth = client.get("/api/v1/patient-app/family/members")
    assert r_unauth.status_code == 401

    # 2. Authenticated user adds self and child
    headers = _get_authenticated_patient_headers("9876500005")

    # Add Self
    r_self = client.post(
        "/api/v1/patient-app/family/members",
        json={"full_name": "Rajesh Sharma", "relationship": "SELF", "age_years": 40, "gender": "MALE"},
        headers=headers,
    )
    assert r_self.status_code == 200
    self_id = r_self.json()["id"]

    # Add Child (Kannada script)
    r_child = client.post(
        "/api/v1/patient-app/family/members",
        json={"full_name": "ಬಸವರಾಜ", "relationship": "CHILD", "age_years": 8, "gender": "MALE"},
        headers=headers,
    )
    assert r_child.status_code == 200
    assert r_child.json()["transliterated_name"] is not None

    # List members
    r_list = client.get("/api/v1/patient-app/family/members", headers=headers)
    assert r_list.status_code == 200
    members = r_list.json()
    assert len(members) >= 2


# ---------------------------------------------------------------------------
# Test 7: DPDP Rights & Grievance Ticketing (PRD Section 8.2)
# ---------------------------------------------------------------------------

def test_dpdp_rights_ticket_submission_and_sla_timeline():
    """PRD 8.2: Ticket tracking with 72-hour acknowledgment and statutory resolution timeline."""
    headers = _get_authenticated_patient_headers("9876500006")

    ticket_in = {
        "request_type": "CORRECTION",
        "details": {"reason": "Update village spelling from Bengaluru North to Yelahanka"},
    }
    r = client.post("/api/v1/patient-app/me/dpdp-requests", json=ticket_in, headers=headers)
    assert r.status_code == 200, r.text
    ticket = r.json()

    assert ticket["ticket_no"].startswith("DPDP-")
    assert ticket["sla_acknowledgment_hours"] == 72
    assert ticket["sla_resolution_days"] == 30
    assert "statutory medical council requirements" in ticket["retention_notice"]

    # List tickets
    r_list = client.get("/api/v1/patient-app/me/dpdp-requests", headers=headers)
    assert r_list.status_code == 200
    assert len(r_list.json()) >= 1
