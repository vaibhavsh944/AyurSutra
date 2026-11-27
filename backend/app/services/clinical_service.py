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

    stmt = (
        select(Visit, Patient, AppUser)
        .join(Patient, Visit.patient_uhid == Patient.uhid)
        .outerjoin(AppUser, Visit.consulting_doctor_id == AppUser.user_id)
        .where(
            Visit.status.in_(["CHECKED_IN", "IN_CONSULTATION"]),
            Visit.voided_at.is_(None),
        )
    )

    rows = session.execute(stmt).all()
    queue_items: list[tuple[int, int, DoctorQueueItem]] = []

    priority_order = {"EMERGENCY": 0, "PRIORITY": 1, "VIP": 2, "OPD": 3}

    for visit, patient, doc in rows:
        # If common pool, show all; if assigned doctor is set and different from current, skip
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
            consulting_doctor_id=visit.consulting_doctor_id,
            consulting_doctor_name=doc.name if doc else None,
            consultation_started_at=visit.consultation_started_at.isoformat() if visit.consultation_started_at else None,
        )
        queue_items.append((p_rank, visit.token_number, item))

    # Sort primarily by p_rank, then token_number
    queue_items.sort(key=lambda x: (x[0], x[1]))
    return [qi[2] for qi in queue_items]


def call_patient(
    session: Session,
    doctor_user: AppUser,
    device_id: str,
    visit_id: str | None = None,
) -> Visit:
    """Call next patient or pick specific visit from queue (PRD Section 6.1)."""
    now_utc = datetime.now(UTC)

    if visit_id:
        visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
        if not visit:
            raise ValueError(f"Visit '{visit_id}' not found.")
    else:
        queue = get_doctor_queue(session, doctor_user.user_id)
        waiting = [q for q in queue if q.status == "CHECKED_IN"]
        if not waiting:
            raise ValueError("No waiting patients in queue.")
        visit = session.scalars(select(Visit).where(Visit.visit_id == waiting[0].visit_id)).first()
        if not visit:
            raise ValueError("Visit no longer available.")

    if visit.status == "IN_CONSULTATION" and visit.consulting_doctor_id != doctor_user.user_id:
        consulting_doc = session.scalars(select(AppUser).where(AppUser.user_id == visit.consulting_doctor_id)).first()
        doc_name = consulting_doc.name if consulting_doc else visit.consulting_doctor_id
        raise ValueError(f"Being seen by Dr. {doc_name}.")

    visit.status = "IN_CONSULTATION"
    visit.consultation_started_at = now_utc
    visit.consulting_doctor_id = doctor_user.user_id
    visit.updated_at = now_utc
    visit.updated_by = doctor_user.user_id

    # Create initial draft Consultation record if none exists
    consult = session.scalars(select(Consultation).where(Consultation.visit_id == visit.visit_id)).first()
    if not consult:
        is_pg = False
        if doctor_user.doctor_attributes and isinstance(doctor_user.doctor_attributes, dict):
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
        action="CALL_NEXT_PATIENT",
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
    visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
    if not visit:
        raise ValueError(f"Visit '{visit_id}' not found.")

    if visit.status != "IN_CONSULTATION":
        raise ValueError(f"Visit is not in consultation (current status: {visit.status}).")

    if visit.consulting_doctor_id != doctor_user.user_id:
        raise ValueError("Cannot reverse a consultation started by another doctor.")

    visit.status = "CHECKED_IN"
    visit.consultation_started_at = None
    visit.consulting_doctor_id = None
    visit.updated_at = now_utc
    visit.updated_by = doctor_user.user_id

    # Clean up empty draft consultation
    consult = session.scalars(select(Consultation).where(Consultation.visit_id == visit.visit_id)).first()
    if consult and consult.status == "DRAFT":
        session.delete(consult)

    sync_log_event(
        session=session,
        entity_type="visit",
        entity_id=visit.visit_id,
        action="NOT_THIS_PATIENT",
        user_id=doctor_user.user_id,
        device_id=device_id,
        old_value={"status": "IN_CONSULTATION"},
        new_value={"status": "CHECKED_IN", "reason": reason},
        source="live",
    )
    session.commit()
    return visit


