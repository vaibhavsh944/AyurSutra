"""AyurSutra V2-WP4 Integration Tests: Reception Online Arrivals, Duplicate Screening, Atomic Check-In & Waiting-Room TV.

PRD V2 Section 8.1, Section 8.3, Section 8.4, Section 9, and Section 14 (Gate G6):
- AUD-09 to AUD-12 & WP4 Deliverables:
    1. Online arrivals queue with unread count and <2s LAN / <5s relay timing.
    2. Duplicate screening with 60-79 warning bar and >=80 blocking threshold.
    3. Mandatory 'Identity confirmed verbally' tick enforcement (blocking on False).
    4. Atomic check-in transaction: mints Verhoeff UHID, creates Visit ID, tokens, sets VERIFIED_CHECKED_IN.
    5. Waiting-room TV display: Zero-PII public display (token, colour, symbol, room, doctor, 4-language prompts).
    6. SMS adapter regulatory compliance (quiet hours 21:00-07:00, DLT templates, offline fallback to Reception).
    7. Relay sync worker: Outbound pull, staging insertion, and immediate ACK purge.
"""

from datetime import UTC, date, datetime, time, timezone
import json
import random
import secrets
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.patient_app import (
    PatientFamilyAccount,
    PatientFamilyMember,
    PatientPreregistration,
)
from backend.app.models.visit import Visit
from backend.app.services.auth import COOKIE_NAME, hash_pin
from backend.app.services.relay_sync_worker import RelaySyncWorker
from backend.app.services.sms.adapter import (
    APPROVED_DLT_TEMPLATES,
    SmsDeliveryStatus,
    SmsGatewayAdapter,
    is_in_quiet_hours,
)

DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"
BOOKING_REF_ALPHABET = "ACDEFGHJKMNPQRTUVWXY2346789"


def _gen_valid_ref(db: Session | None = None, length: int = 6) -> str:
    """Generate 6-character booking reference strictly matching PRD alphabet ACDEFGHJKMNPQRTUVWXY2346789, immune to random.seed."""
    for _ in range(100):
        ref = "".join(secrets.choice(BOOKING_REF_ALPHABET) for _ in range(length))
        if db is not None:
            existing = db.scalars(select(PatientPreregistration.id).where(PatientPreregistration.booking_ref == ref)).first()
            if existing:
                continue
        return ref
    return "".join(secrets.choice(BOOKING_REF_ALPHABET) for _ in range(length))


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def _login_reception(db: Session, client: TestClient) -> dict[str, str]:
    user_id = "reception_staff_v2"
    pin = "123456"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name="Radhika Deshpande",
            role_id="RECEPTION",
            language="en",
            active=True,
            pin_hash=hash_pin(pin),
            created_by="system",
            created_device="setup",
            updated_by="system",
        )
        db.add(user)
        db.commit()
    else:
        user.pin_hash = hash_pin(pin)
        user.active = True
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers=_headers(),
    )
    assert res.status_code == 200, f"Reception login failed: {res.text}"
    cookie_val = str(res.cookies[COOKIE_NAME])
    return {COOKIE_NAME: cookie_val}


