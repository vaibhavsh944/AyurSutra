"""Phase 5 IPD Admissions, Ward/Bed Management, Nursing Care, & Discharge API."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
import json
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.floor import AdverseEvent
from backend.app.models.hospital_ops import (
    Bed,
    DietPlan,
    DischargeSummary,
    FollowUpPlan,
    IpdAdmission,
    MedicationAdminLog,
    NurseObservation,
    NursingTask,
    Ward,
)
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.scheduling import Course, Session as SchedSession
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event

router = APIRouter(prefix="/ipd", tags=["IPD, Wards, Nursing & Discharge"])


def _resolve_admission(db: Session, admission_ref: str) -> IpdAdmission:
    adm = db.scalars(
        select(IpdAdmission).where(IpdAdmission.admission_id == admission_ref, IpdAdmission.voided_at.is_(None))
    ).first()
    if not adm:
        try:
            adm = db.get(IpdAdmission, uuid.UUID(admission_ref))
        except ValueError:
            adm = None
    if not adm or adm.voided_at is not None:
        raise HTTPException(status_code=404, detail=f"IPD Admission '{admission_ref}' not found.")
    return adm


def _get_billing_clearance_required(db: Session) -> bool:
    setting = db.scalars(select(Setting).where(Setting.key == "ipd.require_billing_clearance")).first()
    if setting and setting.value is not None:
        val = setting.value
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except ValueError:
                return val.strip().lower() == "true"
        if isinstance(val, dict):
            return bool(val.get("enabled", False))
        return bool(val)
    return False


def _pending_clearances(db: Session, adm: IpdAdmission) -> dict[str, Any]:
    held_sessions = db.scalars(
        select(SchedSession)
        .join(Course, SchedSession.course_id == Course.id)
        .where(
            Course.patient_uhid == adm.patient_uhid,
            SchedSession.status == "HOLD",
            SchedSession.voided_at.is_(None),
        )
    ).all()
    open_adverse = db.scalars(
        select(AdverseEvent)
        .join(SchedSession, AdverseEvent.session_id == SchedSession.id)
        .join(Course, SchedSession.course_id == Course.id)
        .where(
            Course.patient_uhid == adm.patient_uhid,
            AdverseEvent.is_closed.is_(False),
            AdverseEvent.voided_at.is_(None),
        )
    ).all()
    pending_tasks = db.scalars(
        select(NursingTask).where(
            NursingTask.admission_id == adm.id,
            NursingTask.status == "PENDING",
            NursingTask.voided_at.is_(None),
        )
    ).all()
    pending_mar = db.scalars(
        select(MedicationAdminLog).where(
            MedicationAdminLog.admission_id == adm.id,
            MedicationAdminLog.status == "SCHEDULED",
            MedicationAdminLog.voided_at.is_(None),
        )
    ).all()
    ds = db.scalars(
        select(DischargeSummary).where(
            DischargeSummary.admission_id == adm.id,
            DischargeSummary.voided_at.is_(None),
        )
    ).first()
    billing_req = _get_billing_clearance_required(db)
    billing_status = ds.billing_clearance_status if ds else ("PENDING" if billing_req else "CLEARED")
    return {
        "held_sessions_count": len(held_sessions),
        "open_adverse_count": len(open_adverse),
        "has_clinical_hold": len(held_sessions) > 0 or len(open_adverse) > 0,
        "pending_tasks_count": len(pending_tasks),
        "pending_mar_count": len(pending_mar),
        "billing_clearance_required": billing_req,
        "billing_clearance_status": billing_status,
        "billing_cleared": (not billing_req) or billing_status == "CLEARED",
    }


@router.get("/wards-beds")
def get_wards_and_beds(
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ipd:view", "nurse:view", "clinical:view", "visit:create")
    ),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Return wards, beds, and current active admissions per occupied bed."""
    wards = db.scalars(select(Ward).where(Ward.voided_at.is_(None)).order_by(Ward.code.asc())).all()
    beds = db.scalars(select(Bed).where(Bed.voided_at.is_(None)).order_by(Bed.bed_code.asc())).all()
    active_admissions = db.scalars(
        select(IpdAdmission).where(IpdAdmission.status == "ADMITTED", IpdAdmission.voided_at.is_(None))
    ).all()
    pat_uhids = {a.patient_uhid for a in active_admissions}
    pat_map = {p.uhid: p.full_name for p in db.scalars(select(Patient).where(Patient.uhid.in_(pat_uhids))).all()} if pat_uhids else {}
    adm_by_bed = {str(a.bed_id): a for a in active_admissions}

    ward_items = []
    for w in wards:
        w_beds = [b for b in beds if b.ward_id == w.id]
        ward_items.append(
            {
                "id": str(w.id),
                "code": w.code,
                "name": w.name,
                "gender_restriction": w.gender_restriction,
                "floor": w.floor,
                "status": w.status,
                "beds": [
                    {
                        "id": str(b.id),
                        "bed_code": b.bed_code,
                        "bed_number": b.bed_number,
                        "ward_id": str(b.ward_id),
                        "ward_name": w.name,
                        "status": b.status,
                        "notes": b.notes,
                        "current_admission": (
                            {
                                "id": str(adm_by_bed[str(b.id)].id),
                                "admission_id": adm_by_bed[str(b.id)].admission_id,
                                "patient_uhid": adm_by_bed[str(b.id)].patient_uhid,
                                "patient_name": pat_map.get(adm_by_bed[str(b.id)].patient_uhid, adm_by_bed[str(b.id)].patient_uhid),
                                "attending_doctor_id": adm_by_bed[str(b.id)].attending_doctor_id,
                                "admission_date": adm_by_bed[str(b.id)].admission_date.isoformat(),
                            }
                            if str(b.id) in adm_by_bed
                            else None
                        ),
                    }
                    for b in w_beds
                ],
            }
        )

    return {
        "wards": ward_items,
        "summary": {
            "total_beds": len(beds),
            "available": sum(1 for b in beds if b.status == "AVAILABLE"),
            "occupied": sum(1 for b in beds if b.status == "OCCUPIED"),
            "cleaning": sum(1 for b in beds if b.status == "CLEANING"),
            "maintenance": sum(1 for b in beds if b.status == "MAINTENANCE"),
        },
    }


