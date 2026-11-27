"""Test Suite for Vitals, Allergy, and Pregnancy Tracking (WP2.3).

PRD Section 6.2 & Section 15:
- Impossible vitals are rejected by database constraints as well as the screen.
- Fahrenheit entry converted and stored as Celsius.
- Adult BMI calculated.
- Amber alert flags for BP >= 140/90, temp >= 38.0, SpO2 < 94.
- Allergy status mandatory: NO_KNOWN, UNKNOWN, or ALLERGIC.
- Pregnancy status tracked for female patients.
"""

from decimal import Decimal
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.clinical import PatientAllergyStatus, Vitals
from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import (
    AllergyEntryCreate,
    AllergyStatusUpdate,
    PregnancyStatusUpdate,
    VitalsCreate,
)
from backend.app.services.clinical_service import (
    get_patient_allergy_status,
    get_pregnancy_status,
    record_allergy_status,
    record_pregnancy_status,
    record_vitals,
)
from backend.app.services.id_service import generate_visit_id


def _create_patient_and_visit(db: Session, gender: str = "FEMALE", age: int = 28) -> tuple[Patient, Visit]:
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-2"
    p = Patient(
        uhid=uhid,
        name_original="Clinical Test Patient",
        name_latin="Clinical Test Patient",
        phonetic_key="clinicalpat",
        gender=gender,
        estimated_age_years=age,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    v = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="Blue",
        token_symbol="Triangle",
        status="CHECKED_IN",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()
    return p, v


def test_vitals_valid_recording_and_fahrenheit_conversion(db: Session) -> None:
    """PRD Section 6.2: Fahrenheit converts to Celsius, BMI calculated for adults, alert flags saved."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None

    _, v = _create_patient_and_visit(db, gender="MALE", age=30)

    # 100.4 F = 38.0 C (Fever alert)
    # BP 145/95 (High BP alert)
    payload = VitalsCreate(
        weight_kg=Decimal("70.0"),
        height_cm=Decimal("175.0"),
        systolic_bp=145,
        diastolic_bp=95,
        pulse_bpm=76,
        temperature_val=Decimal("100.4"),
        temperature_unit="F",
        spo2_percent=93,  # Alert: < 94
        random_blood_sugar_mg_dl=110,
    )

    vitals = record_vitals(db, doc, "device_d1", v.visit_id, payload)
    assert vitals.weight_kg == Decimal("70.0")
    assert vitals.height_cm == Decimal("175.0")
    assert vitals.temperature_c == Decimal("38.00")
    # BMI = 70 / (1.75 * 1.75) = 22.86
    assert vitals.bmi == Decimal("22.86")

    # Alert flags
    assert vitals.alert_flags.get("bp_high") is True
    assert vitals.alert_flags.get("fever") is True
    assert vitals.alert_flags.get("hypoxia") is True


def test_impossible_vitals_rejected_by_db_constraints(db: Session) -> None:
    """PRD Section 15: Impossible vitals are rejected by the database check constraints."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    _, v = _create_patient_and_visit(db)

    # 1. Systolic not greater than Diastolic
    with pytest.raises(IntegrityError):
        bad_vitals = Vitals(
            patient_uhid=v.patient_uhid,
            visit_id=v.visit_id,
            recorded_by=doc.user_id,
            weight_kg=Decimal("60"),
            height_cm=Decimal("160"),
            systolic_bp=100,
            diastolic_bp=110,  # Impossible: diastolic > systolic
            pulse_bpm=72,
            temperature_c=Decimal("37.0"),
            spo2_percent=98,
            created_by=doc.user_id,
            created_device="test",
            updated_by=doc.user_id,
        )
        db.add(bad_vitals)
        db.commit()
    db.rollback()

    # 2. Impossible weight (> 250 kg)
    with pytest.raises(IntegrityError):
        bad_weight = Vitals(
            patient_uhid=v.patient_uhid,
            visit_id=v.visit_id,
            recorded_by=doc.user_id,
            weight_kg=Decimal("350"),  # Impossible
            height_cm=Decimal("160"),
            systolic_bp=120,
            diastolic_bp=80,
            pulse_bpm=72,
            temperature_c=Decimal("37.0"),
            spo2_percent=98,
            created_by=doc.user_id,
            created_device="test",
            updated_by=doc.user_id,
        )
        db.add(bad_weight)
        db.commit()
    db.rollback()


def test_allergy_status_and_allergen_chips_recording(db: Session) -> None:
    """PRD Section 6.2: Record allergy status and allergen codes (e.g. SESAME)."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    p, _ = _create_patient_and_visit(db)

    payload = AllergyStatusUpdate(
        status="ALLERGIC",
        allergies=[
            AllergyEntryCreate(
                allergen_type="SUBSTANCE",
                allergen_code="SESAME",
                allergen_name="Sesame Oil (Tila Taila)",
                severity="SEVERE",
                reaction_notes="Severe contact dermatitis and itching",
            )
        ],
    )

    rec = record_allergy_status(db, doc, "device_d1", p.uhid, payload)
    assert rec.status == "ALLERGIC"

    status_resp = get_patient_allergy_status(db, p.uhid)
    assert status_resp.has_active_allergy is True
    assert len(status_resp.allergies) == 1
    assert status_resp.allergies[0]["code"] == "SESAME"


def test_pregnancy_status_recording(db: Session) -> None:
    """PRD Section 6.2: Pregnancy status recording for female patients."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    p, v = _create_patient_and_visit(db, gender="FEMALE", age=26)

    payload = PregnancyStatusUpdate(
        status="PREGNANT",
        notes="First trimester, confirmed by scan",
    )

    rec = record_pregnancy_status(db, doc, "device_d1", p.uhid, v.visit_id, payload)
    assert rec.status == "PREGNANT"

    resp = get_pregnancy_status(db, p.uhid)
    assert resp is not None
    assert resp.status == "PREGNANT"
    assert resp.notes == "First trimester, confirmed by scan"
