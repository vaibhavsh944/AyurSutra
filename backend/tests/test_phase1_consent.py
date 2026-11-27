"""Automated Test Suite for Phase 1 WP1.5: Consent Management & Production Guard.

PRD Section 4.5, Section 11 (WP1.5), Section 12:
- Starting in production mode with a TEST ONLY consent version fails with a clear message.
- A missing or older consent version opens the consent screen at check-in.
- A withdrawal adds a row, keeps the old row, and the status shows withdrawn.
- A research No excludes the patient from research exports and does not affect Check In.
"""

import uuid
from collections.abc import Generator
from datetime import date

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.consent import ConsentFormVersion, ConsentRecord
from backend.app.models.patient import Patient
from backend.app.services.consent_service import (
    ProductionConsentGuardError,
    check_production_consent_guard,
    get_active_consent_forms,
    get_patient_consent_summary,
    record_consent,
    withdraw_consent,
)
from backend.app.services.name_service import build_phonetic_key
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_production_guard_aborts_on_test_only_consents(db: Session) -> None:
    """Starting in production mode with a TEST ONLY consent version fails with a clear message.

    PRD Section 4.5 & Section 12:
    'Starting in production mode with a TEST ONLY consent version fails with a clear message.'
    """
    # 1. Non-production mode should pass silently
    check_production_consent_guard(db, is_production=False)

    # 2. Production mode should fail because seeded consent versions are marked is_test_only=True
    with pytest.raises(ProductionConsentGuardError) as exc_info:
        check_production_consent_guard(db, is_production=True)

    err_msg = str(exc_info.value)
    assert "Production start aborted" in err_msg
    assert "TEST ONLY" in err_msg
    assert "KLE legal" in err_msg


def test_missing_or_older_consent_triggers_update(db: Session) -> None:
    """A missing or older consent version flags that consent is required before Check In."""
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-261122-{suffix}-1"

    p = Patient(
        uhid=uhid,
        name_original="Raju Belagavi",
        name_latin="Raju Belagavi",
        phonetic_key=build_phonetic_key("Raju Belagavi"),
        gender="MALE",
        dob=date(1995, 2, 20),
        estimated_age_years=31,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    # 1. Initially, patient has no consents -> needs_consent_update is True
    summary1 = get_patient_consent_summary(db, uhid)
    assert summary1["needs_consent_update"] is True
    assert "GENERAL_TREATMENT" in summary1["missing_required"]
    assert "DATA_NOTICE" in summary1["missing_required"]

    # 2. Record the 2 required consents
    active_forms = {f.consent_type: f for f in get_active_consent_forms(db, "en")}
    gt_form = active_forms["GENERAL_TREATMENT"]
    dn_form = active_forms["DATA_NOTICE"]

    record_consent(
        db=db,
        uhid=uhid,
        consent_type="GENERAL_TREATMENT",
        form_version_id=gt_form.id,
        language="en",
        granted=True,
        given_by_name="Raju Belagavi",
        relation="SELF",
        witness_user_id="reception_1",
        device_id="DEV-01",
    )
    record_consent(
        db=db,
        uhid=uhid,
        consent_type="DATA_NOTICE",
        form_version_id=dn_form.id,
        language="en",
        granted=True,
        given_by_name="Raju Belagavi",
        relation="SELF",
        witness_user_id="reception_1",
        device_id="DEV-01",
    )
    db.flush()

    # Now required consents are satisfied
    summary2 = get_patient_consent_summary(db, uhid)
    assert summary2["needs_consent_update"] is False
    assert len(summary2["missing_required"]) == 0

    # 3. Simulate KLE legal releasing a new version v2.0
    v2_form = ConsentFormVersion(
        consent_type="GENERAL_TREATMENT",
        version_tag="v2.0",
        language="en",
        title="General Treatment Consent v2.0",
        content_text="Updated legal text for treatment",
        status="ACTIVE",
        is_test_only=True,
        created_by="LEGAL",
        created_device="DEV-01",
        updated_by="LEGAL",
    )
    # Retire v1.0
    gt_form.status = "RETIRED"
    db.add(v2_form)
    db.flush()

    # Now patient's signed version (v1.0) is older than active version (v2.0)
    summary3 = get_patient_consent_summary(db, uhid)
    assert summary3["needs_consent_update"] is True
    assert "GENERAL_TREATMENT" in summary3["older_versions"]


def test_consent_withdrawal_appends_row(db: Session) -> None:
    """A withdrawal adds a row, keeps the old row, and the status shows withdrawn."""
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-261122-{suffix}-2"

    p = Patient(
        uhid=uhid,
        name_original="Sunita Deshpande",
        name_latin="Sunita Deshpande",
        phonetic_key=build_phonetic_key("Sunita Deshpande"),
        gender="FEMALE",
        dob=date(1988, 9, 10),
        estimated_age_years=38,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    active_forms = {f.consent_type: f for f in get_active_consent_forms(db, "en")}
    comm_form = active_forms["COMMUNICATION"]

    # 1. Initial consent grant
    record_consent(
        db=db,
        uhid=uhid,
        consent_type="COMMUNICATION",
        form_version_id=comm_form.id,
        language="en",
        granted=True,
        given_by_name="Sunita Deshpande",
        relation="SELF",
        witness_user_id="reception_1",
        device_id="DEV-01",
    )
    db.flush()

    # 2. Withdraw consent
    withdraw_consent(
        db=db,
        uhid=uhid,
        consent_type="COMMUNICATION",
        reason="Patient requested no SMS messages",
        witness_user_id="reception_1",
        device_id="DEV-01",
    )
    db.flush()

    # Verify both rows exist in DB (append-only)
    records = list(
        db.scalars(
            select(ConsentRecord)
            .where(
                ConsentRecord.patient_uhid == uhid,
                ConsentRecord.consent_type == "COMMUNICATION",
            )
            .order_by(ConsentRecord.signed_at.asc())
        ).all()
    )
    assert len(records) == 2
    assert records[0].status == "ACTIVE"
    assert records[0].granted is True
    assert records[1].status == "WITHDRAWN"
    assert records[1].granted is False
    assert records[1].withdrawn_reason == "Patient requested no SMS messages"

    # Current status reported as WITHDRAWN
    summary = get_patient_consent_summary(db, uhid)
    assert summary["current_statuses"]["COMMUNICATION"]["status"] == "WITHDRAWN"


def test_research_refusal_sets_exclusion_flag(db: Session) -> None:
    """A research No excludes the patient from research exports and does not affect Check In."""
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-261122-{suffix}-3"

    p = Patient(
        uhid=uhid,
        name_original="Anand Joshi",
        name_latin="Anand Joshi",
        phonetic_key=build_phonetic_key("Anand Joshi"),
        gender="MALE",
        dob=date(1991, 11, 4),
        estimated_age_years=35,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    active_forms = {f.consent_type: f for f in get_active_consent_forms(db, "en")}
    research_form = active_forms["RESEARCH_AI"]

    # Record refusal (granted=False)
    record_consent(
        db=db,
        uhid=uhid,
        consent_type="RESEARCH_AI",
        form_version_id=research_form.id,
        language="en",
        granted=False,
        given_by_name="Anand Joshi",
        relation="SELF",
        witness_user_id="reception_1",
        device_id="DEV-01",
    )
    db.flush()

    summary = get_patient_consent_summary(db, uhid)
    # Research refusal must flag research opt-out
    assert summary["research_opt_out"] is True
    # But does NOT block check-in (only GENERAL_TREATMENT and DATA_NOTICE are required for care)
    assert "RESEARCH_AI" not in summary["missing_required"]
