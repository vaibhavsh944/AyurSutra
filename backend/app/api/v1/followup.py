"""Phase 5 Follow-Up Recommendations & Reception Tracker API."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.hospital_ops import FollowUpPlan
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.reference import Counter, PaymentCategory, Service
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from backend.app.services.permission import has_permission
from backend.app.services.visit_service import create_visit

router = APIRouter(prefix="/followups", tags=["Follow-Up Plans & Reception Tracker"])


@router.get("")
def list_followups(
    fup_status: Annotated[str | None, Query(alias="status")] = None,
    patient_uhid: str | None = None,
    upcoming_days: Annotated[int | None, Query(ge=1, le=180)] = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("followup:view", "clinical:view", "visit:create")
    ),
    db: Session = Depends(get_sync_db),
) -> list[dict[str, Any]]:
    """List scheduled follow-up plans for Reception & Doctors."""
    stmt = select(FollowUpPlan).where(FollowUpPlan.voided_at.is_(None)).order_by(FollowUpPlan.recommended_date.asc())
    if fup_status and fup_status.upper() != "ALL":
        stmt = stmt.where(FollowUpPlan.status == fup_status.upper())
    if patient_uhid:
        stmt = stmt.where(FollowUpPlan.patient_uhid == patient_uhid)
    if upcoming_days is not None:
        cutoff = date.today() + timedelta(days=upcoming_days)
        stmt = stmt.where(FollowUpPlan.recommended_date <= cutoff)

    rows = db.scalars(stmt).all()
    uhids = {r.patient_uhid for r in rows}
    doc_ids = {r.doctor_id for r in rows if r.doctor_id}

    pat_map = {p.uhid: p.full_name for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()} if uhids else {}
    contact_map = {}
    if uhids:
        for c in db.scalars(
            select(PatientContact).where(PatientContact.patient_uhid.in_(uhids), PatientContact.voided_at.is_(None))
        ).all():
            contact_map.setdefault(c.patient_uhid, c.phone)
    doc_map = {u.user_id: u.name for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all()} if doc_ids else {}

    return [
        {
            "id": str(r.id),
            "followup_id": r.followup_id,
            "patient_uhid": r.patient_uhid,
            "patient_name": pat_map.get(r.patient_uhid, r.patient_uhid),
            "patient_phone": contact_map.get(r.patient_uhid),
            "recommended_date": r.recommended_date.isoformat(),
            "department_code": r.department_code,
            "doctor_id": r.doctor_id,
            "doctor_name": doc_map.get(r.doctor_id or "", r.doctor_id),
            "notes": r.notes,
            "status": r.status,
            "source_type": "IPD_DISCHARGE" if r.admission_id else "OPD_CONSULTATION",
            "linked_visit_id": r.linked_visit_id,
            "reminder_sent_at": r.reminder_sent_at.isoformat() if r.reminder_sent_at else None,
        }
        for r in rows
    ]


class FollowUpCreateIn(BaseModel):
    patient_uhid: str
    recommended_date: date
    department_code: str = "KAYACHIKITSA"
    doctor_id: str | None = None
    notes: str | None = None


@router.post("", status_code=status.HTTP_201_CREATED)
def create_followup_plan(
    payload: FollowUpCreateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("followup:manage", "clinical:edit")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    user, device, _ = auth
    pat = db.scalars(select(Patient).where(Patient.uhid == payload.patient_uhid)).first()
    if not pat:
        raise HTTPException(status_code=404, detail=f"Patient '{payload.patient_uhid}' not found.")
    fup = FollowUpPlan(
        followup_id=f"FUP-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=payload.patient_uhid,
        recommended_date=payload.recommended_date,
        department_code=payload.department_code,
        doctor_id=payload.doctor_id or user.user_id,
        notes=payload.notes,
        status="PENDING",
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(fup)
    db.commit()
    return {"followup_id": fup.followup_id, "status": fup.status, "recommended_date": fup.recommended_date.isoformat()}


class FollowUpStatusIn(BaseModel):
    status: str
    notes: str | None = None


@router.post("/{followup_ref}/status")
def update_followup_status(
    followup_ref: str,
    payload: FollowUpStatusIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("followup:manage", "visit:create")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Update Reception outreach status (REMINDED, CONFIRMED, MISSED, CANCELLED)."""
    user, device, _ = auth
    fup = db.scalars(
        select(FollowUpPlan).where(FollowUpPlan.followup_id == followup_ref, FollowUpPlan.voided_at.is_(None))
    ).first()
    if not fup:
        try:
            fup = db.get(FollowUpPlan, uuid.UUID(followup_ref))
        except ValueError:
            fup = None
    if not fup or fup.voided_at is not None:
        raise HTTPException(status_code=404, detail="Follow-up plan not found.")

    next_status = payload.status.upper()
    if next_status not in {"PENDING", "REMINDED", "CONFIRMED", "CHECKED_IN", "MISSED", "CANCELLED"}:
        raise HTTPException(status_code=422, detail="Invalid follow-up status.")

    fup.status = next_status
    if next_status == "REMINDED":
        fup.reminder_sent_at = datetime.now(UTC)
    if payload.notes is not None:
        fup.notes = payload.notes
    fup.updated_by = user.user_id
    fup.updated_at = datetime.now(UTC)
    sync_log_event(
        session=db,
        entity_type="followup_plan",
        entity_id=fup.followup_id,
        action=f"FOLLOWUP_{next_status}",
        user_id=user.user_id,
        device_id=device.id,
    )
    db.commit()
    return {"followup_id": fup.followup_id, "status": fup.status}


