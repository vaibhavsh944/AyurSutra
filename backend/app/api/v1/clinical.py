"""Clinical API Endpoints and Break-Glass Emergency Access.

PRD Section 5.1, Section 5.2 & Section 11:
- ADMIN cannot open any clinical record view (test with a stub clinical route).
- DOCTOR can open clinical records (logs clinical_record_view to event_log).
- DOCTOR may open a record outside their list by choosing Emergency Access with a reason.
- Phone masking helper exposes full phone only to roles with patient:view_full_phone (RECEPTION).
"""

from typing import Annotated, Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from backend.app.services.permission import execute_break_glass, has_permission, mask_phone
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/clinical", tags=["Clinical"])


class BreakGlassRequest(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(
        ..., min_length=5, max_length=500, description="Mandatory reason for emergency access"
    )
    reason_code: str | None = Field(
        None, max_length=64, description="Optional standard reason code"
    )


class BreakGlassResponse(BaseModel):
    break_glass_id: str
    doctor_id: str
    patient_id: str
    reason: str
    reason_code: str | None
    accessed_at: str
    message: str


# Synthetic test patient data
SYNTHETIC_PATIENTS: dict[str, dict[str, Any]] = {
    "P-10001": {
        "patient_id": "P-10001",
        "name": "Ananya Rao",
        "phone": "+919876543210",
        "prakriti": "Vata-Pitta",
        "active_diagnoses": ["Amavata (Rheumatoid arthritis)", "Sandhigata Vata"],
        "assigned_doctor_id": "dr_sharma",
    },
    "P-10002": {
        "patient_id": "P-10002",
        "name": "Kiran Hegde",
        "phone": "+918765432109",
        "prakriti": "Kapha-Pitta",
        "active_diagnoses": ["Prameha (Type 2 Diabetes)"],
        "assigned_doctor_id": "dr_patil",
    },
}


@router.get("/record/{patient_id}", response_model=dict[str, Any])
def get_clinical_record(
    patient_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
    x_request_id: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Retrieve patient clinical record (P0-LOG-1, Section 11).

    ADMIN has NO clinical:view permission and receives 403 Forbidden.
    Authorized DOCTOR receives record and access is audited in event_log.
    """
    user, device, _ = auth

    patient = SYNTHETIC_PATIENTS.get(
        patient_id,
        {
            "patient_id": patient_id,
            "name": "Synthetic Patient",
            "phone": "+919999999999",
            "prakriti": "Pitta-Vata",
            "active_diagnoses": ["Synthetic Consultation Record"],
            "assigned_doctor_id": user.user_id,
        },
    )

    # Record clinical view in tamper-evident event_log (P0-LOG-1)
    sync_log_event(
        session=db,
        entity_type="clinical_record",
        entity_id=patient_id,
        action="clinical_record_view",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"accessed": True},
        request_id=x_request_id,
    )
    db.commit()

    return {
        "patient_id": patient["patient_id"],
        "name": patient["name"],
        "prakriti": patient["prakriti"],
        "active_diagnoses": patient["active_diagnoses"],
        "assigned_doctor_id": patient["assigned_doctor_id"],
        "viewed_by": user.user_id,
    }


@router.post("/break-glass", response_model=BreakGlassResponse)
def break_glass_endpoint(
    payload: BreakGlassRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("clinical:emergency_access")
    ),
    db: Session = Depends(get_sync_db),
    x_request_id: Annotated[str | None, Header()] = None,
) -> BreakGlassResponse:
    """Doctor invokes Emergency Access for an unassigned patient record (Section 5.2)."""
    doctor, device, _ = auth

    log_entry = execute_break_glass(
        session=db,
        doctor=doctor,
        patient_id=payload.patient_id,
        reason=payload.reason,
        reason_code=payload.reason_code,
        device_id=device.id,
        request_id=x_request_id,
    )

    return BreakGlassResponse(
        break_glass_id=str(log_entry.id),
        doctor_id=log_entry.doctor_id,
        patient_id=log_entry.patient_id,
        reason=log_entry.reason,
        reason_code=log_entry.reason_code,
        accessed_at=log_entry.accessed_at.isoformat(),
        message="Emergency access granted and recorded in audit log.",
    )


@router.get("/patient/{patient_id}/contact", response_model=dict[str, Any])
def get_patient_contact(
    patient_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:search")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retrieve patient contact with automatic phone masking (Section 5.2).

    Only roles with patient:view_full_phone (e.g. RECEPTION) see the full number.
    Other roles see only the last 4 digits (e.g. +91******3210).
    """
    user, _, _ = auth
    patient = SYNTHETIC_PATIENTS.get(
        patient_id,
        {
            "patient_id": patient_id,
            "name": "Test Patient",
            "phone": "+919876543210",
        },
    )

    can_view_full = has_permission(db, user.role_id, "patient:view_full_phone")
    displayed_phone = mask_phone(patient["phone"], has_full_permission=can_view_full)

    return {
        "patient_id": patient["patient_id"],
        "name": patient["name"],
        "phone": displayed_phone,
        "is_phone_masked": not can_view_full,
    }


# ==============================================================================
# PHASE 2 CLINICAL WORKFLOW ENDPOINTS (Milestone 2A)
# ==============================================================================

from backend.app.models.clinical import Consultation, Diagnosis, Medicine
from backend.app.models.patient import Patient
from backend.app.models.procedure import FitnessChecklistItem, Procedure
from backend.app.schemas.clinical import (
    AddendumCreate,
    AllergyStatusResponse,
    AllergyStatusUpdate,
    ConsultationResponse,
    ConsultationUpdate,
    DiagnosisItem,
    DoctorQueueItem,
    FitnessChecklistItemResponse,
    MedicineItem,
    PendingSignoffItem,
    PregnancyStatusResponse,
    PregnancyStatusUpdate,
    PrescriptionLineCreate,
    ProcedureItem,
    SafetyCheckResult,
    SevanaKalaItem,
    VitalsCreate,
    VitalsResponse,
)
from backend.app.services.clinical_service import (
    add_consultation_addendum,
    call_patient,
    check_plan_safety,
    check_prescription_safety,
    faculty_cosign_consultation,
    get_doctor_queue,
    get_patient_allergy_status,
    get_pregnancy_status,
    record_allergy_status,
    record_pregnancy_status,
    record_vitals,
    reverse_call_patient,
    save_consultation,
    sign_consultation,
)
from fastapi import HTTPException, status
from sqlalchemy import select


# --- 1. Doctor Queue & Call Next (PRD Section 6.1) ---

@router.get("/queue", response_model=list[DoctorQueueItem], summary="Get doctor waiting queue")
def doctor_queue_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("queue:view")),
    db: Session = Depends(get_sync_db),
) -> list[DoctorQueueItem]:
    """Retrieve checked-in patients sorted by priority and token."""
    user, _, _ = auth
    return get_doctor_queue(db, doctor_id=user.user_id)


