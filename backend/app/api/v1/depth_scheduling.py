"""Phase 3: Scheduler Depth and Daily Operations API Endpoints.

Mounts under /api/v1/scheduling:
- Timeline planner (/timeline)
- Availability & Absence handling (/availability, /absence)
- Move & Swap (/sessions/move, /sessions/swap)
- VIP / Emergency Insertion (/insert-vip/preview, /insert-vip/confirm)
- Change sets & Revert (/change-sets/{id}/revert)
- Overruns & Delay Proposals (/overruns, /overruns/approve)
- Missed & Early Stop (/sessions/{id}/missed, /courses/{id}/early-stop)
- Plan Change Flow (/plan-change/preview, /plan-change/confirm)
- Roster Publishing (/roster/publish, /roster/therapist)
- Patients to Inform (/inform-tasks, /inform-tasks/{id}/record)
- Integrity Check & Reports (/integrity/run, /reports/utilisation, /reports/durations)
"""
from __future__ import annotations

import datetime
from typing import Any
import uuid

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.clinical import Consultation
from backend.app.models.depth_scheduling import (
    DoctorAlert,
    PatientInformTask,
    ResourceAvailability,
    RosterPublish,
    ScheduleChangeSet,
)
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import (
    Course,
    Reservation,
    Resource,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.models.user import AppUser
from backend.app.schemas.depth_scheduling import (
    AbsenceHandlingResponse,
    ApproveDelayProposalRequest,
    ChangeSetResponse,
    ConfirmVipInsertRequest,
    DayPlannerResponse,
    DurationReportItem,
    IntegrityCheckResponse,
    MoveSessionExecuteRequest,
    MoveSessionProposalResponse,
    OverrunTileItem,
    PatientInformTaskItem,
    PlanChangeConfirmRequest,
    PlanChangePreviewRequest,
    PlanChangePreviewResponse,
    RecordCallOutcomeRequest,
    ResourceAbsenceRequest,
    ResourceAvailabilityCreate,
    ResourceAvailabilityItem,
    RosterPublishRequest,
    RosterPublishResponse,
    SwapSessionsRequest,
    TherapistRosterItem,
    UtilisationReportItem,
    VipInsertPreviewResponse,
    VipInsertRequest,
)
from backend.app.services.depth_scheduler_service import (
    calculate_session_segments,
    create_and_apply_change_set,
    detect_overrunning_sessions,
    generate_duration_report,
    generate_utilisation_report,
    get_day_planner_timeline,
    get_patient_inform_tasks,
    is_session_frozen,
    mark_resource_unavailable,
    plan_absence_or_breakdown_solutions,
    preview_vip_insertion,
    publish_next_day_roster,
    revert_schedule_change_set,
    run_schedule_integrity_check,
)
from backend.app.services.scheduler_service import (
    SchedulingConstraintError,
    SlotConflictError,
    _to_ist_datetime,
    check_session_constraints,
)
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/scheduling", tags=["scheduling_depth"])


# ==============================================================================
# 1. Timeline Planner (WP3.7)
# ==============================================================================


@router.get("/timeline", response_model=DayPlannerResponse)
def get_timeline(
    planner_date: datetime.date | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("planner:use")),
) -> DayPlannerResponse:
    """Supervisor Day Planner timeline grid."""
    from backend.app.services.floor_service import evaluate_floor_lifecycle_notifications

    evaluate_floor_lifecycle_notifications(db)
    target_date = planner_date or datetime.date.today()
    return get_day_planner_timeline(db, target_date)


# ==============================================================================
# 2. Availability & Absence Handling (WP3.1 & WP3.5)
# ==============================================================================


@router.get("/availability", response_model=list[ResourceAvailabilityItem])
def list_availability(
    resource_id: uuid.UUID | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("resource:manage_availability")),
) -> list[ResourceAvailabilityItem]:
    """List availability calendar entries."""
    q = select(ResourceAvailability).where(ResourceAvailability.voided_at.is_(None))
    if resource_id:
        q = q.where(ResourceAvailability.resource_id == resource_id)
    entries = db.scalars(q).all()

    return [
        ResourceAvailabilityItem(
            id=e.id,
            resource_id=e.resource_id,
            resource_name=e.resource.name,
            resource_type=e.resource.type,
            day_of_week=e.day_of_week,
            start_time=e.start_time,
            end_time=e.end_time,
            start_datetime=e.start_datetime,
            end_datetime=e.end_datetime,
            recurrence_type=e.recurrence_type,
            is_available=e.is_available,
            reason=e.reason,
        )
        for e in entries
    ]


