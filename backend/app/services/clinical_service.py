"""Phase 2 Clinical Service (Milestone 2A).

PRD Section 6, 7, 12:
- Doctor Queue & Call Next (P0-DOC-1)
- Vitals recording with fail-closed bounds and alert flags
- Allergy status & mandatory check before prescription
- Pregnancy status check for reproductive age band
- Consultation management (DRAFT, PENDING_FACULTY_SIGNOFF, SIGNED)
- Safety check engine (Allergies, Contraindications, Vital Limits, Duplicates)
- Treatment Plan & Fitness Checklist validation
- Faculty Cosigning for PG/Intern notes
- Immutability of signed notes via dated ConsultationAddenda
"""

import json
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
import uuid
from uuid import UUID

from backend.app.services.permission import mask_phone
from backend.app.models.clinical import (
    AllergyEntry,
    ComplaintEntry,
    Consultation,
    ConsultationAddendum,
    Diagnosis,
    DiagnosisEntry,
    Medicine,
    PatientAllergyStatus,
    PregnancyStatus,
    PrescriptionLine,
    Vitals,
)
from backend.app.models.patient import Patient
from backend.app.models.procedure import (
    ChecklistResponse,
    FitnessChecklistItem,
    OverrideRecord,
    Plan,
    Procedure,
)
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import (
    AllergyStatusResponse,
    AllergyStatusUpdate,
    ConsultationResponse,
    ConsultationUpdate,
    DoctorQueueItem,
    PregnancyStatusResponse,
    PregnancyStatusUpdate,
    PrescriptionLineCreate,
    SafetyCheckResult,
    VitalsCreate,
    VitalsResponse,
)
from backend.app.models.event_log import EventLog
from backend.app.models.ai import PrakritiAssessment
from backend.app.models.scheduling import Course
from backend.app.models.floor import AdverseEvent
from backend.app.services.audit import sync_log_event
from backend.app.services.demo_service import get_app_mode
from backend.app.services.id_service import generate_consultation_id
from sqlalchemy import func, select
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))


def get_doctor_queue(session: Session, doctor_id: str | None = None) -> list[DoctorQueueItem]:
    """Retrieve checked-in patients waiting for doctor consultation (PRD Section 6.1).

    Sorted by:
    1. Visit type priority: EMERGENCY (0), PRIORITY (1), VIP (2), OPD (3)
    2. Token number ascending.
    """
    now_utc = datetime.now(UTC)
    ist_today = datetime.now(IST).date()
    day_start = datetime.combine(ist_today, datetime.min.time(), tzinfo=IST).astimezone(UTC)
    day_end = datetime.combine(ist_today, datetime.max.time(), tzinfo=IST).astimezone(UTC)

    stmt = (
        select(Visit, Patient, AppUser)
        .join(Patient, Visit.patient_uhid == Patient.uhid)
        .outerjoin(AppUser, Visit.consulting_doctor_id == AppUser.user_id)
        .where(
            Visit.status.in_(["CHECKED_IN", "IN_CONSULTATION"]),
            Visit.voided_at.is_(None),
            Visit.check_in_time >= day_start,
            Visit.check_in_time <= day_end,
        )
    )

    rows = session.execute(stmt).all()
    assigned_ids = {v.assigned_doctor_id for v, _, _ in rows if v.assigned_doctor_id}
    assigned_names: dict[str, str] = {}
    if assigned_ids:
        for u in session.scalars(select(AppUser).where(AppUser.user_id.in_(assigned_ids))).all():
            assigned_names[u.user_id] = u.name

    queue_items: list[tuple[int, int, DoctorQueueItem]] = []

    priority_order = {"EMERGENCY": 0, "PRIORITY": 1, "VIP": 2, "OPD": 3}

    for visit, patient, doc in rows:
        # Strict physician routing: if visit is assigned to a specific doctor, only show in that doctor's queue
        # (Unassigned pool visits where assigned_doctor_id is None appear in the departmental queue)
        if doctor_id and visit.assigned_doctor_id and visit.assigned_doctor_id != doctor_id:
            continue

        p_rank = priority_order.get(visit.visit_type, 3)
        check_in_dt = visit.check_in_time
        if check_in_dt.tzinfo is None:
            check_in_dt = check_in_dt.replace(tzinfo=UTC)
        waiting_mins = max(0, int((now_utc - check_in_dt).total_seconds() // 60))

        item = DoctorQueueItem(
            visit_id=visit.visit_id,
            patient_uhid=patient.uhid,
            patient_name=patient.name_original,
            patient_gender=patient.gender,
            patient_age=patient.estimated_age_years,
            visit_type=visit.visit_type,
            token_number=visit.token_number,
            token_series=visit.token_series,
            token_colour=visit.token_colour,
            token_symbol=visit.token_symbol,
            status=visit.status,
            check_in_time=check_in_dt.isoformat(),
            minutes_waiting=waiting_mins,
            assigned_doctor_id=visit.assigned_doctor_id,
            assigned_doctor_name=assigned_names.get(visit.assigned_doctor_id) if visit.assigned_doctor_id else None,
            department_code=visit.department_code,
            consulting_doctor_id=visit.consulting_doctor_id,
            consulting_doctor_name=doc.name if doc else None,
            consultation_started_at=visit.consultation_started_at.isoformat() if visit.consultation_started_at else None,
        )
        queue_items.append((p_rank, visit.token_number, item))

    # Sort primarily by p_rank, then token_number ascending (1, 2, 3, ...), then check-in time
    queue_items.sort(key=lambda x: (x[0], x[1], x[2].check_in_time))
    return [qi[2] for qi in queue_items]


def call_patient(
    session: Session,
    doctor_user: AppUser,
    device_id: str,
    visit_id: str | None = None,
) -> Visit:
    """Call next patient or pick specific visit from queue with concurrency row-lock (PRD Section 6.1)."""
    now_utc = datetime.now(UTC)

    if visit_id:
        visit = session.scalars(
            select(Visit).where(Visit.visit_id == visit_id, Visit.voided_at.is_(None)).with_for_update()
        ).first()
        if not visit:
            raise ValueError(f"Visit '{visit_id}' not found.")
    else:
        queue = get_doctor_queue(session, doctor_user.user_id)
        waiting = [q for q in queue if q.status == "CHECKED_IN"]
        if not waiting:
            raise ValueError("No waiting patients in queue.")
        visit = session.scalars(
            select(Visit).where(Visit.visit_id == waiting[0].visit_id, Visit.voided_at.is_(None)).with_for_update()
        ).first()
        if not visit or visit.status != "CHECKED_IN":
            raise ValueError("Visit was just claimed by another doctor or is no longer waiting.")

    if visit.status in ("CONSULT_DONE", "VOIDED", "LEFT_WITHOUT_SEEN"):
        raise ValueError(f"Visit '{visit.visit_id}' is already finalized (status: {visit.status}).")

    if visit.status == "IN_CONSULTATION" and visit.consulting_doctor_id and visit.consulting_doctor_id != doctor_user.user_id:
        consulting_doc = session.scalars(select(AppUser).where(AppUser.user_id == visit.consulting_doctor_id)).first()
        doc_name = consulting_doc.name if consulting_doc else visit.consulting_doctor_id
        raise ValueError(f"Being seen by {doc_name}.")

    if visit.assigned_doctor_id and visit.assigned_doctor_id != doctor_user.user_id:
        is_faculty = (
            getattr(doctor_user, "cadre", None) in ("Faculty", "Senior Doctor", "HOD", "Director")
            or bool((doctor_user.doctor_attributes or {}).get("is_faculty"))
        )
        if not is_faculty:
            assigned_doc = session.scalars(select(AppUser).where(AppUser.user_id == visit.assigned_doctor_id)).first()
            doc_name = assigned_doc.name if assigned_doc else visit.assigned_doctor_id
            raise ValueError(f"Visit is assigned to {doc_name}.")

    was_already_active = visit.status == "IN_CONSULTATION" and visit.consulting_doctor_id == doctor_user.user_id

    visit.status = "IN_CONSULTATION"
    if not visit.consultation_started_at:
        visit.consultation_started_at = now_utc
    visit.consulting_doctor_id = doctor_user.user_id
    visit.updated_at = now_utc
    visit.updated_by = doctor_user.user_id

    # Create initial draft Consultation record if none exists
    consult = session.scalars(select(Consultation).where(Consultation.visit_id == visit.visit_id)).first()
    if not consult:
        is_pg = getattr(doctor_user, "cadre", None) in ("PG Scholar", "Intern")
        if not is_pg and doctor_user.doctor_attributes and isinstance(doctor_user.doctor_attributes, dict):
            if "is_faculty" in doctor_user.doctor_attributes:
                is_pg = not doctor_user.doctor_attributes.get("is_faculty", False)

        consult = Consultation(
            consultation_id=generate_consultation_id(session),
            visit_id=visit.visit_id,
            patient_uhid=visit.patient_uhid,
            doctor_id=doctor_user.user_id,
            status="DRAFT",
            is_pg_or_intern=is_pg,
            is_demo=get_app_mode(session) == "DEMO",
            created_by=doctor_user.user_id,
            created_device=device_id,
            updated_by=doctor_user.user_id,
        )
        session.add(consult)

    sync_log_event(
        session=session,
        entity_type="visit",
        entity_id=visit.visit_id,
        action="RESUME_CONSULTATION" if was_already_active else "CALL_NEXT_PATIENT",
        user_id=doctor_user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={
            "visit_id": visit.visit_id,
            "patient_uhid": visit.patient_uhid,
            "status": "IN_CONSULTATION",
            "consulting_doctor_id": doctor_user.user_id,
        },
        source="live",
    )
    session.commit()
    return visit


def reverse_call_patient(
    session: Session,
    doctor_user: AppUser,
    device_id: str,
    visit_id: str,
    reason: str = "WRONG_PATIENT_PICKED",
) -> Visit:
    """Reverse a wrong patient pick ('Not this patient') (PRD Section 6.1)."""
    now_utc = datetime.now(UTC)
    visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id, Visit.voided_at.is_(None)).with_for_update()).first()
    if not visit:
        raise ValueError(f"Visit '{visit_id}' not found.")

    if visit.status != "IN_CONSULTATION":
        raise ValueError(f"Visit is not in consultation (current status: {visit.status}).")

    is_supervisor_or_faculty = doctor_user.role_id in ("ADMIN", "SUPERVISOR") or (
        getattr(doctor_user, "cadre", None) in ("Faculty", "Senior Doctor", "HOD", "Director")
    )
    if visit.consulting_doctor_id and visit.consulting_doctor_id != doctor_user.user_id and not is_supervisor_or_faculty:
        raise ValueError("Cannot reverse a consultation started by another doctor.")

    prev_doc = visit.consulting_doctor_id
    visit.status = "CHECKED_IN"
    visit.consultation_started_at = None
    visit.consulting_doctor_id = None
    visit.updated_at = now_utc
    visit.updated_by = doctor_user.user_id

    # Clean up empty untouched draft consultation (preserve if already edited)
    consult = session.scalars(select(Consultation).where(Consultation.visit_id == visit.visit_id)).first()
    if consult and consult.status == "DRAFT" and not consult.examination_notes and not consult.diagnoses and not consult.prescriptions:
        session.delete(consult)

    sync_log_event(
        session=session,
        entity_type="visit",
        entity_id=visit.visit_id,
        action="NOT_THIS_PATIENT",
        user_id=doctor_user.user_id,
        device_id=device_id,
        old_value={"status": "IN_CONSULTATION", "consulting_doctor_id": prev_doc},
        new_value={"status": "CHECKED_IN", "reason": reason},
        source="live",
    )
    session.commit()
    return visit