class CallPatientRequest(BaseModel):
    visit_id: str | None = Field(None, description="Optional specific visit_id; if omitted calls next waiting")


@router.post("/visits/call", summary="Call next patient into consultation")
def call_patient_endpoint(
    payload: CallPatientRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:call")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Call next waiting patient or pick specific visit. Sets status IN_CONSULTATION."""
    user, device, _ = auth
    try:
        visit = call_patient(db, user, device.id, visit_id=payload.visit_id)
        return {
            "status": "success",
            "message": f"Patient with token {visit.token_number} called into consultation.",
            "visit_id": visit.visit_id,
            "patient_uhid": visit.patient_uhid,
            "visit_status": visit.status,
            "consultation_started_at": visit.consultation_started_at.isoformat() if visit.consultation_started_at else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/visits/{visit_id}/reverse-call", summary="Reverse wrong patient pick ('Not this patient')")
def reverse_call_endpoint(
    visit_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:call")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Reverse accidental pick, returning visit to CHECKED_IN queue."""
    user, device, _ = auth
    try:
        visit = reverse_call_patient(db, user, device.id, visit_id=visit_id)
        return {
            "status": "success",
            "message": f"Visit {visit.visit_id} returned to waiting queue.",
            "visit_status": visit.status,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- 2. Vitals Recording (PRD Section 6.2) ---

@router.post("/visits/{visit_id}/vitals", response_model=VitalsResponse, summary="Record patient vitals")
def record_vitals_endpoint(
    visit_id: str,
    payload: VitalsCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("vitals:record")),
    db: Session = Depends(get_sync_db),
) -> VitalsResponse:
    """Record patient vitals with fail-closed bounds and amber alert flags."""
    user, device, _ = auth
    try:
        v = record_vitals(db, user, device.id, visit_id, payload)
        return VitalsResponse(
            id=v.id,
            patient_uhid=v.patient_uhid,
            visit_id=v.visit_id,
            recorded_by=v.recorded_by,
            weight_kg=v.weight_kg,
            height_cm=v.height_cm,
            bmi=v.bmi,
            systolic_bp=v.systolic_bp,
            diastolic_bp=v.diastolic_bp,
            pulse_bpm=v.pulse_bpm,
            temperature_c=v.temperature_c,
            spo2_percent=v.spo2_percent,
            random_blood_sugar_mg_dl=v.random_blood_sugar_mg_dl,
            alert_flags=v.alert_flags,
            created_at=v.created_at.isoformat(),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- 3. Allergy Status & Allergens (PRD Section 6.2) ---

@router.get("/patients/{uhid}/allergies", response_model=AllergyStatusResponse, summary="Get patient allergies")
def get_patient_allergies_endpoint(
    uhid: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> AllergyStatusResponse:
    """Retrieve patient allergy status and recorded allergens."""
    return get_patient_allergy_status(db, uhid)


@router.post("/patients/{uhid}/allergies", summary="Record patient allergy status")
def record_patient_allergies_endpoint(
    uhid: str,
    payload: AllergyStatusUpdate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("allergy:record")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Record or update patient allergy status (NO_KNOWN, UNKNOWN, ALLERGIC)."""
    user, device, _ = auth
    try:
        rec = record_allergy_status(db, user, device.id, uhid, payload)
        return {
            "status": "success",
            "patient_uhid": rec.patient_uhid,
            "allergy_status": rec.status,
            "recorded_at": rec.recorded_at.isoformat(),
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- 4. Pregnancy Status (PRD Section 6.2) ---

@router.get("/patients/{uhid}/pregnancy", response_model=PregnancyStatusResponse | None, summary="Get pregnancy status")
def get_pregnancy_status_endpoint(
    uhid: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> PregnancyStatusResponse | None:
    """Retrieve current pregnancy status for patient."""
    return get_pregnancy_status(db, uhid)


@router.post("/patients/{uhid}/pregnancy", summary="Record pregnancy status")
def record_pregnancy_status_endpoint(
    uhid: str,
    payload: PregnancyStatusUpdate,
    visit_id: str | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Record pregnancy status."""
    user, device, _ = auth
    try:
        rec = record_pregnancy_status(db, user, device.id, uhid, visit_id, payload)
        return {
            "status": "success",
            "patient_uhid": rec.patient_uhid,
            "pregnancy_status": rec.status,
            "recorded_at": rec.recorded_at.isoformat(),
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- 5. Clinical Reference Catalogues ---

@router.get("/reference/diagnoses", response_model=list[DiagnosisItem], summary="Get diagnosis catalogue")
def get_diagnoses_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[DiagnosisItem]:
    """Retrieve diagnosis catalogue."""
    rows = db.scalars(select(Diagnosis).where(Diagnosis.voided_at.is_(None))).all()
    return [
        DiagnosisItem(
            code=r.code,
            name_en=r.name_en,
            name_kn=r.name_kn,
            name_hi=r.name_hi,
            name_mr=r.name_mr,
            icd11_code=r.icd11_code,
            namaste_code=r.namaste_code,
        )
        for r in rows
    ]


@router.get("/reference/medicines", response_model=list[MedicineItem], summary="Get formulary catalogue")
def get_medicines_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[MedicineItem]:
    """Retrieve formulary catalogue with allergen codes and Schedule E(1) statutory data."""
    rows = db.scalars(select(Medicine).where(Medicine.voided_at.is_(None))).all()
    return [
        MedicineItem(
            code=r.code,
            name=r.name,
            dosage_form=r.dosage_form,
            allergen_codes=r.allergen_codes or [],
            standard_dose=r.standard_dose,
            default_timing=r.default_timing,
            default_anupana=r.default_anupana,
            is_schedule_e1=bool(r.is_schedule_e1) if r.is_schedule_e1 is not None else False,
            schedule_e1_caution_en=r.schedule_e1_caution_en,
            schedule_e1_caution_hi=r.schedule_e1_caution_hi,
        )
        for r in rows
    ]


@router.get("/reference/sevana-kala", response_model=list[SevanaKalaItem], summary="Get Sevana Kala (meal timings)")
def get_sevana_kala_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[SevanaKalaItem]:
    """Retrieve Sevana Kala meal timings master with multi-language translations (PRD Section 7.6)."""
    from backend.app.models.code_system import Code, CodeSystem
    codes = db.scalars(
        select(Code)
        .join(CodeSystem, Code.system_id == CodeSystem.id)
        .where(CodeSystem.system_code == "SEVANA_KALA", Code.voided_at.is_(None))
        .order_by(Code.code)
    ).all()
    result = []
    for c in codes:
        translations = {t.language: t.translated_text for t in c.translations if t.voided_at is None}
        result.append(
            SevanaKalaItem(
                code=c.code,
                display_en=c.display_en,
                display_kn=translations.get("kn"),
                display_hi=translations.get("hi"),
                display_mr=translations.get("mr"),
                description=c.description,
            )
        )
    return result


@router.get("/reference/procedures", response_model=list[ProcedureItem], summary="Get procedure master")
def get_procedures_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[ProcedureItem]:
    """Retrieve procedure master catalogue."""
    rows = db.scalars(select(Procedure).where(Procedure.voided_at.is_(None), Procedure.is_active.is_(True))).all()
    return [
        ProcedureItem(
            code=r.code,
            name_en=r.name_en,
            name_kn=r.name_kn,
            name_hi=r.name_hi,
            name_mr=r.name_mr,
            room_type_needed=r.room_type_needed,
            standard_duration_minutes=r.standard_duration_minutes,
            rest_days_between=r.rest_days_between,
            is_fitness_checked=r.is_fitness_checked,
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.get("/reference/procedures/{code}/checklist", response_model=list[FitnessChecklistItemResponse], summary="Get procedure fitness checklist")
def get_procedure_checklist_endpoint(
    code: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[FitnessChecklistItemResponse]:
    """Retrieve fitness checklist items for a procedure."""
    items = db.scalars(
        select(FitnessChecklistItem)
        .where(FitnessChecklistItem.procedure_code == code, FitnessChecklistItem.voided_at.is_(None))
        .order_by(FitnessChecklistItem.display_order)
    ).all()
    return [
        FitnessChecklistItemResponse(
            id=i.id,
            procedure_code=i.procedure_code,
            item_code=i.item_code,
            question_text_en=i.question_text_en,
            question_text_kn=i.question_text_kn,
            question_text_hi=i.question_text_hi,
            question_text_mr=i.question_text_mr,
            is_absolute_contraindication=i.is_absolute_contraindication,
            display_order=i.display_order,
        )
        for i in items
    ]


# --- 6. Consultation Management (PRD Section 6.3, 6.4, 6.5) ---

class SafetyCheckRequest(BaseModel):
    patient_uhid: str
    prescriptions: list[PrescriptionLineCreate] = Field(default_factory=list)
    plans: list[Any] = Field(default_factory=list)


@router.post("/check-safety", response_model=list[SafetyCheckResult], summary="Evaluate prescription & plan safety")
def check_safety_endpoint(
    payload: SafetyCheckRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> list[SafetyCheckResult]:
    """Evaluate allergy, contraindication, vital limit, and duplicate checks without saving."""
    results = check_prescription_safety(db, payload.patient_uhid, payload.prescriptions)
    results.extend(check_plan_safety(db, payload.patient_uhid, payload.plans))
    return results


@router.get("/visits/{visit_id}/consultation", response_model=ConsultationResponse | None, summary="Get consultation note")
def get_consultation_endpoint(
    visit_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> ConsultationResponse | None:
    """Retrieve consultation note for a visit."""
    consult = db.scalars(
        select(Consultation).where(Consultation.visit_id == visit_id, Consultation.voided_at.is_(None))
    ).first()
    if not consult:
        return None

    doc = db.scalars(select(AppUser).where(AppUser.user_id == consult.doctor_id)).first()

    return ConsultationResponse(
        id=consult.id,
        consultation_id=consult.consultation_id,
        visit_id=consult.visit_id,
        patient_uhid=consult.patient_uhid,
        doctor_id=consult.doctor_id,
        doctor_name=doc.name if doc else None,
        status=consult.status,
        examination_notes=consult.examination_notes,
        advice_notes=consult.advice_notes,
        follow_up_date=consult.follow_up_date.isoformat() if consult.follow_up_date else None,
        signed_at=consult.signed_at.isoformat() if consult.signed_at else None,
        signed_by=consult.signed_by,
        is_pg_or_intern=consult.is_pg_or_intern,
        faculty_cosigned_at=consult.faculty_cosigned_at.isoformat() if consult.faculty_cosigned_at else None,
        faculty_cosigned_by=consult.faculty_cosigned_by,
        complaints=[
            {"text": c.complaint_text, "duration": f"{c.duration_value} {c.duration_unit}"}
            for c in consult.complaints
        ],
        diagnoses=[
            {"code": d.diagnosis_code, "type": d.diagnosis_type, "is_primary": d.is_primary}
            for d in consult.diagnoses
        ],
        prescriptions=[
            {"medicine_code": p.medicine_code, "dose": p.dose, "timing": p.timing, "duration": p.duration_days}
            for p in consult.prescriptions
        ],
        plans=[
            {"procedure_code": pl.procedure_code, "sittings": pl.number_of_sittings, "status": pl.status}
            for pl in consult.plans
        ],
        addenda=[
            {"id": str(a.id), "doctor_id": a.doctor_id, "content": a.content, "created_at": a.created_at.isoformat()}
            for a in consult.addenda
        ],
        created_at=consult.created_at.isoformat(),
    )


@router.post("/visits/{visit_id}/consultation", summary="Save draft consultation note")
def save_consultation_endpoint(
    visit_id: str,
    payload: ConsultationUpdate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("consult:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Save consultation draft."""
    user, device, _ = auth
    try:
        consult = save_consultation(db, user, device.id, visit_id, payload)
        return {
            "status": "success",
            "consultation_id": consult.consultation_id,
            "consultation_status": consult.status,
            "visit_id": consult.visit_id,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/consultations/{consultation_id}/sign", summary="Sign consultation note")
def sign_consultation_endpoint(
    consultation_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("consult:sign")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Sign and lock consultation note. PG/intern note becomes PENDING_FACULTY_SIGNOFF."""
    user, device, _ = auth
    try:
        consult = sign_consultation(db, user, device.id, consultation_id)
        return {
            "status": "success",
            "consultation_id": consult.consultation_id,
            "consultation_status": consult.status,
            "signed_at": consult.signed_at.isoformat() if consult.signed_at else None,
            "signed_by": consult.signed_by,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/consultations/to-sign", response_model=list[PendingSignoffItem], summary="Get consultations pending faculty signoff")
def get_pending_signoff_consultations(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("faculty:cosign")),
    db: Session = Depends(get_sync_db),
) -> list[PendingSignoffItem]:
    """Retrieve all consultation notes with status PENDING_FACULTY_SIGNOFF for faculty review (PRD Section 7.7)."""
    consults = db.scalars(
        select(Consultation)
        .where(Consultation.status == "PENDING_FACULTY_SIGNOFF", Consultation.voided_at.is_(None))
        .order_by(Consultation.signed_at.asc())
    ).all()
    results = []
    for c in consults:
        patient = db.scalars(select(Patient).where(Patient.uhid == c.patient_uhid)).first()
        doc = db.scalars(select(AppUser).where(AppUser.user_id == c.doctor_id)).first()
        results.append(
            PendingSignoffItem(
                consultation_id=c.consultation_id,
                visit_id=c.visit_id,
                patient_uhid=c.patient_uhid,
                patient_name=patient.name_original if patient else None,
                doctor_id=c.doctor_id,
                doctor_name=doc.name if doc else c.doctor_id,
                created_at=c.created_at.isoformat(),
                signed_at=c.signed_at.isoformat() if c.signed_at else None,
                diagnoses=[d.diagnosis_code for d in c.diagnoses],
            )
        )
    return results


@router.post("/consultations/{consultation_id}/faculty-cosign", summary="Faculty cosign pending PG note")
def faculty_cosign_endpoint(
    consultation_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("faculty:cosign")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Faculty doctor cosigns pending PG/intern note."""
    user, device, _ = auth
    try:
        consult = faculty_cosign_consultation(db, user, device.id, consultation_id)
        return {
            "status": "success",
            "consultation_id": consult.consultation_id,
            "consultation_status": consult.status,
            "faculty_cosigned_at": consult.faculty_cosigned_at.isoformat() if consult.faculty_cosigned_at else None,
            "faculty_cosigned_by": consult.faculty_cosigned_by,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/consultations/{consultation_id}/addenda", summary="Add dated addendum to signed note")
def add_addendum_endpoint(
    consultation_id: str,
    payload: AddendumCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("consult:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Add dated addendum to locked signed consultation note."""
    user, device, _ = auth
    try:
        addendum = add_consultation_addendum(db, user, device.id, consultation_id, payload.content)
        return {
            "status": "success",
            "addendum_id": str(addendum.id),
            "created_at": addendum.created_at.isoformat(),
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _build_rx_print_data(db: Session, consult: Consultation) -> tuple[dict[str, Any], str]:
    """Prepare structured prescription payload for printing (PRD Section 7.6)."""
    patient = db.scalars(select(Patient).where(Patient.uhid == consult.patient_uhid)).first()
    doc = db.scalars(select(AppUser).where(AppUser.user_id == consult.doctor_id)).first()

    rx_lines = []
    for p in consult.prescriptions:
        med = db.scalars(select(Medicine).where(Medicine.code == p.medicine_code)).first()
        rx_lines.append({
            "medicine_code": p.medicine_code,
            "medicine_name": (med.name if med else p.medicine_code).upper(),
            "dose": p.dose,
            "unit": p.unit,
            "route": p.route or "ORAL",
            "timing": p.timing,
            "sevana_kala": p.sevana_kala,
            "anupana": p.anupana,
            "duration_days": p.duration_days,
            "is_schedule_e1": bool(med.is_schedule_e1 if med else False),
            "schedule_e1_caution_en": med.schedule_e1_caution_en if med else None,
            "schedule_e1_caution_hi": med.schedule_e1_caution_hi if med else None,
        })

    rx_data = {
        "prescription_id": f"RX-{consult.consultation_id[2:]}",
        "uhid": consult.patient_uhid,
        "name": patient.name_original if patient else "Patient",
        "age": patient.estimated_age_years if patient else None,
        "gender": patient.gender if patient else None,
        "doctor_name": doc.name if doc else consult.doctor_id,
        "doctor_qualifications": doc.qualifications if doc else None,
        "doctor_reg_number": doc.council_reg_number if doc else None,
        "faculty_cosigned_by": consult.faculty_cosigned_by,
        "diagnoses": [{"code": d.diagnosis_code, "type": d.diagnosis_type} for d in consult.diagnoses],
        "prescriptions": rx_lines,
        "plans": [
            {
                "procedure_code": pl.procedure_code,
                "sittings": pl.number_of_sittings,
                "instructions": pl.special_instructions,
            }
            for pl in consult.plans
        ],
        "advice": consult.advice_notes,
        "follow_up_date": consult.follow_up_date.isoformat() if consult.follow_up_date else None,
    }
    lang = patient.language if patient else "en"
    return rx_data, lang


@router.post("/consultations/{consultation_id}/print", summary="Print prescription and advice sheet")
def print_prescription_endpoint(
    consultation_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Print prescription and advice sheet (PRD Section 7.6). Accessible to Doctor and Reception."""
    user, device, _ = auth
    consult = db.scalars(
        select(Consultation).where(Consultation.consultation_id == consultation_id)
    ).first()
    if not consult:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Consultation '{consultation_id}' not found.")

    if consult.status != "SIGNED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot print an unsigned consultation note.")

    from backend.app.services.print_service import execute_print

    rx_data, lang = _build_rx_print_data(db, consult)

    print_res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="prescription_advice_sheet",
        document_type="a4_pdf",
        language=lang,
        context_reference=f"consultation:{consult.consultation_id}",
        data=rx_data,
        is_reprint_requested=False,
    )

    sync_log_event(
        session=db,
        entity_type="consultation",
        entity_id=consult.consultation_id,
        action="PRINT_PRESCRIPTION_SHEET",
        user_id=user.user_id,
        device_id=device.id,
        old_value=None,
        new_value={"reprint_count": print_res.print_log.reprint_count},
        source="live",
    )
    db.commit()

    return {
        "status": "printed",
        "consultation_id": consult.consultation_id,
        "reprint_count": print_res.print_log.reprint_count,
        "pdf_base64": print_res.pdf_base64,
        "raw_text": print_res.raw_text,
    }


class ReprintPrescriptionRequest(BaseModel):
    reason: str = Field(..., min_length=3, description="Reason for reprinting prescription sheet")


@router.post("/consultations/{consultation_id}/reprint", summary="Reprint prescription and advice sheet")
def reprint_prescription_endpoint(
    consultation_id: str,
    payload: ReprintPrescriptionRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("doc:reprint")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Reprint prescription and advice sheet (PRD Section 6.5 & 7.6). Accessible to Reception and Doctor."""
    user, device, _ = auth
    consult = db.scalars(
        select(Consultation).where(Consultation.consultation_id == consultation_id)
    ).first()
    if not consult:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Consultation '{consultation_id}' not found.")

    if consult.status != "SIGNED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot print or reprint an unsigned consultation note.")

    from backend.app.services.print_service import execute_print

    rx_data, lang = _build_rx_print_data(db, consult)

    print_res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="prescription_advice_sheet",
        document_type="a4_pdf",
        language=lang,
        context_reference=f"consultation:{consult.consultation_id}",
        data=rx_data,
        is_reprint_requested=True,
    )

    sync_log_event(
        session=db,
        entity_type="consultation",
        entity_id=consult.consultation_id,
        action="REPRINT_PRESCRIPTION_SHEET",
        user_id=user.user_id,
        device_id=device.id,
        old_value=None,
        new_value={"reprint_count": print_res.print_log.reprint_count, "reason": payload.reason},
        source="live",
    )
    db.commit()

    return {
        "status": "reprinted",
        "consultation_id": consult.consultation_id,
        "reprint_count": print_res.print_log.reprint_count,
        "pdf_base64": print_res.pdf_base64,
        "raw_text": print_res.raw_text,
    }

    return {
        "status": "reprinted",
        "consultation_id": consult.consultation_id,
        "reprint_count": print_res.print_log.reprint_count,
        "pdf_base64": print_res.pdf_base64,
        "raw_text": print_res.raw_text,
    }
