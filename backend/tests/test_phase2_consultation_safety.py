"""Test Suite for Clinical Safety Rules, Overrides, and Fitness Checklists (WP2.4 & WP2.5).

PRD Section 7 & Section 15:
- A prescription cannot be signed while allergy status is missing.
- A medicine whose allergen tag matches a recorded allergy is a hard stop; an override needs a reason.
- A fitness-checked procedure cannot be approved without its checklist, and an absolute contraindication needs a second approver.
- With vital limits unset, a fitness-checked procedure is blocked and names the missing setting.
- Duplicate medicine in same prescription produces a soft warning.
"""

from decimal import Decimal
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.clinical import Diagnosis, Medicine
from backend.app.models.patient import Patient
from backend.app.models.procedure import FitnessChecklistItem, Procedure
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import (
    AllergyEntryCreate,
    AllergyStatusUpdate,
    ChecklistResponseItem,
    ComplaintCreate,
    ConsultationUpdate,
    DiagnosisEntryCreate,
    OverrideRecordCreate,
    PlanCreate,
    PrescriptionLineCreate,
    VitalsCreate,
)
from backend.app.services.clinical_service import (
    check_plan_safety,
    check_prescription_safety,
    record_allergy_status,
    record_vitals,
    save_consultation,
    sign_consultation,
)
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.id_service import generate_visit_id


def _setup_clinical_fixture(db: Session) -> tuple[Patient, Visit, AppUser, AppUser]:
    seed_phase2_demo_data(db, user_id="test_runner")
    doc_faculty = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc_faculty is not None
    doc_pg = db.scalars(select(AppUser).where(AppUser.user_id == "doc_pg")).first()
    assert doc_pg is not None

    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-3"
    p = Patient(
        uhid=uhid,
        name_original="Safety Test Patient",
        name_latin="Safety Test Patient",
        phonetic_key="safetypat",
        gender="FEMALE",
        estimated_age_years=32,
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
        consulting_doctor_id=doc_faculty.user_id,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()
    return p, v, doc_faculty, doc_pg


def test_missing_allergy_status_hard_stops_prescription(db: Session) -> None:
    """PRD Section 15: A prescription cannot be signed while allergy status is missing."""
    p, v, doc_faculty, _ = _setup_clinical_fixture(db)

    # Patient has no allergy status recorded
    lines = [
        PrescriptionLineCreate(
            medicine_code="TRIPHALA_GUGGULU",
            dose="2 tabs",
            timing="AFTER_FOOD",
            anupana="Warm water",
            duration_days=7,
        )
    ]

    checks = check_prescription_safety(db, p.uhid, lines)
    hard_stops = [c for c in checks if c.status == "HARD_STOP"]
    assert len(hard_stops) >= 1
    assert any("allergy status is missing" in hs.message.lower() for hs in hard_stops)


def test_medicine_allergen_matching_recorded_allergy_hard_stops(db: Session) -> None:
    """PRD Section 15: Medicine allergen tag matches recorded allergy -> hard stop."""
    p, v, doc_faculty, _ = _setup_clinical_fixture(db)

    # 1. Record sesame allergy
    record_allergy_status(
        db,
        doc_faculty,
        "device_d1",
        p.uhid,
        AllergyStatusUpdate(
            status="ALLERGIC",
            allergies=[
                AllergyEntryCreate(
                    allergen_type="SUBSTANCE",
                    allergen_code="SESAME",
                    allergen_name="Sesame Oil",
                    severity="SEVERE",
                )
            ],
        ),
    )

    # 2. Prescribe Mahanarayana Taila (which contains SESAME)
    lines = [
        PrescriptionLineCreate(
            medicine_code="MAHANARAYANA_TAILA",
            dose="20 ml",
            timing="BEFORE_FOOD",
            anupana="Warm water",
            duration_days=14,
        )
    ]

    checks = check_prescription_safety(db, p.uhid, lines)
    allergy_stops = [c for c in checks if c.rule_type == "ALLERGY" and c.status == "HARD_STOP"]
    assert len(allergy_stops) >= 1
    assert "Mahanarayana Taila contains 'Sesame Oil' (SESAME)" in allergy_stops[0].message
    assert allergy_stops[0].can_override is True


def test_fitness_checked_procedure_without_checklist_hard_stops(db: Session) -> None:
    """PRD Section 15: Fitness-checked procedure cannot be approved without its checklist."""
    p, v, doc_faculty, _ = _setup_clinical_fixture(db)

    # Plan Vamana without checklist responses
    plans = [
        PlanCreate(
            procedure_code="VAMANA",
            number_of_sittings=1,
            preferred_start_window="MORNING",
            checklist_responses=[],  # Missing!
        )
    ]

    checks = check_plan_safety(db, p.uhid, plans)
    stops = [c for c in checks if c.status == "HARD_STOP"]
    assert len(stops) >= 1
    assert any("missing fitness checklist" in s.message.lower() for s in stops)


def test_absolute_contraindication_requires_second_approver(db: Session) -> None:
    """PRD Section 15: Absolute contraindication needs a second approver."""
    p, v, doc_faculty, _ = _setup_clinical_fixture(db)

    # Fetch checklist items for VAMANA
    items = db.scalars(
        select(FitnessChecklistItem).where(FitnessChecklistItem.procedure_code == "VAMANA")
    ).all()

    # Find the pregnant item (absolute contraindication)
    preg_item = [i for i in items if i.is_absolute_contraindication][0]

    # Create responses marking pregnant item as False (contraindication present)
    responses = [
        ChecklistResponseItem(
            checklist_item_id=i.id,
            response_value=False if i.id == preg_item.id else True,
        )
        for i in items
    ]

    plans = [
        PlanCreate(
            procedure_code="VAMANA",
            number_of_sittings=1,
            checklist_responses=responses,
        )
    ]

    checks = check_plan_safety(db, p.uhid, plans)
    abs_stops = [c for c in checks if c.requires_second_approver is True]
    assert len(abs_stops) >= 1
    assert "Absolute Contraindication for VAMANA" in abs_stops[0].message


def test_vital_limits_unset_blocks_fitness_checked_procedure(db: Session) -> None:
    """PRD Section 15: With vital limits unset, a fitness-checked procedure is blocked and names missing setting."""
    p, v, doc_faculty, _ = _setup_clinical_fixture(db)

    # Delete vital_limits.vamana
    st = db.scalars(select(Setting).where(Setting.key == "vital_limits.vamana")).first()
    if st:
        db.delete(st)
        db.commit()

    items = db.scalars(select(FitnessChecklistItem).where(FitnessChecklistItem.procedure_code == "VAMANA")).all()
    responses = [ChecklistResponseItem(checklist_item_id=i.id, response_value=True) for i in items]

    plans = [PlanCreate(procedure_code="VAMANA", number_of_sittings=1, checklist_responses=responses)]
    checks = check_plan_safety(db, p.uhid, plans)

    vital_stops = [c for c in checks if c.rule_type == "VITAL_LIMIT"]
    assert len(vital_stops) >= 1
    assert "vital_limits.vamana" in vital_stops[0].message