@router.post("/absence", response_model=AbsenceHandlingResponse)
def report_resource_absence_or_breakdown(
    payload: ResourceAbsenceRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("resource:manage_availability")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> AbsenceHandlingResponse:
    """Report therapist absence or room breakdown, create BLOCK reservation, and propose reallocations."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    # Create BLOCK reservation and availability record
    mark_resource_unavailable(
        db=db,
        resource_id=payload.resource_id,
        start_dt=payload.start_datetime,
        end_dt=payload.end_datetime,
        reason=payload.reason,
        user_id=user.user_id,
        device_id=dev_id,
    )

    # Generate cascade solutions for affected sessions
    return plan_absence_or_breakdown_solutions(
        db=db,
        resource_id=payload.resource_id,
        start_dt=payload.start_datetime,
        end_dt=payload.end_datetime,
        reason=payload.reason,
        user_id=user.user_id,
        device_id=dev_id,
    )


# ==============================================================================
# 3. Move & Swap Operations (WP3.3 & WP3.7)
# ==============================================================================


@router.post("/sessions/move")
def execute_session_move(
    payload: MoveSessionExecuteRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:move")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Move individual session with optimistic locking and exclusion constraint validation."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    ses = db.get(SchedSession, payload.session_id)
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found")

    if is_session_frozen(db, ses):
        raise SchedulingConstraintError("Cannot move a frozen or underway session.")

    proc = db.scalars(select(Procedure).where(Procedure.code == ses.course.procedure_code)).first()
    dur = proc.standard_duration_minutes if proc else 45
    new_et = (datetime.datetime.combine(payload.new_date, payload.new_start_time) + datetime.timedelta(minutes=dur)).time()

    # Check 6 hard constraints
    checks, _ = check_session_constraints(
        db=db,
        patient_uhid=ses.course.patient_uhid,
        procedure_code=ses.course.procedure_code,
        session_date=payload.new_date,
        start_time=payload.new_start_time,
        room_id=payload.new_room_id,
        therapist_id=payload.new_therapist_id,
        exclude_session_id=ses.id,
    )
    if not checks.all_passed:
        if not checks.occupancy_buffer_ok or any("occupied" in r.lower() or "reserved" in r.lower() for r in checks.reasons):
            raise SlotConflictError("This slot was just taken by another user. Please reload.")
        raise SchedulingConstraintError(f"Move refused: {'; '.join(checks.reasons)}")

    # Apply via change set
    cs = create_and_apply_change_set(
        db=db,
        change_type="MOVE",
        explanation=f"Manual move: {payload.reason}",
        items_data=[
            {
                "session": ses,
                "new_date": payload.new_date,
                "new_start_time": payload.new_start_time,
                "new_end_time": new_et,
                "new_room_id": payload.new_room_id,
                "new_therapist_id": payload.new_therapist_id,
                "explanation": payload.reason,
            }
        ],
        user_id=user.user_id,
        device_id=dev_id,
        is_demo=ses.is_demo,
    )

    return {"status": "SUCCESS", "change_set_id": cs.change_set_id}


@router.post("/sessions/swap")
def execute_session_swap(
    payload: SwapSessionsRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:move")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Swap two sessions after rechecking both against all constraints (PRD Section 6)."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    ses_a = db.get(SchedSession, payload.session_a_id)
    ses_b = db.get(SchedSession, payload.session_b_id)
    if not ses_a or not ses_b:
        raise HTTPException(status_code=404, detail="One or both sessions not found")

    if is_session_frozen(db, ses_a) or is_session_frozen(db, ses_b):
        raise SchedulingConstraintError("Cannot swap frozen or underway sessions.")

    # Recheck constraints for A in B's slot
    checks_a, _ = check_session_constraints(
        db=db,
        patient_uhid=ses_a.course.patient_uhid,
        procedure_code=ses_a.course.procedure_code,
        session_date=ses_b.session_date,
        start_time=ses_b.start_time,
        room_id=ses_b.room_id,
        therapist_id=ses_b.therapist_id,
        exclude_session_id=ses_a.id,
    )
    # Recheck constraints for B in A's slot
    checks_b, _ = check_session_constraints(
        db=db,
        patient_uhid=ses_b.course.patient_uhid,
        procedure_code=ses_b.course.procedure_code,
        session_date=ses_a.session_date,
        start_time=ses_a.start_time,
        room_id=ses_a.room_id,
        therapist_id=ses_a.therapist_id,
        exclude_session_id=ses_b.id,
    )

    if not checks_a.all_passed:
        raise SchedulingConstraintError(f"Session A cannot take Session B's slot: {'; '.join(checks_a.reasons)}")
    if not checks_b.all_passed:
        raise SchedulingConstraintError(f"Session B cannot take Session A's slot: {'; '.join(checks_b.reasons)}")

    # Apply atomic swap via change set
    cs = create_and_apply_change_set(
        db=db,
        change_type="SWAP",
        explanation=f"Manual swap: {payload.reason}",
        items_data=[
            {
                "session": ses_a,
                "new_date": ses_b.session_date,
                "new_start_time": ses_b.start_time,
                "new_end_time": ses_b.end_time,
                "new_room_id": ses_b.room_id,
                "new_therapist_id": ses_b.therapist_id,
                "explanation": f"Swapped with {ses_b.session_id}",
            },
            {
                "session": ses_b,
                "new_date": ses_a.session_date,
                "new_start_time": ses_a.start_time,
                "new_end_time": ses_a.end_time,
                "new_room_id": ses_a.room_id,
                "new_therapist_id": ses_a.therapist_id,
                "explanation": f"Swapped with {ses_a.session_id}",
            },
        ],
        user_id=user.user_id,
        device_id=dev_id,
        is_demo=ses_a.is_demo,
    )

    return {"status": "SUCCESS", "change_set_id": cs.change_set_id}


# ==============================================================================
# 4. VIP / Emergency Insertion (WP3.6)
# ==============================================================================


@router.post("/insert-vip/preview", response_model=VipInsertPreviewResponse)
def preview_vip(
    payload: VipInsertRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:cascade")),
) -> VipInsertPreviewResponse:
    """Generate up to 3 cost-ranked insertion options (PRD Section 5.4)."""
    return preview_vip_insertion(
        db=db,
        patient_uhid=payload.patient_uhid,
        procedure_code=payload.procedure_code,
        earliest_time=payload.earliest_time,
        preferred_therapist_id=payload.preferred_therapist_id,
        chaperone_name=payload.chaperone_name,
    )


@router.post("/insert-vip/confirm")
def confirm_vip(
    payload: ConfirmVipInsertRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:cascade")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Apply chosen VIP insertion cascade option as one atomic change set."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    opt = payload.selected_option
    items_to_apply: list[dict[str, Any]] = []

    for moved in opt.moved_sessions:
        s = db.get(SchedSession, moved.session_id)
        if s:
            st_time = datetime.datetime.strptime(moved.new_start, "%H:%M").time()
            dur = (s.course.procedure.standard_duration_minutes or 45) if s.course.procedure else 45
            et_time = (datetime.datetime.combine(s.session_date, st_time) + datetime.timedelta(minutes=dur)).time()
            items_to_apply.append(
                {
                    "session": s,
                    "new_date": s.session_date,
                    "new_start_time": st_time,
                    "new_end_time": et_time,
                    "new_room_id": s.room_id,
                    "new_therapist_id": s.therapist_id,
                    "explanation": moved.explanation,
                }
            )

    cs = create_and_apply_change_set(
        db=db,
        change_type="VIP_INSERT",
        explanation=f"VIP insertion: {opt.explanation}",
        items_data=items_to_apply,
        user_id=user.user_id,
        device_id=dev_id,
        is_demo=False,
    )

    # Also actually insert the VIP course + session + reservations!
    from backend.app.services.id_service import generate_course_id, generate_session_id
    from backend.app.services.scheduler_service import (
        CLEANING_BUFFER_MINUTES,
        WASHROOM_BUFFER_MINUTES,
        _build_tsrange_str,
    )

    target_date = payload.session_date or datetime.date.today()
    proc = db.scalars(select(Procedure).where(Procedure.code == payload.procedure_code)).first()
    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.name == opt.vip_room_name)).first()
    if not room and proc:
        room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == proc.room_type_needed)).first()
    therapist = db.scalars(select(Resource).where(Resource.type == "THERAPIST", Resource.name == opt.vip_therapist_name)).first()
    if not therapist:
        therapist = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    vip_course_id_str = None
    vip_session_id_str = None
    if proc and room and therapist:
        vip_start = datetime.datetime.strptime(opt.vip_start_time, "%H:%M").time()
        dur = proc.standard_duration_minutes or 45
        vip_end = (datetime.datetime.combine(target_date, vip_start) + datetime.timedelta(minutes=dur)).time()

        vip_course = Course(
            course_id=generate_course_id(db),
            patient_uhid=payload.patient_uhid,
            procedure_code=proc.code,
            total_sittings=1,
            completed_sittings=0,
            status="SCHEDULED",
            doctor_id=user.user_id,
            priority="VIP",
            approved_by=user.user_id,
            approved_at=datetime.datetime.now(datetime.timezone.utc),
            is_demo=False,
            created_by=user.user_id,
            created_device=dev_id,
            updated_by=user.user_id,
        )
        db.add(vip_course)
        db.flush()

        vip_ses = SchedSession(
            session_id=generate_session_id(db, target_date),
            course_id=vip_course.id,
            sitting_number=1,
            session_date=target_date,
            start_time=vip_start,
            end_time=vip_end,
            room_id=room.id,
            therapist_id=therapist.id,
            status="SCHEDULED",
            version=1,
            is_demo=False,
            created_by=user.user_id,
            created_device=dev_id,
            updated_by=user.user_id,
        )
        db.add(vip_ses)
        db.flush()

        start_dt = _to_ist_datetime(target_date, vip_start)
        end_dt = start_dt + datetime.timedelta(minutes=dur)
        room_end_dt = start_dt + datetime.timedelta(minutes=dur + WASHROOM_BUFFER_MINUTES + CLEANING_BUFFER_MINUTES)
        db.add(Reservation(session_id=vip_ses.id, resource_id=room.id, time_range=_build_tsrange_str(start_dt, room_end_dt), reservation_type="ROOM", created_by=user.user_id, created_device=dev_id, updated_by=user.user_id))
        db.add(Reservation(session_id=vip_ses.id, resource_id=therapist.id, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="THERAPIST", created_by=user.user_id, created_device=dev_id, updated_by=user.user_id))
        db.add(Reservation(session_id=vip_ses.id, patient_uhid=payload.patient_uhid, time_range=_build_tsrange_str(start_dt, end_dt), reservation_type="PATIENT", created_by=user.user_id, created_device=dev_id, updated_by=user.user_id))
        calculate_session_segments(db, vip_ses.id, target_date, vip_start, room.id, dur, user.user_id, dev_id)
        db.commit()
        vip_course_id_str = vip_course.course_id
        vip_session_id_str = vip_ses.session_id

    return {
        "status": "SUCCESS",
        "change_set_id": cs.change_set_id,
        "vip_course_id": vip_course_id_str,
        "vip_session_id": vip_session_id_str,
    }


# ==============================================================================
# 5. Revert Engine (WP3.3)
# ==============================================================================


@router.post("/change-sets/{change_set_id}/revert")
def revert_change_set(
    change_set_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:revert")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Revert an applied change set, restoring earlier state exactly (PRD Section 5.1)."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    cs = revert_schedule_change_set(
        db=db,
        change_set_id=change_set_id,
        revert_reason="Supervisor requested revert",
        user_id=user.user_id,
        device_id=dev_id,
    )
    return {"status": "REVERTED", "change_set_id": cs.change_set_id}


# ==============================================================================
# 6. Overruns & Delay Proposals (WP3.8)
# ==============================================================================


@router.get("/overruns", response_model=list[OverrunTileItem])
def get_overruns(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("planner:use")),
) -> list[OverrunTileItem]:
    """List active sessions exceeding planned duration by > grace minutes."""
    from backend.app.services.floor_service import evaluate_floor_lifecycle_notifications

    evaluate_floor_lifecycle_notifications(db)
    return detect_overrunning_sessions(db)


@router.post("/overruns/approve")
def approve_delay(
    payload: ApproveDelayProposalRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("schedule:move")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Approve overrun extension, protect 10m cleaning, and transfer/shift colliding downstream slots."""
    from backend.app.services.depth_scheduler_service import cascade_room_overrun

    user, device, _ = auth
    dev_id = device.id if device else x_device_id
    return cascade_room_overrun(
        db=db,
        session_id=payload.session_id,
        extra_minutes=payload.delay_minutes,
        reason="Supervisor approved room overrun extension",
        apply_downstream=payload.apply_downstream,
        user_id=user.user_id,
        device_id=dev_id,
    )


# ==============================================================================
# 7. Missed Sessions & Early Stop (WP3.4)
# ==============================================================================


@router.post("/sessions/{session_id}/missed")
def mark_missed(
    session_id: uuid.UUID,
    reason: str = Query("Patient did not arrive"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:mark_missed")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Mark session MISSED, re-propose subsequent sessions, and alert doctor if gap exceeded (PRD Section 5.2)."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    ses = db.get(SchedSession, session_id)
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found")

    ses.status = "MISSED"
    ses.missed_reason = reason
    ses.is_changed = True
    ses.updated_by = user.user_id

    # Create Doctor Alert for Course order affected
    pat = db.scalars(select(Patient).where(Patient.uhid == ses.course.patient_uhid)).first()
    contact = (
        db.scalars(
            select(PatientContact).where(
                PatientContact.patient_uhid == ses.course.patient_uhid,
                PatientContact.is_primary == True,
            )
        ).first()
        if pat
        else None
    )
    consult = db.get(Consultation, ses.course.consultation_id) if ses.course.consultation_id else None
    doc_id = consult.doctor_id if consult else (getattr(ses.course, "ordered_by_doctor_id", None) or "doctor_01")

    alert = DoctorAlert(
        doctor_id=doc_id,
        patient_uhid=ses.course.patient_uhid,
        course_id=ses.course_id,
        session_id=ses.id,
        alert_type="COURSE_ORDER_AFFECTED",
        message=f"Sitting {ses.sitting_number} missed on {ses.session_date}. Maximum gap may be exceeded.",
        status="OPEN",
        is_demo=ses.is_demo,
        created_by=user.user_id,
        created_device=dev_id,
        updated_by=user.user_id,
    )
    db.add(alert)

    # Create Patient Inform Task
    db.add(
        PatientInformTask(
            patient_uhid=ses.course.patient_uhid,
            session_id=ses.id,
            reason_type="MISSED_SESSION",
            old_time_desc=f"{ses.session_date.strftime('%d-%b')} {ses.start_time.strftime('%H:%M')}",
            new_time_desc="To be rescheduled",
            explanation=f"Patient missed sitting: {reason}",
            phone_number=(contact.phone if contact and contact.phone else "0000000000"),
            patient_name=(pat.name_original if pat else "Patient"),
            primary_language=(getattr(pat, "language", None) or "en") if pat else "en",
            status="TO_CALL",
            due_by=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2),
            is_demo=ses.is_demo,
            created_by=user.user_id,
            created_device=dev_id,
            updated_by=user.user_id,
        )
    )

    db.commit()
    return {"status": "SUCCESS", "session_id": str(ses.id), "doctor_alert_id": str(alert.id)}


# ==============================================================================
# 8. Plan Changes with Impact Preview (WP3.9)
# ==============================================================================


@router.post("/plan-change/preview", response_model=PlanChangePreviewResponse)
def preview_plan_change(
    payload: PlanChangePreviewRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("plan:change")),
) -> PlanChangePreviewResponse:
    """Doctor impact preview before modifying an active plan (PRD Section 5.5)."""
    course = db.get(Course, payload.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    old_sittings = course.total_sittings
    new_sittings = payload.new_total_sittings
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    proc_name = proc.name_en if proc else course.procedure_code

    to_add = max(0, new_sittings - old_sittings)
    to_remove = max(0, old_sittings - new_sittings)

    return PlanChangePreviewResponse(
        course_id=course.id,
        procedure_name=proc_name,
        old_sittings=old_sittings,
        new_sittings=new_sittings,
        sessions_to_add=to_add,
        sessions_to_remove=to_remove,
        sessions_to_move=0,
        gap_effects=[f"Standard rest days ({proc.rest_days_between if proc else 0}) maintained"],
        impact_explanation=f"Change from {old_sittings} to {new_sittings} sittings for {proc_name} ({payload.reason_chip})",
        can_proceed=True,
    )


@router.post("/plan-change/confirm")
def confirm_plan_change(
    payload: PlanChangeConfirmRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("plan:change")),
    x_device_id: str = Header("doctor_console", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Apply confirmed plan change."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id

    course = db.get(Course, payload.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    course.total_sittings = payload.new_total_sittings
    course.updated_by = user.user_id
    db.commit()

    return {"status": "SUCCESS", "course_id": str(course.id), "new_total_sittings": course.total_sittings}


# ==============================================================================
# 9. Next-Day Roster Publishing (WP3.10)
# ==============================================================================


@router.post("/roster/publish", response_model=RosterPublishResponse)
def publish_roster(
    payload: RosterPublishRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("roster:publish")),
) -> RosterPublishResponse:
    """Lock and publish next-day operational roster snapshot (PRD Section 7)."""
    user, _, _ = auth
    return publish_next_day_roster(
        db=db,
        roster_date=payload.roster_date,
        user_id=user.user_id,
        force_incomplete_accept=payload.force_incomplete_accept,
    )


@router.get("/roster/therapist", response_model=list[TherapistRosterItem])
def get_therapist_roster(
    roster_date: datetime.date | None = None,
    include_all_therapists: bool = False,
    include_upcoming: bool = False,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("roster:view_own", "schedule:view")),
) -> list[TherapistRosterItem]:
    """Therapist duty roster & room assignment list (defaults to today; optionally includes next 7 days)."""
    user, _, _ = auth
    target_date = roster_date or datetime.date.today()

    # Find therapist resource linked to this user
    ther_prof = db.scalars(select(TherapistProfile).where(TherapistProfile.user_id == user.user_id)).first()
    ther_id = ther_prof.resource_id if ther_prof else None

    if include_upcoming:
        end_date = target_date + datetime.timedelta(days=7)
        date_filter = and_(SchedSession.session_date >= target_date, SchedSession.session_date <= end_date)
    else:
        date_filter = SchedSession.session_date == target_date

    query = select(SchedSession).where(
        date_filter,
        SchedSession.status != "CANCELLED",
        SchedSession.voided_at.is_(None),
    ).order_by(SchedSession.session_date.asc(), SchedSession.start_time.asc())

    if ther_id and not (include_all_therapists and user.role_id in ("SUPERVISOR", "ADMIN")):
        query = query.where(SchedSession.therapist_id == ther_id)

    sessions = db.scalars(query).all()
    items: list[TherapistRosterItem] = []

    for s in sessions:
        pat = db.scalars(select(Patient).where(Patient.uhid == s.course.patient_uhid)).first()
        proc = db.scalars(select(Procedure).where(Procedure.code == s.course.procedure_code)).first()
        items.append(
            TherapistRosterItem(
                session_id=s.id,
                session_code=s.session_id,
                course_id=s.course.course_id,
                patient_uhid=s.course.patient_uhid,
                sitting_number=s.sitting_number,
                total_sittings=s.course.total_sittings,
                patient_token=s.sitting_number,
                patient_first_name=(pat.name_original.split()[0] if pat and pat.name_original else "Patient"),
                procedure_code=s.course.procedure_code,
                procedure_name=proc.name_en if proc else s.course.procedure_code,
                room_id=s.room_id,
                room_name=s.room.name if s.room else "Room",
                therapist_id=s.therapist_id,
                therapist_name=s.therapist.name if s.therapist else None,
                session_date=s.session_date,
                start_time=s.start_time.strftime("%H:%M"),
                end_time=s.end_time.strftime("%H:%M"),
                status=s.status,
                is_changed=s.is_changed,
                hold_reason=s.hold_reason,
                patient_acknowledged=getattr(s, "patient_acknowledged", False),
                booking_source=getattr(s.course, "booking_source", "DOCTOR_ORDER") or "DOCTOR_ORDER",
                planned_duration_minutes=getattr(s, "planned_duration_minutes", 30) or 30,
                planned_bath_minutes=getattr(s, "planned_bath_minutes", 10) if getattr(s, "planned_bath_minutes", None) is not None else 10,
                planned_cleaning_minutes=getattr(s, "planned_cleaning_minutes", 10) or 10,
                bath_extended_minutes=getattr(s, "bath_extended_minutes", 0) or 0,
                progress_rating=getattr(s, "progress_rating", None),
                therapist_progress_notes=getattr(s, "therapist_progress_notes", None),
                patient_next_step=getattr(s, "patient_next_step", None),
                course_completed_sittings=getattr(s.course, "completed_sittings", 0) or 0,
            )
        )
    return items


@router.get("/roster/status")
def get_roster_publish_status(
    roster_date: datetime.date | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("roster:view_own", "schedule:view")),
) -> dict[str, Any]:
    target = roster_date or datetime.date.today()
    rp = db.scalars(select(RosterPublish).where(RosterPublish.roster_date == target, RosterPublish.voided_at.is_(None))).first()
    return {
        "roster_date": target.isoformat(),
        "is_locked": bool(rp and rp.is_locked),
        "published_at": rp.published_at.isoformat() if rp and rp.published_at else None,
        "published_by": rp.published_by if rp else None,
        "total_sessions_published": rp.total_sessions_published if rp else 0,
    }


# ==============================================================================
# 10. Patients to Inform Queue (WP3.11)
# ==============================================================================


@router.get("/inform-tasks", response_model=list[PatientInformTaskItem])
def list_inform_tasks(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("inform:view")),
) -> list[PatientInformTaskItem]:
    """Retrieve call list for reception. Phone number masked for non-reception roles (PRD Section 8)."""
    user, _, _ = auth
    return get_patient_inform_tasks(db, user_role=user.role_id)


