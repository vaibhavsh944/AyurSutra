"""API endpoints for AyurSutra Scheduling (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.schemas.scheduling import (
    AcceptCourseRequest,
    CourseProposalResponse,
    EditSessionRequest,
    FeasibleSlotItem,
    NeedsSchedulingItem,
    ProposedSessionItem,
)
from backend.app.services.print_service import execute_print
from backend.app.services.scheduler_service import (
    accept_course_and_reserve,
    create_or_get_course_proposal,
    edit_single_session,
    get_feasible_slots_for_session,
)
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/scheduling", tags=["scheduling"])


@router.get("/needs-scheduling", response_model=list[NeedsSchedulingItem])
def list_needs_scheduling(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[NeedsSchedulingItem]:
    """List treatment courses awaiting supervisor scheduling (PRD Section 8.3)."""
    courses = db.scalars(
        select(Course).where(
            Course.status == "PROPOSED",
            Course.voided_at.is_(None),
        ).order_by(Course.created_at.desc())
    ).all()

    items: list[NeedsSchedulingItem] = []
    for c in courses:
        pat = db.scalars(select(Patient).where(Patient.uhid == c.patient_uhid)).first()
        proc = db.scalars(select(Procedure).where(Procedure.code == c.procedure_code)).first()
        items.append(
            NeedsSchedulingItem(
                course_id=c.course_id,
                patient_uhid=c.patient_uhid,
                patient_name=pat.full_name if pat else "Unknown",
                patient_gender=pat.gender if pat and pat.gender else "UNKNOWN",
                consultation_id=c.consultation_id,
                procedure_code=c.procedure_code,
                procedure_name=proc.name_en if proc else c.procedure_code,
                total_sittings=c.total_sittings,
                created_at=c.created_at,
            )
        )
    return items


@router.get("/courses/{course_id}/proposal", response_model=CourseProposalResponse)
def get_course_proposal(
    course_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> CourseProposalResponse:
    """Retrieve proposal for a course with six constraint check marks for each sitting (PRD Section 8.3 #3)."""
    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id)).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    return create_or_get_course_proposal(
        db=db,
        patient_uhid=course.patient_uhid,
        procedure_code=course.procedure_code,
        total_sittings=course.total_sittings,
        consultation_id=course.consultation_id,
        plan_id=course.plan_id,
        user_id=user.user_id,
        device_id=device.id,
    )


@router.post("/sessions/{session_id}/feasible-slots", response_model=list[FeasibleSlotItem])
def get_session_feasible_slots(
    session_id: uuid.UUID,
    search_date: datetime.date = Query(...),
    chaperone_name: str | None = Query(None),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[FeasibleSlotItem]:
    """Retrieve alternative candidate slots passing all 6 constraints for editing one session (PRD Section 8.3 #4)."""
    return get_feasible_slots_for_session(
        db=db,
        session_id=session_id,
        search_date=search_date,
        chaperone_name=chaperone_name,
    )


@router.put("/sessions/{session_id}")
def edit_session(
    session_id: uuid.UUID,
    req: EditSessionRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Edit a single proposed session with optimistic locking version check (PRD Section 8.3 #4 & 8.4)."""
    user, device, _ = auth
    updated = edit_single_session(
        db=db,
        session_id=session_id,
        session_date=req.session_date,
        start_time_str=req.start_time,
        room_id=req.room_id,
        therapist_id=req.therapist_id,
        equipment_id=req.equipment_id,
        client_version=req.version,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
    )
    return {
        "status": "SUCCESS",
        "session_id": str(updated.id),
        "new_version": updated.version,
        "session_date": str(updated.session_date),
        "start_time": updated.start_time.strftime("%H:%M"),
        "end_time": updated.end_time.strftime("%H:%M"),
    }


@router.post("/courses/{course_id}/accept")
def accept_course(
    course_id: str,
    req: AcceptCourseRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:accept")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Accept course, write reservations under PostgreSQL exclusion constraints, and change status to SCHEDULED (PRD Section 8.3 #5)."""
    user, device, _ = auth
    course = accept_course_and_reserve(
        db=db,
        course_id=course_id,
        patient_agreed=req.patient_agreed,
        agreed_by_name=req.agreed_by_name,
        chaperone_name=req.chaperone_name,
        notes=req.notes,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
    )
    return {
        "status": "SUCCESS",
        "course_id": course.course_id,
        "course_status": course.status,
        "sessions_scheduled": len(course.sessions),
    }


@router.get("/courses/{course_id}/card")
def get_schedule_card_pdf(
    course_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> Response:
    """Render Panchakarma Treatment Schedule Card A4 PDF in patient language (PRD Section 8.3 #6)."""
    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id)).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    patient = db.scalars(select(Patient).where(Patient.uhid == course.patient_uhid)).first()
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()

    sessions_data = []
    for s in course.sessions:
        sessions_data.append(
            {
                "sitting_number": s.sitting_number,
                "date": str(s.session_date),
                "start_time": s.start_time.strftime("%H:%M"),
                "end_time": s.end_time.strftime("%H:%M"),
                "room_name": s.room.name if s.room else "Room",
                "therapist_name": s.therapist.name if s.therapist else "Therapist",
                "status": s.status,
            }
        )

    data = {
        "course_id": course.course_id,
        "uhid": course.patient_uhid,
        "patient_name": patient.full_name if patient else "Unknown",
        "patient_gender": patient.gender if patient and patient.gender else "Unknown",
        "procedure_name": proc.name_en if proc else course.procedure_code,
        "total_sittings": course.total_sittings,
        "sessions": sessions_data,
    }

    print_result = execute_print(
        session=db,
        user=user,
        device_id=device.id or x_device_id,
        template_name="treatment_schedule_card",
        document_type="a4_pdf",
        language=patient.primary_language if patient and patient.primary_language else "en",
        context_reference=f"course:{course.course_id}",
        data=data,
    )

    return Response(
        content=print_result.pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=schedule_{course.course_id}.pdf"},
    )