def record_vitals(
    session: Session,
    user: AppUser,
    device_id: str,
    visit_id: str,
    payload: VitalsCreate,
) -> Vitals:
    """Record patient vital signs with physiological range checks and alert flags (PRD Section 6.2)."""
    now_utc = datetime.now(UTC)
    visit = session.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
    if not visit:
        raise ValueError(f"Visit '{visit_id}' not found.")

    patient = session.scalars(select(Patient).where(Patient.uhid == visit.patient_uhid)).first()
    if not patient:
        raise ValueError(f"Patient '{visit.patient_uhid}' not found.")

    # 1. Convert Fahrenheit to Celsius if supplied in Fahrenheit
    temp_val = payload.temperature_val
    if payload.temperature_unit.upper() == "F":
        temp_c = (temp_val - Decimal("32")) * Decimal("5") / Decimal("9")
    else:
        temp_c = temp_val
    temp_c = round(temp_c, 2)

    # 2. Compute BMI for adults (age >= 18)
    bmi_val = None
    if patient.estimated_age_years is not None and patient.estimated_age_years >= 18:
        height_m = payload.height_cm / Decimal("100")
        if height_m > 0:
            bmi_val = round(payload.weight_kg / (height_m * height_m), 2)

    # 3. Compute Amber Alert Flags (assumed clinical limits from PRD Section 6.2)
    # Alert values: adult BP >= 140/90 or <= 90/60; pulse < 50 or > 110; temp >= 38.0; spo2 < 94
    alert_flags: dict[str, Any] = {}
    if payload.systolic_bp >= 140 or payload.diastolic_bp >= 90:
        alert_flags["bp_high"] = True
    elif payload.systolic_bp <= 90 or payload.diastolic_bp <= 60:
        alert_flags["bp_low"] = True

    if payload.pulse_bpm > 110:
        alert_flags["pulse_high"] = True
    elif payload.pulse_bpm < 50:
        alert_flags["pulse_low"] = True

    if temp_c >= Decimal("38.0"):
        alert_flags["fever"] = True

    if payload.spo2_percent < 94:
        alert_flags["hypoxia"] = True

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
        spo2_percent=payload.spo2_percent,
        random_blood_sugar_mg_dl=payload.random_blood_sugar_mg_dl,
        alert_flags=alert_flags,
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
        action="RECORD_VITALS",
        user_id=user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={
            "visit_id": visit_id,
            "patient_uhid": visit.patient_uhid,
            "weight_kg": str(payload.weight_kg),
            "height_cm": str(payload.height_cm),
            "bmi": str(bmi_val) if bmi_val else None,
            "bp": f"{payload.systolic_bp}/{payload.diastolic_bp}",
            "pulse": payload.pulse_bpm,
            "temp_c": str(temp_c),
            "spo2": payload.spo2_percent,
            "alert_flags": alert_flags,
        },
        source="live",
    )
    session.commit()
    return vitals


def get_patient_allergy_status(session: Session, uhid: str) -> AllergyStatusResponse:
    """Get active allergy status and allergen entries for a patient."""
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
        )
    ).all()

    status_str = status_rec.status if status_rec else "UNKNOWN"
    return AllergyStatusResponse(
        patient_uhid=uhid,
        status=status_str,
        recorded_by=status_rec.recorded_by if status_rec else "system",
        recorded_at=status_rec.recorded_at.isoformat() if status_rec else datetime.now(UTC).isoformat(),
        has_active_allergy=status_str == "ALLERGIC" and len(allergies) > 0,
        allergies=[
            {
                "id": str(a.id),
                "type": a.allergen_type,
                "code": a.allergen_code,
                "name": a.allergen_name,
                "severity": a.severity,
                "notes": a.reaction_notes,
            }
            for a in allergies
        ],
    )


