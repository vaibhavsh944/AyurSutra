"""Regression tests for Phase 1 OPD Stabilization (2.1 - 2.7)."""

from decimal import Decimal
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.clinical import AllergyEntry
from backend.app.models.patient import Patient
from backend.app.models.print_log import PrintLog
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import (
    AllergyEntryCreate,
    AllergyStatusUpdate,
    ConsultationUpdate,
    DiagnosisEntryCreate,
    PregnancyStatusUpdate,
    PrescriptionLineCreate,
    VitalsCreate,
)
from backend.app.services.clinical_service import (
    call_patient,
    get_patient_allergy_status,
    get_patient_clinical_history,
    get_patient_vitals_history,
    get_visit_vitals,
    record_allergy_status,
    record_pregnancy_status,
    record_vitals,
    reverse_call_patient,
    save_consultation,
    sign_consultation,
)
from backend.app.services.id_service import generate_visit_id
from backend.app.services.print_service import execute_print
from backend.app.services.visit_service import (
    DuplicateActiveVisitError,
    create_visit,
    reassign_visit_doctor,
)


def _new_patient(db: Session, name: str = "Phase1 Test Patient") -> Patient:
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-3"
    p = Patient(
        uhid=uhid,
        name_original=name,
        name_latin=name,
        phonetic_key="phaseonepat",
        gender="FEMALE",
        estimated_age_years=34,
        dob_estimated=True,
        language="en",
        status="ACTIVE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(p)
    db.commit()
    return p


def _new_visit(db: Session, uhid: str, assigned_doctor_id: str | None = None) -> Visit:
    v = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        department_code="KAYACHIKITSA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="Blue",
        token_symbol="Triangle",
        assigned_doctor_id=assigned_doctor_id,
        status="CHECKED_IN",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()
    return v


def test_vitals_respiratory_rate_cf_conversion_and_correction_history(db: Session) -> None:
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    p = _new_patient(db)
    v = _new_visit(db, p.uhid, assigned_doctor_id=doc.user_id)

    v1 = record_vitals(
        db,
        doc,
        "test_dev",
        v.visit_id,
        VitalsCreate(
            systolic_bp=122,
            diastolic_bp=78,
            pulse_bpm=74,
            respiratory_rate=16,
            temperature_val=Decimal("98.24"),
            temperature_unit="F",
            spo2_percent=99,
            weight_kg=Decimal("60.0"),
            height_cm=Decimal("160.0"),
        ),
    )
    assert v1.respiratory_rate == 16
    assert abs(float(v1.temperature_c) - 36.8) < 0.05
    assert v1.temperature_unit_entered == "F"

    v2 = record_vitals(
        db,
        doc,
        "test_dev",
        v.visit_id,
        VitalsCreate(
            systolic_bp=124,
            diastolic_bp=80,
            pulse_bpm=76,
            respiratory_rate=18,
            temperature_val=Decimal("36.9"),
            temperature_unit="C",
            spo2_percent=98,
            weight_kg=Decimal("60.0"),
            height_cm=Decimal("160.0"),
            supersedes_vitals_id=v1.id,
            correction_reason="Thermometer re-check",
        ),
    )
    assert v2.supersedes_vitals_id == v1.id
    assert v2.correction_reason == "Thermometer re-check"

    visit_vitals = get_visit_vitals(db, v.visit_id)
    assert len(visit_vitals) == 2
    assert visit_vitals[0].id == v2.id

    patient_vitals = get_patient_vitals_history(db, p.uhid)
    assert len(patient_vitals) >= 2


def test_structured_allergies_default_and_updates(db: Session) -> None:
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    p = _new_patient(db)

    initial = get_patient_allergy_status(db, p.uhid)
    assert initial.status == "NOT_ASSESSED"
    assert initial.allergies == []

    record_allergy_status(
        db,
        doc,
        "test_dev",
        p.uhid,
        AllergyStatusUpdate(
            status="RECORDED_LIST",
            notes="Verified with patient",
            allergies=[
                AllergyEntryCreate(
                    allergen_type="FOOD",
                    allergen_code="GROUNDNUT",
                    allergen_name="Peanuts",
                    reaction="Urticaria",
                    severity="MODERATE",
                )
            ],
        ),
    )
    updated = get_patient_allergy_status(db, p.uhid)
    assert updated.status == "RECORDED_LIST"
    assert len(updated.allergies) == 1
    assert updated.allergies[0]["name"] == "Peanuts"
    assert updated.allergies[0]["reaction"] == "Urticaria"

    record_allergy_status(
        db,
        doc,
        "test_dev",
        p.uhid,
        AllergyStatusUpdate(status="NO_KNOWN_ALLERGIES", allergies=[]),
    )
    cleared = get_patient_allergy_status(db, p.uhid)
    assert cleared.status == "NO_KNOWN_ALLERGIES"
    assert cleared.allergies == []
    active_entries = db.scalars(
        select(AllergyEntry).where(AllergyEntry.patient_uhid == p.uhid, AllergyEntry.voided_at.is_(None))
    ).all()
    assert len(active_entries) == 0


def test_clinical_history_excludes_current_visit_and_shows_prior(db: Session) -> None:
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc is not None
    p = _new_patient(db)
    v1 = _new_visit(db, p.uhid, assigned_doctor_id=doc.user_id)
    call_patient(db, doc, "test_dev", visit_id=v1.visit_id)
    record_allergy_status(db, doc, "test_dev", p.uhid, AllergyStatusUpdate(status="NO_KNOWN_ALLERGIES", allergies=[]))
    record_pregnancy_status(db, doc, "test_dev", p.uhid, v1.visit_id, PregnancyStatusUpdate(status="NOT_PREGNANT"))
    record_vitals(
        db,
        doc,
        "test_dev",
        v1.visit_id,
        VitalsCreate(
            systolic_bp=120,
            diastolic_bp=80,
            pulse_bpm=72,
            weight_kg=Decimal("65.0"),
            height_cm=Decimal("165.0"),
            temperature_val=Decimal("36.8"),
            temperature_unit="C",
            spo2_percent=99,
        ),
    )
    c1 = save_consultation(
        db,
        doc,
        "test_dev",
        v1.visit_id,
        ConsultationUpdate(
            examination_notes="Darshana: Normal gait",
            diagnoses=[DiagnosisEntryCreate(diagnosis_code="KATISULA", is_primary=True)],
            prescriptions=[
                PrescriptionLineCreate(
                    medicine_code="YOGARAJA_GUGGULU",
                    dose="2 tabs",
                    timing="AFTER_FOOD",
                    anupana="Warm water",
                    duration_days=7,
                )
            ],
        ),
    )
    sign_consultation(db, doc, "test_dev", c1.consultation_id)

    v2 = _new_visit(db, p.uhid, assigned_doctor_id=doc.user_id)
    hist = get_patient_clinical_history(db, p.uhid, exclude_visit_id=v2.visit_id)
    assert hist["total_visits"] == 1
    assert hist["visits"][0]["visit_id"] == v1.visit_id
    assert hist["visits"][0]["diagnoses"][0]["code"] == "KATISULA"
    assert hist["visits"][0]["vitals"]["systolic_bp"] == 120


def test_duplicate_active_visit_and_reassign_doctor_and_print(db: Session) -> None:
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    rec = db.scalars(select(AppUser).where(AppUser.user_id == "reception_01")).first()
    doc2 = db.scalars(select(AppUser).where(AppUser.user_id == "doctor_01")).first()
    assert doc is not None and rec is not None and doc2 is not None

    p = _new_patient(db)
    v1 = create_visit(
        db,
        patient_uhid=p.uhid,
        service_code="OPD_GENERAL",
        department_code="KAYACHIKITSA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id=rec.user_id,
        device_id="test_dev",
        user_permissions=set(),
        assigned_doctor_id=doc.user_id,
        check_duplicate_active=True,
    )

    with pytest.raises(DuplicateActiveVisitError):
        create_visit(
            db,
            patient_uhid=p.uhid,
            service_code="OPD_GENERAL",
            department_code="KAYACHIKITSA",
            visit_type="OPD",
            payment_category_code="SELF_PAY",
            counter_code="C1",
            user_id=rec.user_id,
            device_id="test_dev",
            user_permissions=set(),
            assigned_doctor_id=doc.user_id,
            check_duplicate_active=True,
        )

    v2 = create_visit(
        db,
        patient_uhid=p.uhid,
        service_code="OPD_GENERAL",
        department_code="PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id=rec.user_id,
        device_id="test_dev",
        user_permissions={"visit:create", "visit:duplicate_override"},
        assigned_doctor_id=doc2.user_id,
        check_duplicate_active=True,
        allow_duplicate_encounter=True,
        duplicate_override_reason="Cross-department consult",
    )
    assert v2.visit_id != v1.visit_id

    reassigned = reassign_visit_doctor(db, v1.visit_id, doc2.user_id, None, "Doctor in OT", rec.user_id, "test_dev")
    assert reassigned.assigned_doctor_id == doc2.user_id
    assert reassigned.reassignment_reason == "Doctor in OT"

    slip_res = execute_print(
        db,
        rec,
        "test_dev",
        "patient_visit_slip",
        "thermal_slip_80mm",
        "en",
        v1.visit_id,
        {"uhid": p.uhid, "visit_id": v1.visit_id, "patient_name": p.name_original, "token_number": 1},
    )
    sum_res = execute_print(
        db,
        doc2,
        "test_dev",
        "visit_summary",
        "a4_pdf",
        "en",
        v1.visit_id,
        {"uhid": p.uhid, "patient_name": p.name_original, "visit_id": v1.visit_id},
    )
    assert slip_res.pdf_bytes
    assert sum_res.pdf_bytes
    logs = db.scalars(select(PrintLog).where(PrintLog.context_reference == v1.visit_id)).all()
    assert len(logs) >= 2