class BedStatusIn(BaseModel):
    status: str = Field(..., description="AVAILABLE, CLEANING, MAINTENANCE")
    notes: str | None = None


@router.post("/beds/{bed_id}/status")
def update_bed_status(
    bed_id: uuid.UUID,
    payload: BedStatusIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ipd:manage", "ipd:admit", "admin:manage_users", "admin:manage_settings")
    ),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Transition bed status (e.g., CLEANING -> AVAILABLE after nursing hygiene check)."""
    user, device, _ = auth
    bed = db.get(Bed, bed_id)
    if not bed or bed.voided_at is not None:
        raise HTTPException(status_code=404, detail="Bed not found.")

    next_status = payload.status.upper()
    if next_status not in {"AVAILABLE", "CLEANING", "MAINTENANCE"}:
        raise HTTPException(status_code=422, detail="Allowed statuses: AVAILABLE, CLEANING, MAINTENANCE.")

    active_adm = db.scalars(
        select(IpdAdmission).where(
            IpdAdmission.bed_id == bed.id,
            IpdAdmission.status == "ADMITTED",
            IpdAdmission.voided_at.is_(None),
        )
    ).first()
    if active_adm:
        raise HTTPException(
            status_code=409,
            detail=f"Bed {bed.bed_code} has active admission {active_adm.admission_id}; discharge first.",
        )

    old_status = bed.status
    bed.status = next_status
    if payload.notes is not None:
        bed.notes = payload.notes
    bed.updated_by = user.user_id
    bed.updated_at = datetime.now(UTC)

    sync_log_event(
        session=db,
        entity_type="bed",
        entity_id=bed.bed_code,
        action="BED_STATUS_CHANGED",
        user_id=user.user_id,
        device_id=device.id,
        old_value={"status": old_status},
        new_value={"status": next_status},
    )
    db.commit()
    return {"id": str(bed.id), "bed_code": bed.bed_code, "status": bed.status}


class IpdAdmissionCreateIn(BaseModel):
    patient_uhid: str
    bed_id: uuid.UUID
    attending_doctor_id: str | None = None
    department_code: str = "PANCHAKARMA"
    reason: str = Field(..., min_length=3)
    clinical_notes: str | None = None


@router.get("/admissions")
def list_admissions(
    admission_status: Annotated[str | None, Query(alias="status")] = "ADMITTED",
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ipd:view", "nurse:view", "clinical:view", "diet:view")
    ),
    db: Session = Depends(get_sync_db),
) -> list[dict[str, Any]]:
    """List IPD admissions with patient, bed, pending tasks, MAR, and discharge info."""
    stmt = select(IpdAdmission).where(IpdAdmission.voided_at.is_(None)).order_by(IpdAdmission.admission_date.desc())
    if admission_status and admission_status.upper() != "ALL":
        stmt = stmt.where(IpdAdmission.status == admission_status.upper())

    admissions = db.scalars(stmt).all()
    uhids = {a.patient_uhid for a in admissions}
    doc_ids = {a.attending_doctor_id for a in admissions if a.attending_doctor_id}
    pat_map = {p.uhid: p for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()} if uhids else {}
    doc_map = {u.user_id: u.name for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all()} if doc_ids else {}

    out = []
    for a in admissions:
        pat = pat_map.get(a.patient_uhid)
        clear = _pending_clearances(db, a)
        ds = db.scalars(
            select(DischargeSummary).where(DischargeSummary.admission_id == a.id, DischargeSummary.voided_at.is_(None))
        ).first()
        out.append(
            {
                "id": str(a.id),
                "admission_id": a.admission_id,
                "patient_uhid": a.patient_uhid,
                "patient_name": pat.full_name if pat else a.patient_uhid,
                "patient_gender": pat.gender if pat else None,
                "patient_age": pat.estimated_age_years if pat else None,
                "bed_id": str(a.bed_id),
                "bed_code": a.bed.bed_code if a.bed else None,
                "ward_name": a.bed.ward.name if a.bed and a.bed.ward else None,
                "attending_doctor_id": a.attending_doctor_id,
                "attending_doctor_name": doc_map.get(a.attending_doctor_id or "", a.attending_doctor_id),
                "department_code": a.department_code,
                "admission_date": a.admission_date.isoformat(),
                "discharged_at": a.discharged_at.isoformat() if a.discharged_at else None,
                "reason": a.reason,
                "clinical_notes": a.clinical_notes,
                "status": a.status,
                "pending_tasks_count": clear["pending_tasks_count"],
                "pending_mar_count": clear["pending_mar_count"],
                "has_clinical_hold": clear["has_clinical_hold"],
                "discharge_status": ds.status if ds else None,
                "discharge_id": ds.discharge_id if ds else None,
            }
        )
    return out


@router.post("/admissions", status_code=status.HTTP_201_CREATED)
def admit_patient(
    payload: IpdAdmissionCreateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ipd:admit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Admit a patient to an AVAILABLE bed with DB-level double-occupancy lock."""
    user, device, _ = auth
    pat = db.scalars(select(Patient).where(Patient.uhid == payload.patient_uhid)).first()
    if not pat:
        raise HTTPException(status_code=404, detail=f"Patient '{payload.patient_uhid}' not found.")

    bed = db.scalars(select(Bed).where(Bed.id == payload.bed_id).with_for_update()).first()
    if not bed or bed.voided_at is not None:
        raise HTTPException(status_code=404, detail="Selected bed not found.")
    if bed.status != "AVAILABLE":
        raise HTTPException(
            status_code=409,
            detail=f"Bed {bed.bed_code} is not available (current status: {bed.status}).",
        )

    ward = db.get(Ward, bed.ward_id)
    if ward and ward.gender_restriction in ("MALE", "FEMALE"):
        if (pat.gender or "").upper() != ward.gender_restriction:
            raise HTTPException(
                status_code=409,
                detail=f"Ward {ward.name} is restricted to {ward.gender_restriction} patients.",
            )

    existing_pat_adm = db.scalars(
        select(IpdAdmission).where(
            IpdAdmission.patient_uhid == payload.patient_uhid,
            IpdAdmission.status == "ADMITTED",
            IpdAdmission.voided_at.is_(None),
        )
    ).first()
    if existing_pat_adm:
        raise HTTPException(
            status_code=409,
            detail=f"Patient {payload.patient_uhid} already has active admission {existing_pat_adm.admission_id}.",
        )

    adm = IpdAdmission(
        admission_id=f"IPD-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=payload.patient_uhid,
        bed_id=bed.id,
        attending_doctor_id=payload.attending_doctor_id or user.user_id,
        department_code=payload.department_code,
        admission_date=datetime.now(UTC),
        reason=payload.reason.strip(),
        clinical_notes=payload.clinical_notes,
        status="ADMITTED",
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    bed.status = "OCCUPIED"
    bed.updated_by = user.user_id
    bed.updated_at = datetime.now(UTC)

    db.add(adm)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Concurrent admission conflict: bed or patient already active.",
        ) from exc

    # Create standard initial nursing admission task
    db.add(
        NursingTask(
            admission_id=adm.id,
            patient_uhid=adm.patient_uhid,
            task_title="Initial IPD Nursing Assessment & Baseline Vitals",
            task_type="ADMISSION_VITALS",
            due_at=datetime.now(UTC),
            status="PENDING",
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
    )

    sync_log_event(
        session=db,
        entity_type="ipd_admission",
        entity_id=adm.admission_id,
        action="IPD_PATIENT_ADMITTED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"patient_uhid": adm.patient_uhid, "bed_code": bed.bed_code},
    )
    db.commit()

    return {
        "id": str(adm.id),
        "admission_id": adm.admission_id,
        "patient_uhid": adm.patient_uhid,
        "patient_name": pat.full_name,
        "bed_code": bed.bed_code,
        "ward_name": ward.name if ward else None,
        "status": adm.status,
    }


@router.get("/admissions/{admission_ref}/detail")
def get_admission_detail(
    admission_ref: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ipd:view", "nurse:view", "clinical:view", "diet:view")
    ),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Return full IPD admission chart: observations, MAR, nursing tasks, diet plans, clearances, discharge."""
    adm = _resolve_admission(db, admission_ref)
    pat = db.scalars(select(Patient).where(Patient.uhid == adm.patient_uhid)).first()

    observations = db.scalars(
        select(NurseObservation)
        .where(NurseObservation.admission_id == adm.id, NurseObservation.voided_at.is_(None))
        .order_by(NurseObservation.recorded_at.desc())
    ).all()
    mar_rows = db.scalars(
        select(MedicationAdminLog)
        .where(MedicationAdminLog.admission_id == adm.id, MedicationAdminLog.voided_at.is_(None))
        .order_by(MedicationAdminLog.created_at.desc())
    ).all()
    tasks = db.scalars(
        select(NursingTask)
        .where(NursingTask.admission_id == adm.id, NursingTask.voided_at.is_(None))
        .order_by(NursingTask.status.desc(), NursingTask.created_at.desc())
    ).all()
    diets = db.scalars(
        select(DietPlan)
        .where(DietPlan.patient_uhid == adm.patient_uhid, DietPlan.voided_at.is_(None))
        .order_by(DietPlan.created_at.desc())
    ).all()
    ds = db.scalars(
        select(DischargeSummary).where(DischargeSummary.admission_id == adm.id, DischargeSummary.voided_at.is_(None))
    ).first()
    clearances = _pending_clearances(db, adm)

    return {
        "admission": {
            "id": str(adm.id),
            "admission_id": adm.admission_id,
            "patient_uhid": adm.patient_uhid,
            "patient_name": pat.full_name if pat else adm.patient_uhid,
            "patient_age": pat.estimated_age_years if pat else None,
            "patient_gender": pat.gender if pat else None,
            "bed_id": str(adm.bed_id),
            "bed_code": adm.bed.bed_code if adm.bed else None,
            "ward_name": adm.bed.ward.name if adm.bed and adm.bed.ward else None,
            "attending_doctor_id": adm.attending_doctor_id,
            "department_code": adm.department_code,
            "admission_date": adm.admission_date.isoformat(),
            "discharged_at": adm.discharged_at.isoformat() if adm.discharged_at else None,
            "reason": adm.reason,
            "clinical_notes": adm.clinical_notes,
            "status": adm.status,
        },
        "observations": [
            {
                "id": str(o.id),
                "nurse_id": o.nurse_id,
                "recorded_at": o.recorded_at.isoformat(),
                "systolic_bp": o.systolic_bp,
                "diastolic_bp": o.diastolic_bp,
                "pulse_bpm": o.pulse_bpm,
                "temperature_c": float(o.temperature_c) if o.temperature_c is not None else None,
                "spo2_percent": o.spo2_percent,
                "respiratory_rate": o.respiratory_rate,
                "intake_ml": o.intake_ml,
                "output_ml": o.output_ml,
                "shift_notes": o.shift_notes,
            }
            for o in observations
        ],
        "mar": [
            {
                "id": str(m.id),
                "medicine_name": m.medicine_name,
                "dose": m.dose,
                "route": m.route,
                "scheduled_time": m.scheduled_time,
                "administered_at": m.administered_at.isoformat() if m.administered_at else None,
                "administered_by": m.administered_by,
                "status": m.status,
                "notes": m.notes,
            }
            for m in mar_rows
        ],
        "tasks": [
            {
                "id": str(t.id),
                "task_title": t.task_title,
                "task_type": t.task_type,
                "due_at": t.due_at.isoformat() if t.due_at else None,
                "status": t.status,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "completed_by": t.completed_by,
                "notes": t.notes,
            }
            for t in tasks
        ],
        "diet_plans": [
            {
                "plan_id": d.plan_id,
                "plan_type": d.plan_type,
                "shuddhi_grade": d.shuddhi_grade,
                "duration_days": d.duration_days,
                "start_date": d.start_date.isoformat(),
                "status": d.status,
                "restrictions": d.restrictions,
            }
            for d in diets
        ],
        "clearances": clearances,
        "discharge_summary": (
            {
                "id": str(ds.id),
                "discharge_id": ds.discharge_id,
                "diagnosis_summary": ds.diagnosis_summary,
                "treatment_given": ds.treatment_given,
                "panchakarma_summary": ds.panchakarma_summary,
                "discharge_medications": ds.discharge_medications,
                "diet_advice": ds.diet_advice,
                "followup_date": ds.followup_date.isoformat() if ds.followup_date else None,
                "followup_instructions": ds.followup_instructions,
                "billing_clearance_status": ds.billing_clearance_status,
                "nursing_clearance": ds.nursing_clearance,
                "status": ds.status,
                "finalized_at": ds.finalized_at.isoformat() if ds.finalized_at else None,
            }
            if ds
            else None
        ),
    }


class NurseObservationIn(BaseModel):
    systolic_bp: int | None = Field(None, ge=40, le=300)
    diastolic_bp: int | None = Field(None, ge=20, le=200)
    pulse_bpm: int | None = Field(None, ge=25, le=240)
    temperature_c: float | None = Field(None, ge=30.0, le=45.0)
    spo2_percent: int | None = Field(None, ge=50, le=100)
    respiratory_rate: int | None = Field(None, ge=5, le=60)
    intake_ml: int | None = Field(None, ge=0, le=10000)
    output_ml: int | None = Field(None, ge=0, le=10000)
    shift_notes: str | None = None


@router.post("/admissions/{admission_ref}/observations", status_code=status.HTTP_201_CREATED)
def record_nurse_observation(
    admission_ref: str,
    payload: NurseObservationIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("vitals:record", "ipd:manage", "clinical:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Record inpatient vitals, intake/output, and nursing shift notes."""
    user, device, _ = auth
    adm = _resolve_admission(db, admission_ref)

    obs = NurseObservation(
        admission_id=adm.id,
        patient_uhid=adm.patient_uhid,
        nurse_id=user.user_id,
        recorded_at=datetime.now(UTC),
        systolic_bp=payload.systolic_bp,
        diastolic_bp=payload.diastolic_bp,
        pulse_bpm=payload.pulse_bpm,
        temperature_c=Decimal(str(payload.temperature_c)) if payload.temperature_c is not None else None,
        spo2_percent=payload.spo2_percent,
        respiratory_rate=payload.respiratory_rate,
        intake_ml=payload.intake_ml,
        output_ml=payload.output_ml,
        shift_notes=payload.shift_notes,
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(obs)

    abnormal: list[str] = []
    if payload.systolic_bp and (payload.systolic_bp >= 140 or payload.systolic_bp < 90):
        abnormal.append(f"BP {payload.systolic_bp}/{payload.diastolic_bp or '-'} mmHg")
    if payload.spo2_percent and payload.spo2_percent < 94:
        abnormal.append(f"Low SpO2 {payload.spo2_percent}%")
    if payload.temperature_c and payload.temperature_c >= 37.8:
        abnormal.append(f"Fever {payload.temperature_c} C")

    sync_log_event(
        session=db,
        entity_type="nurse_observation",
        entity_id=adm.admission_id,
        action="NURSE_OBSERVATION_RECORDED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"abnormal_flags": abnormal},
    )
    db.commit()
    return {"id": str(obs.id), "recorded_at": obs.recorded_at.isoformat(), "abnormal_flags": abnormal}


class MarCreateIn(BaseModel):
    medicine_name: str = Field(..., min_length=2)
    dose: str = Field(..., min_length=1)
    route: str = "ORAL"
    scheduled_time: str | None = None
    notes: str | None = None


@router.post("/admissions/{admission_ref}/mar", status_code=status.HTTP_201_CREATED)
def schedule_mar_entry(
    admission_ref: str,
    payload: MarCreateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("nurse:mar", "ipd:manage", "clinical:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Add an inpatient medication order to the Medication Administration Record (MAR)."""
    user, device, _ = auth
    adm = _resolve_admission(db, admission_ref)

    mar = MedicationAdminLog(
        admission_id=adm.id,
        patient_uhid=adm.patient_uhid,
        medicine_name=payload.medicine_name.strip(),
        dose=payload.dose.strip(),
        route=payload.route.upper(),
        scheduled_time=payload.scheduled_time,
        status="SCHEDULED",
        notes=payload.notes,
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(mar)
    db.commit()
    return {"id": str(mar.id), "medicine_name": mar.medicine_name, "status": mar.status}


class MarAdministerIn(BaseModel):
    status: str = Field("GIVEN", description="GIVEN, HELD, REFUSED")
    notes: str | None = None


@router.post("/mar/{mar_id}/administer")
def administer_mar_entry(
    mar_id: uuid.UUID,
    payload: MarAdministerIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("nurse:mar")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Nurse marks a scheduled MAR dose as GIVEN, HELD, or REFUSED."""
    user, device, _ = auth
    mar = db.get(MedicationAdminLog, mar_id)
    if not mar or mar.voided_at is not None:
        raise HTTPException(status_code=404, detail="MAR entry not found.")

    next_status = payload.status.upper()
    if next_status not in {"GIVEN", "HELD", "REFUSED"}:
        raise HTTPException(status_code=422, detail="Status must be GIVEN, HELD, or REFUSED.")

    mar.status = next_status
    mar.administered_at = datetime.now(UTC)
    mar.administered_by = user.user_id
    if payload.notes:
        mar.notes = payload.notes
    mar.updated_by = user.user_id
    mar.updated_at = datetime.now(UTC)

    sync_log_event(
        session=db,
        entity_type="medication_admin_log",
        entity_id=str(mar.id),
        action=f"MAR_{next_status}",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"medicine": mar.medicine_name, "status": next_status},
    )
    db.commit()
    return {"id": str(mar.id), "status": mar.status, "administered_by": mar.administered_by}


class NursingTaskCreateIn(BaseModel):
    task_title: str = Field(..., min_length=3)
    task_type: str = "GENERAL_CARE"
    notes: str | None = None


@router.post("/admissions/{admission_ref}/tasks", status_code=status.HTTP_201_CREATED)
def create_nursing_task(
    admission_ref: str,
    payload: NursingTaskCreateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("nurse:tasks", "ipd:manage", "clinical:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    user, device, _ = auth
    adm = _resolve_admission(db, admission_ref)
    task = NursingTask(
        admission_id=adm.id,
        patient_uhid=adm.patient_uhid,
        task_title=payload.task_title.strip(),
        task_type=payload.task_type.upper(),
        due_at=datetime.now(UTC),
        status="PENDING",
        notes=payload.notes,
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(task)
    db.commit()
    return {"id": str(task.id), "task_title": task.task_title, "status": task.status}


class NursingTaskCompleteIn(BaseModel):
    status: str = "COMPLETED"
    notes: str | None = None


@router.post("/tasks/{task_id}/complete")
def complete_nursing_task(
    task_id: uuid.UUID,
    payload: NursingTaskCompleteIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("nurse:tasks")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    user, device, _ = auth
    task = db.get(NursingTask, task_id)
    if not task or task.voided_at is not None:
        raise HTTPException(status_code=404, detail="Nursing task not found.")

    task.status = payload.status.upper() if payload.status.upper() in {"COMPLETED", "CANCELLED"} else "COMPLETED"
    task.completed_at = datetime.now(UTC)
    task.completed_by = user.user_id
    if payload.notes:
        task.notes = payload.notes
    task.updated_by = user.user_id
    task.updated_at = datetime.now(UTC)
    sync_log_event(
        session=db,
        entity_type="nursing_task",
        entity_id=str(task.id),
        action="NURSING_TASK_COMPLETED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"status": task.status},
    )
    db.commit()
    return {"id": str(task.id), "status": task.status}


class ClearanceSettingIn(BaseModel):
    enabled: bool


@router.get("/settings/clearance")
def get_clearance_setting(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ipd:view", "admin:manage_settings", "setting:edit", "clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    return {"require_billing_clearance": _get_billing_clearance_required(db)}


@router.put("/settings/clearance")
def update_clearance_setting(
    payload: ClearanceSettingIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_settings", "setting:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    user, device, _ = auth
    setting = db.scalars(select(Setting).where(Setting.key == "ipd.require_billing_clearance")).first()
    serialized = json.dumps({"enabled": payload.enabled})
    if setting:
        setting.value = serialized
        setting.updated_by = user.user_id
        setting.updated_at = datetime.now(UTC)
    else:
        db.add(
            Setting(
                key="ipd.require_billing_clearance",
                value=serialized,
                default_value=json.dumps({"enabled": False}),
                description="Require billing clearance before finalizing IPD discharge.",
                created_by=user.user_id,
                created_device=device.id,
                updated_by=user.user_id,
            )
        )
    db.commit()
    return {"require_billing_clearance": payload.enabled}


@router.post("/admissions/{admission_ref}/billing-clear")
def mark_billing_cleared(
    admission_ref: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:create", "admin:manage_settings", "ipd:discharge")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Record billing clearance prior to discharge finalization."""
    user, device, _ = auth
    adm = _resolve_admission(db, admission_ref)
    ds = db.scalars(
        select(DischargeSummary).where(DischargeSummary.admission_id == adm.id, DischargeSummary.voided_at.is_(None))
    ).first()
    if not ds:
        ds = DischargeSummary(
            discharge_id=f"DIS-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
            admission_id=adm.id,
            patient_uhid=adm.patient_uhid,
            doctor_id=adm.attending_doctor_id or user.user_id,
            diagnosis_summary=adm.reason,
            treatment_given="Inpatient Ayurvedic & Panchakarma Care",
            billing_clearance_status="CLEARED",
            billing_cleared_by=user.user_id,
            nursing_clearance=True,
            status="DRAFT",
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(ds)
    else:
        ds.billing_clearance_status = "CLEARED"
        ds.billing_cleared_by = user.user_id
        ds.updated_by = user.user_id
        ds.updated_at = datetime.now(UTC)
    db.commit()
    return {"admission_id": adm.admission_id, "billing_clearance_status": "CLEARED", "cleared_by": user.user_id}


class DischargeIn(BaseModel):
    diagnosis_summary: str = Field(..., min_length=3)
    treatment_given: str = Field(..., min_length=3)
    panchakarma_summary: str | None = None
    discharge_medications: list[dict[str, Any]] = Field(default_factory=list)
    diet_advice: str | None = None
    followup_date: date | None = None
    followup_instructions: str | None = None
    nursing_clearance: bool = True
    finalize: bool = True


@router.post("/admissions/{admission_ref}/discharge")
def save_or_finalize_discharge(
    admission_ref: str,
    payload: DischargeIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ipd:discharge")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Create/update formal Discharge Summary; on finalize, verify checks, release bed to CLEANING, & create FollowUpPlan."""
    user, device, _ = auth
    adm = _resolve_admission(db, admission_ref)
    if adm.status == "DISCHARGED" and payload.finalize:
        raise HTTPException(status_code=409, detail="Admission is already finalized and discharged.")

    ds = db.scalars(
        select(DischargeSummary).where(DischargeSummary.admission_id == adm.id, DischargeSummary.voided_at.is_(None))
    ).first()
    if not ds:
        ds = DischargeSummary(
            discharge_id=f"DIS-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
            admission_id=adm.id,
            patient_uhid=adm.patient_uhid,
            doctor_id=user.user_id,
            diagnosis_summary=payload.diagnosis_summary.strip(),
            treatment_given=payload.treatment_given.strip(),
            panchakarma_summary=payload.panchakarma_summary,
            discharge_medications=payload.discharge_medications,
            diet_advice=payload.diet_advice,
            followup_date=payload.followup_date,
            followup_instructions=payload.followup_instructions,
            billing_clearance_status="PENDING" if _get_billing_clearance_required(db) else "CLEARED",
            nursing_clearance=payload.nursing_clearance,
            status="DRAFT",
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(ds)
        db.flush()
    else:
        ds.diagnosis_summary = payload.diagnosis_summary.strip()
        ds.treatment_given = payload.treatment_given.strip()
        ds.panchakarma_summary = payload.panchakarma_summary
        ds.discharge_medications = payload.discharge_medications
        ds.diet_advice = payload.diet_advice
        ds.followup_date = payload.followup_date
        ds.followup_instructions = payload.followup_instructions
        ds.nursing_clearance = payload.nursing_clearance
        ds.updated_by = user.user_id
        ds.updated_at = datetime.now(UTC)

    if payload.finalize:
        checks = _pending_clearances(db, adm)
        if checks["has_clinical_hold"]:
            raise HTTPException(
                status_code=409,
                detail="Cannot finalize discharge while patient has active Ayush Suraksha / session clinical HOLD.",
            )
        if not ds.nursing_clearance:
            raise HTTPException(status_code=409, detail="Nursing clearance is required to finalize discharge.")
        if checks["billing_clearance_required"] and ds.billing_clearance_status != "CLEARED":
            raise HTTPException(
                status_code=409,
                detail="Billing clearance is required before finalizing discharge (clear via Billing/Reception or disable setting).",
            )

        now_utc = datetime.now(UTC)
        ds.status = "FINALIZED"
        ds.finalized_at = now_utc
        adm.status = "DISCHARGED"
        adm.discharged_at = now_utc
        adm.updated_by = user.user_id

        bed = db.get(Bed, adm.bed_id)
        if bed:
            bed.status = "CLEANING"
            bed.updated_by = user.user_id
            bed.updated_at = now_utc

        if ds.followup_date:
            fup = db.scalars(
                select(FollowUpPlan).where(FollowUpPlan.admission_id == adm.id, FollowUpPlan.voided_at.is_(None))
            ).first()
            if not fup:
                db.add(
                    FollowUpPlan(
                        followup_id=f"FUP-{now_utc.strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
                        patient_uhid=adm.patient_uhid,
                        admission_id=adm.id,
                        recommended_date=ds.followup_date,
                        department_code=adm.department_code,
                        doctor_id=adm.attending_doctor_id or user.user_id,
                        notes=ds.followup_instructions,
                        status="PENDING",
                        created_by=user.user_id,
                        created_device=device.id,
                        updated_by=user.user_id,
                    )
                )

        sync_log_event(
            session=db,
            entity_type="discharge_summary",
            entity_id=ds.discharge_id,
            action="IPD_DISCHARGE_FINALIZED",
            user_id=user.user_id,
            device_id=device.id,
            new_value={"admission_id": adm.admission_id, "bed_status": "CLEANING"},
        )

    db.commit()
    return {
        "discharge_id": ds.discharge_id,
        "admission_id": adm.admission_id,
        "status": ds.status,
        "admission_status": adm.status,
        "bed_status": adm.bed.status if adm.bed else None,
        "finalized_at": ds.finalized_at.isoformat() if ds.finalized_at else None,
    }


def render_discharge_summary_pdf_bytes(db: Session, ds: DischargeSummary, adm: IpdAdmission) -> bytes:
    """Render an A4 PDF byte buffer for a DischargeSummary."""
    pat = db.scalars(select(Patient).where(Patient.uhid == ds.patient_uhid)).first()
    doc = db.scalars(select(AppUser).where(AppUser.user_id == ds.doctor_id)).first()

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 20 * mm

    c.setFont("Helvetica-Bold", 15)
    c.drawString(20 * mm, y, "KLE AYURVEDIC HOSPITAL — IPD DISCHARGE SUMMARY")
    y -= 7 * mm
    c.setFont("Helvetica", 9)
    c.drawString(
        20 * mm,
        y,
        f"Discharge ID: {ds.discharge_id}   |   Admission ID: {adm.admission_id}   |   Status: {ds.status}",
    )
    y -= 5 * mm
    c.line(20 * mm, y, width - 20 * mm, y)
    y -= 8 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, f"Patient: {pat.full_name if pat else ds.patient_uhid} ({ds.patient_uhid})")
    y -= 5 * mm
    c.setFont("Helvetica", 9)
    c.drawString(
        20 * mm,
        y,
        f"Age/Gender: {pat.estimated_age_years if pat else '-'} yrs / {pat.gender if pat else '-'}   |   "
        f"Bed: {adm.bed.bed_code if adm.bed else '-'}   |   Doctor: {doc.name if doc else ds.doctor_id}",
    )
    y -= 5 * mm
    c.drawString(
        20 * mm,
        y,
        f"Admitted: {adm.admission_date.strftime('%Y-%m-%d %H:%M')}   |   "
        f"Discharged: {adm.discharged_at.strftime('%Y-%m-%d %H:%M') if adm.discharged_at else 'In Progress'}",
    )
    y -= 9 * mm

    def write_section(title: str, body: str | None) -> None:
        nonlocal y
        if y < 35 * mm:
            c.showPage()
            y = height - 20 * mm
        c.setFont("Helvetica-Bold", 10)
        c.drawString(20 * mm, y, title)
        y -= 5 * mm
        c.setFont("Helvetica", 9)
        text = body or "-"
        for raw_line in text.splitlines() or ["-"]:
            while len(raw_line) > 95:
                c.drawString(22 * mm, y, raw_line[:95])
                raw_line = raw_line[95:]
                y -= 4.5 * mm
            c.drawString(22 * mm, y, raw_line)
            y -= 4.5 * mm
        y -= 3 * mm

    write_section("1. Diagnosis Summary", ds.diagnosis_summary)
    write_section("2. Treatment Given During Stay", ds.treatment_given)
    if ds.panchakarma_summary:
        write_section("3. Panchakarma Procedures & Response", ds.panchakarma_summary)
    meds_text = "\n".join(
        f"- {m.get('medicine', m.get('name', 'Medicine'))} ({m.get('dose', '')}) {m.get('instructions', '')}".strip()
        for m in (ds.discharge_medications or [])
    ) or "Continue prescribed Ayurvedic oral formulations as advised."
    write_section("4. Discharge Medications", meds_text)
    write_section("5. Diet & Samsarjana Krama Advice", ds.diet_advice or "Warm freshly cooked Pathya diet.")
    fup_text = (
        f"Recommended Follow-Up Date: {ds.followup_date.isoformat() if ds.followup_date else 'As advised'}\n"
        f"{ds.followup_instructions or ''}"
    ).strip()
    write_section("6. Follow-Up Plan", fup_text)

    y -= 6 * mm
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, y, f"Authorized Physician Sign-Off: Dr. {doc.name if doc else ds.doctor_id}")
    c.showPage()
    c.save()
    return buf.getvalue()


@router.get("/admissions/{admission_ref}/discharge/pdf")
def download_discharge_pdf(
    admission_ref: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ipd:view", "clinical:view", "print:render", "ipd:discharge")
    ),
    db: Session = Depends(get_sync_db),
) -> Response:
    """Download A4 PDF of the IPD Discharge Summary."""
    adm = _resolve_admission(db, admission_ref)
    ds = db.scalars(
        select(DischargeSummary).where(DischargeSummary.admission_id == adm.id, DischargeSummary.voided_at.is_(None))
    ).first()
    if not ds:
        raise HTTPException(status_code=404, detail="No discharge summary found for this admission.")

    pdf_bytes = render_discharge_summary_pdf_bytes(db, ds, adm)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ds.discharge_id}.pdf"'},
    )