@router.post("/{followup_ref}/checkin")
def checkin_from_followup(
    followup_ref: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:create")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Check in a returning patient directly from their scheduled FollowUpPlan."""
    user, device, _ = auth
    fup = db.scalars(
        select(FollowUpPlan).where(FollowUpPlan.followup_id == followup_ref, FollowUpPlan.voided_at.is_(None))
    ).first()
    if not fup or fup.voided_at is not None:
        raise HTTPException(status_code=404, detail="Follow-up plan not found.")
    if fup.status == "CHECKED_IN" and fup.linked_visit_id:
        raise HTTPException(status_code=409, detail=f"Already checked in under visit {fup.linked_visit_id}.")

    svc = db.scalars(select(Service).order_by(Service.code.asc())).first()
    pay = db.scalars(select(PaymentCategory).order_by(PaymentCategory.code.asc())).first()
    cnt = db.scalars(select(Counter).order_by(Counter.code.asc())).first()
    user_perms = {"visit:create"}
    if has_permission(db, user.role_id, "visit:set_vip"):
        user_perms.add("visit:set_vip")

    visit = create_visit(
        db=db,
        patient_uhid=fup.patient_uhid,
        service_code=svc.code if svc else "OPD_GENERAL",
        visit_type="OPD",
        payment_category_code=pay.code if pay else "GENERAL",
        counter_code=cnt.code if cnt else "C1",
        user_id=user.user_id,
        device_id=device.id,
        user_permissions=user_perms,
        who_answered="PATIENT",
        patient_kind="RETURNING",
        department_code=fup.department_code,
        assigned_doctor_id=fup.doctor_id,
        allow_duplicate_encounter=True,
        duplicate_override_reason=f"Follow-up check-in ({fup.followup_id})",
    )
    fup.status = "CHECKED_IN"
    fup.linked_visit_id = visit.visit_id
    fup.updated_by = user.user_id
    fup.updated_at = datetime.now(UTC)

    sync_log_event(
        session=db,
        entity_type="followup_plan",
        entity_id=fup.followup_id,
        action="FOLLOWUP_CHECKED_IN",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"visit_id": visit.visit_id, "token_number": visit.token_number},
    )
    db.commit()
    return {
        "followup_id": fup.followup_id,
        "status": fup.status,
        "visit_id": visit.visit_id,
        "token_number": visit.token_number,
    }