def _format_vitals_response(v: Vitals, recorded_by_name: str | None = None) -> VitalsResponse:
    temp_f = round((v.temperature_c * Decimal("9") / Decimal("5")) + Decimal("32"), 2)
    return VitalsResponse(
        id=v.id,
        patient_uhid=v.patient_uhid,
        visit_id=v.visit_id,
        recorded_by=v.recorded_by,
        recorded_by_name=recorded_by_name,
        weight_kg=v.weight_kg,
        height_cm=v.height_cm,
        bmi=v.bmi,
        systolic_bp=v.systolic_bp,
        diastolic_bp=v.diastolic_bp,
        pulse_bpm=v.pulse_bpm,
        temperature_c=v.temperature_c,
        temperature_f=temp_f,
        temperature_unit_entered=getattr(v, "temperature_unit_entered", "C") or "C",
        spo2_percent=v.spo2_percent,
        respiratory_rate=getattr(v, "respiratory_rate", None),
        random_blood_sugar_mg_dl=v.random_blood_sugar_mg_dl,
        alert_flags=v.alert_flags or {},
        supersedes_vitals_id=getattr(v, "supersedes_vitals_id", None),
        correction_reason=getattr(v, "correction_reason", None),
        recorded_at=(v.recorded_at or v.created_at).isoformat(),
        created_at=v.created_at.isoformat(),
    )


def get_visit_vitals(session: Session, visit_id: str) -> list[VitalsResponse]:
    """Retrieve recorded vitals for a visit (newest first, preserving history)."""
    rows = session.scalars(
        select(Vitals)
        .where(Vitals.visit_id == visit_id, Vitals.voided_at.is_(None))
        .order_by(Vitals.recorded_at.desc(), Vitals.created_at.desc())
    ).all()
    user_ids = {r.recorded_by for r in rows}
    names: dict[str, str] = {}
    if user_ids:
        for u in session.scalars(select(AppUser).where(AppUser.user_id.in_(user_ids))).all():
            names[u.user_id] = u.name
    return [_format_vitals_response(r, names.get(r.recorded_by)) for r in rows]


def get_patient_vitals_history(session: Session, uhid: str, limit: int = 20) -> list[VitalsResponse]:
    """Retrieve historical vitals across visits for a patient."""
    rows = session.scalars(
        select(Vitals)
        .where(Vitals.patient_uhid == uhid, Vitals.voided_at.is_(None))
        .order_by(Vitals.recorded_at.desc(), Vitals.created_at.desc())
        .limit(limit)
    ).all()
    user_ids = {r.recorded_by for r in rows}
    names: dict[str, str] = {}
    if user_ids:
        for u in session.scalars(select(AppUser).where(AppUser.user_id.in_(user_ids))).all():
            names[u.user_id] = u.name
    return [_format_vitals_response(r, names.get(r.recorded_by)) for r in rows]