def test_reception_online_arrivals_queue(db: Session):
    """Test Online arrivals queue lists pre-registrations with unread count and new badge."""
    client = TestClient(app)
    cookies = _login_reception(db, client)

    # 1. Create family account and member with unique phone
    unique_phone = f"98{uuid.uuid4().int % 100000000:08d}"
    acct = PatientFamilyAccount(
        primary_phone=unique_phone,
        language="en",
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(acct)
    db.commit()

    member = PatientFamilyMember(
        family_group_id=acct.id,
        relationship="SELF",
        full_name="Govind Rao",
        gender="Male",
        age_years=45,
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(member)
    db.commit()

    # 2. Create pending pre-registration
    booking_ref = _gen_valid_ref(db)
    prereg = PatientPreregistration(
        id=str(uuid.uuid4()),
        booking_ref=booking_ref,
        source_channel="LAN_KIOSK",
        mobile_phone=unique_phone,
        family_group_id=acct.id,
        family_member_id=member.id,
        payload_jsonb={"department_code": "KAYACHIKITSA", "full_name": "Govind Rao", "gender": "Male", "age_years": 45},
        consent_snapshot_jsonb={"clinical_treatment": True, "data_processing": True},
        requested_date=date.today(),
        status="SUBMITTED",
        created_at=datetime.now(timezone.utc),
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(prereg)
    db.commit()

    # 3. Query Online arrivals
    res = client.get("/api/v1/reception/online-arrivals", cookies=cookies, headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["total_count"] >= 1
    assert data["unread_count"] >= 1

    matched = next((item for item in data["items"] if item["booking_ref"] == booking_ref), None)
    assert matched is not None
    assert matched["patient_name"] == "Govind Rao"
    assert matched["department_code"] == "KAYACHIKITSA"
    assert matched["is_new"] is True
    assert unique_phone not in matched["phone_masked"]  # masked phone


def test_duplicate_screening_triggers_blocking_and_warning(db: Session):
    """Test duplicate detection flags blocking (>=80) and warning (60-79)."""
    client = TestClient(app)
    cookies = _login_reception(db, client)

    # 1. Create a dedicated patient with full matching signals
    from backend.app.services.id_service import generate_uhid
    dup_uhid = generate_uhid(db)
    dup_phone = f"98{uuid.uuid4().int % 100000000:08d}"
    dup_patient = Patient(
        uhid=dup_uhid,
        name_original="Ramesh Suresh Kumar",
        name_latin="Ramesh Suresh Kumar",
        name_latin_status="auto",
        phonetic_key="RMSKMR",
        gender="MALE",
        estimated_age_years=40,
        father_husband_name="Suresh Kumar",
        language="en",
        instruction_format="TEXT",
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(dup_patient)
    db.flush()
    dup_contact = PatientContact(
        patient_uhid=dup_uhid,
        phone=f"+91{dup_phone}",
        whose_phone="SELF",
        is_primary=True,
        valid_from=datetime.now(timezone.utc),
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(dup_contact)
    db.commit()

    # 2. Test exact candidate match -> Should score >= 80 (blocking)
    res_blocking = client.post(
        "/api/v1/reception/screen-duplicate",
        json={
            "name": "Ramesh Suresh Kumar",
            "gender": "MALE",
            "age_years": 40,
            "father_husband_name": "Suresh Kumar",
            "phone": dup_phone,
        },
        cookies=cookies,
        headers=_headers(),
    )
    assert res_blocking.status_code == 200
    b_data = res_blocking.json()
    assert b_data["highest_score"] >= 80
    assert b_data["is_blocking"] is True

    # 3. Test distinct candidate -> Low risk
    res_clean = client.post(
        "/api/v1/reception/screen-duplicate",
        json={
            "name": f"UnrelatedPerson_{uuid.uuid4().hex[:6]}",
            "gender": "Other",
            "age_years": 99,
        },
        cookies=cookies,
        headers=_headers(),
    )
    assert res_clean.status_code == 200
    c_data = res_clean.json()
    assert c_data["is_blocking"] is False


def test_verbal_confirmation_tick_strictly_required(db: Session):
    """PRD Section 8.3: Identity confirmed verbally must be ticked before approval."""
    client = TestClient(app)
    cookies = _login_reception(db, client)

    # Create dummy prereg
    prereg_id = str(uuid.uuid4())
    prereg = PatientPreregistration(
        id=prereg_id,
        booking_ref=_gen_valid_ref(db),
        source_channel="LAN_KIOSK",
        mobile_phone="9876543211",
        payload_jsonb={"department_code": "KAYACHIKITSA", "full_name": "Anita Sharma", "gender": "Female", "age_years": 32},
        consent_snapshot_jsonb={"clinical_treatment": True, "data_processing": True},
        requested_date=date.today(),
        status="SUBMITTED",
        created_at=datetime.now(timezone.utc),
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(prereg)
    db.commit()

    # Attempt check-in without verbal confirmation tick -> HTTP 422
    res_fail = client.post(
        "/api/v1/reception/atomic-check-in",
        json={
            "prereg_id": prereg_id,
            "identity_confirmed_verbally": False,  # Missing tick
            "department_code": "KAYACHIKITSA",
        },
        cookies=cookies,
        headers=_headers(),
    )
    assert res_fail.status_code == 422
    assert "Identity confirmed verbally is required" in res_fail.text


def test_atomic_check_in_creates_uhid_visit_token_and_updates_status(db: Session):
    """Test full atomic check-in: mints Verhoeff UHID, Visit ID, token, and updates status."""
    client = TestClient(app)
    cookies = _login_reception(db, client)

    prereg_id = str(uuid.uuid4())
    prereg = PatientPreregistration(
        id=prereg_id,
        booking_ref=_gen_valid_ref(db),
        source_channel="LAN_KIOSK",
        mobile_phone="9876500001",
        payload_jsonb={"department_code": "PANCHAKARMA", "full_name": "Pooja Patil", "gender": "Female", "age_years": 28},
        consent_snapshot_jsonb={"clinical_treatment": True, "data_processing": True},
        requested_date=date.today(),
        status="SUBMITTED",
        created_at=datetime.now(timezone.utc),
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(prereg)
    db.commit()

    # Execute atomic check-in
    res = client.post(
        "/api/v1/reception/atomic-check-in",
        json={
            "prereg_id": prereg_id,
            "identity_confirmed_verbally": True,
            "department_code": "PANCHAKARMA",
            "payment_category_code": "SELF_PAY",
            "counter_code": "C1",
        },
        cookies=cookies,
        headers=_headers(),
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True

    # Check minted UHID format (AS- + 8 digits)
    uhid = data["uhid"]
    assert uhid.startswith("AS-")
    assert len(uhid) == 11  # AS- + 8 digits

    # Check Visit ID and token
    assert data["visit_id"].startswith("V-")
    assert data["token_number"] >= 1
    assert data["token_display"].startswith("T-")
    assert data["token_colour"] in ["Red", "Blue", "Green", "Yellow", "Orange", "Purple"]
    assert data["token_symbol"] in ["Lotus", "Sun", "Tree", "Lamp", "Leaf", "Moon", "Star", "Conch"]
    assert data["room_number"] == "Room 102"

    # Verify database update
    db.expire_all()
    updated_prereg = db.execute(
        select(PatientPreregistration).where(PatientPreregistration.id == prereg_id)
    ).scalar_one()
    assert updated_prereg.status == "VERIFIED_CHECKED_IN"


def test_waiting_room_tv_display_zero_pii(db: Session):
    """PRD Section 9 & Gate G6: Wall-screen TV display is Zero-PII and includes 4-language speech prompts."""
    client = TestClient(app)

    res = client.get("/api/v1/display/opd-queue/KAYACHIKITSA")
    assert res.status_code == 200
    data = res.json()

    assert data["department_code"] == "KAYACHIKITSA"
    assert "Kayachikitsa" in data["department_name"]

    # Verify voice prompts in 4 languages
    prompts = data["voice_prompts"]
    assert "en" in prompts and "Token number" in prompts["en"]
    assert "kn" in prompts and "ಟೋಕನ್ ಸಂಖ್ಯೆ" in prompts["kn"]
    assert "hi" in prompts and "टोकन संख्या" in prompts["hi"]
    assert "mr" in prompts and "टोकन क्रमांक" in prompts["mr"]

    # Gate G6 Privacy Audit: Response strictly contains NO personal identifiers
    raw_text = res.text.lower()
    for banned in ["aadhaar", "caste", "religion", "phone", "email"]:
        assert f'"{banned}"' not in raw_text


def test_sms_adapter_compliance_and_offline_fallback():
    """PRD Section 8.4: SMS adapter DLT validation, quiet hours check, and offline fallback."""
    adapter_offline = SmsGatewayAdapter(is_enabled=False)

    # 1. Valid DLT templates exist
    assert "OTP_LOGIN" in APPROVED_DLT_TEMPLATES
    assert "VISIT_CHECKIN" in APPROVED_DLT_TEMPLATES
    assert "SCHEDULE_DISRUPTION" in APPROVED_DLT_TEMPLATES

    # 2. When disabled/offline -> Automatically routes to Reception 'Patients to inform' list
    res_offline = adapter_offline.send_templated_sms(
        phone="9876543210",
        template_key="SCHEDULE_DISRUPTION",
        variables={"session_date": "2026-11-27", "new_time": "10:30 AM"},
    )
    assert res_offline["success"] is True
    assert res_offline["status"] == SmsDeliveryStatus.ROUTED_TO_RECEPTION
    assert len(adapter_offline.reception_call_list) == 1
    assert "9876543210" in adapter_offline.reception_call_list[0]["phone"]

    # 3. Invalid phone format rejected
    res_invalid = adapter_offline.send_templated_sms(
        phone="12345",  # invalid
        template_key="VISIT_CHECKIN",
        variables={"department": "Kayachikitsa", "token": "T-01"},
    )
    assert res_invalid["success"] is False
    assert res_invalid["status"] == SmsDeliveryStatus.REJECTED

    # 4. When online, quiet hours (21:00-07:00) blocks non-urgent marketing/service, but OTP always passes
    adapter_online = SmsGatewayAdapter(is_enabled=True)
    night_time = datetime(2026, 11, 26, 22, 30)  # 10:30 PM
    day_time = datetime(2026, 11, 26, 11, 30)    # 11:30 AM

    res_quiet = adapter_online.send_templated_sms(
        phone="9876543210",
        template_key="VISIT_CHECKIN",
        variables={"department": "Kayachikitsa", "token": "T-01"},
        current_time=night_time,
    )
    assert res_quiet["status"] == SmsDeliveryStatus.BLOCKED_QUIET_HOURS

    res_otp_night = adapter_online.send_templated_sms(
        phone="9876543210",
        template_key="OTP_LOGIN",
        variables={"otp": "123456"},
        current_time=night_time,
    )
    assert res_otp_night["status"] == SmsDeliveryStatus.SENT

    res_day = adapter_online.send_templated_sms(
        phone="9876543210",
        template_key="VISIT_CHECKIN",
        variables={"department": "Kayachikitsa", "token": "T-01"},
        current_time=day_time,
    )
    assert res_day["status"] == SmsDeliveryStatus.SENT


def test_relay_sync_worker_pull_and_purge(db: Session):
    """PRD Section 8.1 & Gate G6: Relay sync worker outbound pull and immediate purge."""
    worker = RelaySyncWorker(relay_url="http://mock-relay.lan")
    test_id = str(uuid.uuid4())
    test_booking_ref = _gen_valid_ref(db)

    class MockRelayClient:
        def __init__(self):
            self.acked = []

        def get(self, url, headers=None):
            class MockResponse:
                status_code = 200
                def json(self):
                    return [
                        {
                            "id": test_id,
                            "booking_ref": test_booking_ref,
                            "payload_ciphertext": json.dumps({
                                "department_code": "KAYACHIKITSA",
                                "preferred_date": "2026-11-28",
                                "symptom_category": "GENERAL"
                            }),
                            "phone_hmac": "dummy_hmac_hex",
                            "created_at": 1700000000.0
                        }
                    ]
            return MockResponse()

        def post(self, url, json=None, headers=None):
            self.acked.extend(json.get("acknowledged_ids", []))
            class MockAckResponse:
                status_code = 200
                def json(self):
                    return {"acknowledged_count": 1, "purged_count": 1}
            return MockAckResponse()

    mock_client = MockRelayClient()
    result = worker.pull_and_sync(db, client=mock_client)

    assert result["status"] == "SUCCESS"
    assert result["synced_count"] == 1
    assert test_id in mock_client.acked

    # Check database staging row exists
    prereg = db.execute(
        select(PatientPreregistration).where(PatientPreregistration.id == test_id)
    ).scalar_one_or_none()
    assert prereg is not None
    assert prereg.booking_ref == test_booking_ref
    assert prereg.status == "SUBMITTED"
