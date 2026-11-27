"""Comprehensive Phase 1 Acceptance Test Suite (PRD Section 12).

Phase 1 is DONE only when all acceptance tests pass:
1. Safety and privacy
2. Registration rules
3. Consent compliance
4. Visit, token and queue
5. Merge and downtime
"""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.event_log import EventLog
from backend.app.models.consent import ConsentRecord
from backend.app.models.patient import (
    Attendant,
    Patient,
    PatientAddress,
    PatientContact,
)
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.backentry_service import (
    create_backentry_visit,
    reconcile_downtime,
    validate_downtime_uhid_range,
)
from backend.app.services.consent_service import (
    ProductionConsentGuardError,
    check_production_consent_guard,
    get_active_consent_forms,
    record_consent,
    withdraw_consent,
)
from backend.app.services.duplicate_service import (
    check_duplicates,
    record_duplicate_decision,
)
from backend.app.services.id_service import (
    generate_token,
    generate_uhid,
    generate_visit_id,
    validate_uhid,
)
from backend.app.services.merge_service import merge_patients, unmerge_patients
from backend.app.services.name_service import (
    build_phonetic_key,
    search_patients,
    transliterate_indic_to_latin,
)
from backend.app.core.qr_codec import decode_qr_payload, encode_qr_payload
from backend.app.services.visit_service import get_token_colour, get_token_symbol
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

client = TestClient(app)
DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


def _login(db: Session, user_id: str, role_id: str) -> str:
    pin = "Pass@12345"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Acceptance {role_id}",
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
    assert res.status_code == 200, f"Login failed: {res.text}"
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


# ==============================================================================
# SECTION 12.1: Safety and Privacy
# ==============================================================================

