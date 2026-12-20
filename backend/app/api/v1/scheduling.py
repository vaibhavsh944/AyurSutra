"""API endpoints for AyurSutra Scheduling (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.depth_scheduling import DoctorAlert, StaffNotification
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.procedure import Plan, Procedure
from backend.app.models.scheduling import (
    Course,
    PatientAvailability,
    Reservation,
    RescheduleRequest,
    Resource,
    RoomMaintenance,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from backend.app.services.floor_service import (
    evaluate_floor_lifecycle_notifications,
    queue_next_patient_for_room,
)
from backend.app.services.scheduler_service import _to_ist_datetime, check_session_constraints
from pydantic import BaseModel, Field
from backend.app.schemas.scheduling import (
    AcceptCourseRequest,
    CourseDurationUpdate,
    CoursePlanConfigUpdate,
    CourseProposalResponse,
    EditSessionRequest,
    FeasibleSlotItem,
    HospitalTimingsConfig,
    HospitalTimingsUpdate,
    NeedsSchedulingItem,
    ProposedSessionItem,
    QueueNextPatientRequest,
    SessionDurationUpdate,
    StaffNotificationItem,
)
from backend.app.services.print_service import execute_print
from backend.app.services.scheduler_service import (
    _build_tsrange_str,
    accept_course_and_reserve,
    create_or_get_course_proposal,
    create_patient_notification,
    edit_single_session,
    get_active_patient_availability,
    get_feasible_slots_for_session,
    list_matching_dates_for_availability,
    realign_course_sessions_to_availability,
    resolve_hospital_timing_config,
    resolve_session_timings,
    serialize_patient_availability,
    session_fits_patient_availability,
    sync_patient_availability_impact,
    today_ist,
)
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/scheduling", tags=["scheduling"])


@router.get("/needs-scheduling", response_model=list[NeedsSchedulingItem])
def list_needs_scheduling(
    include_clarification: bool = True,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[NeedsSchedulingItem]:
    """List treatment courses awaiting supervisor scheduling or partial/clarification review (PRD Section 8.3)."""
    statuses = ["PROPOSED", "PARTIAL", "CLARIFICATION_REQUESTED"] if include_clarification else ["PROPOSED", "PARTIAL"]
    courses = db.scalars(
        select(Course).where(
            Course.status.in_(statuses),
            Course.voided_at.is_(None),
        ).order_by(Course.created_at.desc())
    ).all()

    docs = {u.user_id: u.name for u in db.scalars(select(AppUser)).all()}
    today_d = today_ist()
    items: list[NeedsSchedulingItem] = []
    for c in courses:
        pat = db.scalars(select(Patient).where(Patient.uhid == c.patient_uhid)).first()
        proc = db.scalars(select(Procedure).where(Procedure.code == c.procedure_code)).first()
        avail = get_active_patient_availability(db, c.patient_uhid)
        avail_dict = serialize_patient_availability(avail)
        matching_preview = list_matching_dates_for_availability(avail, from_date=today_d, count=6) if avail else []
        t_dur, b_dur, _ = resolve_session_timings(db, proc, c) if proc else (30, 10, 10)
        conflicts_cnt = 0
        for s in c.sessions:
            if s.status in ("PROPOSED", "SCHEDULED") and s.session_date >= today_d and s.voided_at is None:
                ok_fit, _ = session_fits_patient_availability(s.session_date, s.start_time, t_dur + b_dur, avail)
                if not ok_fit:
                    conflicts_cnt += 1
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
                doctor_ordered_sittings=getattr(c, "doctor_ordered_sittings", None),
                created_at=c.created_at,
                doctor_name=docs.get(c.doctor_id, c.doctor_id) if getattr(c, "doctor_id", None) else None,
                priority=getattr(c, "priority", "ROUTINE") or "ROUTINE",
                frequency=getattr(c, "frequency", "DAILY") or "DAILY",
                preferred_start_date=getattr(c, "preferred_start_date", None),
                preferred_window=getattr(c, "preferred_window", "MORNING") or "MORNING",
                supervisor_notes=getattr(c, "supervisor_notes", None),
                clarification_notes=getattr(c, "clarification_notes", None),
                status=c.status,
                scheduled_sittings=len([s for s in c.sessions if s.status != "CANCELLED"]),
                scheduling_mode=getattr(c, "scheduling_mode", "EARLIEST_COMPATIBLE") or "EARLIEST_COMPATIBLE",
                preferred_therapist_id=getattr(c, "preferred_therapist_id", None),
                depends_on_course_id=getattr(c, "depends_on_course_id", None),
                booking_source=getattr(c, "booking_source", "DOCTOR_ORDER") or "DOCTOR_ORDER",
                custom_duration_minutes=getattr(c, "custom_duration_minutes", None),
                custom_bath_minutes=getattr(c, "custom_bath_minutes", None),
                effective_duration_minutes=t_dur,
                availability_sync_status=getattr(c, "availability_sync_status", "SYNCED") or "SYNCED",
                availability_synced_at=getattr(c, "availability_synced_at", None),
                conflicting_scheduled_count=conflicts_cnt,
                matching_dates_preview=matching_preview,
                patient_availability=avail_dict,
            )
        )
    return items


@router.get("/hospital-timings", response_model=HospitalTimingsConfig, summary="Get hospital operating hours, break & default therapy/cleaning durations")
def get_hospital_timings_endpoint(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> HospitalTimingsConfig:
    cfg = resolve_hospital_timing_config(db)
    return HospitalTimingsConfig(
        open_time=cfg["open_time"].strftime("%H:%M"),
        break_start=cfg["break_start"].strftime("%H:%M") if cfg["break_start"] else "NONE",
        break_end=cfg["break_end"].strftime("%H:%M") if cfg["break_end"] else "NONE",
        close_time=cfg["close_time"].strftime("%H:%M"),
        default_duration_minutes=cfg["default_duration_minutes"],
        fixed_cleaning_minutes=cfg["fixed_cleaning_minutes"],
        default_bath_minutes=cfg["default_bath_minutes"],
    )


@router.put("/hospital-timings", response_model=HospitalTimingsConfig, summary="Supervisor updates hospital open/break/close timings & base therapy duration")
def update_hospital_timings_endpoint(
    payload: HospitalTimingsUpdate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit", "roster:manage")),
) -> HospitalTimingsConfig:
    from backend.app.models.setting import Setting

    user, device, _ = auth
    cfg = resolve_hospital_timing_config(db)

    def _parse_time_field(raw: str | None, name: str) -> datetime.time | None:
        if raw is None:
            return None
        s = raw.strip()
        if s.upper() in ("NONE", "OFF", ""):
            return None
        try:
            parts = s.split(":")
            return datetime.time(int(parts[0]), int(parts[1]))
        except Exception:
            raise HTTPException(status_code=400, detail=f"Invalid {name} time '{raw}'. Use HH:MM format.")

    new_open = _parse_time_field(payload.open_time, "open_time") if payload.open_time is not None else cfg["open_time"]
    new_close = _parse_time_field(payload.close_time, "close_time") if payload.close_time is not None else cfg["close_time"]
    if payload.break_start is not None:
        new_bs = _parse_time_field(payload.break_start, "break_start")
    else:
        new_bs = cfg["break_start"]
    if payload.break_end is not None:
        new_be = _parse_time_field(payload.break_end, "break_end")
    else:
        new_be = cfg["break_end"]

    if not new_open or not new_close or new_open >= new_close:
        raise HTTPException(status_code=400, detail="Hospital opening time must be before closing time.")
    if new_bs and new_be:
        if new_bs >= new_be:
            raise HTTPException(status_code=400, detail="Break start time must be before break end time.")
        if new_bs <= new_open or new_be >= new_close:
            raise HTTPException(status_code=400, detail="Break window must fall inside hospital operating hours.")

    updates: dict[str, str] = {}
    if payload.open_time is not None:
        updates["hospital.open_time"] = new_open.strftime("%H:%M")
    if payload.close_time is not None:
        updates["hospital.close_time"] = new_close.strftime("%H:%M")
    if payload.break_start is not None:
        updates["hospital.break_start"] = new_bs.strftime("%H:%M") if new_bs else "NONE"
    if payload.break_end is not None:
        updates["hospital.break_end"] = new_be.strftime("%H:%M") if new_be else "NONE"
    if payload.default_duration_minutes is not None:
        updates["panchakarma.default_duration_minutes"] = str(payload.default_duration_minutes)
    if payload.default_bath_minutes is not None:
        updates["panchakarma.default_bath_minutes"] = str(payload.default_bath_minutes)

    for k, v in updates.items():
        row = db.scalars(select(Setting).where(Setting.key == k)).first()
        if row:
            row.value = v
            row.status = "USER_SET"
            row.updated_by = user.user_id
        else:
            db.add(Setting(key=k, value=v, default_value=v, status="USER_SET", created_by=user.user_id, created_device=device.id, updated_by=user.user_id))

    sync_log_event(
        session=db,
        entity_type="setting",
        entity_id="hospital_timings",
        action="SUPERVISOR_TIMINGS_UPDATED",
        user_id=user.user_id,
        device_id=device.id,
        new_value=updates,
        source="live",
    )
    db.commit()
    return get_hospital_timings_endpoint(db=db, auth=auth)


@router.put("/courses/{course_id}/duration", summary="Supervisor manually sets therapy/bath duration for a course")
def update_course_duration(
    course_id: str,
    payload: CourseDurationUpdate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit")),
) -> dict[str, Any]:
    from sqlalchemy import delete
    from backend.app.models.scheduling import Reservation

    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    course.custom_duration_minutes = payload.custom_duration_minutes
    if payload.custom_bath_minutes is not None:
        course.custom_bath_minutes = payload.custom_bath_minutes
    if payload.notes:
        course.supervisor_notes = payload.notes
    course.updated_by = user.user_id

    updated_sessions: list[str] = []
    skipped_conflicts: list[str] = []

    for ses in course.sessions:
        if ses.status not in ("PROPOSED", "SCHEDULED") or ses.voided_at is not None:
            continue
        t_mins, b_mins, c_mins = resolve_session_timings(
            db, proc, course, None, duration_override=payload.custom_duration_minutes, bath_override=payload.custom_bath_minutes
        )
        checks, new_end_t = check_session_constraints(
            db=db,
            patient_uhid=course.patient_uhid,
            procedure_code=course.procedure_code,
            session_date=ses.session_date,
            start_time=ses.start_time,
            room_id=ses.room_id,
            therapist_id=ses.therapist_id,
            equipment_id=ses.equipment_id,
            exclude_session_id=ses.id,
            duration_minutes_override=t_mins,
            bath_minutes_override=b_mins,
            ignore_patient_pref_window=True,
        )
        if not checks.all_passed:
            skipped_conflicts.append(f"Sitting #{ses.sitting_number}: {'; '.join(checks.reasons)}")
            continue

        ses.planned_duration_minutes = t_mins
        ses.planned_bath_minutes = b_mins
        ses.planned_cleaning_minutes = c_mins
        ses.end_time = new_end_t
        ses.is_changed = True
        ses.version += 1
        ses.updated_by = user.user_id

        if ses.status == "SCHEDULED":
            db.execute(delete(Reservation).where(Reservation.session_id == ses.id))
            db.flush()
            start_dt = _to_ist_datetime(ses.session_date, ses.start_time)
            end_dt = start_dt + datetime.timedelta(minutes=t_mins)
            room = db.get(Resource, ses.room_id)
            eff_clean = max(c_mins, getattr(room, "cleaning_buffer_minutes", c_mins) or c_mins)
            room_end_dt = start_dt + datetime.timedelta(minutes=t_mins + b_mins + eff_clean)
            db.add(Reservation(session_id=ses.id, resource_id=ses.room_id, time_range=_build_tsrange_str(start_dt, room_end_dt), reservation_type="ROOM", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))
            db.add(Reservation(session_id=ses.id, resource_id=ses.therapist_id, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="THERAPIST", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))
            db.add(Reservation(session_id=ses.id, patient_uhid=course.patient_uhid, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="PATIENT", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))
        updated_sessions.append(str(ses.id))

    if skipped_conflicts and not updated_sessions and any(s.status == "SCHEDULED" for s in course.sessions):
        db.rollback()
        raise HTTPException(status_code=409, detail="; ".join(skipped_conflicts))

    db.commit()
    return {
        "course_id": course.course_id,
        "custom_duration_minutes": course.custom_duration_minutes,
        "updated_sessions": updated_sessions,
        "conflicts": skipped_conflicts,
    }


@router.patch("/sessions/{session_id}/duration", summary="Supervisor manually adjusts one sitting's duration")
def update_single_session_duration(
    session_id: uuid.UUID,
    payload: SessionDurationUpdate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit")),
) -> dict[str, Any]:
    from sqlalchemy import delete
    from backend.app.models.scheduling import Reservation

    user, device, _ = auth
    ses = db.get(SchedSession, session_id)
    if not ses or ses.voided_at is not None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if ses.status not in ("PROPOSED", "SCHEDULED", "ARRIVED"):
        raise HTTPException(status_code=400, detail=f"Cannot change planned duration in status '{ses.status}'.")

    course = ses.course
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    t_mins, b_mins, c_mins = resolve_session_timings(
        db, proc, course, ses, duration_override=payload.planned_duration_minutes, bath_override=payload.planned_bath_minutes
    )
    checks, new_end_t = check_session_constraints(
        db=db,
        patient_uhid=course.patient_uhid,
        procedure_code=course.procedure_code,
        session_date=ses.session_date,
        start_time=ses.start_time,
        room_id=ses.room_id,
        therapist_id=ses.therapist_id,
        equipment_id=ses.equipment_id,
        exclude_session_id=ses.id,
        duration_minutes_override=t_mins,
        bath_minutes_override=b_mins,
        ignore_patient_pref_window=True,
    )
    if not checks.all_passed:
        raise HTTPException(status_code=409, detail="; ".join(checks.reasons))

    ses.planned_duration_minutes = t_mins
    ses.planned_bath_minutes = b_mins
    ses.planned_cleaning_minutes = c_mins
    ses.end_time = new_end_t
    ses.is_changed = True
    ses.version += 1
    ses.updated_by = user.user_id

    if ses.status != "PROPOSED":
        db.execute(delete(Reservation).where(Reservation.session_id == ses.id))
        db.flush()
        start_dt = _to_ist_datetime(ses.session_date, ses.start_time)
        end_dt = start_dt + datetime.timedelta(minutes=t_mins)
        room = db.get(Resource, ses.room_id)
        eff_clean = max(c_mins, getattr(room, "cleaning_buffer_minutes", c_mins) or c_mins)
        room_end_dt = start_dt + datetime.timedelta(minutes=t_mins + b_mins + eff_clean)
        db.add(Reservation(session_id=ses.id, resource_id=ses.room_id, time_range=_build_tsrange_str(start_dt, room_end_dt), reservation_type="ROOM", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))
        db.add(Reservation(session_id=ses.id, resource_id=ses.therapist_id, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="THERAPIST", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))
        db.add(Reservation(session_id=ses.id, patient_uhid=course.patient_uhid, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="PATIENT", is_demo=ses.is_demo, created_by=user.user_id, created_device=device.id, updated_by=user.user_id))

    db.commit()
    return {
        "session_id": str(ses.id),
        "planned_duration_minutes": ses.planned_duration_minutes,
        "planned_bath_minutes": ses.planned_bath_minutes,
        "planned_cleaning_minutes": ses.planned_cleaning_minutes,
        "start_time": ses.start_time.strftime("%H:%M"),
        "end_time": ses.end_time.strftime("%H:%M"),
    }


@router.get("/procedures", summary="List Panchakarma procedure master specifications")
def list_panchakarma_procedures(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[dict[str, Any]]:
    procs = db.scalars(select(Procedure).where(Procedure.voided_at.is_(None)).order_by(Procedure.code)).all()
    return [
        {
            "code": p.code,
            "name_en": p.name_en,
            "room_type_needed": p.room_type_needed,
            "standard_duration_minutes": p.standard_duration_minutes,
            "default_bath_minutes": getattr(p, "default_bath_minutes", 10),
            "allow_direct_booking": getattr(p, "allow_direct_booking", True),
            "prep_buffer_minutes": getattr(p, "prep_buffer_minutes", 10),
            "requires_attached_washroom": getattr(p, "requires_attached_washroom", False),
            "depends_on_procedure_code": getattr(p, "depends_on_procedure_code", None),
            "rest_days_between": p.rest_days_between,
            "allowed_time_window_start": p.allowed_time_window_start.strftime("%H:%M") if p.allowed_time_window_start else "08:00",
            "allowed_time_window_end": p.allowed_time_window_end.strftime("%H:%M") if p.allowed_time_window_end else "17:00",
        }
        for p in procs
    ]


class DirectCourseCreateRequest(BaseModel):
    patient_uhid: str
    procedure_code: str
    total_sittings: int = Field(7, ge=1, le=30)
    frequency: str = "DAILY"
    preferred_start_date: datetime.date | None = None
    preferred_window: str = "MORNING"
    preferred_therapist_id: uuid.UUID | None = None
    scheduling_mode: str = "EARLIEST_COMPATIBLE"
    depends_on_course_id: str | None = None
    priority: str = "ROUTINE"
    supervisor_notes: str | None = None


@router.post("/courses/direct", status_code=status.HTTP_201_CREATED, summary="Create a Panchakarma course directly for scheduling")
def create_direct_course(
    payload: DirectCourseCreateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    from backend.app.services.id_service import generate_course_id

    user, device, _ = auth
    pat = db.scalars(select(Patient).where(Patient.uhid == payload.patient_uhid, Patient.voided_at.is_(None))).first()
    if not pat:
        raise HTTPException(status_code=404, detail=f"Patient '{payload.patient_uhid}' not found.")
    proc = db.scalars(select(Procedure).where(Procedure.code == payload.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail=f"Procedure '{payload.procedure_code}' not found.")

    cid = generate_course_id(db)
    course = Course(
        course_id=cid,
        patient_uhid=payload.patient_uhid,
        doctor_id=user.user_id,
        procedure_code=payload.procedure_code,
        total_sittings=payload.total_sittings,
        completed_sittings=0,
        frequency=payload.frequency,
        preferred_start_date=payload.preferred_start_date or datetime.date.today(),
        preferred_window=payload.preferred_window,
        priority=payload.priority,
        supervisor_notes=payload.supervisor_notes,
        depends_on_course_id=payload.depends_on_course_id or None,
        preferred_therapist_id=payload.preferred_therapist_id,
        scheduling_mode=payload.scheduling_mode or "EARLIEST_COMPATIBLE",
        status="PROPOSED",
        is_demo=False,
        created_by=user.user_id,
        created_device=device.id or x_device_id,
        updated_by=user.user_id,
    )
    db.add(course)
    sync_log_event(
        session=db,
        entity_type="course",
        entity_id=cid,
        action="DIRECT_PANCHAKARMA_COURSE_CREATED",
        user_id=user.user_id,
        device_id=device.id or x_device_id,
        new_value={"procedure": payload.procedure_code, "sittings": payload.total_sittings, "mode": payload.scheduling_mode},
        source="live",
    )
    db.commit()
    return {"course_id": cid, "status": course.status, "patient_uhid": course.patient_uhid}


@router.get("/courses/{course_id}/proposal", response_model=CourseProposalResponse)
def get_course_proposal(
    course_id: str,
    force_regenerate: bool = Query(False),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> CourseProposalResponse:
    """Retrieve proposal for a course with six constraint check marks, auto-refreshing if availability changed."""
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
        course_id=course.course_id,
        force_regenerate=force_regenerate,
        raise_on_empty=False,
    )


@router.put("/courses/{course_id}/plan-config", response_model=CourseProposalResponse, summary="Supervisor decides sittings, cadence, start date & duration based on patient availability")
def update_course_plan_config(
    course_id: str,
    payload: CoursePlanConfigUpdate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:edit")),
) -> CourseProposalResponse:
    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    if course.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Cannot adjust course plan in status '{course.status}'.")

    old_sittings = course.total_sittings
    if payload.total_sittings is not None and payload.total_sittings != old_sittings:
        if getattr(course, "doctor_ordered_sittings", None) is None:
            course.doctor_ordered_sittings = old_sittings
        course.total_sittings = payload.total_sittings
        if course.doctor_id:
            db.add(
                DoctorAlert(
                    doctor_id=course.doctor_id,
                    patient_uhid=course.patient_uhid,
                    course_id=course.id,
                    alert_type="PLAN_MODIFIED_BY_SUPERVISOR",
                    message=(
                        f"Panchakarma Supervisor adjusted {course.course_id} ({course.procedure_code}) sittings "
                        f"from {old_sittings} to {payload.total_sittings} based on patient availability."
                    ),
                    status="OPEN",
                    is_demo=course.is_demo,
                    created_by=user.user_id,
                    created_device=device.id,
                    updated_by=user.user_id,
                )
            )
    if payload.frequency is not None:
        freq_u = payload.frequency.strip().upper()
        if freq_u not in ("DAILY", "ALTERNATE_DAY", "WEEKLY", "AVAILABLE_DAYS"):
            raise HTTPException(status_code=400, detail="Frequency must be DAILY, ALTERNATE_DAY, WEEKLY, or AVAILABLE_DAYS.")
        course.frequency = freq_u
    if payload.preferred_start_date is not None:
        course.preferred_start_date = payload.preferred_start_date
    if payload.preferred_window is not None:
        course.preferred_window = payload.preferred_window.strip().upper()
    if payload.custom_duration_minutes is not None:
        course.custom_duration_minutes = payload.custom_duration_minutes
    if payload.custom_bath_minutes is not None:
        course.custom_bath_minutes = payload.custom_bath_minutes
    if payload.preferred_therapist_id is not None:
        course.preferred_therapist_id = payload.preferred_therapist_id
    if payload.supervisor_notes is not None:
        course.supervisor_notes = payload.supervisor_notes.strip() or None
    course.updated_by = user.user_id

    # Wipe unreserved PROPOSED sessions so new sittings & cadence take effect strictly
    proposed_ids = [s.id for s in course.sessions if s.status == "PROPOSED" and s.voided_at is None]
    if proposed_ids:
        db.execute(delete(Reservation).where(Reservation.session_id.in_(proposed_ids)))
        for s in list(course.sessions):
            if s.id in proposed_ids:
                db.delete(s)
        db.flush()
        db.expire(course, ["sessions"])

    sync_log_event(
        session=db,
        entity_type="course",
        entity_id=course.course_id,
        action="SUPERVISOR_COURSE_PLAN_CONFIGURED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={
            "total_sittings": course.total_sittings,
            "frequency": course.frequency,
            "preferred_start_date": course.preferred_start_date.isoformat() if course.preferred_start_date else None,
            "custom_duration_minutes": course.custom_duration_minutes,
        },
        source="live",
    )
    db.commit()

    proposal = create_or_get_course_proposal(
        db=db,
        patient_uhid=course.patient_uhid,
        procedure_code=course.procedure_code,
        total_sittings=course.total_sittings,
        consultation_id=course.consultation_id,
        plan_id=course.plan_id,
        user_id=user.user_id,
        device_id=device.id,
        course_id=course.course_id,
        force_regenerate=True,
        raise_on_empty=False,
    )

    if proposal.sessions:
        dates_preview = ", ".join(f"{s.session_date.isoformat()} ({s.weekday})" for s in proposal.sessions[:3])
        create_patient_notification(
            db=db,
            uhid=course.patient_uhid,
            kind="PROPOSAL_UPDATED",
            title=f"Sitting Plan Updated ({len(proposal.sessions)}/{course.total_sittings} Sittings)",
            message=(
                f"Supervisor scheduled {proposal.procedure_name} across your available dates: {dates_preview}"
                + ("…" if len(proposal.sessions) > 3 else ".")
            ),
            course_id=course.id,
            user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()

    return proposal


@router.post("/courses/{course_id}/realign-availability", summary="Realign future conflicting SCHEDULED sittings to updated patient availability")
def realign_course_availability_endpoint(
    course_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:move", "schedule:edit")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    user, device, _ = auth
    return realign_course_sessions_to_availability(
        db=db,
        course_id=course_id,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
    )


@router.get("/patients/{uhid}/matching-dates", summary="Return patient availability & upcoming matching dates for Supervisor slot picker")
def get_patient_matching_dates(
    uhid: str,
    target_date: datetime.date | None = None,
    count: int = Query(10, ge=1, le=20),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    from backend.app.services.scheduler_service import date_matches_patient_availability

    avail = get_active_patient_availability(db, uhid)
    matching = list_matching_dates_for_availability(avail, from_date=today_ist(), count=count)
    date_ok = True
    mismatch_reason = None
    if target_date and avail:
        date_ok, mismatch_reason = date_matches_patient_availability(target_date, avail)
    return {
        "patient_uhid": uhid,
        "availability": serialize_patient_availability(avail),
        "matching_dates": matching,
        "target_date_ok": date_ok,
        "mismatch_reason": mismatch_reason,
    }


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


# ==============================================================================
# Phase 2 Panchakarma Extensions: Course Review, Rooms, Calendars, Therapists,
# Patient Availability, Reschedule Requests & Published Floor Board
# ==============================================================================


class CourseClarifyRequest(BaseModel):
    clarification_notes: str = Field(..., min_length=3)


@router.post("/courses/{course_id}/clarify")
def request_course_clarification(
    course_id: str,
    payload: CourseClarifyRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("course:approve", "schedule:edit")),
) -> dict[str, Any]:
    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    course.status = "CLARIFICATION_REQUESTED"
    course.clarification_notes = payload.clarification_notes.strip()
    course.updated_by = user.user_id
    sync_log_event(
        session=db,
        entity_type="course",
        entity_id=course.course_id,
        action="SUPERVISOR_REQUEST_CLARIFICATION",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"notes": course.clarification_notes},
        source="live",
    )
    db.commit()
    return {"course_id": course.course_id, "status": course.status}


@router.post("/courses/{course_id}/cancel")
def supervisor_cancel_course(
    course_id: str,
    reason: str = "Cancelled by Panchakarma Supervisor",
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("course:approve", "schedule:edit")),
) -> dict[str, Any]:
    user, device, _ = auth
    course = db.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    course.status = "CANCELLED"
    course.clarification_notes = reason
    course.updated_by = user.user_id
    for s in course.sessions:
        if s.status not in ("COMPLETED",):
            s.status = "CANCELLED"
            s.updated_by = user.user_id
    if course.plan_id:
        pl = db.get(Plan, course.plan_id)
        if pl:
            pl.status = "CANCELLED"
    sync_log_event(
        session=db,
        entity_type="course",
        entity_id=course.course_id,
        action="SUPERVISOR_CANCEL_COURSE",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"reason": reason},
        source="live",
    )
    db.commit()
    return {"course_id": course.course_id, "status": course.status}


@router.get("/rooms", summary="List Panchakarma therapy rooms with capabilities & maintenance")
def list_rooms(
    include_archived: bool = False,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[dict[str, Any]]:
    stmt = select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None))
    if not include_archived:
        stmt = stmt.where(Resource.status != "ARCHIVED")
    rooms = db.scalars(stmt.order_by(Resource.code)).all()
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    maint_rows = db.scalars(
        select(RoomMaintenance).where(
            RoomMaintenance.status.in_(["SCHEDULED", "ACTIVE"]),
            RoomMaintenance.end_at >= now_utc,
            RoomMaintenance.voided_at.is_(None),
        ).order_by(RoomMaintenance.start_at)
    ).all()
    maint_by_room: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for m in maint_rows:
        maint_by_room.setdefault(m.room_id, []).append({
            "id": str(m.id),
            "start_at": m.start_at.isoformat(),
            "end_at": m.end_at.isoformat(),
            "reason": m.reason,
            "status": m.status,
        })
    return [
        {
            "id": str(r.id),
            "code": r.code,
            "name": r.name,
            "room_type": r.room_type,
            "floor": r.floor,
            "washroom_type": r.washroom_type,
            "status": r.status,
            "supported_procedures": r.supported_procedures or [],
            "open_time": r.open_time.strftime("%H:%M") if getattr(r, "open_time", None) else "08:00",
            "close_time": r.close_time.strftime("%H:%M") if getattr(r, "close_time", None) else "17:00",
            "cleaning_buffer_minutes": getattr(r, "cleaning_buffer_minutes", 15),
            "shared_washroom_id": str(r.shared_washroom_id) if getattr(r, "shared_washroom_id", None) else None,
            "equipment_tags": getattr(r, "equipment_tags", None) or [],
            "maintenance_windows": maint_by_room.get(r.id, []),
        }
        for r in rooms
    ]


def _resolve_shared_washroom_uuid(db: Session, raw_val: str | None, user_id: str, device_id: str) -> uuid.UUID | None:
    if not raw_val or not raw_val.strip():
        return None
    cleaned = raw_val.strip()
    try:
        return uuid.UUID(cleaned)
    except ValueError:
        code = cleaned.upper()[:64]
        wash = db.scalars(
            select(Resource).where(Resource.code == code, Resource.voided_at.is_(None))
        ).first()
        if not wash:
            wash = Resource(
                code=code,
                name=f"Shared Washroom ({code})",
                type="WASHROOM",
                status="AVAILABLE",
                washroom_type="SHARED",
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(wash)
            db.flush()
        return wash.id


class RoomCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=128)
    room_type: str = "PANCHAKARMA"
    floor: str = "Ground Floor"
    washroom_type: str = "ATTACHED"
    shared_washroom_id: str | None = None
    supported_procedures: list[str] = Field(default_factory=list)
    open_time: str = "08:00"
    close_time: str = "17:00"
    cleaning_buffer_minutes: int = 15
    equipment_tags: list[str] = Field(default_factory=list)


@router.post("/rooms", status_code=status.HTTP_201_CREATED, summary="Create a new Panchakarma therapy room")
def create_room(
    payload: RoomCreateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("room:manage", "schedule:edit")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    user, device, _ = auth
    clean_code = payload.code.strip().upper()
    existing = db.scalars(select(Resource).where(Resource.code == clean_code, Resource.voided_at.is_(None))).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Room code '{clean_code}' already exists.")
    shared_wash_uuid = _resolve_shared_washroom_uuid(
        db, payload.shared_washroom_id, user.user_id, device.id or x_device_id
    )
    room = Resource(
        code=clean_code,
        type="ROOM",
        name=payload.name.strip(),
        room_type=payload.room_type,
        floor=payload.floor,
        washroom_type=payload.washroom_type,
        shared_washroom_id=shared_wash_uuid,
        status="AVAILABLE",
        supported_procedures=payload.supported_procedures,
        open_time=datetime.datetime.strptime(payload.open_time, "%H:%M").time(),
        close_time=datetime.datetime.strptime(payload.close_time, "%H:%M").time(),
        cleaning_buffer_minutes=max(0, payload.cleaning_buffer_minutes),
        equipment_tags=payload.equipment_tags,
        created_by=user.user_id,
        created_device=device.id or x_device_id,
        updated_by=user.user_id,
    )
    db.add(room)
    sync_log_event(
        session=db,
        entity_type="resource",
        entity_id=clean_code,
        action="ROOM_CREATED",
        user_id=user.user_id,
        device_id=device.id or x_device_id,
        new_value={"name": room.name, "room_type": room.room_type},
        source="live",
    )
    db.commit()
    db.refresh(room)
    return {"id": str(room.id), "code": room.code, "name": room.name, "status": room.status}


class RoomConfigUpdateRequest(BaseModel):
    status: str | None = None
    room_type: str | None = None
    floor: str | None = None
    washroom_type: str | None = None
    shared_washroom_id: str | None = None
    supported_procedures: list[str] | None = None
    open_time: str | None = None
    close_time: str | None = None
    cleaning_buffer_minutes: int | None = None
    equipment_tags: list[str] | None = None


@router.put("/rooms/{room_id}", summary="Configure room capabilities, operating hours & status")
def update_room_config(
    room_id: uuid.UUID,
    payload: RoomConfigUpdateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("room:manage", "schedule:edit")),
) -> dict[str, Any]:
    user, device, _ = auth
    room = db.scalars(select(Resource).where(Resource.id == room_id, Resource.type == "ROOM")).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    if payload.status is not None:
        room.status = payload.status
    if payload.room_type is not None:
        room.room_type = payload.room_type
    if payload.floor is not None:
        room.floor = payload.floor
    if payload.washroom_type is not None:
        room.washroom_type = payload.washroom_type
    if payload.shared_washroom_id is not None:
        room.shared_washroom_id = _resolve_shared_washroom_uuid(
            db, payload.shared_washroom_id, user.user_id, device.id
        )
    if payload.supported_procedures is not None:
        room.supported_procedures = payload.supported_procedures
    if payload.open_time is not None:
        room.open_time = datetime.datetime.strptime(payload.open_time, "%H:%M").time()
    if payload.close_time is not None:
        room.close_time = datetime.datetime.strptime(payload.close_time, "%H:%M").time()
    if payload.cleaning_buffer_minutes is not None:
        room.cleaning_buffer_minutes = max(0, payload.cleaning_buffer_minutes)
    if payload.equipment_tags is not None:
        room.equipment_tags = payload.equipment_tags
    room.updated_by = user.user_id
    sync_log_event(
        session=db,
        entity_type="resource",
        entity_id=room.code,
        action="ROOM_CONFIG_UPDATED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"status": room.status, "supported_procedures": room.supported_procedures},
        source="live",
    )
    db.commit()
    return {"id": str(room.id), "code": room.code, "status": room.status}


class RoomMaintenanceCreateRequest(BaseModel):
    start_at: datetime.datetime
    end_at: datetime.datetime
    reason: str = Field(..., min_length=3)


@router.post("/rooms/{room_id}/maintenance", summary="Block room maintenance window")
def create_room_maintenance(
    room_id: uuid.UUID,
    payload: RoomMaintenanceCreateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("room:manage", "schedule:edit")),
) -> dict[str, Any]:
    user, device, _ = auth
    room = db.scalars(select(Resource).where(Resource.id == room_id, Resource.type == "ROOM")).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    if payload.end_at <= payload.start_at:
        raise HTTPException(status_code=400, detail="Maintenance end time must be after start time.")
    maint = RoomMaintenance(
        room_id=room_id,
        start_at=payload.start_at,
        end_at=payload.end_at,
        reason=payload.reason.strip(),
        status="SCHEDULED",
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(maint)
    db.commit()
    db.refresh(maint)
    return {"id": str(maint.id), "room_code": room.code, "status": maint.status}


@router.post("/rooms/maintenance/{maint_id}/cancel", summary="Cancel room maintenance window")
def cancel_room_maintenance(
    maint_id: uuid.UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("room:manage", "schedule:edit")),
) -> dict[str, Any]:
    user, _, _ = auth
    maint = db.get(RoomMaintenance, maint_id)
    if not maint:
        raise HTTPException(status_code=404, detail="Maintenance record not found.")
    maint.status = "CANCELLED"
    maint.updated_by = user.user_id
    db.commit()
    return {"id": str(maint.id), "status": maint.status}


@router.get("/rooms/calendar", summary="Daily or weekly room calendar showing sessions, buffers, and maintenance")
def get_room_calendar(
    start_date: datetime.date | None = None,
    days: int = Query(7, ge=1, le=14),
    room_id: uuid.UUID | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    base_date = start_date or datetime.date.today()
    end_date = base_date + datetime.timedelta(days=days - 1)

    room_q = select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None)).order_by(Resource.code)
    if room_id:
        room_q = room_q.where(Resource.id == room_id)
    rooms = db.scalars(room_q).all()
    room_ids = [r.id for r in rooms]

    sess_q = (
        select(SchedSession)
        .where(
            SchedSession.session_date >= base_date,
            SchedSession.session_date <= end_date,
            SchedSession.status != "CANCELLED",
            SchedSession.voided_at.is_(None),
        )
        .order_by(SchedSession.session_date, SchedSession.start_time)
    )
    if room_id:
        sess_q = sess_q.where(SchedSession.room_id == room_id)
    sessions = db.scalars(sess_q).all()

    uhids = list({s.course.patient_uhid for s in sessions if s.course})
    pats = {p.uhid: p.name_original for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()} if uhids else {}
    procs = {pr.code: pr.name_en for pr in db.scalars(select(Procedure)).all()}

    maint_start = datetime.datetime.combine(base_date, datetime.time(0, 0), tzinfo=datetime.timezone.utc)
    maint_end = datetime.datetime.combine(end_date, datetime.time(23, 59), tzinfo=datetime.timezone.utc)
    maints = db.scalars(
        select(RoomMaintenance).where(
            RoomMaintenance.room_id.in_(room_ids) if room_ids else False,
            RoomMaintenance.status.in_(["SCHEDULED", "ACTIVE"]),
            RoomMaintenance.start_at <= maint_end,
            RoomMaintenance.end_at >= maint_start,
            RoomMaintenance.voided_at.is_(None),
        )
    ).all() if room_ids else []

    return {
        "start_date": base_date.isoformat(),
        "end_date": end_date.isoformat(),
        "rooms": [
            {
                "id": str(r.id),
                "code": r.code,
                "name": r.name,
                "room_type": r.room_type,
                "status": r.status,
                "washroom_type": r.washroom_type,
                "supported_procedures": r.supported_procedures or [],
            }
            for r in rooms
        ],
        "sessions": [
            {
                "id": str(s.id),
                "session_id": s.session_id,
                "room_id": str(s.room_id),
                "room_code": s.room.code if s.room else "",
                "room_name": s.room.name if s.room else "",
                "therapist_id": str(s.therapist_id),
                "therapist_name": s.therapist.name if s.therapist else "",
                "patient_uhid": s.course.patient_uhid if s.course else "",
                "patient_name": pats.get(s.course.patient_uhid, "") if s.course else "",
                "procedure_code": s.course.procedure_code if s.course else "",
                "procedure_name": procs.get(s.course.procedure_code, s.course.procedure_code) if s.course else "",
                "sitting_number": s.sitting_number,
                "session_date": s.session_date.isoformat(),
                "start_time": s.start_time.strftime("%H:%M"),
                "end_time": s.end_time.strftime("%H:%M"),
                "status": s.status,
            }
            for s in sessions
        ],
        "maintenance": [
            {
                "id": str(m.id),
                "room_id": str(m.room_id),
                "start_at": m.start_at.isoformat(),
                "end_at": m.end_at.isoformat(),
                "reason": m.reason,
                "status": m.status,
            }
            for m in maints
        ],
    }


@router.get("/therapists", summary="List therapist profiles with shifts, qualifications, leave & workload")
def list_therapists(
    target_date: datetime.date | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[dict[str, Any]]:
    t_date = target_date or datetime.date.today()
    therapists = db.scalars(
        select(Resource).where(Resource.type == "THERAPIST", Resource.voided_at.is_(None)).order_by(Resource.code)
    ).all()
    profiles = {tp.resource_id: tp for tp in db.scalars(select(TherapistProfile)).all()}
    sessions = db.scalars(
        select(SchedSession).where(
            SchedSession.session_date == t_date,
            SchedSession.status.notin_(["CANCELLED", "MISSED"]),
            SchedSession.voided_at.is_(None),
        )
    ).all()
    counts: dict[uuid.UUID, int] = {}
    for s in sessions:
        counts[s.therapist_id] = counts.get(s.therapist_id, 0) + 1

    out: list[dict[str, Any]] = []
    for r in therapists:
        p = profiles.get(r.id)
        out.append({
            "resource_id": str(r.id),
            "code": r.code,
            "name": r.name,
            "status": r.status,
            "user_id": p.user_id if p else None,
            "gender": p.gender if p else "OTHER",
            "qualifications": p.qualifications if p else [],
            "shift_start": p.shift_start.strftime("%H:%M") if p else "08:00",
            "shift_end": p.shift_end.strftime("%H:%M") if p else "17:00",
            "max_sessions_per_day": getattr(p, "max_sessions_per_day", 4) if p else 4,
            "is_on_leave": getattr(p, "is_on_leave", False) if p else False,
            "leave_until": p.leave_until.isoformat() if (p and getattr(p, "leave_until", None)) else None,
            "sessions_on_date": counts.get(r.id, 0),
        })
    return out


class TherapistUpdateRequest(BaseModel):
    qualifications: list[str] | None = None
    shift_start: str | None = None
    shift_end: str | None = None
    max_sessions_per_day: int | None = None
    is_on_leave: bool | None = None
    leave_until: datetime.date | None = None


@router.put("/therapists/{resource_id}", summary="Update therapist qualifications, shift, leave & workload limit")
def update_therapist_profile(
    resource_id: uuid.UUID,
    payload: TherapistUpdateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("roster:manage", "schedule:edit")),
) -> dict[str, Any]:
    user, _, _ = auth
    prof = db.scalars(select(TherapistProfile).where(TherapistProfile.resource_id == resource_id)).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Therapist profile not found.")
    if payload.qualifications is not None:
        prof.qualifications = payload.qualifications
    if payload.shift_start is not None:
        prof.shift_start = datetime.datetime.strptime(payload.shift_start, "%H:%M").time()
    if payload.shift_end is not None:
        prof.shift_end = datetime.datetime.strptime(payload.shift_end, "%H:%M").time()
    if payload.max_sessions_per_day is not None:
        prof.max_sessions_per_day = max(1, payload.max_sessions_per_day)
    if payload.is_on_leave is not None:
        prof.is_on_leave = payload.is_on_leave
    if payload.leave_until is not None or payload.is_on_leave is False:
        prof.leave_until = payload.leave_until if payload.is_on_leave is not False else None
    prof.updated_by = user.user_id
    db.commit()
    return {"resource_id": str(resource_id), "is_on_leave": prof.is_on_leave}


class PatientAvailabilityUpsert(BaseModel):
    course_id: uuid.UUID | None = None
    available_days: list[str] = Field(default_factory=lambda: ["MON", "TUE", "WED", "THU", "FRI", "SAT"])
    preferred_start_time: str = "08:00"
    preferred_end_time: str = "16:30"
    blocked_dates: list[str] = Field(default_factory=list)
    notes: str | None = None


@router.get("/patients/{uhid}/availability", summary="Get patient Panchakarma availability constraints")
def get_patient_availability(
    uhid: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any] | None:
    avail = db.scalars(
        select(PatientAvailability)
        .where(PatientAvailability.patient_uhid == uhid, PatientAvailability.voided_at.is_(None))
        .order_by(PatientAvailability.created_at.desc())
    ).first()
    if not avail:
        return None
    return {
        "id": str(avail.id),
        "patient_uhid": avail.patient_uhid,
        "available_days": avail.available_days,
        "preferred_start_time": avail.preferred_start_time.strftime("%H:%M"),
        "preferred_end_time": avail.preferred_end_time.strftime("%H:%M"),
        "blocked_dates": avail.blocked_dates,
        "notes": avail.notes,
        "submitted_via": avail.submitted_via,
    }


@router.put("/patients/{uhid}/availability", summary="Save patient Panchakarma availability preferences & sync courses")
def upsert_patient_availability(
    uhid: str,
    payload: PatientAvailabilityUpsert,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("availability:manage", "schedule:edit", "plan:create")),
) -> dict[str, Any]:
    user, device, _ = auth
    clean_days = [d.upper().strip() for d in (payload.available_days or []) if d and d.strip()]
    if not clean_days:
        raise HTTPException(status_code=400, detail="Select at least one available day.")
    st = datetime.datetime.strptime(payload.preferred_start_time, "%H:%M").time()
    et = datetime.datetime.strptime(payload.preferred_end_time, "%H:%M").time()
    if st >= et:
        raise HTTPException(status_code=400, detail="Preferred Start time must be earlier than Preferred End time.")
    clean_blocked = sorted({datetime.date.fromisoformat(x.strip()).isoformat() for x in (payload.blocked_dates or []) if x and x.strip()})

    avail = get_active_patient_availability(db, uhid)
    if not avail:
        avail = PatientAvailability(
            patient_uhid=uhid,
            course_id=payload.course_id,
            available_days=clean_days,
            preferred_start_time=st,
            preferred_end_time=et,
            blocked_dates=clean_blocked,
            notes=payload.notes,
            submitted_via="STAFF",
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(avail)
    else:
        avail.available_days = clean_days
        avail.preferred_start_time = st
        avail.preferred_end_time = et
        avail.blocked_dates = clean_blocked
        avail.notes = payload.notes
        avail.updated_by = user.user_id
    db.flush()
    impact = sync_patient_availability_impact(
        db=db,
        patient_uhid=uhid,
        avail=avail,
        actor_id=user.user_id,
        device_id=device.id,
        notify_patient=True,
        notify_supervisor=True,
    )
    return {"patient_uhid": uhid, "status": "SAVED", **impact}


@router.get("/reschedule-requests", summary="List Panchakarma session reschedule requests for Supervisor review")
def list_reschedule_requests(
    status_filter: str | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> list[dict[str, Any]]:
    q = select(RescheduleRequest).where(RescheduleRequest.voided_at.is_(None))
    if status_filter:
        q = q.where(RescheduleRequest.status == status_filter)
    reqs = db.scalars(q.order_by(RescheduleRequest.created_at.desc())).all()
    if not reqs:
        return []
    uhids = list({r.patient_uhid for r in reqs})
    pats = {p.uhid: p.name_original for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()}
    procs = {pr.code: pr.name_en for pr in db.scalars(select(Procedure)).all()}
    out: list[dict[str, Any]] = []
    for r in reqs:
        ses = db.get(SchedSession, r.session_id)
        course = db.get(Course, r.course_id)
        out.append({
            "id": str(r.id),
            "request_id": r.request_id,
            "session_id": str(r.session_id),
            "session_code": ses.session_id if ses else None,
            "sitting_number": ses.sitting_number if ses else None,
            "current_date": ses.session_date.isoformat() if ses else None,
            "current_time": ses.start_time.strftime("%H:%M") if ses else None,
            "room_id": str(ses.room_id) if ses else None,
            "therapist_id": str(ses.therapist_id) if ses else None,
            "procedure_name": procs.get(course.procedure_code, course.procedure_code) if course else "",
            "course_id": course.course_id if course else "",
            "patient_uhid": r.patient_uhid,
            "patient_name": pats.get(r.patient_uhid, r.patient_uhid),
            "requested_via": r.requested_via,
            "preferred_date": r.preferred_date.isoformat() if r.preferred_date else None,
            "preferred_window": r.preferred_window,
            "reason": r.reason,
            "status": r.status,
            "review_notes": r.review_notes,
            "created_at": r.created_at.isoformat(),
        })
    return out


class ReviewRescheduleRequest(BaseModel):
    action: str  # APPROVE or REJECT
    new_date: datetime.date | None = None
    new_start_time: str | None = None
    room_id: uuid.UUID | None = None
    therapist_id: uuid.UUID | None = None
    review_notes: str | None = None


@router.post("/reschedule-requests/{request_id}/review", summary="Approve or reject a reschedule request")
def review_reschedule_request(
    request_id: str,
    payload: ReviewRescheduleRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("reschedule:review", "schedule:edit")),
) -> dict[str, Any]:
    from backend.app.services.depth_scheduler_service import create_and_apply_change_set

    user, device, _ = auth
    req_row = db.scalars(
        select(RescheduleRequest).where(RescheduleRequest.request_id == request_id, RescheduleRequest.voided_at.is_(None))
    ).first()
    if not req_row:
        raise HTTPException(status_code=404, detail="Reschedule request not found.")
    if req_row.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Request is already {req_row.status}.")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    if payload.action.upper() == "REJECT":
        req_row.status = "REJECTED"
        req_row.reviewed_by = user.user_id
        req_row.reviewed_at = now_utc
        req_row.review_notes = payload.review_notes
        req_row.updated_by = user.user_id
        db.commit()
        return {"request_id": req_row.request_id, "status": "REJECTED"}

    ses = db.get(SchedSession, req_row.session_id)
    if not ses:
        raise HTTPException(status_code=404, detail="Associated session not found.")
    new_date = payload.new_date or req_row.preferred_date or ses.session_date
    new_st = (
        datetime.datetime.strptime(payload.new_start_time, "%H:%M").time()
        if payload.new_start_time
        else ses.start_time
    )
    new_room = payload.room_id or ses.room_id
    new_ther = payload.therapist_id or ses.therapist_id
    checks, end_time = check_session_constraints(
        db=db,
        patient_uhid=req_row.patient_uhid,
        procedure_code=ses.course.procedure_code,
        session_date=new_date,
        start_time=new_st,
        room_id=new_room,
        therapist_id=new_ther,
        exclude_session_id=ses.id,
    )
    if not checks.all_passed:
        raise HTTPException(status_code=422, detail="; ".join(checks.reasons))

    create_and_apply_change_set(
        db=db,
        change_type="SUPERVISOR_MOVE",
        explanation=f"Approved reschedule {req_row.request_id}: {payload.review_notes or req_row.reason}",
        items_data=[{
            "session": ses,
            "new_date": new_date,
            "new_start_time": new_st,
            "new_end_time": end_time,
            "new_room_id": new_room,
            "new_therapist_id": new_ther,
            "explanation": payload.review_notes or req_row.reason,
        }],
        user_id=user.user_id,
        device_id=device.id,
    )
    req_row.status = "APPROVED"
    req_row.reviewed_by = user.user_id
    req_row.reviewed_at = now_utc
    req_row.review_notes = payload.review_notes
    req_row.updated_by = user.user_id
    create_patient_notification(
        db=db,
        uhid=req_row.patient_uhid,
        kind="RESCHEDULE_DECISION",
        title=f"Reschedule Approved · Sitting #{ses.sitting_number}",
        message=f"Sitting #{ses.sitting_number} moved to {new_date.isoformat()} at {new_st.strftime('%H:%M')}.",
        course_id=ses.course_id,
        session_id=ses.id,
        user_id=user.user_id,
        device_id=device.id,
    )
    open_rsch = db.scalars(
        select(StaffNotification).where(
            StaffNotification.session_id == ses.id,
            StaffNotification.kind == "RESCHEDULE_REQUESTED",
            StaffNotification.resolved_at.is_(None),
            StaffNotification.voided_at.is_(None),
        )
    ).all()
    for n in open_rsch:
        n.resolved_at = now_utc
        n.resolved_by = user.user_id
        n.is_read = True
    db.commit()
    return {"request_id": req_row.request_id, "status": "APPROVED", "new_date": new_date.isoformat(), "new_start_time": new_st.strftime("%H:%M")}


# ==============================================================================
# Live Supervisor / Staff Notifications & Cleaning Turnover Queue-Next Control
# ==============================================================================


@router.get("/notifications", summary="Run idempotent floor timer sweep & list Staff notifications")
def list_staff_notifications(
    role: str = Query("SUPERVISOR"),
    include_resolved: bool = Query(False),
    limit: int = Query(40, ge=1, le=100),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    evaluate_floor_lifecycle_notifications(db)
    role_u = role.strip().upper()
    stmt = select(StaffNotification).where(
        StaffNotification.target_role.in_([role_u, "ALL_PANCHAKARMA"]),
        StaffNotification.voided_at.is_(None),
    )
    if not include_resolved:
        stmt = stmt.where(StaffNotification.resolved_at.is_(None))
    rows = db.scalars(stmt.order_by(StaffNotification.created_at.desc()).limit(limit)).all()

    course_ids = list({r.course_id for r in rows if r.course_id})
    room_ids = list({r.room_id for r in rows if r.room_id})
    courses_map = (
        {c.id: c.course_id for c in db.scalars(select(Course).where(Course.id.in_(course_ids))).all()}
        if course_ids
        else {}
    )
    rooms_map = (
        {rm.id: rm.name for rm in db.scalars(select(Resource).where(Resource.id.in_(room_ids))).all()}
        if room_ids
        else {}
    )

    items = [
        StaffNotificationItem(
            id=r.id,
            target_role=r.target_role,
            kind=r.kind,
            priority=r.priority,
            title=r.title,
            message=r.message,
            patient_uhid=r.patient_uhid,
            course_code=courses_map.get(r.course_id) if r.course_id else r.action_payload.get("course_id"),
            room_id=r.room_id,
            room_name=rooms_map.get(r.room_id) if r.room_id else None,
            session_id=r.session_id,
            next_session_id=r.next_session_id,
            action_type=r.action_type,
            action_payload=r.action_payload or {},
            is_read=r.is_read,
            resolved_at=r.resolved_at,
            created_at=r.created_at,
        ).model_dump(mode="json")
        for r in rows
    ]
    unread_count = sum(1 for r in rows if not r.is_read)
    open_count = sum(1 for r in rows if r.resolved_at is None)
    return {
        "unread_count": unread_count,
        "open_count": open_count,
        "notifications": items,
    }


@router.post("/notifications/{notification_id}/read", summary="Mark staff notification as read")
def mark_staff_notification_read(
    notification_id: uuid.UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    notif = db.get(StaffNotification, notification_id)
    if not notif or notif.voided_at is not None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    notif.read_at = notif.read_at or datetime.datetime.now(datetime.timezone.utc)
    db.commit()
    return {"id": str(notif.id), "is_read": True}


@router.post("/notifications/{notification_id}/resolve", summary="Resolve / dismiss a supervisor notification")
def resolve_staff_notification(
    notification_id: uuid.UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    user, _, _ = auth
    notif = db.get(StaffNotification, notification_id)
    if not notif or notif.voided_at is not None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    notif.is_read = True
    notif.read_at = notif.read_at or now_utc
    notif.resolved_at = now_utc
    notif.resolved_by = user.user_id
    db.commit()
    return {"id": str(notif.id), "resolved": True}


@router.post("/notifications/read-all", summary="Mark all unread supervisor notifications read")
def mark_all_staff_notifications_read(
    role: str = Query("SUPERVISOR"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view")),
) -> dict[str, Any]:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    rows = db.scalars(
        select(StaffNotification).where(
            StaffNotification.target_role.in_([role.upper(), "ALL_PANCHAKARMA"]),
            StaffNotification.is_read.is_(False),
            StaffNotification.voided_at.is_(None),
        )
    ).all()
    for r in rows:
        r.is_read = True
        r.read_at = now_utc
    db.commit()
    return {"marked_read": len(rows)}


@router.post("/rooms/{room_id}/queue-next", summary="Finalize room cleaning and queue the next available patient into the suite")
def queue_next_patient_endpoint(
    room_id: uuid.UUID,
    payload: QueueNextPatientRequest | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:view", "session:tap")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    user, device, _ = auth
    req = payload or QueueNextPatientRequest()
    return queue_next_patient_for_room(
        db=db,
        room_id=room_id,
        completed_session_id=req.completed_session_id,
        next_session_id=req.next_session_id,
        notes=req.notes,
        user_id=user.user_id,
        device_id=device.id if device else x_device_id,
    )
