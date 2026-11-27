"""Test Suite for Consultation Sign-off, Faculty Cosigning, and Addenda (WP2.6).

PRD Section 6.3, 6.4, 6.5 & Section 15:
- A PG note reaches printing and the scheduler only after faculty sign.
- A signed note cannot be edited, only addended.
- Each stored decision records its rule version.
- Prescription sheet prints with Zero-PII QR and reprint banner.
"""

from decimal import Decimal
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.clinical import Consultation, ConsultationAddendum
from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import (
    AllergyStatusUpdate,
    ChecklistResponseItem,
    ComplaintCreate,
    ConsultationUpdate,
    DiagnosisEntryCreate,
    PlanCreate,
    PrescriptionLineCreate,
    VitalsCreate,
)
from backend.app.services.clinical_service import (
    add_consultation_addendum,
    faculty_cosign_consultation,
    record_allergy_status,
    record_vitals,
    save_consultation,
    sign_consultation,
)
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.id_service import generate_visit_id


def _setup_consultation_case(db: Session) -> tuple[Patient, Visit, AppUser, AppUser]:
    seed_phase2_demo_data(db, user_id="test_runner")
    doc_faculty = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc_faculty is not None
    doc_pg = db.scalars(select(AppUser).where(AppUser.user_id == "doc_pg")).first()
    assert doc_pg is not None

    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-4"
    p = Patient(
        uhid=uhid,
        name_original="Signoff Patient",
        name_latin="Signoff Patient",
        phonetic_key="signoffpat",
        gender="MALE",
        estimated_age_years=40,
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
        status="IN_CONSULTATION",
        consulting_doctor_id=doc_pg.user_id,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()

    # Record vitals & allergy status (NO_KNOWN)
    record_vitals(
        db,
        doc_pg,
        "device_d1",
        v.visit_id,
        VitalsCreate(
            weight_kg=Decimal("72.0"),
            height_cm=Decimal("170.0"),
            systolic_bp=120,
            diastolic_bp=80,
            pulse_bpm=72,
            temperature_val=Decimal("36.8"),
            temperature_unit="C",
            spo2_percent=98,
        ),
    )
    record_allergy_status(db, doc_pg, "device_d1", p.uhid, AllergyStatusUpdate(status="NO_KNOWN"))

    return p, v, doc_faculty, doc_pg


def test_pg_note_requires_faculty_cosign_before_scheduling(db: Session) -> None:
    """PRD Section 6.4 & 15: PG note becomes PENDING_FACULTY_SIGNOFF until faculty signs."""
    p, v, doc_faculty, doc_pg = _setup_consultation_case(db)

    # 1. PG prepares and saves consultation
    update_data = ConsultationUpdate(
        examination_notes="Pulse normal, tongue clean, appetite moderate.",
        advice_notes="Avoid cold foods and daytime sleep. Drink boiled warm water.",
        complaints=[ComplaintCreate(complaint_text="Knee pain", duration_value=2, duration_unit="WEEKS")],
        diagnoses=[DiagnosisEntryCreate(diagnosis_code="SANDHIVATA", is_primary=True, diagnosis_type="CONFIRMED")],
        prescriptions=[
            PrescriptionLineCreate(
                medicine_code="YOGARAJA_GUGGULU",
                dose="2 tabs twice daily",
                timing="AFTER_FOOD",
                anupana="Warm water",
                duration_days=14,
            )
        ],
        plans=[
            PlanCreate(
                procedure_code="ABHYANGA",
                number_of_sittings=7,
                preferred_start_window="MORNING",
            )
        ],
    )
    consult = save_consultation(db, doc_pg, "device_d1", v.visit_id, update_data)
    assert consult.status == "DRAFT"

    # 2. PG signs the consultation
    signed_pg = sign_consultation(db, doc_pg, "device_d1", consult.consultation_id)
    assert signed_pg.status == "PENDING_FACULTY_SIGNOFF"
    assert signed_pg.is_pg_or_intern is True

    db.refresh(v)
    assert v.status == "PENDING_FACULTY_SIGNOFF"

    # Verify plan is still PLANNED (not yet approved for supervisor scheduling)
    assert signed_pg.plans[0].status == "PLANNED"

    # 3. Faculty cosigns the consultation
    cosigned = faculty_cosign_consultation(db, doc_faculty, "device_faculty", consult.consultation_id)
    assert cosigned.status == "SIGNED"
    assert cosigned.faculty_cosigned_by == doc_faculty.user_id
    assert cosigned.faculty_cosigned_at is not None

    db.refresh(v)
    assert v.status == "CONSULT_DONE"
    # Plan is now APPROVED and reaches the scheduler!
    assert cosigned.plans[0].status == "APPROVED"


def test_signed_consultation_is_immutable_and_accepts_addenda(db: Session) -> None:
    """PRD Section 15: A signed note cannot be edited, only addended."""
    p, v, doc_faculty, _ = _setup_consultation_case(db)

    update_data = ConsultationUpdate(
        examination_notes="General exam normal.",
        advice_notes="Rest recommended.",
        complaints=[ComplaintCreate(complaint_text="Lower back ache", duration_value=1, duration_unit="MONTHS")],
        diagnoses=[DiagnosisEntryCreate(diagnosis_code="KATISULA", is_primary=True, diagnosis_type="CONFIRMED")],
        prescriptions=[
            PrescriptionLineCreate(
                medicine_code="TRIPHALA_GUGGULU",
                dose="2 tabs",
                timing="AFTER_FOOD",
                anupana="Warm water",
                duration_days=10,
            )
        ],
    )
    consult = save_consultation(db, doc_faculty, "device_d1", v.visit_id, update_data)
    sign_consultation(db, doc_faculty, "device_d1", consult.consultation_id)

    # Attempting to edit signed note must raise ValueError
    with pytest.raises(ValueError) as exc:
        save_consultation(db, doc_faculty, "device_d1", v.visit_id, update_data)
    assert "Signed consultation notes cannot be edited" in str(exc.value)

    # Adding a dated addendum succeeds
    addendum = add_consultation_addendum(
        db,
        doc_faculty,
        "device_d1",
        consult.consultation_id,
        "Addendum: Patient contacted clinic reporting mild improvement after first dose.",
    )
    assert addendum is not None
    assert addendum.doctor_id == doc_faculty.user_id
    assert "Patient contacted clinic" in addendum.content
