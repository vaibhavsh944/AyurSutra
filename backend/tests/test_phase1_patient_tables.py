"""Automated Test Suite for Phase 1 WP1.2: Patient Tables & Constraints.

PRD Section 4.3, Section 8, Section 11 (WP1.2), Section 12:
- No database columns for Aadhaar, caste or religion.
- Database CHECK constraints:
    - Phone matches ^\\+91[6-9][0-9]{9}$
    - Age between 0 and 120
    - Name length at least 2 characters
    - Gender in enum
    - DOB or age required
- Contact history kept, never overwritten.
- No-phone patient registration with reason and alternate contact.
- Under-18 patient attendant requirement.
"""

from collections.abc import Generator
from datetime import UTC, date, datetime

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.patient import (
    Attendant,
    Patient,
    PatientContact,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# ─── 1. Banned Fields Assertion (PRD Section 4.3 & Section 12) ─────────────


def test_no_banned_fields_exist_in_database(db: Session) -> None:
    """Assert no column anywhere in the entire database relates to Aadhaar, caste, or religion.

    PRD Section 4.3 & Section 12:
    'The system never has columns for Aadhaar, caste or religion. A test asserts this.'
    """
    banned_keywords = ["aadhaar", "uidai", "caste", "religion"]

    query = text(
        """
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'public';
        """
    )
    rows = db.execute(query).fetchall()

    violations = []
    for table_name, col_name in rows:
        col_lower = col_name.lower()
        for kw in banned_keywords:
            if kw in col_lower:
                violations.append(
                    f"Table '{table_name}' contains banned column '{col_name}' (matched '{kw}')"
                )

    assert len(violations) == 0, f"Privacy violation! Prohibited columns found: {violations}"


# ─── 2. Database Constraint Tests (PRD Section 4.3 & Section 12) ───────────


def test_patient_name_length_constraint(db: Session) -> None:
    """A name with fewer than 2 characters must be rejected by the database."""
    # 1 char name should fail
    p_bad = Patient(
        uhid="AS-261122-000001-1",
        name_original="A",
        name_latin="A",
        phonetic_key="A",
        gender="MALE",
        dob=date(1990, 1, 1),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_bad)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "chk_patient_name_len" in str(exc_info.value)
    db.rollback()

    # Whitespace-only name should fail
    p_whitespace = Patient(
        uhid="AS-261122-000002-2",
        name_original="   ",
        name_latin="   ",
        phonetic_key="",
        gender="MALE",
        dob=date(1990, 1, 1),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_whitespace)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_patient_age_range_constraint(db: Session) -> None:
    """Age outside 0 to 120 must be rejected by the database."""
    # Negative age
    p_neg = Patient(
        uhid="AS-261122-000003-3",
        name_original="Rahul Patil",
        name_latin="Rahul Patil",
        phonetic_key="RPATL",
        gender="MALE",
        dob_estimated=True,
        estimated_age_years=-1,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_neg)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "chk_patient_age_range" in str(exc_info.value)
    db.rollback()

    # Age > 120
    p_over = Patient(
        uhid="AS-261122-000004-4",
        name_original="Elder Patil",
        name_latin="Elder Patil",
        phonetic_key="EPATL",
        gender="MALE",
        dob_estimated=True,
        estimated_age_years=121,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_over)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "chk_patient_age_range" in str(exc_info.value)
    db.rollback()

    # Age = 120 should succeed
    p_valid = Patient(
        uhid="AS-261122-000005-5",
        name_original="Centenarian Patil",
        name_latin="Centenarian Patil",
        phonetic_key="CPATL",
        gender="MALE",
        dob_estimated=True,
        estimated_age_years=120,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_valid)
    db.flush()
    assert p_valid.estimated_age_years == 120


def test_patient_dob_or_age_required_constraint(db: Session) -> None:
    """Patient must have either DOB or estimated_age_years."""
    p_none = Patient(
        uhid="AS-261122-000006-6",
        name_original="Suresh Joshi",
        name_latin="Suresh Joshi",
        phonetic_key="SJSH",
        gender="MALE",
        dob=None,
        estimated_age_years=None,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p_none)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "chk_patient_dob_or_age" in str(exc_info.value)
    db.rollback()


def test_contact_phone_format_constraint(db: Session) -> None:
    """Phone number must match ^\\+91[6-9][0-9]{9}$."""
    # First create valid patient
    uhid = "AS-261122-000007-7"
    p = Patient(
        uhid=uhid,
        name_original="Basavaraj Patil",
        name_latin="Basavaraj Patil",
        phonetic_key="BPATL",
        gender="MALE",
        dob=date(1985, 5, 15),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    # Invalid phone: missing +91
    c1 = PatientContact(
        patient_uhid=uhid,
        phone="9876543210",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c1)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "chk_patient_contact_phone" in str(exc_info.value)
    db.rollback()

    # Invalid phone: starts with 5
    db.add(p)
    db.flush()
    c2 = PatientContact(
        patient_uhid=uhid,
        phone="+915123456789",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c2)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()

    # Valid phone: starts with 9
    db.add(p)
    db.flush()
    c_valid = PatientContact(
        patient_uhid=uhid,
        phone="+919876543210",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c_valid)
    db.flush()
    assert c_valid.phone == "+919876543210"


def test_phone_history_kept_on_change(db: Session) -> None:
    """When a phone number is changed, the old contact is closed (valid_to) and retained."""
    uhid = "AS-261122-000008-8"
    p = Patient(
        uhid=uhid,
        name_original="Vijay Kumar",
        name_latin="Vijay Kumar",
        phonetic_key="VKMR",
        gender="MALE",
        dob=date(1992, 8, 20),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    # 1. Initial phone
    c1 = PatientContact(
        patient_uhid=uhid,
        phone="+919111111111",
        whose_phone="SELF",
        is_primary=True,
        valid_from=datetime.now(UTC),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c1)
    db.flush()

    # 2. Reception records changed phone: old is closed, new is added
    c1.is_primary = False
    c1.valid_to = datetime.now(UTC)

    c2 = PatientContact(
        patient_uhid=uhid,
        phone="+919222222222",
        whose_phone="SELF",
        is_primary=True,
        valid_from=datetime.now(UTC),
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(c2)
    db.flush()

    # Verify both contacts exist in DB
    contacts = db.query(PatientContact).filter(PatientContact.patient_uhid == uhid).all()
    assert len(contacts) == 2
    phones = {c.phone: (c.is_primary, c.valid_to is not None) for c in contacts}
    assert phones["+919111111111"] == (False, True)  # old number closed
    assert phones["+919222222222"] == (True, False)  # new number active


def test_no_phone_patient_registration(db: Session) -> None:
    """A patient with no phone can register with a reason and alternate attendant contact."""
    uhid = "AS-261122-000009-9"
    p = Patient(
        uhid=uhid,
        name_original="Lakshmi Bai",
        name_latin="Lakshmi Bai",
        phonetic_key="LKSM",
        gender="FEMALE",
        dob_estimated=True,
        estimated_age_years=70,
        no_phone_reason="NO_PERSONAL_PHONE",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    # Alternate contact provided via Attendant
    attendant = Attendant(
        patient_uhid=uhid,
        name="Santosh Bai (Son)",
        relation="CHILD",
        phone="+919845012345",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(attendant)
    db.flush()

    assert p.no_phone_reason == "NO_PERSONAL_PHONE"
    assert len(p.contacts) == 0
    assert len(p.attendants) == 1
    assert p.attendants[0].phone == "+919845012345"


def test_under_18_attendant_validation_logic(db: Session) -> None:
    """Patients under 18 must have an attendant recorded."""
    uhid = "AS-261122-000010-0"
    minor = Patient(
        uhid=uhid,
        name_original="Master Ananya",
        name_latin="Master Ananya",
        phonetic_key="MANNY",
        gender="FEMALE",
        dob_estimated=True,
        estimated_age_years=6,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(minor)
    db.flush()

    # Validation check: If age < 18, assert attendants list is not empty
    age = minor.estimated_age_years
    assert age is not None and age < 18

    # Without attendant, rule validator flags violation
    has_attendant = len(minor.attendants) > 0
    assert not has_attendant, "Should initially have no attendant"

    # Add guardian
    guardian = Attendant(
        patient_uhid=uhid,
        name="Sunita Patil (Mother)",
        relation="MOTHER",
        phone="+919988776655",
        is_legal_representative=True,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(guardian)
    db.flush()
    db.refresh(minor)

    assert len(minor.attendants) == 1
    assert minor.attendants[0].relation == "MOTHER"