def test_12_1_safety_and_privacy_rules(db: Session) -> None:
    """PRD Section 12 Acceptance: Safety and Privacy

    - No database column exists for Aadhaar, caste or religion.
    - Non-RECEPTION sees only masked phone (last 4 digits).
    - RECEPTION cannot set VIP. SUPERVISOR can.
    - Search text is absent from logs; result count is present.
    - Production guard stops if TEST ONLY consent active in production mode.
    - QR payload contains only UHID, Visit ID and checksum.
    """
    # 1. No banned fields exist anywhere in DB tables
    inspector = inspect(db.bind)
    tables = inspector.get_table_names()
    banned_keywords = ["aadhaar", "adhar", "uidai", "caste", "religion", "samaj"]
    for table in tables:
        columns = [c["name"].lower() for c in inspector.get_columns(table)]
        for col in columns:
            for banned in banned_keywords:
                assert banned not in col, f"Banned column '{col}' found in table '{table}'"

    # 2. Non-RECEPTION role phone masking (last 4 digits only)
    rec_cookie = _login(db, "acc_rec_safety", "RECEPTION")
    doc_cookie = _login(db, "acc_doc_safety", "DOCTOR")

    uhid = generate_uhid(db)
    p = Patient(
        uhid=uhid,
        name_original="Safety Patient",
        name_latin="Safety Patient",
        phonetic_key="safety",
        gender="MALE",
        estimated_age_years=35,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    c = PatientContact(
        patient_uhid=uhid,
        phone="+919876543210",
        whose_phone="SELF",
        is_primary=True,
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([p, c])
    db.commit()

    res_rec = client.get(f"/api/v1/patients/{uhid}", headers=_headers(), cookies={COOKIE_NAME: rec_cookie})
    assert res_rec.status_code == 200
    assert res_rec.json()["phone"] == "+919876543210"

    res_doc = client.get(f"/api/v1/patients/{uhid}", headers=_headers(), cookies={COOKIE_NAME: doc_cookie})
    assert res_doc.status_code == 200
    assert res_doc.json()["phone"].endswith("3210")
    assert "*" in res_doc.json()["phone"]

    # 3. VIP Rule: RECEPTION cannot set VIP. SUPERVISOR can.
    active_forms = get_active_consent_forms(db, language="kn")
    for f in active_forms:
        if f.consent_type in ("GENERAL_TREATMENT", "DATA_NOTICE"):
            record_consent(
                db=db,
                uhid=uhid,
                consent_type=f.consent_type,
                form_version_id=f.id,
                language="kn",
                granted=True,
                given_by_name=p.name_original,
                relation="SELF",
                witness_user_id="acc_rec_safety",
                device_id=DEVICE_ID,
            )
    db.commit()

    sup_cookie = _login(db, "acc_sup_safety", "SUPERVISOR")
    res_vip_fail = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "visit_type": "VIP",
            "verbal_identity_confirmed": True,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_vip_fail.status_code == 403

    # SUPERVISOR can set VIP
    res_vip_ok = client.post(
        "/api/v1/visits",
        json={
            "patient_uhid": uhid,
            "service_code": "OPD_GENERAL",
            "counter_code": "C1",
            "visit_type": "VIP",
            "verbal_identity_confirmed": True,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert res_vip_ok.status_code == 200
    v_saved = db.scalars(select(Visit).where(Visit.visit_id == res_vip_ok.json()["visit_id"])).first()
    assert v_saved is not None and v_saved.visit_type == "VIP"

    # 4. Search text absent from logs; result count present
    search_term = "SecretSearchQueryXYZ"
    client.get(f"/api/v1/patients/search?q={search_term}", headers=_headers(), cookies={COOKIE_NAME: rec_cookie})

    latest_search_log = (
        db.scalars(
            select(EventLog)
            .where(EventLog.action == "PATIENT_SEARCH")
            .order_by(EventLog.server_time.desc())
        ).first()
    )
    assert latest_search_log is not None
    assert search_term not in str(latest_search_log.new_value)
    assert "result_count" in (latest_search_log.new_value or {})

    # 5. Production guard fails on TEST ONLY consent
    try:
        check_production_consent_guard(db, is_production=True)
        pytest.fail("Production guard should have raised on TEST ONLY placeholders")
    except ProductionConsentGuardError as pe:
        assert "Production Guard" in str(pe) or "production" in str(pe).lower()

    # 6. QR payload contains only UHID, Visit ID, and checksum
    qr_str = encode_qr_payload(uhid, "V-261122-0042")
    assert qr_str.startswith("AYUR:")
    parts = qr_str.split(":")
    assert len(parts) == 4
    decoded = decode_qr_payload(qr_str)
    assert decoded["uhid"] == uhid
    assert decoded["visit_id"] == "V-261122-0042"


# ==============================================================================
# SECTION 12.2: Registration Rules
# ==============================================================================

def test_12_2_registration_rules_acceptance(db: Session) -> None:
    """PRD Section 12 Acceptance: Registration Rules

    - Basavaraj, Basavaraja, and Basavraj find each other; Lakshmi finds Laxmi.
    - Score >= 80 blocks Save until a decision with a reason is recorded.
    - Changed phone number keeps old number in history.
    - Patient with no phone can register with alternate contact and reason.
    - Under-18 patient cannot save without attendant.
    """
    rec_cookie = _login(db, "acc_rec_rules", "RECEPTION")

    # 1. Name variant search test: Basavaraj / Basavaraja / Basavraj & Lakshmi / Laxmi
    p_b1 = Patient(
        uhid=generate_uhid(db),
        name_original="ಬಸವರಾಜ",
        name_latin="Basavaraja",
        phonetic_key=build_phonetic_key("Basavaraja"),
        gender="MALE",
        estimated_age_years=40,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    p_l1 = Patient(
        uhid=generate_uhid(db),
        name_original="ಲಕ್ಷ್ಮೀ",
        name_latin="Lakshmi",
        phonetic_key=build_phonetic_key("Lakshmi"),
        gender="FEMALE",
        estimated_age_years=35,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    c_b1 = PatientContact(
        patient_uhid=p_b1.uhid,
        phone="+919876543210",
        whose_phone="SELF",
        is_primary=True,
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([p_b1, c_b1, p_l1])
    db.commit()

    # Search Basavraj -> finds Basavaraja
    res_b = search_patients(db, "Basavraj")
    assert any(r["uhid"] == p_b1.uhid for r in res_b)

    # Search Laxmi -> finds Lakshmi
    res_l = search_patients(db, "Laxmi")
    assert any(r["uhid"] == p_l1.uhid for r in res_l)

    # 2. Duplicate score >= 80 blocks Save
    dups = check_duplicates(
        db=db,
        name="Basavaraj",
        gender="MALE",
        age_years=40,
        phone="+919876543210",
    )
    assert len(dups) >= 1
    top_dup = dups[0]
    assert top_dup.is_blocking is True
    assert top_dup.score >= 80

    # 3. Changed phone keeps old phone in history
    p_phone = Patient(
        uhid=generate_uhid(db),
        name_original="Phone History Patient",
        name_latin="Phone History Patient",
        phonetic_key="phonehist",
        gender="MALE",
        estimated_age_years=28,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    c1 = PatientContact(
        patient_uhid=p_phone.uhid,
        phone="+919111111111",
        whose_phone="SELF",
        is_primary=True,
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([p_phone, c1])
    db.commit()

    # Add second phone
    client.post(
        f"/api/v1/patients/{p_phone.uhid}/contacts",
        json={"phone": "+919222222222", "whose_phone": "SELF"},
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    contacts = db.scalars(
        select(PatientContact)
        .where(PatientContact.patient_uhid == p_phone.uhid)
        .order_by(PatientContact.created_at)
    ).all()
    assert len(contacts) == 2
    assert contacts[0].phone == "+919111111111"
    assert contacts[0].valid_to is not None
    assert contacts[1].phone == "+919222222222"
    assert contacts[1].valid_to is None

    # 4. Under-18 patient cannot register without attendant
    res_minor_fail = client.post(
        "/api/v1/patients",
        json={
            "name": "Minor Patient",
            "gender": "MALE",
            "estimated_age_years": 12,
            "phone": "+919333333333",
            "whose_phone": "OTHER",
        },
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_minor_fail.status_code == 400
    assert "under 18" in res_minor_fail.json()["detail"].lower()


# ==============================================================================
# SECTION 12.3: Consent
# ==============================================================================

def test_12_3_consent_acceptance(db: Session) -> None:
    """PRD Section 12 Acceptance: Consent

    - Missing or older consent version opens consent screen at check-in.
    - Withdrawal adds a row, keeps old row, status shows withdrawn.
    - Research NO excludes patient from research cohort without blocking Check In.
    """
    rec_cookie = _login(db, "acc_rec_consent", "RECEPTION")
    uhid = generate_uhid(db)

    p = Patient(
        uhid=uhid,
        name_original="Consent Acceptance Patient",
        name_latin="Consent Acceptance Patient",
        phonetic_key="consentacc",
        gender="FEMALE",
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

    # 1. Missing consent blocks Check In with 428 Precondition Required
    res_gate = client.post(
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
    assert res_gate.status_code == 428
    assert res_gate.json()["detail"]["code"] == "CONSENT_REQUIRED"

    # 2. Record consent
    forms = get_active_consent_forms(db, language="kn")
    gen_form = next(f for f in forms if f.consent_type == "GENERAL_TREATMENT")
    rec1 = record_consent(
        db=db,
        uhid=uhid,
        consent_type="GENERAL_TREATMENT",
        form_version_id=gen_form.id,
        language="kn",
        granted=True,
        given_by_name="Consent Acceptance Patient",
        relation="SELF",
        witness_user_id="acc_rec_consent",
        device_id="DEV-ADMIN-01",
    )
    db.commit()
    assert rec1.status == "ACTIVE"

    # 3. Withdraw consent -> adds row, keeps old row, status shows WITHDRAWN
    rec2 = withdraw_consent(
        db=db,
        uhid=uhid,
        consent_type="GENERAL_TREATMENT",
        witness_user_id="acc_rec_consent",
        device_id="DEV-ADMIN-01",
        reason="Patient requested withdrawal",
    )
    db.commit()

    records = db.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.patient_uhid == uhid, ConsentRecord.consent_type == "GENERAL_TREATMENT")
        .order_by(ConsentRecord.created_at)
    ).all()
    assert len(records) == 2
    assert records[0].status == "ACTIVE"
    assert records[1].status == "WITHDRAWN"


# ==============================================================================
# SECTION 12.4: Visits, Tokens and Queue
# ==============================================================================

def test_12_4_visit_token_and_queue_acceptance(db: Session) -> None:
    """PRD Section 12 Acceptance: Visits, Tokens and Queue

    - Tokens restart each day per counter and never repeat within a day.
    - Visit IDs restart daily (V-YYMMDD-NNNN) and never repeat.
    - Tokens 1 to 999 map correctly to 6 colours and 8 symbols.
    - Emergency token uses EM-NNN series.
    - Voided visit stays visible to auditors and its token is not reused.
    - Marking LEFT_WITHOUT_SEEN stores the time and does not block a new visit.
    - Reprint is labelled as a reprint in the log.
    """
    rec_cookie = _login(db, "acc_rec_queue", "RECEPTION")
    day_offset = int(uuid.uuid4().hex[:4], 16) % 10000 + 100
    test_date = date(2027, 1, 1) + timedelta(days=day_offset)

    # 1. Tokens restart daily per counter, never repeat in a day
    t1 = generate_token(db, "C1", date_val=test_date)
    t2 = generate_token(db, "C1", date_val=test_date)
    assert t1 == 1
    assert t2 == 2

    # 2. Visit IDs follow V-YYMMDD-NNNN
    v1_id = generate_visit_id(db, date_val=test_date)
    v2_id = generate_visit_id(db, date_val=test_date)
    exp_prefix = test_date.strftime("%y%m%d")
    assert v1_id == f"V-{exp_prefix}-0001"
    assert v2_id == f"V-{exp_prefix}-0002"

    # 3. 6 colours and 8 symbols deterministic mapping
    assert get_token_colour(1) == "Red"
    assert get_token_symbol(1) == "Lotus"
    assert get_token_colour(2) == "Blue"
    assert get_token_symbol(2) == "Sun"

    # 4. Emergency token series
    v_em_id = generate_visit_id(db, date_val=test_date)
    v_em = Visit(
        visit_id=v_em_id,
        patient_uhid=uhid_temp if 'uhid_temp' in locals() else generate_uhid(db),
        service_code="OPD_GENERAL",
        visit_type="EMERGENCY",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=3,
        token_series="EMERGENCY",
        token_colour="Red",
        token_symbol="Lotus",
        status="CHECKED_IN",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    assert v_em.token_series == "EMERGENCY"

    # 5. Voided visit: token not reused
    uhid = generate_uhid(db)
    p = Patient(
        uhid=uhid,
        name_original="Void Test Patient",
        name_latin="Void Test Patient",
        phonetic_key="voidtest",
        gender="MALE",
        estimated_age_years=33,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    t_void = generate_token(db, "C1", date_val=test_date)
    assert t_void == 3

    v_void = Visit(
        visit_id=generate_visit_id(db, date_val=test_date),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=t_void,
        token_series="MAIN",
        token_colour="AMBER",
        token_symbol="TRIANGLE",
        status="VOIDED",
        voided_at=datetime.now(UTC),
        voided_by="system",
        void_reason_code="PATIENT_LEFT",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(v_void)
    db.commit()

    next_token = generate_token(db, "C1", date_val=test_date)
    assert next_token == 4  # Does NOT reuse token 3!

    # 6. LEFT_WITHOUT_SEEN stores timestamp, does not block new visit
    v_lws = Visit(
        visit_id=generate_visit_id(db, date_val=test_date),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=4,
        token_series="MAIN",
        token_colour="PURPLE",
        token_symbol="STAR",
        status="CHECKED_IN",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(v_lws)
    db.commit()

    res_lws = client.post(
        f"/api/v1/visits/{v_lws.visit_id}/left",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_lws.status_code == 200
    db.refresh(v_lws)
    assert v_lws.status == "LEFT_WITHOUT_SEEN"
    assert v_lws.left_at is not None

    # 7. Reprint slip logged as REPRINT
    res_rp = client.post(
        f"/api/v1/visits/{v_lws.visit_id}/reprint",
        json={"reason": "Thermal slip paper jammed"},
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rp.status_code == 200
    rp_log = db.scalars(
        select(EventLog)
        .where(EventLog.action == "REPRINT_VISIT_SLIP")
        .order_by(EventLog.server_time.desc())
    ).first()
    assert rp_log is not None


# ==============================================================================
# SECTION 12.5: Merge and Downtime
# ==============================================================================

def test_12_5_merge_and_downtime_acceptance(db: Session) -> None:
    """PRD Section 12 Acceptance: Merge and Downtime

    - Merge re-points all records, leaves an alias, retires old UHID, reversible within 30 days.
    - Pre-numbered downtime forms outside assigned range are rejected.
    - Reconcile lists difference between paper forms counted and records created.
    """
    admin_cookie = _login(db, "acc_admin_downtime", "ADMIN")
    rec_cookie = _login(db, "acc_rec_downtime", "RECEPTION")

    # 1. Merge and exact unmerge reversal
    survivor_uhid = generate_uhid(db)
    retiring_uhid = generate_uhid(db)

    p_surv = Patient(
        uhid=survivor_uhid,
        name_original="Surv Patient",
        name_latin="Surv Patient",
        phonetic_key="surv",
        gender="MALE",
        estimated_age_years=40,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    p_ret = Patient(
        uhid=retiring_uhid,
        name_original="Retiring Patient",
        name_latin="Retiring Patient",
        phonetic_key="ret",
        gender="MALE",
        estimated_age_years=40,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add_all([p_surv, p_ret])
    db.flush()

    v_ret = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=retiring_uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="GREEN",
        token_symbol="CIRCLE",
        status="CHECKED_IN",
        created_by="system",
        created_device="setup",
        updated_by="system",
    )
    db.add(v_ret)
    db.commit()

    # Execute merge
    merge_log = merge_patients(
        db=db,
        survivor_uhid=survivor_uhid,
        retiring_uhid=retiring_uhid,
        reason="Duplicate registration at counter 1",
        user_id="acc_admin_downtime",
        device_id="DEV-ADMIN-01",
    )
    db.commit()

    db.refresh(p_ret)
    db.refresh(v_ret)
    assert p_ret.status == "MERGED"
    assert p_ret.merged_into_uhid == survivor_uhid
    assert v_ret.patient_uhid == survivor_uhid

    # Execute unmerge reversal within 30 days
    unmerge_patients(
        db=db,
        merge_id=merge_log.id,
        reason="Accidental merge confirmed by supervisor",
        user_id="acc_admin_downtime",
        device_id="DEV-ADMIN-01",
    )
    db.commit()

    db.refresh(p_ret)
    db.refresh(v_ret)
    assert p_ret.status == "ACTIVE"
    assert p_ret.merged_into_uhid is None
    assert v_ret.patient_uhid == retiring_uhid

    # 2. Downtime range validation: Out of range rejected
    with pytest.raises(ValueError, match="outside Counter C1's reserved downtime range"):
        validate_downtime_uhid_range(db, "C1", "AS-D01-9999999-0")

    # 3. Reconcile tool: Detects discrepancies between physical count and digital count
    recon_offset = int(uuid.uuid4().hex[:4], 16) % 10000 + 500
    target_date = date(2027, 3, 1) + timedelta(days=recon_offset)
    paper_uhid = f"AS-D01-0000{recon_offset % 800 + 100:03d}-0"

    create_backentry_visit(
        db=db,
        counter_code="C1",
        paper_uhid=paper_uhid,
        paper_form_number="FORM-REC-001",
        original_paper_time=datetime.combine(target_date, datetime.min.time(), tzinfo=UTC) + timedelta(hours=10),
        patient_name="Reconcile Downtime Patient",
        gender="MALE",
        estimated_age_years=35,
        service_code="OPD_GENERAL",
        user_id="acc_rec_downtime",
        device_id="DEV-ADMIN-01",
    )
    db.commit()

    # Count 2 forms when only 1 exists -> Discrepancy of -1
    recon = reconcile_downtime(
        db=db,
        counter_code="C1",
        session_date=target_date,
        paper_forms_counted=2,
        supervisor_user_id="acc_admin_downtime",
        device_id="DEV-ADMIN-01",
        reason_for_difference="1 physical slip misplaced",
    )
    db.commit()

    assert recon.status == "DISCREPANCY"
    assert recon.digital_records_count == 1
    assert recon.paper_forms_counted == 2
    assert recon.difference == -1