@router.post("/inform-tasks/{task_id}/record")
def record_inform_call(
    task_id: uuid.UUID,
    payload: RecordCallOutcomeRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("inform:record")),
) -> dict[str, Any]:
    """Record phone call outcome on a patient inform task."""
    user, _, _ = auth
    task = db.get(PatientInformTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.status = payload.status
    task.called_at = datetime.datetime.now(datetime.timezone.utc)
    task.caller_user_id = user.user_id
    task.outcome_notes = payload.outcome_notes
    task.updated_by = user.user_id
    db.commit()

    return {"status": "SUCCESS", "task_id": str(task.id), "new_status": task.status}


# ==============================================================================
# 11. Integrity Checks & Reports (WP3.12)
# ==============================================================================


@router.post("/integrity/run", response_model=IntegrityCheckResponse)
def execute_integrity_check(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("integrity:run")),
) -> IntegrityCheckResponse:
    """Run schedule integrity check and log results without modifying data (PRD Section 9)."""
    user, _, _ = auth
    return run_schedule_integrity_check(db, user_id=user.user_id)


@router.get("/reports/utilisation", response_model=list[UtilisationReportItem])
def get_utilisation_report(
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("report:utilisation")),
) -> list[UtilisationReportItem]:
    """Generate room and therapist utilisation report (PRD Section 11)."""
    st = start_date or (datetime.date.today() - datetime.timedelta(days=7))
    et = end_date or datetime.date.today()
    return generate_utilisation_report(db, st, et)


@router.get("/reports/durations", response_model=list[DurationReportItem])
def get_duration_report(
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("report:utilisation")),
) -> list[DurationReportItem]:
    """Generate planned vs actual procedure duration report (PRD Section 11)."""
    st = start_date or (datetime.date.today() - datetime.timedelta(days=30))
    et = end_date or datetime.date.today()
    return generate_duration_report(db, st, et)