def record_vitals(
    session: Session,
    user: AppUser,
    device_id: str,
    visit_id: str,
    payload: VitalsCreate,
) -> Vitals:
    """Record patient vital signs with physiological range checks, alert flags, and non-destructive correction history."""
    now_utc = datetime.now(UTC)
    visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
    if not visit:
        raise ValueError(f"Visit '{visit_id}' not found.")

    patient = session.scalars(select(Patient).where(Patient.uhid == visit.patient_uhid)).first()
    if not patient:
        raise ValueError(f"Patient '{visit.patient_uhid}' not found.")

    # 1. Convert Fahrenheit to Celsius if supplied in Fahrenheit
    temp_val = payload.temperature_val
    unit_entered = (payload.temperature_unit or "C").upper()
    if unit_entered == "F":
        temp_c = (temp_val - Decimal("32")) * Decimal("5") / Decimal("9")
    else:
        temp_c = temp_val
    temp_c = round(temp_c, 2)

    # 2. Compute BMI for adults (age >= 18)
    bmi_val = None
    if patient.estimated_age_years is None or patient.estimated_age_years >= 18:
        height_m = payload.height_cm / Decimal("100")
        if height_m > 0:
            bmi_val = round(payload.weight_kg / (height_m * height_m), 2)

    # 3. Compute Clinical Alert Flags
    alert_flags: dict[str, Any] = {}
    if payload.systolic_bp >= 140 or payload.diastolic_bp >= 90:
        alert_flags["bp_high"] = True
    elif payload.systolic_bp <= 90 or payload.diastolic_bp <= 60:
        alert_flags["bp_low"] = True

    if payload.pulse_bpm > 100:
        alert_flags["pulse_high"] = True
    elif payload.pulse_bpm < 50:
        alert_flags["pulse_low"] = True

    if temp_c >= Decimal("38.0"):
        alert_flags["fever"] = True
    elif temp_c < Decimal("35.5"):
        alert_flags["hypothermia"] = True

    if payload.spo2_percent < 94:
        alert_flags["hypoxia"] = True

    if payload.respiratory_rate is not None:
        if payload.respiratory_rate > 22:
            alert_flags["tachypnea"] = True
        elif payload.respiratory_rate < 12:
            alert_flags["bradypnea"] = True

    if payload.random_blood_sugar_mg_dl is not None:
        if payload.random_blood_sugar_mg_dl > 200:
            alert_flags["rbs_high"] = True
        elif payload.random_blood_sugar_mg_dl < 70:
            alert_flags["rbs_low"] = True

    # Verify supersedes_vitals_id if correcting an existing entry (never overwrite old rows)
    supersedes_id = payload.supersedes_vitals_id
    if supersedes_id:
        prior = session.scalars(select(Vitals).where(Vitals.id == supersedes_id)).first()
        if not prior or prior.patient_uhid != visit.patient_uhid:
            raise ValueError("Superseded vitals record not found for this patient.")
        if not payload.correction_reason or len(payload.correction_reason.strip()) < 3:
            raise ValueError("A correction reason (min 3 chars) is required when revising recorded vitals.")

    vitals = Vitals(
        patient_uhid=visit.patient_uhid,
        visit_id=visit.visit_id,
        recorded_by=user.user_id,
        weight_kg=payload.weight_kg,
        height_cm=payload.height_cm,
        bmi=bmi_val,
        systolic_bp=payload.systolic_bp,
        diastolic_bp=payload.diastolic_bp,
        pulse_bpm=payload.pulse_bpm,
        temperature_c=temp_c,
        temperature_unit_entered=unit_entered,
        spo2_percent=payload.spo2_percent,
        respiratory_rate=payload.respiratory_rate,
        random_blood_sugar_mg_dl=payload.random_blood_sugar_mg_dl,
        alert_flags=alert_flags,
        supersedes_vitals_id=supersedes_id,
        correction_reason=payload.correction_reason.strip() if payload.correction_reason else None,
        recorded_at=now_utc,
        is_demo=get_app_mode(session) == "DEMO",
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(vitals)

    sync_log_event(
        session=session,
        entity_type="vitals",
        entity_id=str(vitals.id),
        action="CORRECT_VITALS" if supersedes_id else "RECORD_VITALS",
        user_id=user.user_id,
        device_id=device_id,
        old_value={"supersedes_vitals_id": str(supersedes_id)} if supersedes_id else None,
        new_value={
            "visit_id": visit_id,
            "patient_uhid": visit.patient_uhid,
            "weight_kg": str(payload.weight_kg),
            "height_cm": str(payload.height_cm),
            "bmi": str(bmi_val) if bmi_val else None,
            "bp": f"{payload.systolic_bp}/{payload.diastolic_bp}",
            "pulse": payload.pulse_bpm,
            "resp_rate": payload.respiratory_rate,
            "temp_c": str(temp_c),
            "unit_entered": unit_entered,
            "spo2": payload.spo2_percent,
            "alert_flags": alert_flags,
            "correction_reason": payload.correction_reason,
        },
        source="live",
    )
    session.commit()
    return vitals


def get_patient_allergy_status(session: Session, uhid: str) -> AllergyStatusResponse:
    """Get active allergy status, structured allergen entries, and audit history for a patient."""
    status_rec = session.scalars(
        select(PatientAllergyStatus).where(
            PatientAllergyStatus.patient_uhid == uhid,
            PatientAllergyStatus.voided_at.is_(None),
        )
    ).first()

    allergies = session.scalars(
        select(AllergyEntry).where(
            AllergyEntry.patient_uhid == uhid,
            AllergyEntry.voided_at.is_(None),
        ).order_by(AllergyEntry.created_at.desc())
    ).all()

    user_ids = {status_rec.recorded_by} if status_rec else set()
    user_ids.update(a.recorded_by or a.created_by for a in allergies)
    names: dict[str, str] = {}
    if user_ids:
        for u in session.scalars(select(AppUser).where(AppUser.user_id.in_(user_ids))).all():
            names[u.user_id] = u.name

    audit_rows = session.scalars(
        select(EventLog).where(
            EventLog.entity_type == "patient_allergy_status",
            EventLog.entity_id == uhid,
        ).order_by(EventLog.server_time.desc()).limit(10)
    ).all()

    status_str = status_rec.status if status_rec else "NOT_ASSESSED"
    is_allergic_state = status_str in ("ALLERGIC", "RECORDED_LIST")
    return AllergyStatusResponse(
        patient_uhid=uhid,
        status=status_str,
        recorded_by=status_rec.recorded_by if status_rec else "unassessed",
        recorded_by_name=names.get(status_rec.recorded_by) if status_rec else None,
        recorded_at=status_rec.recorded_at.isoformat() if status_rec else datetime.now(UTC).isoformat(),
        notes=getattr(status_rec, "notes", None) if status_rec else None,
        has_active_allergy=is_allergic_state and len(allergies) > 0,
        allergies=[
            {
                "id": str(a.id),
                "type": a.allergen_type,
                "code": a.allergen_code,
                "name": a.allergen_name,
                "reaction": getattr(a, "reaction", None),
                "severity": a.severity,
                "notes": a.reaction_notes,
                "recorded_by": a.recorded_by or a.created_by,
                "recorded_by_name": names.get(a.recorded_by or a.created_by),
                "recorded_at": (getattr(a, "recorded_at", None) or a.created_at).isoformat(),
            }
            for a in allergies
        ],
        audit_history=[
            {
                "action": ev.action,
                "user_id": ev.user_id,
                "at": ev.server_time.isoformat(),
                "old_value": ev.old_value,
                "new_value": ev.new_value,
            }
            for ev in audit_rows
        ],
    )


def record_allergy_status(
    session: Session,
    user: AppUser,
    device_id: str,
    uhid: str,
    payload: AllergyStatusUpdate,
) -> PatientAllergyStatus:
    """Record or update patient allergy status with full audit history (PRD Section 6.2)."""
    now_utc = datetime.now(UTC)
    patient = session.scalars(select(Patient).where(Patient.uhid == uhid)).first()
    if not patient:
        raise ValueError(f"Patient '{uhid}' not found.")

    norm_status = payload.status.upper().strip()
    if norm_status in ("ALLERGIC", "RECORDED_LIST") and not payload.allergies:
        raise ValueError("Known allergy status requires at least one substance/medicine allergen entry.")
    if norm_status == "UNABLE_TO_CONFIRM" and (not payload.notes or len(payload.notes.strip()) < 3):
        raise ValueError("Please document why allergy history could not be confirmed.")

    status_rec = session.scalars(
        select(PatientAllergyStatus).where(PatientAllergyStatus.patient_uhid == uhid)
    ).first()

    old_status = status_rec.status if status_rec else "NOT_ASSESSED"

    if status_rec:
        status_rec.status = norm_status
        status_rec.notes = payload.notes.strip() if payload.notes else None
        status_rec.recorded_by = user.user_id
        status_rec.recorded_at = now_utc
        status_rec.updated_at = now_utc
        status_rec.updated_by = user.user_id
    else:
        status_rec = PatientAllergyStatus(
            patient_uhid=uhid,
            status=norm_status,
            notes=payload.notes.strip() if payload.notes else None,
            recorded_by=user.user_id,
            recorded_at=now_utc,
            is_demo=get_app_mode(session) == "DEMO",
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(status_rec)

    existing_active = session.scalars(
        select(AllergyEntry).where(
            AllergyEntry.patient_uhid == uhid,
            AllergyEntry.voided_at.is_(None),
        )
    ).all()

    if norm_status in ("ALLERGIC", "RECORDED_LIST"):
        incoming_codes = {e.allergen_code.upper() for e in payload.allergies}
        for old_e in existing_active:
            if old_e.allergen_code.upper() not in incoming_codes:
                old_e.voided_at = now_utc
                old_e.voided_by = user.user_id
                old_e.void_reason_code = "CLINICAL_REVISION"

        for entry in payload.allergies:
            code_u = entry.allergen_code.upper()
            existing_entry = next((e for e in existing_active if e.allergen_code.upper() == code_u and e.voided_at is None), None)
            if existing_entry:
                existing_entry.allergen_type = entry.allergen_type
                existing_entry.allergen_name = entry.allergen_name
                existing_entry.reaction = entry.reaction
                existing_entry.severity = entry.severity
                existing_entry.reaction_notes = entry.reaction_notes
                existing_entry.recorded_by = user.user_id
                existing_entry.recorded_at = now_utc
                existing_entry.updated_at = now_utc
                existing_entry.updated_by = user.user_id
            else:
                session.add(
                    AllergyEntry(
                        patient_uhid=uhid,
                        allergen_type=entry.allergen_type,
                        allergen_code=code_u,
                        allergen_name=entry.allergen_name,
                        reaction=entry.reaction,
                        severity=entry.severity,
                        reaction_notes=entry.reaction_notes,
                        recorded_by=user.user_id,
                        recorded_at=now_utc,
                        is_demo=get_app_mode(session) == "DEMO",
                        created_by=user.user_id,
                        created_device=device_id,
                        updated_by=user.user_id,
                    )
                )
    else:
        for old_e in existing_active:
            old_e.voided_at = now_utc
            old_e.voided_by = user.user_id
            old_e.void_reason_code = f"STATUS_CHANGED_{norm_status}"

    sync_log_event(
        session=session,
        entity_type="patient_allergy_status",
        entity_id=uhid,
        action="UPDATE_ALLERGY_STATUS",
        user_id=user.user_id,
        device_id=device_id,
        old_value={"status": old_status},
        new_value={
            "status": norm_status,
            "notes": payload.notes,
            "allergens": [
                {"name": e.allergen_name, "reaction": e.reaction, "severity": e.severity}
                for e in payload.allergies
            ],
        },
        source="live",
    )
    session.commit()
    return status_rec


def get_pregnancy_status(session: Session, uhid: str) -> PregnancyStatusResponse | None:
    """Retrieve pregnancy status for female patient."""
    rec = session.scalars(
        select(PregnancyStatus)
        .where(PregnancyStatus.patient_uhid == uhid, PregnancyStatus.voided_at.is_(None))
        .order_by(PregnancyStatus.recorded_at.desc())
    ).first()

    if not rec:
        return None

    return PregnancyStatusResponse(
        patient_uhid=uhid,
        visit_id=rec.visit_id,
        status=rec.status,
        recorded_by=rec.recorded_by,
        recorded_at=rec.recorded_at.isoformat(),
        notes=rec.notes,
    )


def record_pregnancy_status(
    session: Session,
    user: AppUser,
    device_id: str,
    uhid: str,
    visit_id: str | None,
    payload: PregnancyStatusUpdate,
) -> PregnancyStatus:
    """Record pregnancy status (PRD Section 6.2)."""
    now_utc = datetime.now(UTC)
    patient = session.scalars(select(Patient).where(Patient.uhid == uhid)).first()
    if not patient:
        raise ValueError(f"Patient '{uhid}' not found.")

    rec = PregnancyStatus(
        patient_uhid=uhid,
        visit_id=visit_id,
        status=payload.status,
        recorded_by=user.user_id,
        recorded_at=now_utc,
        notes=payload.notes,
        is_demo=get_app_mode(session) == "DEMO",
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(rec)

    sync_log_event(
        session=session,
        entity_type="pregnancy_status",
        entity_id=str(rec.id),
        action="RECORD_PREGNANCY_STATUS",
        user_id=user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={"patient_uhid": uhid, "status": payload.status},
        source="live",
    )
    session.commit()
    return rec


# --- Safety Rule Engine (PRD Section 7 & Section 15) ---

def check_prescription_safety(
    session: Session,
    uhid: str,
    prescriptions: list[PrescriptionLineCreate],
) -> list[SafetyCheckResult]:
    """Evaluate clinical safety rules for prescription lines (PRD Section 7).

    Rules:
    - Allergy status missing -> HARD_STOP
    - Medicine allergen tag matches recorded allergy -> HARD_STOP
    - Duplicate medicine in same prescription -> SOFT_WARNING
    """
    results: list[SafetyCheckResult] = []

    # 1. Allergy status mandatory
    allergy_status_rec = session.scalars(
        select(PatientAllergyStatus).where(
            PatientAllergyStatus.patient_uhid == uhid,
            PatientAllergyStatus.voided_at.is_(None),
        )
    ).first()

    if not allergy_status_rec or allergy_status_rec.status in ("UNKNOWN", "NOT_ASSESSED"):
        results.append(
            SafetyCheckResult(
                status="HARD_STOP",
                rule_type="ALLERGY",
                message="Allergy status is missing or UNKNOWN. Allergy status must be explicitly assessed before signing prescription.",
                rule_version="1.0",
                can_override=False,
            )
        )
        return results

    # Get active allergens
    active_allergens: dict[str, str] = {}
    if allergy_status_rec.status in ("ALLERGIC", "RECORDED_LIST"):
        entries = session.scalars(
            select(AllergyEntry).where(
                AllergyEntry.patient_uhid == uhid,
                AllergyEntry.voided_at.is_(None),
            )
        ).all()
        for e in entries:
            active_allergens[e.allergen_code.upper()] = e.allergen_name

    # 2. Check each medicine
    seen_codes: set[str] = set()
    for line in prescriptions:
        med = session.scalars(select(Medicine).where(Medicine.code == line.medicine_code)).first()
        if not med:
            continue

        # Duplicate check (Soft Warning)
        if med.code in seen_codes:
            results.append(
                SafetyCheckResult(
                    status="SOFT_WARNING",
                    rule_type="DUPLICATE_MEDICINE",
                    message=f"Duplicate medicine prescribed: {med.name} ({med.code}).",
                    rule_version="1.0",
                    can_override=True,
                )
            )
        seen_codes.add(med.code)

        # Allergen match (Hard Stop)
        med_allergens = [a.upper() for a in med.allergen_codes]
        for allergen in med_allergens:
            if allergen in active_allergens:
                results.append(
                    SafetyCheckResult(
                        status="HARD_STOP",
                        rule_type="ALLERGY",
                        message=f"Allergy Hard Stop: {med.name} contains '{active_allergens[allergen]}' ({allergen}) to which patient is allergic.",
                        rule_version="1.0",
                        can_override=True,  # Can override with doctor reason
                    )
                )

    return results


def check_plan_safety(
    session: Session,
    uhid: str,
    plans: list[Any],
) -> list[SafetyCheckResult]:
    """Evaluate safety rules for planned procedures (PRD Section 7 & Section 15).

    Rules:
    - Fail-closed: missing room type, duration, or window cannot be scheduled.
    - Fitness-checked procedures require completed checklist responses.
    - Absolute contraindication -> HARD_STOP (requires second faculty approver).
    - Standard contraindication -> HARD_STOP (requires doctor reason override).
    - Vital limits for fitness-checked procedures must be configured and satisfied.
    """
    results: list[SafetyCheckResult] = []

    # Get latest vitals for patient
    latest_vitals = session.scalars(
        select(Vitals)
        .where(Vitals.patient_uhid == uhid, Vitals.voided_at.is_(None))
        .order_by(Vitals.created_at.desc())
    ).first()

    for p in plans:
        proc = session.scalars(select(Procedure).where(Procedure.code == p.procedure_code)).first()
        if not proc:
            results.append(
                SafetyCheckResult(
                    status="HARD_STOP",
                    rule_type="PROCEDURE_CONFIG",
                    message=f"Procedure '{p.procedure_code}' does not exist in Procedure Master.",
                    rule_version="1.0",
                )
            )
            continue

        # 1. Fail-closed: missing room type, duration, or window
        missing_configs = []
        if not proc.room_type_needed:
            missing_configs.append("room_type_needed")
        if not proc.standard_duration_minutes:
            missing_configs.append("standard_duration_minutes")
        if not proc.allowed_time_window_start or not proc.allowed_time_window_end:
            missing_configs.append("allowed_time_window")

        if missing_configs:
            results.append(
                SafetyCheckResult(
                    status="HARD_STOP",
                    rule_type="PROCEDURE_CONFIG",
                    message=f"Procedure '{proc.code}' is missing required configuration ({', '.join(missing_configs)}) — fail closed.",
                    rule_version="1.0",
                    can_override=False,
                )
            )

        # 2. If fitness-checked:
        if proc.is_fitness_checked:
            checklist_items = session.scalars(
                select(FitnessChecklistItem).where(
                    FitnessChecklistItem.procedure_code == proc.code,
                    FitnessChecklistItem.voided_at.is_(None),
                )
            ).all()

            responses_by_id = {str(r.checklist_item_id): r.response_value for r in getattr(p, "checklist_responses", [])}

            # Check for missing checklist responses
            for item in checklist_items:
                item_id_str = str(item.id)
                if item_id_str not in responses_by_id:
                    results.append(
                        SafetyCheckResult(
                            status="HARD_STOP",
                            rule_type="CONTRAINDICATION",
                            message=f"Missing fitness checklist response for '{item.question_text_en}' ({proc.code}).",
                            rule_version="1.0",
                            can_override=False,
                        )
                    )
                elif responses_by_id[item_id_str] is False:
                    # Contraindication present!
                    if item.is_absolute_contraindication:
                        results.append(
                            SafetyCheckResult(
                                status="HARD_STOP",
                                rule_type="CONTRAINDICATION",
                                message=f"Absolute Contraindication for {proc.code}: '{item.question_text_en}'. Requires second approver from faculty approval group.",
                                rule_version="1.0",
                                can_override=True,
                                requires_second_approver=True,
                            )
                        )
                    else:
                        results.append(
                            SafetyCheckResult(
                                status="HARD_STOP",
                                rule_type="CONTRAINDICATION",
                                message=f"Relative Contraindication for {proc.code}: '{item.question_text_en}'. Override requires doctor reason chip.",
                                rule_version="1.0",
                                can_override=True,
                                requires_second_approver=False,
                            )
                        )

            # 3. Check vital limits setting
            setting_key = f"vital_limits.{proc.code.lower()}"
            limit_setting = session.scalars(select(Setting).where(Setting.key == setting_key)).first()
            if not limit_setting or not limit_setting.value:
                results.append(
                    SafetyCheckResult(
                        status="HARD_STOP",
                        rule_type="VITAL_LIMIT",
                        message=f"Vital limits for '{proc.code}' are not configured in settings ({setting_key}) — fail closed.",
                        rule_version="1.0",
                        can_override=False,
                    )
                )
            elif latest_vitals:
                limits = json.loads(limit_setting.value)
                v = latest_vitals
                out_of_range = []
                if "systolic_max" in limits and v.systolic_bp > limits["systolic_max"]:
                    out_of_range.append(f"Systolic BP {v.systolic_bp} > {limits['systolic_max']}")
                if "systolic_min" in limits and v.systolic_bp < limits["systolic_min"]:
                    out_of_range.append(f"Systolic BP {v.systolic_bp} < {limits['systolic_min']}")
                if "diastolic_max" in limits and v.diastolic_bp > limits["diastolic_max"]:
                    out_of_range.append(f"Diastolic BP {v.diastolic_bp} > {limits['diastolic_max']}")
                if "diastolic_min" in limits and v.diastolic_bp < limits["diastolic_min"]:
                    out_of_range.append(f"Diastolic BP {v.diastolic_bp} < {limits['diastolic_min']}")
                if "pulse_max" in limits and v.pulse_bpm > limits["pulse_max"]:
                    out_of_range.append(f"Pulse {v.pulse_bpm} > {limits['pulse_max']}")
                if "pulse_min" in limits and v.pulse_bpm < limits["pulse_min"]:
                    out_of_range.append(f"Pulse {v.pulse_bpm} < {limits['pulse_min']}")
                if "temp_max" in limits and v.temperature_c > Decimal(str(limits["temp_max"])):
                    out_of_range.append(f"Temperature {v.temperature_c}°C > {limits['temp_max']}°C")
                if "spo2_min" in limits and v.spo2_percent < limits["spo2_min"]:
                    out_of_range.append(f"SpO2 {v.spo2_percent}% < {limits['spo2_min']}%")

                if out_of_range:
                    results.append(
                        SafetyCheckResult(
                            status="HARD_STOP",
                            rule_type="VITAL_LIMIT",
                            message=f"Patient vitals out of safe limits for {proc.code}: {'; '.join(out_of_range)}.",
                            rule_version="1.0",
                            can_override=True,
                        )
                    )

    return results


# --- Consultation Workflow (PRD Section 6.3, 6.4, 6.5) ---

def save_consultation(
    session: Session,
    user: AppUser,
    device_id: str,
    visit_id: str,
    payload: ConsultationUpdate,
) -> Consultation:
    """Save or update draft consultation note (PRD Section 6.3)."""
    now_utc = datetime.now(UTC)
    is_demo_mode = get_app_mode(session) == "DEMO"
    consult = session.scalars(select(Consultation).where(Consultation.visit_id == visit_id)).first()
    if not consult:
        visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
        if not visit:
            raise ValueError(f"Visit '{visit_id}' not found.")
        is_pg = False
        if user.doctor_attributes and isinstance(user.doctor_attributes, dict):
            is_pg = not user.doctor_attributes.get("is_faculty", False)
        consult = Consultation(
            consultation_id=generate_consultation_id(session),
            visit_id=visit_id,
            patient_uhid=visit.patient_uhid,
            doctor_id=user.user_id,
            status="DRAFT",
            is_pg_or_intern=is_pg,
            is_demo=is_demo_mode,
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(consult)
        session.flush()

    if consult.status == "SIGNED":
        raise ValueError("Signed consultation notes cannot be edited. Use addenda.")

    consult.examination_notes = payload.examination_notes
    consult.advice_notes = payload.advice_notes
    consult.follow_up_date = payload.follow_up_date
    consult.updated_at = now_utc
    consult.updated_by = user.user_id

    # 1. Update complaints
    consult.complaints.clear()
    for c in payload.complaints:
        consult.complaints.append(
            ComplaintEntry(
                consultation_id=consult.id,
                complaint_text=c.complaint_text,
                duration_value=c.duration_value,
                duration_unit=c.duration_unit,
                mapped_code=c.mapped_code,
                confirmed_by_doctor=c.confirmed_by_doctor,
                is_demo=is_demo_mode,
                created_by=user.user_id,
                created_device=device_id,
                updated_by=user.user_id,
            )
        )

    # 2. Update diagnoses
    consult.diagnoses.clear()
    for d in payload.diagnoses:
        dx_master = session.scalars(select(Diagnosis).where(Diagnosis.code == d.diagnosis_code)).first()
        if not dx_master:
            raise ValueError(f"Invalid diagnosis code '{d.diagnosis_code}'. Code must exist in Diagnosis Master.")
        consult.diagnoses.append(
            DiagnosisEntry(
                consultation_id=consult.id,
                diagnosis_code=d.diagnosis_code,
                is_primary=d.is_primary,
                diagnosis_type=d.diagnosis_type,
                modern_code=d.modern_code,
                notes=d.notes,
                is_demo=is_demo_mode,
                created_by=user.user_id,
                created_device=device_id,
                updated_by=user.user_id,
            )
        )

    # 3. Update prescriptions
    consult.prescriptions.clear()
    for p in payload.prescriptions:
        consult.prescriptions.append(
            PrescriptionLine(
                consultation_id=consult.id,
                medicine_code=p.medicine_code,
                dose=p.dose,
                unit=getattr(p, "unit", None),
                route=getattr(p, "route", "ORAL") or "ORAL",
                timing=p.timing,
                sevana_kala=getattr(p, "sevana_kala", None),
                anupana=p.anupana,
                duration_days=p.duration_days,
                special_instructions=p.special_instructions,
                is_demo=is_demo_mode,
                created_by=user.user_id,
                created_device=device_id,
                updated_by=user.user_id,
            )
        )

    # 4. Update plans and checklist responses
    consult.plans.clear()
    for pl in payload.plans:
        proc_obj = session.scalars(select(Procedure).where(Procedure.code == pl.procedure_code)).first()
        if not proc_obj:
            raise ValueError(f"Unknown procedure code '{pl.procedure_code}'. Select from Procedure Master.")
        plan_obj = Plan(
            consultation_id=consult.id,
            procedure_code=pl.procedure_code,
            number_of_sittings=pl.number_of_sittings,
            frequency=getattr(pl, "frequency", "DAILY") or "DAILY",
            start_date=getattr(pl, "start_date", None),
            end_date=getattr(pl, "end_date", None),
            contraindications_notes=getattr(pl, "contraindications_notes", None),
            preferred_start_window=pl.preferred_start_window,
            medicine_or_oil_text=pl.medicine_or_oil_text,
            special_instructions=pl.special_instructions,
            needs_ground_floor=pl.needs_ground_floor,
            time_window_override=pl.time_window_override,
            time_window_override_reason=pl.time_window_override_reason,
            custom_duration_minutes=getattr(pl, "custom_duration_minutes", None),
            preferred_slot_time=(
                datetime.strptime(pl.preferred_slot_time[:5], "%H:%M").time()
                if getattr(pl, "preferred_slot_time", None)
                else None
            ),
            preferred_room_id=getattr(pl, "preferred_room_id", None),
            preferred_therapist_id=getattr(pl, "preferred_therapist_id", None),
            status="PLANNED",
            is_demo=is_demo_mode,
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        consult.plans.append(plan_obj)
        session.flush()

        for cr in pl.checklist_responses:
            plan_obj.checklist_responses.append(
                ChecklistResponse(
                    plan_id=plan_obj.id,
                    checklist_item_id=cr.checklist_item_id,
                    response_value=cr.response_value,
                    notes=cr.notes,
                    is_demo=is_demo_mode,
                    created_by=user.user_id,
                    created_device=device_id,
                    updated_by=user.user_id,
                )
            )

    # 5. Record any overrides
    for ov in payload.overrides:
        session.add(
            OverrideRecord(
                override_type=ov.override_type,
                entity_type=ov.entity_type,
                entity_id=ov.entity_id,
                reason_chip=ov.reason_chip,
                justification=ov.justification,
                doctor_id=user.user_id,
                second_approver_id=ov.second_approver_id,
                rule_version="1.0",
                is_demo=is_demo_mode,
                created_by=user.user_id,
                created_device=device_id,
                updated_by=user.user_id,
            )
        )

    sync_log_event(
        session=session,
        entity_type="consultation",
        entity_id=consult.consultation_id,
        action="SAVE_CONSULTATION_DRAFT",
        user_id=user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={
            "consultation_id": consult.consultation_id,
            "complaints_count": len(consult.complaints),
            "diagnoses_count": len(consult.diagnoses),
            "prescriptions_count": len(consult.prescriptions),
            "plans_count": len(consult.plans),
        },
        source="live",
    )
    session.commit()
    return consult


def sign_consultation(
    session: Session,
    user: AppUser,
    device_id: str,
    consultation_id: str,
) -> Consultation:
    """Sign and lock consultation note (PRD Section 6.3, 6.4, 6.5).

    Enforces:
    - Allergy status mandatory.
    - All safety checks pass or have valid logged overrides.
    - If doctor is PG or intern: status -> PENDING_FACULTY_SIGNOFF.
    - If doctor is Faculty: status -> SIGNED; visit -> CONSULT_DONE; triggers printing and scheduler.
    """
    now_utc = datetime.now(UTC)
    consult = session.scalars(
        select(Consultation).where(Consultation.consultation_id == consultation_id)
    ).first()
    if not consult:
        raise ValueError(f"Consultation '{consultation_id}' not found.")

    if consult.status == "SIGNED":
        raise ValueError("Consultation is already signed and locked.")

    # Guard A: Mandatory Allergy Status Check (PRD Section 7.3)
    allergy_status_rec = session.scalars(
        select(PatientAllergyStatus).where(
            PatientAllergyStatus.patient_uhid == consult.patient_uhid,
            PatientAllergyStatus.voided_at.is_(None),
        )
    ).first()
    if not allergy_status_rec or not allergy_status_rec.status or allergy_status_rec.status == "NOT_ASSESSED":
        raise ValueError("Allergy status must be explicitly assessed and confirmed before signing consultation (No Known Allergies, Known Allergies, or Unable to Confirm with reason).")
    if allergy_status_rec.status == "UNKNOWN" and not (allergy_status_rec.notes or "").strip():
        raise ValueError("When allergy status is 'Unable to Confirm', please enter a brief clinical reason/note before signing.")

    # Guard B: Mandatory Pregnancy Status Check for female patients in reproductive age (PRD Section 7.3)
    patient = session.scalars(select(Patient).where(Patient.uhid == consult.patient_uhid)).first()
    if patient and getattr(patient, "gender", "").upper() == "FEMALE":
        age = getattr(patient, "estimated_age_years", None)
        if age is None or (12 <= age <= 55):
            preg_rec = session.scalars(
                select(PregnancyStatus).where(
                    PregnancyStatus.patient_uhid == consult.patient_uhid,
                    PregnancyStatus.voided_at.is_(None),
                )
            ).first()
            if not preg_rec or not preg_rec.status:
                raise ValueError("Pregnancy status must be explicitly recorded for female patient in reproductive age band before signing consultation (NOT_PREGNANT, PREGNANT, LACTATING, or UNKNOWN).")

    # Guard C: Mandatory Coded Primary Diagnosis (PRD Section 7.5)
    primary_dx = [d for d in consult.diagnoses if d.is_primary]
    if not primary_dx:
        raise ValueError("Primary diagnosis code is required to sign consultation.")
    secondary_dx = [d for d in consult.diagnoses if not d.is_primary]
    if len(secondary_dx) > 3:
        raise ValueError("A maximum of 3 secondary diagnoses is allowed.")
    for d in consult.diagnoses:
        dx_master = session.scalars(select(Diagnosis).where(Diagnosis.code == d.diagnosis_code)).first()
        if not dx_master:
            raise ValueError(f"Invalid diagnosis code '{d.diagnosis_code}'. Code must exist in Diagnosis Master.")

    # Guard D: Schedule E(1) Numeric Duration Guard (PRD Section 7.6)
    for line in consult.prescriptions:
        med = session.scalars(select(Medicine).where(Medicine.code == line.medicine_code)).first()
        if med and getattr(med, "is_schedule_e1", False):
            if not line.duration_days or line.duration_days <= 0:
                raise ValueError(f"Schedule E(1) medicine '{med.name}' ({med.code}) requires a positive numeric duration.")

    # 1. Check prescription safety
    lines_schema = [
        PrescriptionLineCreate(
            medicine_code=l.medicine_code,
            dose=l.dose,
            timing=l.timing,
            anupana=l.anupana,
            duration_days=l.duration_days,
            special_instructions=l.special_instructions,
        )
        for l in consult.prescriptions
    ]
    rx_safety = check_prescription_safety(session, consult.patient_uhid, lines_schema)
    hard_stops = [s for s in rx_safety if s.status == "HARD_STOP"]

    # 2. Check plan safety
    plan_safety = check_plan_safety(session, consult.patient_uhid, consult.plans)
    hard_stops.extend([s for s in plan_safety if s.status == "HARD_STOP"])

    # 3. Check overrides for any hard stops
    if hard_stops:
        overrides = session.scalars(
            select(OverrideRecord).where(
                OverrideRecord.entity_id == consult.consultation_id,
                OverrideRecord.voided_at.is_(None),
            )
        ).all()

        unresolved_reasons = []
        for hs in hard_stops:
            if not hs.can_override:
                unresolved_reasons.append(hs.message)
                continue

            # Find matching override
            matched_ov = [ov for ov in overrides if ov.override_type == hs.rule_type]
            if not matched_ov:
                unresolved_reasons.append(f"Unresolved Hard Stop ({hs.rule_type}): {hs.message}")
            elif hs.requires_second_approver and not matched_ov[0].second_approver_id:
                unresolved_reasons.append(f"Absolute Contraindication requires second approver: {hs.message}")

        if unresolved_reasons:
            raise ValueError(f"Cannot sign consultation due to safety violations: {'; '.join(unresolved_reasons)}")

    # 4. Check whether signing doctor is PG or Faculty (PRD Section 7.7)
    user_cadre = getattr(user, "cadre", None)
    is_faculty = False
    if user_cadre and user_cadre in ("Faculty", "Senior Resident", "Medical Officer", "HOD", "Director"):
        is_faculty = True
    elif user_cadre in ("PG Scholar", "Intern"):
        is_faculty = False
    elif user.doctor_attributes and isinstance(user.doctor_attributes, dict):
        is_faculty = user.doctor_attributes.get("is_faculty", False)

    visit = session.scalars(select(Visit).where(Visit.visit_id == consult.visit_id)).first()

    if not is_faculty:
        # Note signed by PG/intern -> PENDING_FACULTY_SIGNOFF
        consult.status = "PENDING_FACULTY_SIGNOFF"
        consult.signed_at = now_utc
        consult.signed_by = user.user_id
        consult.is_pg_or_intern = True
        consult.updated_at = now_utc
        consult.updated_by = user.user_id

        if visit:
            visit.status = "PENDING_FACULTY_SIGNOFF"
            visit.updated_at = now_utc
            visit.updated_by = user.user_id

        sync_log_event(
            session=session,
            entity_type="consultation",
            entity_id=consult.consultation_id,
            action="SIGN_PG_CONSULTATION",
            user_id=user.user_id,
            device_id=device_id,
            old_value={"status": "DRAFT"},
            new_value={"status": "PENDING_FACULTY_SIGNOFF", "signed_by": user.user_id},
            source="live",
        )
    else:
        # Note signed by Faculty -> SIGNED
        consult.status = "SIGNED"
        consult.signed_at = now_utc
        consult.signed_by = user.user_id
        consult.faculty_cosigned_at = now_utc
        consult.faculty_cosigned_by = user.user_id
        consult.updated_at = now_utc
        consult.updated_by = user.user_id

        if visit:
            visit.status = "CONSULT_DONE"
            visit.consultation_ended_at = now_utc
            visit.updated_at = now_utc
            visit.updated_by = user.user_id

        # Update planned procedures to APPROVED so they appear in Needs Scheduling & create Courses
        for pl in consult.plans:
            pl.status = "APPROVED"
        _create_courses_for_approved_plans(session, consult, visit, user, device_id)

        sync_log_event(
            session=session,
            entity_type="consultation",
            entity_id=consult.consultation_id,
            action="SIGN_FACULTY_CONSULTATION",
            user_id=user.user_id,
            device_id=device_id,
            old_value={"status": "DRAFT"},
            new_value={"status": "SIGNED", "signed_by": user.user_id},
            source="live",
        )

    _upsert_consultation_followup(session, consult, visit, user.user_id, device_id)
    session.commit()
    return consult


def _upsert_consultation_followup(
    session: Session,
    consult: Consultation,
    visit: Visit | None,
    actor_id: str,
    device_id: str,
) -> None:
    """Create or update a FollowUpPlan whenever a consultation records a follow_up_date."""
    if not consult.follow_up_date:
        return
    from backend.app.models.hospital_ops import FollowUpPlan

    existing = session.scalars(
        select(FollowUpPlan).where(
            FollowUpPlan.consultation_id == consult.id,
            FollowUpPlan.voided_at.is_(None),
        )
    ).first()
    dept_code = getattr(visit, "department_code", None) or "PANCHAKARMA"
    if existing:
        existing.recommended_date = consult.follow_up_date
        existing.doctor_id = consult.doctor_id
        existing.department_code = dept_code
        existing.notes = consult.advice_notes
        existing.updated_by = actor_id
    else:
        session.add(
            FollowUpPlan(
                followup_id=f"FUP-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
                patient_uhid=consult.patient_uhid,
                consultation_id=consult.id,
                recommended_date=consult.follow_up_date,
                department_code=dept_code,
                doctor_id=consult.doctor_id,
                notes=consult.advice_notes,
                status="PENDING",
                created_by=actor_id,
                created_device=device_id,
                updated_by=actor_id,
            )
        )


def faculty_cosign_consultation(
    session: Session,
    faculty_user: AppUser,
    device_id: str,
    consultation_id: str,
) -> Consultation:
    """Faculty doctor cosigns pending PG/intern consultation note (PRD Section 6.4)."""
    now_utc = datetime.now(UTC)
    consult = session.scalars(
        select(Consultation).where(Consultation.consultation_id == consultation_id)
    ).first()
    if not consult:
        raise ValueError(f"Consultation '{consultation_id}' not found.")

    if consult.status != "PENDING_FACULTY_SIGNOFF":
        raise ValueError(f"Consultation is not awaiting faculty signoff (status: {consult.status}).")

    consult.status = "SIGNED"
    consult.faculty_cosigned_at = now_utc
    consult.faculty_cosigned_by = faculty_user.user_id
    consult.updated_at = now_utc
    consult.updated_by = faculty_user.user_id

    visit = session.scalars(select(Visit).where(Visit.visit_id == consult.visit_id)).first()
    if visit:
        visit.status = "CONSULT_DONE"
        visit.consultation_ended_at = now_utc
        visit.updated_at = now_utc
        visit.updated_by = faculty_user.user_id

    for pl in consult.plans:
        pl.status = "APPROVED"
    _create_courses_for_approved_plans(session, consult, visit, faculty_user, device_id)

    sync_log_event(
        session=session,
        entity_type="consultation",
        entity_id=consult.consultation_id,
        action="FACULTY_COSIGN_CONSULTATION",
        user_id=faculty_user.user_id,
        device_id=device_id,
        old_value={"status": "PENDING_FACULTY_SIGNOFF"},
        new_value={"status": "SIGNED", "faculty_cosigned_by": faculty_user.user_id},
        source="live",
    )
    _upsert_consultation_followup(session, consult, visit, faculty_user.user_id, device_id)
    session.commit()
    return consult


def add_consultation_addendum(
    session: Session,
    user: AppUser,
    device_id: str,
    consultation_id: str,
    content: str,
) -> ConsultationAddendum:
    """Add dated addendum to a locked signed consultation note (PRD Section 6.3 & Section 15)."""
    now_utc = datetime.now(UTC)
    consult = session.scalars(
        select(Consultation).where(Consultation.consultation_id == consultation_id)
    ).first()
    if not consult:
        raise ValueError(f"Consultation '{consultation_id}' not found.")

    if consult.status != "SIGNED":
        raise ValueError("Addenda can only be added to SIGNED consultation notes.")

    addendum = ConsultationAddendum(
        consultation_id=consult.id,
        doctor_id=user.user_id,
        content=content,
        is_demo=get_app_mode(session) == "DEMO",
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(addendum)

    sync_log_event(
        session=session,
        entity_type="consultation_addendum",
        entity_id=str(addendum.id),
        action="ADD_CONSULTATION_ADDENDUM",
        user_id=user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={"consultation_id": consult.consultation_id, "addendum_length": len(content)},
        source="live",
    )
    session.commit()
    return addendum


def get_patient_clinical_history(
    session: Session,
    uhid: str,
    exclude_visit_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve complete real historical clinical visits, vitals, Prakriti, prescriptions, therapies, and adverse events."""
    patient = session.scalars(select(Patient).where(Patient.uhid == uhid, Patient.voided_at.is_(None))).first()
    if not patient:
        raise ValueError(f"Patient '{uhid}' not found.")

    visits_q = select(Visit).where(
        Visit.patient_uhid == uhid,
        Visit.voided_at.is_(None),
        Visit.status != "VOIDED",
    )
    if exclude_visit_id:
        visits_q = visits_q.where(Visit.visit_id != exclude_visit_id)
    visits = session.scalars(visits_q.order_by(Visit.check_in_time.desc())).all()

    consults = session.scalars(
        select(Consultation).where(Consultation.patient_uhid == uhid, Consultation.voided_at.is_(None))
    ).all()
    consult_by_visit = {c.visit_id: c for c in consults}

    all_vitals = get_patient_vitals_history(session, uhid, limit=50)
    vitals_by_visit: dict[str, list[dict[str, Any]]] = {}
    for vr in all_vitals:
        vitals_by_visit.setdefault(vr.visit_id, []).append(vr.model_dump())

    all_prakriti = session.scalars(
        select(PrakritiAssessment)
        .where(PrakritiAssessment.patient_uhid == uhid, PrakritiAssessment.voided_at.is_(None))
        .order_by(PrakritiAssessment.created_at.desc())
    ).all()

    courses = session.scalars(
        select(Course).where(Course.patient_uhid == uhid, Course.voided_at.is_(None)).order_by(Course.created_at.desc())
    ).all()
    courses_by_consult_id: dict[UUID, list[dict[str, Any]]] = {}
    for c in courses:
        completed_cnt = sum(1 for s in c.sessions if s.status == "COMPLETED")
        scheduled_cnt = sum(1 for s in c.sessions if s.status in ("SCHEDULED", "ARRIVED", "IN_PROCEDURE"))
        missed_cnt = sum(1 for s in c.sessions if s.status == "MISSED")
        hold_cnt = sum(1 for s in c.sessions if s.status == "HOLD")
        c_dict = {
            "course_id": c.course_id,
            "procedure_code": c.procedure_code,
            "total_sittings": c.total_sittings,
            "completed_sittings": completed_cnt or c.completed_sittings,
            "scheduled_sittings": scheduled_cnt,
            "missed_sittings": missed_cnt,
            "hold_sittings": hold_cnt,
            "status": c.status,
            "created_at": c.created_at.isoformat(),
        }
        if c.consultation_id:
            courses_by_consult_id.setdefault(c.consultation_id, []).append(c_dict)

    # Collect doctor & diagnosis/medicine lookup names
    doc_ids = {v.consulting_doctor_id for v in visits if v.consulting_doctor_id} | {
        v.assigned_doctor_id for v in visits if v.assigned_doctor_id
    } | {c.doctor_id for c in consults}
    doc_names: dict[str, str] = {}
    if doc_ids:
        for u in session.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all():
            doc_names[u.user_id] = u.name

    dx_names = {d.code: d.name_en for d in session.scalars(select(Diagnosis)).all()}
    med_names = {m.code: m.name for m in session.scalars(select(Medicine)).all()}
    proc_names = {p.code: p.name_en for p in session.scalars(select(Procedure)).all()}

    # Adverse events linked to this patient's sessions
    adverse_events_list: list[dict[str, Any]] = []
    session_ids = [s.id for c in courses for s in c.sessions]
    if session_ids:
        ae_rows = session.scalars(
            select(AdverseEvent)
            .where(AdverseEvent.session_id.in_(session_ids), AdverseEvent.voided_at.is_(None))
            .order_by(AdverseEvent.reported_at.desc())
        ).all()
        for ae in ae_rows:
            adverse_events_list.append({
                "id": str(ae.id),
                "session_id": str(ae.session_id),
                "symptoms": ae.symptoms,
                "severity": ae.severity,
                "notes": ae.notes,
                "reported_by": ae.reported_by,
                "reported_at": ae.reported_at.isoformat(),
                "is_closed": ae.is_closed,
                "review_notes": ae.review_notes,
            })

    visit_history: list[dict[str, Any]] = []
    for v in visits:
        # Skip unfinished/brand-new empty visits if looking up prior visits? Include COMPLETED / CONSULT_DONE / PENDING_FACULTY_SIGNOFF / IN_CONSULTATION if consultation exists
        c = consult_by_visit.get(v.visit_id)
        doc_id = (c.doctor_id if c else None) or v.consulting_doctor_id or v.assigned_doctor_id
        v_vitals = vitals_by_visit.get(v.visit_id, [])
        c_courses = courses_by_consult_id.get(c.id, []) if c else []

        visit_history.append({
            "visit_id": v.visit_id,
            "uhid": patient.uhid,
            "patient_name": patient.name_original,
            "visit_date": v.check_in_time.isoformat(),
            "department_code": v.department_code or "PANCHAKARMA",
            "visit_type": v.visit_type,
            "visit_status": v.status,
            "consulting_doctor_id": doc_id,
            "consulting_doctor_name": doc_names.get(doc_id, doc_id) if doc_id else "Unassigned",
            "consultation_id": c.consultation_id if c else None,
            "consultation_status": c.status if c else None,
            "signed_at": c.signed_at.isoformat() if (c and c.signed_at) else None,
            "faculty_cosigned_by": doc_names.get(c.faculty_cosigned_by, c.faculty_cosigned_by) if (c and c.faculty_cosigned_by) else None,
            "complaints": [
                {"text": ce.complaint_text, "duration": f"{ce.duration_value or ''} {ce.duration_unit or ''}".strip()}
                for ce in c.complaints
            ] if c else [],
            "examination_notes": c.examination_notes if c else None,
            "advice_notes": c.advice_notes if c else None,
            "follow_up_date": c.follow_up_date.isoformat() if (c and c.follow_up_date) else None,
            "vitals": v_vitals[0] if v_vitals else None,
            "vitals_history": v_vitals,
            "diagnoses": [
                {
                    "code": d.diagnosis_code,
                    "name": dx_names.get(d.diagnosis_code, d.diagnosis_code),
                    "is_primary": d.is_primary,
                    "type": d.diagnosis_type,
                }
                for d in c.diagnoses
            ] if c else [],
            "prescriptions": [
                {
                    "medicine_code": p.medicine_code,
                    "medicine_name": med_names.get(p.medicine_code, p.medicine_code),
                    "dose": p.dose,
                    "unit": p.unit,
                    "route": p.route,
                    "sevana_kala": p.sevana_kala,
                    "timing": p.timing,
                    "anupana": p.anupana,
                    "duration_days": p.duration_days,
                }
                for p in c.prescriptions
            ] if c else [],
            "plans": [
                {
                    "procedure_code": pl.procedure_code,
                    "procedure_name": proc_names.get(pl.procedure_code, pl.procedure_code),
                    "sittings": pl.number_of_sittings,
                    "instructions": pl.special_instructions,
                    "status": pl.status,
                }
                for pl in c.plans
            ] if c else [],
            "panchakarma_courses": c_courses,
            "addenda": [
                {"doctor_id": a.doctor_id, "content": a.content, "created_at": a.created_at.isoformat()}
                for a in c.addenda
            ] if c else [],
        })

    prakriti_list = [
        {
            "assessment_id": pa.assessment_id,
            "verified_dosha_primary": pa.verified_dosha_primary,
            "verified_dosha_secondary": pa.verified_dosha_secondary,
            "doctor_first_value": pa.doctor_first_value,
            "status": pa.status,
            "created_at": pa.created_at.isoformat(),
        }
        for pa in all_prakriti
    ]

    allergy_status = get_patient_allergy_status(session, uhid)

    return {
        "patient_uhid": patient.uhid,
        "patient_name": patient.name_original,
        "allergy_status": allergy_status.model_dump(),
        "prakriti_history": prakriti_list,
        "adverse_events": adverse_events_list,
        "visits": visit_history,
        "total_visits": len(visit_history),
    }


def _create_courses_for_approved_plans(
    session: Session,
    consult: Consultation,
    visit: Visit | None,
    user: AppUser,
    device_id: str,
) -> list[Any]:
    """Ensure every APPROVED Plan creates a real Panchakarma Course (status=PROPOSED) for scheduling."""
    from backend.app.models.scheduling import Course

    now_utc = datetime.now(UTC)
    created: list[Course] = []
    for pl in consult.plans:
        if pl.status != "APPROVED":
            continue
        existing = session.scalars(
            select(Course).where(Course.plan_id == pl.id, Course.voided_at.is_(None))
        ).first()
        if existing:
            continue
        cid = f"CRS-{now_utc.strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        pref_slot_t = getattr(pl, "preferred_slot_time", None)
        pref_window = (
            ("MORNING" if pref_slot_t.hour < 13 else "AFTERNOON")
            if pref_slot_t
            else (pl.preferred_start_window or "MORNING")
        )
        notes_parts = [
            pl.medicine_or_oil_text,
            pl.special_instructions,
            getattr(pl, "contraindications_notes", None),
            (f"Doctor preferred slot: {pref_slot_t.strftime('%H:%M')}" if pref_slot_t else None),
        ]
        c = Course(
            course_id=cid,
            patient_uhid=consult.patient_uhid,
            consultation_id=consult.id,
            plan_id=pl.id,
            procedure_code=pl.procedure_code,
            total_sittings=pl.number_of_sittings,
            completed_sittings=0,
            status="PROPOSED",
            booking_source="DOCTOR_ORDER",
            custom_duration_minutes=getattr(pl, "custom_duration_minutes", None),
            preferred_therapist_id=getattr(pl, "preferred_therapist_id", None),
            doctor_id=consult.doctor_id,
            department_code=(visit.department_code if visit else None) or "PANCHAKARMA",
            priority=visit.visit_type if visit else "ROUTINE",
            frequency=getattr(pl, "frequency", "DAILY") or "DAILY",
            preferred_start_date=getattr(pl, "start_date", None),
            preferred_window=pref_window,
            supervisor_notes=" | ".join(p for p in notes_parts if p) or None,
            is_demo=consult.is_demo,
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(c)
        session.flush()
        created.append(c)

        # If Doctor picked a specific open slot on the consultation screen, reserve it safely in a savepoint!
        if pref_slot_t and pl.number_of_sittings >= 1 and getattr(pl, "assign_immediately", False) is not False:
            try:
                from backend.app.services.scheduler_service import reserve_direct_panchakarma_slot
                target_d = getattr(pl, "start_date", None) or now_utc.date()
                with session.begin_nested():
                    reserve_direct_panchakarma_slot(
                        db=session,
                        patient_uhid=consult.patient_uhid,
                        procedure_code=pl.procedure_code,
                        session_date=target_d,
                        start_time=pref_slot_t,
                        sittings_count=pl.number_of_sittings,
                        duration_minutes_override=getattr(pl, "custom_duration_minutes", None),
                        preferred_room_id=getattr(pl, "preferred_room_id", None),
                        preferred_therapist_id=getattr(pl, "preferred_therapist_id", None),
                        course_id=c.course_id,
                        booking_source="DOCTOR_ORDER",
                        notes=c.supervisor_notes,
                        user_id=user.user_id,
                        device_id=device_id,
                        auto_commit=False,
                    )
            except Exception:
                # Safely leave Course as PROPOSED for Supervisor Needs Scheduling if slot raced
                pass
    if created:
        session.flush()
    return created


def get_doctor_panchakarma_courses(
    session: Session,
    doctor_id: str | None = None,
    patient_uhid: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return real Panchakarma courses with session progress, rooms, therapists, holds & alerts."""
    from backend.app.models.scheduling import Course, Resource
    from backend.app.models.scheduling import Session as SchedSession
    from backend.app.models.floor import AdverseEvent

    stmt = select(Course).where(Course.voided_at.is_(None))
    if doctor_id:
        stmt = stmt.where(Course.doctor_id == doctor_id)
    if patient_uhid:
        stmt = stmt.where(Course.patient_uhid == patient_uhid)
    courses = session.scalars(stmt.order_by(Course.created_at.desc()).limit(limit)).all()
    if not courses:
        return []

    uhids = list({c.patient_uhid for c in courses})
    pats = {p.uhid: p for p in session.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()}
    procs = {pr.code: pr for pr in session.scalars(select(Procedure)).all()}
    docs = {u.user_id: u.name for u in session.scalars(select(AppUser)).all()}
    res_map = {r.id: r.name for r in session.scalars(select(Resource)).all()}

    cids = [c.id for c in courses]
    sessions = session.scalars(
        select(SchedSession)
        .where(SchedSession.course_id.in_(cids), SchedSession.voided_at.is_(None))
        .order_by(SchedSession.sitting_number.asc(), SchedSession.session_date.asc())
    ).all()
    sess_by_course: dict[uuid.UUID, list[SchedSession]] = {}
    for s in sessions:
        sess_by_course.setdefault(s.course_id, []).append(s)

    sids = [s.id for s in sessions]
    ae_by_session: dict[uuid.UUID, list[AdverseEvent]] = {}
    if sids:
        for ae in session.scalars(select(AdverseEvent).where(AdverseEvent.session_id.in_(sids), AdverseEvent.voided_at.is_(None))).all():
            ae_by_session.setdefault(ae.session_id, []).append(ae)

    out: list[dict[str, Any]] = []
    for c in courses:
        cs = sess_by_course.get(c.id, [])
        completed = sum(1 for s in cs if s.status == "COMPLETED")
        missed = sum(1 for s in cs if s.status == "MISSED")
        holds = sum(1 for s in cs if s.status == "HOLD")
        upcoming = next((s for s in cs if s.status not in ("COMPLETED", "CANCELLED", "MISSED")), None)
        proc = procs.get(c.procedure_code)
        pat = pats.get(c.patient_uhid)
        out.append({
            "id": str(c.id),
            "course_id": c.course_id,
            "patient_uhid": c.patient_uhid,
            "patient_name": pat.name_original if pat else c.patient_uhid,
            "procedure_code": c.procedure_code,
            "procedure_name": proc.name_en if proc else c.procedure_code,
            "doctor_id": c.doctor_id,
            "doctor_name": docs.get(c.doctor_id, c.doctor_id) if c.doctor_id else "Attending Physician",
            "status": c.status,
            "booking_source": getattr(c, "booking_source", "DOCTOR_ORDER") or "DOCTOR_ORDER",
            "custom_duration_minutes": getattr(c, "custom_duration_minutes", None),
            "latest_progress_note": getattr(c, "latest_progress_note", None),
            "next_step_summary": getattr(c, "next_step_summary", None),
            "priority": c.priority,
            "frequency": c.frequency,
            "total_sittings": c.total_sittings,
            "completed_sittings": max(completed, c.completed_sittings or 0),
            "scheduled_sittings": len(cs),
            "missed_sittings": missed,
            "hold_sittings": holds,
            "preferred_start_date": c.preferred_start_date.isoformat() if c.preferred_start_date else None,
            "preferred_window": c.preferred_window,
            "supervisor_notes": c.supervisor_notes,
            "clarification_notes": c.clarification_notes,
            "next_session_date": upcoming.session_date.isoformat() if upcoming else None,
            "next_session_time": upcoming.start_time.strftime("%H:%M") if upcoming else None,
            "next_room_name": res_map.get(upcoming.room_id) if upcoming else None,
            "next_therapist_name": res_map.get(upcoming.therapist_id) if upcoming else None,
            "sessions": [
                {
                    "id": str(s.id),
                    "session_id": s.session_id,
                    "sitting_number": s.sitting_number,
                    "session_date": s.session_date.isoformat(),
                    "start_time": s.start_time.strftime("%H:%M"),
                    "end_time": s.end_time.strftime("%H:%M"),
                    "planned_duration_minutes": getattr(s, "planned_duration_minutes", 30) or 30,
                    "planned_bath_minutes": getattr(s, "planned_bath_minutes", 10) if getattr(s, "planned_bath_minutes", None) is not None else 10,
                    "bath_extended_minutes": getattr(s, "bath_extended_minutes", 0) or 0,
                    "room_name": res_map.get(s.room_id, str(s.room_id)),
                    "therapist_name": res_map.get(s.therapist_id, str(s.therapist_id)),
                    "status": s.status,
                    "progress_rating": getattr(s, "progress_rating", None),
                    "therapist_progress_notes": getattr(s, "therapist_progress_notes", None),
                    "patient_next_step": getattr(s, "patient_next_step", None),
                    "hold_reason": s.hold_reason,
                    "missed_reason": s.missed_reason,
                    "patient_acknowledged": s.patient_acknowledged,
                    "adverse_events": [
                        {"id": str(ae.id), "severity": ae.severity, "symptoms": ae.symptoms, "is_closed": ae.is_closed}
                        for ae in ae_by_session.get(s.id, [])
                    ],
                }
                for s in cs
            ],
        })
    return out


def update_course_order_by_doctor(
    session: Session,
    course_id: str,
    user: AppUser,
    device_id: str,
    total_sittings: int | None = None,
    frequency: str | None = None,
    supervisor_notes: str | None = None,
    cancel: bool = False,
) -> Any:
    """Allow prescribing doctor or faculty to adjust course sittings/instructions or cancel unstarted course."""
    from backend.app.models.scheduling import Course, Session as SchedSession
    from backend.app.models.procedure import Plan

    course = session.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise ValueError(f"Course '{course_id}' not found.")
    now_utc = datetime.now(UTC)

    if cancel:
        course.status = "CANCELLED"
        for s in session.scalars(select(SchedSession).where(SchedSession.course_id == course.id, SchedSession.status.in_(["PROPOSED", "CONFIRMED", "SCHEDULED", "HOLD"]))).all():
            s.status = "CANCELLED"
            s.updated_by = user.user_id
    else:
        if total_sittings is not None:
            course.total_sittings = max(1, total_sittings)
        if frequency:
            course.frequency = frequency
        if supervisor_notes is not None:
            course.supervisor_notes = supervisor_notes
        if course.status == "CLARIFICATION_REQUESTED":
            course.status = "PROPOSED"
            course.clarification_notes = f"{course.clarification_notes or ''}\n[Doctor Update]: {supervisor_notes or 'Clarified'}".strip()

    if course.plan_id:
        plan = session.get(Plan, course.plan_id)
        if plan:
            if cancel:
                plan.status = "CANCELLED"
            elif total_sittings is not None:
                plan.number_of_sittings = course.total_sittings
            if supervisor_notes is not None:
                plan.special_instructions = supervisor_notes

    course.updated_by = user.user_id
    course.updated_at = now_utc
    sync_log_event(
        session=session,
        entity_type="course",
        entity_id=course.course_id,
        action="DOCTOR_CANCEL_COURSE" if cancel else "DOCTOR_UPDATE_COURSE",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"total_sittings": course.total_sittings, "status": course.status},
        source="live",
    )
    session.commit()
    return course