def record_allergy_status(
    session: Session,
    user: AppUser,
    device_id: str,
    uhid: str,
    payload: AllergyStatusUpdate,
) -> PatientAllergyStatus:
    """Record or update patient allergy status (PRD Section 6.2)."""
    now_utc = datetime.now(UTC)
    patient = session.scalars(select(Patient).where(Patient.uhid == uhid)).first()
    if not patient:
        raise ValueError(f"Patient '{uhid}' not found.")

    status_rec = session.scalars(
        select(PatientAllergyStatus).where(PatientAllergyStatus.patient_uhid == uhid)
    ).first()

    old_status = status_rec.status if status_rec else None

    if status_rec:
        status_rec.status = payload.status
        status_rec.recorded_by = user.user_id
        status_rec.recorded_at = now_utc
        status_rec.updated_at = now_utc
        status_rec.updated_by = user.user_id
    else:
        status_rec = PatientAllergyStatus(
            patient_uhid=uhid,
            status=payload.status,
            recorded_by=user.user_id,
            recorded_at=now_utc,
            is_demo=get_app_mode(session) == "DEMO",
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(status_rec)

    # If ALLERGIC, store or append specific allergen entries
    if payload.status == "ALLERGIC":
        for entry in payload.allergies:
            existing_entry = session.scalars(
                select(AllergyEntry).where(
                    AllergyEntry.patient_uhid == uhid,
                    AllergyEntry.allergen_code == entry.allergen_code,
                    AllergyEntry.voided_at.is_(None),
                )
            ).first()
            if not existing_entry:
                session.add(
                    AllergyEntry(
                        patient_uhid=uhid,
                        allergen_type=entry.allergen_type,
                        allergen_code=entry.allergen_code,
                        allergen_name=entry.allergen_name,
                        severity=entry.severity,
                        reaction_notes=entry.reaction_notes,
                        is_demo=get_app_mode(session) == "DEMO",
                        created_by=user.user_id,
                        created_device=device_id,
                        updated_by=user.user_id,
                    )
                )

    sync_log_event(
        session=session,
        entity_type="patient_allergy_status",
        entity_id=uhid,
        action="UPDATE_ALLERGY_STATUS",
        user_id=user.user_id,
        device_id=device_id,
        old_value={"status": old_status},
        new_value={"status": payload.status, "allergens_count": len(payload.allergies)},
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

    if not allergy_status_rec or allergy_status_rec.status == "UNKNOWN":
        results.append(
            SafetyCheckResult(
                status="HARD_STOP",
                rule_type="ALLERGY",
                message="Allergy status is missing or UNKNOWN. Allergy status must be recorded before signing prescription.",
                rule_version="1.0",
                can_override=False,
            )
        )
        return results

    # Get active allergens
    active_allergens: dict[str, str] = {}
    if allergy_status_rec.status == "ALLERGIC":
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
        plan_obj = Plan(
            consultation_id=consult.id,
            procedure_code=pl.procedure_code,
            number_of_sittings=pl.number_of_sittings,
            preferred_start_window=pl.preferred_start_window,
            medicine_or_oil_text=pl.medicine_or_oil_text,
            special_instructions=pl.special_instructions,
            needs_ground_floor=pl.needs_ground_floor,
            time_window_override=pl.time_window_override,
            time_window_override_reason=pl.time_window_override_reason,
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
    if not allergy_status_rec or not allergy_status_rec.status:
        raise ValueError("Allergy status must be explicitly recorded before signing consultation (NO_KNOWN_ALLERGIES, UNKNOWN, or RECORDED_LIST).")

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

        # Update planned procedures to APPROVED so they appear in Needs Scheduling
        for pl in consult.plans:
            pl.status = "APPROVED"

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

    session.commit()
    return consult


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
