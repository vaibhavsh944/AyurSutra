"""Scheduler engine implementing six constraints, auto-proposal, exclusion locks, and supervisor grid (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.core.config import get_settings
from backend.app.models.clinical import Consultation
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import (
    Course,
    PatientAvailability,
    Reservation,
    Resource,
    RoomMaintenance,
    ScheduleAgreement,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.schemas.scheduling import (
    ConstraintCheckResult,
    CourseProposalResponse,
    FeasibleSlotItem,
    ProposedSessionItem,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from fastapi import HTTPException, status
from psycopg2.errorcodes import EXCLUSION_VIOLATION
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

WASHROOM_BUFFER_MINUTES = 15
CLEANING_BUFFER_MINUTES = 15
GRID_STEP_MINUTES = 15


class SchedulingConstraintError(HTTPException):
    """Refusal error when a scheduling constraint is violated."""

    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


class SlotConflictError(HTTPException):
    """Conflict error when a slot has already been taken (exclusion constraint or version mismatch)."""

    def __init__(self, detail: str = "This slot was just taken by another user. Please reload."):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _to_ist_datetime(date_val: datetime.date, time_val: datetime.time) -> datetime.datetime:
    """Combine date and time with UTC/IST awareness."""
    # Assuming standard UTC naive or aware for database TSTZRANGE
    # AyurSutra uses UTC timestamps with timezone
    dt = datetime.datetime.combine(date_val, time_val)
    # Using timezone-aware UTC representation for ranges
    return dt.replace(tzinfo=datetime.timezone.utc)


def check_session_constraints(
    db: Session,
    patient_uhid: str,
    procedure_code: str,
    session_date: datetime.date,
    start_time: datetime.time,
    room_id: uuid.UUID,
    therapist_id: uuid.UUID,
    equipment_id: uuid.UUID | None = None,
    chaperone_name: str | None = None,
    exclude_session_id: uuid.UUID | None = None,
) -> tuple[ConstraintCheckResult, datetime.time]:
    """Validate all six clinical & operational scheduling constraints (PRD Section 8.2).

    Returns (ConstraintCheckResult, calculated_end_time).
    """
    reasons: list[str] = []

    # 0. Procedure validity
    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code)).first()
    if not proc:
        raise SchedulingConstraintError(f"Procedure '{procedure_code}' does not exist.")

    if not proc.room_type_needed or not proc.standard_duration_minutes or proc.standard_duration_minutes <= 0:
        raise SchedulingConstraintError(
            f"Procedure '{procedure_code}' is missing room type or duration configuration and cannot be scheduled."
        )

    duration_mins = proc.standard_duration_minutes
    start_dt = _to_ist_datetime(session_date, start_time)
    end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
    end_time = end_dt.time()

    # 1. Room type matches procedure + availability/operating hours + attached washroom rule
    room = db.scalars(select(Resource).where(Resource.id == room_id, Resource.type == "ROOM")).first()
    room_clean_mins = getattr(room, "cleaning_buffer_minutes", None) if room else None
    effective_clean_mins = room_clean_mins if (room_clean_mins is not None and room_clean_mins >= 0) else CLEANING_BUFFER_MINUTES
    total_occupancy_mins = duration_mins + WASHROOM_BUFFER_MINUTES + effective_clean_mins
    room_occupied_end_dt = start_dt + datetime.timedelta(minutes=total_occupancy_mins)

    room_type_ok = False
    if not room:
        reasons.append(f"Room with id '{room_id}' not found.")
    elif getattr(room, "status", "AVAILABLE") in ("OUT_OF_SERVICE", "MAINTENANCE", "DISABLED"):
        reasons.append(f"Room '{room.code}' is currently marked {room.status}.")
    elif room.room_type != proc.room_type_needed:
        reasons.append(
            f"Room '{room.code}' ({room.room_type}) cannot accommodate procedure '{proc.code}' (requires '{proc.room_type_needed}')."
        )
    elif getattr(proc, "requires_attached_washroom", False) and getattr(room, "washroom_type", "SHARED") != "ATTACHED":
        reasons.append(
            f"Procedure '{proc.code}' requires an attached private washroom, but room '{room.code}' has {getattr(room, 'washroom_type', 'SHARED')} washroom."
        )
    else:
        supported = getattr(room, "supported_procedures", None) or []
        if supported and proc.code not in supported:
            reasons.append(f"Room '{room.code}' is not configured to support procedure '{proc.code}'.")
        else:
            room_type_ok = True

    # 2. Session falls inside allowed time window, room operating hours, and patient availability
    time_window_ok = False
    window_start = proc.allowed_time_window_start or datetime.time(7, 0)
    window_end = proc.allowed_time_window_end or datetime.time(18, 0)
    if room:
        r_open = getattr(room, "open_time", None)
        r_close = getattr(room, "close_time", None)
        if r_open and r_open > window_start:
            window_start = r_open
        if r_close and r_close < window_end:
            window_end = r_close

    pat_avail = db.scalars(
        select(PatientAvailability)
        .where(PatientAvailability.patient_uhid == patient_uhid, PatientAvailability.voided_at.is_(None))
        .order_by(PatientAvailability.created_at.desc())
    ).first()
    if pat_avail:
        weekday_code = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][session_date.weekday()]
        if pat_avail.available_days and weekday_code not in pat_avail.available_days:
            reasons.append(f"Patient is not available on {weekday_code} ({session_date}).")
        elif pat_avail.blocked_dates and session_date.isoformat() in pat_avail.blocked_dates:
            reasons.append(f"Date {session_date} is marked unavailable in patient availability.")
        elif start_time < pat_avail.preferred_start_time or end_time > pat_avail.preferred_end_time:
            reasons.append(
                f"Slot {start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')} falls outside patient's preferred window ({pat_avail.preferred_start_time.strftime('%H:%M')}-{pat_avail.preferred_end_time.strftime('%H:%M')})."
            )

    if start_time < window_start or end_time > window_end:
        reasons.append(
            f"Session time {start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')} falls outside allowed window ({window_start.strftime('%H:%M')}-{window_end.strftime('%H:%M')}) for {proc.code}."
        )
    elif not any("patient" in r.lower() and ("available" in r.lower() or "preferred window" in r.lower()) for r in reasons):
        time_window_ok = True

    # 3 & 4. Therapist qualifications & Gender match
    therapist = db.scalars(select(Resource).where(Resource.id == therapist_id, Resource.type == "THERAPIST")).first()
    therapist_qualified_ok = False
    gender_match_ok = False

    patient = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    patient_gender = patient.gender.upper() if patient and patient.gender else "UNKNOWN"

    if not therapist:
        reasons.append(f"Therapist with id '{therapist_id}' not found.")
    else:
        profile = db.scalars(select(TherapistProfile).where(TherapistProfile.resource_id == therapist.id)).first()
        if not profile:
            reasons.append(f"Therapist '{therapist.name}' has no profile.")
        else:
            # Leave / absence check
            if getattr(profile, "is_on_leave", False) and (
                not getattr(profile, "leave_until", None) or session_date <= profile.leave_until
            ):
                reasons.append(f"Therapist '{therapist.name}' is marked on leave for {session_date}.")
            # Shift check
            elif start_time < profile.shift_start or end_time > profile.shift_end:
                reasons.append(
                    f"Session time falls outside therapist shift ({profile.shift_start.strftime('%H:%M')}-{profile.shift_end.strftime('%H:%M')})."
                )
            else:
                # Workload check
                day_count = db.scalars(
                    select(func.count(SchedSession.id)).where(
                        SchedSession.therapist_id == therapist.id,
                        SchedSession.session_date == session_date,
                        SchedSession.status.notin_(["CANCELLED", "MISSED"]),
                        SchedSession.voided_at.is_(None),
                        SchedSession.id != exclude_session_id if exclude_session_id else True,
                    )
                ).one()
                max_per_day = getattr(profile, "max_sessions_per_day", 6) or 6
                if day_count >= max_per_day:
                    reasons.append(
                        f"Therapist '{therapist.name}' reached daily workload limit ({day_count}/{max_per_day} sessions on {session_date})."
                    )
                else:
                    # Qualification check
                    quals = profile.qualifications or []
                    if "ALL" in quals or proc.code in quals:
                        therapist_qualified_ok = True
                    else:
                        reasons.append(
                            f"Therapist '{therapist.name}' is not qualified for procedure '{proc.code}'."
                        )

            # Gender match check (PRD Section 8.2 #4):
            # Female patient -> female therapist; male therapist requires recorded chaperone
            ther_gender = profile.gender.upper()
            if patient_gender == "FEMALE":
                if ther_gender == "FEMALE":
                    gender_match_ok = True
                elif chaperone_name and chaperone_name.strip():
                    gender_match_ok = True
                else:
                    reasons.append(
                        f"Female patient requires a female therapist. Male therapist '{therapist.name}' requires a recorded chaperone."
                    )
            elif patient_gender == "MALE":
                if ther_gender == "MALE":
                    gender_match_ok = True
                elif chaperone_name and chaperone_name.strip():
                    gender_match_ok = True
                else:
                    # Allow same-gender or chaperone
                    gender_match_ok = True
            else:
                gender_match_ok = True

    # 5. Equipment free for whole slot (if required)
    equipment_ok = True
    if equipment_id:
        eq = db.scalars(select(Resource).where(Resource.id == equipment_id, Resource.type == "EQUIPMENT")).first()
        if not eq:
            equipment_ok = False
            reasons.append(f"Equipment with id '{equipment_id}' not found.")
        else:
            # Check for overlapping reservation on equipment
            eq_overlap = db.scalars(
                select(Reservation).where(
                    Reservation.resource_id == equipment_id,
                    Reservation.voided_at.is_(None),
                    Reservation.time_range.op("&&")(_build_tsrange_str(start_dt, end_dt)),
                    or_(Reservation.session_id != exclude_session_id, Reservation.session_id.is_(None)) if exclude_session_id else True,
                )
            ).first()
            if eq_overlap:
                equipment_ok = False
                reasons.append(f"Equipment '{eq.name}' is already reserved during this time slot.")

    # 6. Full occupancy buffer (room & therapist free)
    occupancy_buffer_ok = True
    # Check room maintenance windows
    maint_overlap = db.scalars(
        select(RoomMaintenance).where(
            RoomMaintenance.room_id == room_id,
            RoomMaintenance.status.in_(["SCHEDULED", "ACTIVE"]),
            RoomMaintenance.voided_at.is_(None),
            RoomMaintenance.start_at < room_occupied_end_dt,
            RoomMaintenance.end_at > start_dt,
        )
    ).first()
    if maint_overlap:
        occupancy_buffer_ok = False
        reasons.append(
            f"Room '{room.name if room else room_id}' has scheduled maintenance ({maint_overlap.reason}) during this slot."
        )

    # Check room occupancy (including 15m washroom + per-room cleaning buffer)
    room_overlap = db.scalars(
        select(Reservation).where(
            Reservation.resource_id == room_id,
            Reservation.voided_at.is_(None),
            Reservation.time_range.op("&&")(_build_tsrange_str(start_dt, room_occupied_end_dt)),
            or_(Reservation.session_id != exclude_session_id, Reservation.session_id.is_(None)) if exclude_session_id else True,
        )
    ).first()
    if room_overlap:
        occupancy_buffer_ok = False
        reasons.append(f"Room '{room.name if room else room_id}' is occupied or cleaning-buffered during this slot.")

    # Shared washroom contention check (rooms sharing a washroom cannot finish therapy simultaneously)
    if room and getattr(room, "shared_washroom_id", None):
        sibling_rooms = db.scalars(
            select(Resource).where(
                Resource.shared_washroom_id == room.shared_washroom_id,
                Resource.id != room.id,
                Resource.voided_at.is_(None),
            )
        ).all()
        sibling_ids = [sr.id for sr in sibling_rooms]
        if sibling_ids:
            my_wash_start = end_dt
            my_wash_end = end_dt + datetime.timedelta(minutes=WASHROOM_BUFFER_MINUTES)
            sib_sessions = db.scalars(
                select(SchedSession).where(
                    SchedSession.room_id.in_(sibling_ids),
                    SchedSession.session_date == session_date,
                    SchedSession.status.notin_(["CANCELLED", "MISSED"]),
                    SchedSession.voided_at.is_(None),
                    SchedSession.id != exclude_session_id if exclude_session_id else True,
                )
            ).all()
            for oses in sib_sessions:
                other_wash_start = _to_ist_datetime(oses.session_date, oses.end_time)
                other_wash_end = other_wash_start + datetime.timedelta(minutes=WASHROOM_BUFFER_MINUTES)
                if my_wash_start < other_wash_end and my_wash_end > other_wash_start:
                    occupancy_buffer_ok = False
                    reasons.append(
                        f"Shared washroom conflict ({room.shared_washroom_id}): post-therapy washroom window {my_wash_start.strftime('%H:%M')}-{my_wash_end.strftime('%H:%M')} overlaps sitting #{oses.sitting_number}."
                    )
                    break

    # Check therapist occupancy
    ther_overlap = db.scalars(
        select(Reservation).where(
            Reservation.resource_id == therapist_id,
            Reservation.voided_at.is_(None),
            Reservation.time_range.op("&&")(_build_tsrange_str(start_dt, end_dt)),
            or_(Reservation.session_id != exclude_session_id, Reservation.session_id.is_(None)) if exclude_session_id else True,
        )
    ).first()
    if ther_overlap:
        occupancy_buffer_ok = False
        reasons.append(f"Therapist '{therapist.name if therapist else therapist_id}' is already reserved during this time slot.")

    # Patient conflict check (patient cannot be in two sessions at once)
    pat_overlap = db.scalars(
        select(Reservation).where(
            Reservation.patient_uhid == patient_uhid,
            Reservation.voided_at.is_(None),
            Reservation.time_range.op("&&")(_build_tsrange_str(start_dt, end_dt)),
            or_(Reservation.session_id != exclude_session_id, Reservation.session_id.is_(None)) if exclude_session_id else True,
        )
    ).first()
    if pat_overlap:
        occupancy_buffer_ok = False
        reasons.append(f"Patient '{patient_uhid}' already has a scheduled session during this time slot.")

    all_passed = (
        room_type_ok
        and time_window_ok
        and therapist_qualified_ok
        and gender_match_ok
        and equipment_ok
        and occupancy_buffer_ok
    )

    return (
        ConstraintCheckResult(
            room_type_ok=room_type_ok,
            time_window_ok=time_window_ok,
            therapist_qualified_ok=therapist_qualified_ok,
            gender_match_ok=gender_match_ok,
            equipment_ok=equipment_ok,
            occupancy_buffer_ok=occupancy_buffer_ok,
            all_passed=all_passed,
            reasons=reasons,
        ),
        end_time,
    )


def _build_tsrange_str(start_dt: datetime.datetime, end_dt: datetime.datetime) -> Any:
    """Build a PostgreSQL TSTZRANGE text construct."""
    return func.tstzrange(start_dt, end_dt, "[)")


def find_earliest_feasible_slot(
    db: Session,
    patient_uhid: str,
    procedure_code: str,
    start_date: datetime.date,
    chaperone_name: str | None = None,
    max_days_horizon: int = 30,
    preferred_window: str | None = None,
    preferred_therapist_id: uuid.UUID | None = None,
    exact_start_time: datetime.time | None = None,
) -> tuple[datetime.date, datetime.time, datetime.time, uuid.UUID, uuid.UUID, uuid.UUID | None] | None:
    """Scan candidate dates and 15-minute grid slots for the earliest slot passing all 6 constraints."""
    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code)).first()
    if not proc or not proc.room_type_needed or not proc.standard_duration_minutes:
        return None

    # Get compatible rooms (filtering operational status and attached washroom preference if required)
    rooms = db.scalars(
        select(Resource)
        .where(
            Resource.type == "ROOM",
            Resource.room_type == proc.room_type_needed,
            Resource.voided_at.is_(None),
        )
        .order_by(Resource.code)
    ).all()
    if getattr(proc, "requires_attached_washroom", False):
        rooms = [r for r in rooms if getattr(r, "washroom_type", "SHARED") == "ATTACHED"]
    if not rooms:
        return None

    # Auto-resolve equipment candidates matching required_equipment_tag if configured
    eq_candidates: list[uuid.UUID | None] = [None]
    req_eq_tag = getattr(proc, "required_equipment_tag", None)
    if req_eq_tag:
        eq_rows = db.scalars(
            select(Resource).where(Resource.type == "EQUIPMENT", Resource.voided_at.is_(None))
        ).all()
        matching_eq = [
            eq.id for eq in eq_rows
            if req_eq_tag in (getattr(eq, "equipment_tags", None) or []) or eq.code == req_eq_tag
        ]
        if matching_eq:
            eq_candidates = matching_eq

    # Get compatible therapists (pre-filtered by procedure qualification, deterministic order by Resource.code)
    all_therapists = db.scalars(
        select(Resource)
        .where(Resource.type == "THERAPIST", Resource.voided_at.is_(None))
        .order_by(Resource.code)
    ).all()
    if not all_therapists:
        return None
    prof_rows = db.scalars(
        select(TherapistProfile).where(
            TherapistProfile.resource_id.in_([t.id for t in all_therapists]),
            TherapistProfile.voided_at.is_(None),
        )
    ).all()
    prof_map = {p.resource_id: p for p in prof_rows}
    therapists = [
        t
        for t in all_therapists
        if (p := prof_map.get(t.id)) is not None
        and ("ALL" in (p.qualifications or []) or proc.code in (p.qualifications or []))
    ]
    therapists.sort(
        key=lambda t: (0 if (preferred_therapist_id and t.id == preferred_therapist_id) else 1, t.code)
    )
    if not therapists:
        return None

    window_start = proc.allowed_time_window_start or datetime.time(8, 0)
    window_end = proc.allowed_time_window_end or datetime.time(17, 0)

    pat_avail = db.scalars(
        select(PatientAvailability)
        .where(PatientAvailability.patient_uhid == patient_uhid, PatientAvailability.voided_at.is_(None))
        .order_by(PatientAvailability.created_at.desc())
    ).first()
    if pat_avail:
        if pat_avail.preferred_start_time > window_start:
            window_start = pat_avail.preferred_start_time
        if pat_avail.preferred_end_time < window_end:
            window_end = pat_avail.preferred_end_time
    elif preferred_window:
        pref_u = preferred_window.upper().strip()
        if pref_u == "MORNING":
            window_end = min(window_end, datetime.time(12, 0))
        elif pref_u == "AFTERNOON":
            window_start = max(window_start, datetime.time(12, 0))

    cur_date = start_date
    days_checked = 0

    while days_checked < max_days_horizon:
        if pat_avail:
            weekday_code = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][cur_date.weekday()]
            if (pat_avail.available_days and weekday_code not in pat_avail.available_days) or (
                pat_avail.blocked_dates and cur_date.isoformat() in pat_avail.blocked_dates
            ):
                cur_date += datetime.timedelta(days=1)
                days_checked += 1
                continue

        # Generate 15-minute slots between window_start and window_end (prioritizing exact_start_time if requested)
        cur_min = window_start.hour * 60 + window_start.minute
        max_min = window_end.hour * 60 + window_end.minute - proc.standard_duration_minutes
        candidate_mins: list[int] = []
        if exact_start_time is not None:
            ex_min = exact_start_time.hour * 60 + exact_start_time.minute
            if cur_min <= ex_min <= max_min:
                candidate_mins.append(ex_min)
        m = cur_min
        while m <= max_min:
            if m not in candidate_mins:
                candidate_mins.append(m)
            m += GRID_STEP_MINUTES

        for slot_min in candidate_mins:
            slot_time = datetime.time(slot_min // 60, slot_min % 60)
            for room in rooms:
                for therapist in therapists:
                    for eq_id in eq_candidates:
                        res, end_t = check_session_constraints(
                            db=db,
                            patient_uhid=patient_uhid,
                            procedure_code=procedure_code,
                            session_date=cur_date,
                            start_time=slot_time,
                            room_id=room.id,
                            therapist_id=therapist.id,
                            equipment_id=eq_id,
                            chaperone_name=chaperone_name,
                        )
                        if res.all_passed:
                            return (cur_date, slot_time, end_t, room.id, therapist.id, eq_id)

        cur_date += datetime.timedelta(days=1)
        days_checked += 1

    return None


def create_or_get_course_proposal(
    db: Session,
    patient_uhid: str,
    procedure_code: str,
    total_sittings: int,
    consultation_id: uuid.UUID | None = None,
    plan_id: uuid.UUID | None = None,
    user_id: str = "system",
    device_id: str = "system",
    course_id: str | None = None,
) -> CourseProposalResponse:
    """Generate or retrieve proposed treatment course with 6-constraint checks & partial honesty."""
    patient = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail=f"Procedure '{procedure_code}' not found.")

    if not proc.room_type_needed or not proc.standard_duration_minutes or proc.standard_duration_minutes <= 0:
        raise SchedulingConstraintError(
            f"Procedure '{procedure_code}' is missing duration or room type and cannot be scheduled."
        )

    # Check for existing proposed/partial course
    if course_id:
        course = db.scalars(
            select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))
        ).first()
    else:
        course = db.scalars(
            select(Course).where(
                Course.patient_uhid == patient_uhid,
                Course.procedure_code == procedure_code,
                Course.status == "PROPOSED",
                Course.voided_at.is_(None),
            )
        ).first()

    if not course:
        course_id_str = generate_course_id(db)
        course = Course(
            course_id=course_id_str,
            patient_uhid=patient_uhid,
            consultation_id=consultation_id,
            plan_id=plan_id,
            procedure_code=procedure_code,
            total_sittings=total_sittings,
            completed_sittings=0,
            status="PROPOSED",
            is_demo=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(course)
        db.flush()

    unscheduled_sittings: list[dict[str, Any]] = []
    if not course.sessions:
        base_start = getattr(course, "preferred_start_date", None) or datetime.date.today()
        if base_start < datetime.date.today():
            base_start = datetime.date.today()

        # Sequential course dependency check (e.g. Shodhana/Basti starts after Abhyanga course)
        dep_cid = getattr(course, "depends_on_course_id", None)
        if dep_cid:
            dep_course = db.scalars(
                select(Course).where(Course.course_id == dep_cid, Course.voided_at.is_(None))
            ).first()
            if dep_course and dep_course.sessions:
                dep_last = max(s.session_date for s in dep_course.sessions if s.status != "CANCELLED")
                min_after_dep = dep_last + datetime.timedelta(days=1)
                if min_after_dep > base_start:
                    base_start = min_after_dep

        rest_days = proc.rest_days_between or 0
        freq = (getattr(course, "frequency", "DAILY") or "DAILY").upper()
        freq_step = 7 if freq == "WEEKLY" else 2 if freq == "ALTERNATE_DAY" else 1
        step_days = max(freq_step, 1 + rest_days)

        sched_mode = (getattr(course, "scheduling_mode", "EARLIEST_COMPATIBLE") or "EARLIEST_COMPATIBLE").upper()
        locked_therapist_id = getattr(course, "preferred_therapist_id", None)
        locked_time: datetime.time | None = None

        start_date = base_start
        created_count = 0
        for sitting_num in range(1, course.total_sittings + 1):
            slot = find_earliest_feasible_slot(
                db=db,
                patient_uhid=patient_uhid,
                procedure_code=procedure_code,
                start_date=start_date,
                max_days_horizon=30,
                preferred_window=getattr(course, "preferred_window", None),
                preferred_therapist_id=locked_therapist_id,
                exact_start_time=locked_time if sched_mode == "FIXED_TIME_SAME_THERAPIST" else None,
            )
            if not slot:
                unscheduled_sittings.append({
                    "sitting_number": sitting_num,
                    "attempted_from": start_date.isoformat(),
                    "reason": f"No conflict-free slot found within 30 days from {start_date.isoformat()} satisfying room, therapist, gender, and patient availability rules.",
                })
                start_date = start_date + datetime.timedelta(days=step_days)
                continue

            s_date, s_start, s_end, s_room_id, s_ther_id, s_eq_id = slot
            if sched_mode == "FIXED_TIME_SAME_THERAPIST":
                if locked_time is None:
                    locked_time = s_start
                if locked_therapist_id is None:
                    locked_therapist_id = s_ther_id
            ses = SchedSession(
                session_id=generate_session_id(db, s_date),
                course_id=course.id,
                sitting_number=sitting_num,
                session_date=s_date,
                start_time=s_start,
                end_time=s_end,
                room_id=s_room_id,
                therapist_id=s_ther_id,
                equipment_id=s_eq_id,
                status="PROPOSED",
                version=1,
                is_demo=False,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(ses)
            created_count += 1
            start_date = s_date + datetime.timedelta(days=step_days)

        db.flush()
        db.refresh(course)
        if created_count == 0 and unscheduled_sittings:
            db.rollback()
            raise SchedulingConstraintError(
                f"No feasible slot could be found for sitting 1 of {proc.code}: {unscheduled_sittings[0]['reason']}"
            )
        db.commit()
        db.refresh(course)

    # Format output with 6 constraint checks
    session_items: list[ProposedSessionItem] = []
    all_feasible = True
    blocking_msg = None

    for s in course.sessions:
        checks, _ = check_session_constraints(
            db=db,
            patient_uhid=course.patient_uhid,
            procedure_code=course.procedure_code,
            session_date=s.session_date,
            start_time=s.start_time,
            room_id=s.room_id,
            therapist_id=s.therapist_id,
            equipment_id=s.equipment_id,
            exclude_session_id=s.id,
        )
        if not checks.all_passed:
            all_feasible = False
            if not blocking_msg:
                blocking_msg = "; ".join(checks.reasons)

        session_items.append(
            ProposedSessionItem(
                id=s.id,
                sitting_number=s.sitting_number,
                session_date=s.session_date,
                start_time=s.start_time.strftime("%H:%M"),
                end_time=s.end_time.strftime("%H:%M"),
                room_id=s.room_id,
                room_name=s.room.name if s.room else "Room",
                room_code=s.room.code if s.room else "",
                therapist_id=s.therapist_id,
                therapist_name=s.therapist.name if s.therapist else "Therapist",
                equipment_id=s.equipment_id,
                equipment_name=s.equipment.name if s.equipment else None,
                status=s.status,
                version=s.version,
                checks=checks,
            )
        )

    scheduled_nums = {s.sitting_number for s in course.sessions}
    for n in range(1, course.total_sittings + 1):
        if n not in scheduled_nums and not any(u["sitting_number"] == n for u in unscheduled_sittings):
            unscheduled_sittings.append({
                "sitting_number": n,
                "reason": "Not yet scheduled due to resource, maintenance, or availability constraint.",
            })

    partial_scheduled = len(session_items) < course.total_sittings
    if partial_scheduled:
        all_feasible = False
        partial_msg = f"Partial schedule only: {len(session_items)} of {course.total_sittings} sittings could be placed ({len(unscheduled_sittings)} unscheduled due to constraints)."
        blocking_msg = f"{partial_msg} {blocking_msg or ''}".strip()

    return CourseProposalResponse(
        course_id=course.course_id,
        patient_uhid=course.patient_uhid,
        patient_name=patient.full_name,
        patient_gender=patient.gender or "UNKNOWN",
        procedure_code=course.procedure_code,
        procedure_name=proc.name_en,
        total_sittings=course.total_sittings,
        status=course.status,
        sessions=session_items,
        feasible=all_feasible,
        blocking_reason=blocking_msg,
        partial_scheduled=partial_scheduled,
        scheduled_count=len(session_items),
        unscheduled_sittings=unscheduled_sittings,
    )


def get_feasible_slots_for_session(
    db: Session,
    session_id: uuid.UUID,
    search_date: datetime.date,
    chaperone_name: str | None = None,
) -> list[FeasibleSlotItem]:
    """Return all alternative slots passing all 6 constraints for editing one session."""
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    course = ses.course
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    rooms = db.scalars(
        select(Resource).where(
            Resource.type == "ROOM",
            Resource.room_type == proc.room_type_needed,
            Resource.voided_at.is_(None),
        )
    ).all()
    therapists = db.scalars(
        select(Resource).where(Resource.type == "THERAPIST", Resource.voided_at.is_(None))
    ).all()

    window_start = proc.allowed_time_window_start or datetime.time(8, 0)
    window_end = proc.allowed_time_window_end or datetime.time(17, 0)

    cur_min = window_start.hour * 60 + window_start.minute
    max_min = window_end.hour * 60 + window_end.minute - proc.standard_duration_minutes

    feasible_slots: list[FeasibleSlotItem] = []

    while cur_min <= max_min:
        slot_time = datetime.time(cur_min // 60, cur_min % 60)
        for r in rooms:
            for t in therapists:
                checks, end_t = check_session_constraints(
                    db=db,
                    patient_uhid=course.patient_uhid,
                    procedure_code=course.procedure_code,
                    session_date=search_date,
                    start_time=slot_time,
                    room_id=r.id,
                    therapist_id=t.id,
                    chaperone_name=chaperone_name,
                    exclude_session_id=ses.id,
                )
                if checks.all_passed:
                    feasible_slots.append(
                        FeasibleSlotItem(
                            session_date=search_date,
                            start_time=slot_time.strftime("%H:%M"),
                            end_time=end_t.strftime("%H:%M"),
                            room_id=r.id,
                            room_name=r.name,
                            therapist_id=t.id,
                            therapist_name=t.name,
                            equipment_id=None,
                        )
                    )
        cur_min += GRID_STEP_MINUTES

    return feasible_slots


def edit_single_session(
    db: Session,
    session_id: uuid.UUID,
    session_date: datetime.date,
    start_time_str: str,
    room_id: uuid.UUID,
    therapist_id: uuid.UUID,
    equipment_id: uuid.UUID | None,
    client_version: int,
    user_id: str,
    device_id: str,
    chaperone_name: str | None = None,
) -> SchedSession:
    """Edit one session with optimistic locking check and six-constraint verification (PRD Section 8.3 #4)."""
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    # 1. Optimistic locking check (Section 8.4: stale screen cannot overwrite)
    if ses.version != client_version:
        raise SlotConflictError(
            f"This session was just modified by another user (server version: {ses.version}, client version: {client_version}). Please reload."
        )

    course = ses.course
    start_time = datetime.time.fromisoformat(start_time_str)

    # 2. Check 6 constraints
    checks, end_time = check_session_constraints(
        db=db,
        patient_uhid=course.patient_uhid,
        procedure_code=course.procedure_code,
        session_date=session_date,
        start_time=start_time,
        room_id=room_id,
        therapist_id=therapist_id,
        equipment_id=equipment_id,
        chaperone_name=chaperone_name,
        exclude_session_id=ses.id,
    )
    if not checks.all_passed:
        raise SchedulingConstraintError("; ".join(checks.reasons))

    # 3. Check spacing with other sittings in course
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    rest_days = proc.rest_days_between if proc else 0
    if rest_days > 0:
        for other in course.sessions:
            if other.id != ses.id:
                if other.sitting_number < ses.sitting_number:
                    min_date = other.session_date + datetime.timedelta(days=1 + rest_days)
                    if session_date < min_date:
                        raise SchedulingConstraintError(
                            f"Sitting {ses.sitting_number} must be at least {rest_days} rest day(s) after sitting {other.sitting_number} ({other.session_date}). Minimum allowed date is {min_date}."
                        )
                elif other.sitting_number > ses.sitting_number:
                    max_date = other.session_date - datetime.timedelta(days=1 + rest_days)
                    if session_date > max_date:
                        raise SchedulingConstraintError(
                            f"Sitting {ses.sitting_number} must be at least {rest_days} rest day(s) before sitting {other.sitting_number} ({other.session_date}). Maximum allowed date is {max_date}."
                        )

    # 4. Apply changes and increment version
    ses.session_date = session_date
    ses.start_time = start_time
    ses.end_time = end_time
    ses.room_id = room_id
    ses.therapist_id = therapist_id
    ses.equipment_id = equipment_id
    ses.version += 1
    ses.updated_by = user_id

    db.commit()
    db.refresh(ses)
    return ses


def accept_course_and_reserve(
    db: Session,
    course_id: str,
    patient_agreed: bool,
    agreed_by_name: str,
    chaperone_name: str | None,
    notes: str | None,
    user_id: str,
    device_id: str,
) -> Course:
    """Accept course proposal and create reservations under PostgreSQL exclusion constraints (PRD Section 8.3 & 8.4).

    Two supervisors saving the same slot together: one succeeds, the other sees
    'This slot was just taken' and the screen reloads.
    """
    if not patient_agreed:
        raise SchedulingConstraintError("Cannot accept course without recorded patient agreement.")

    course = db.scalars(select(Course).where(Course.course_id == course_id)).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    if course.status == "SCHEDULED":
        raise SchedulingConstraintError("Course is already accepted and scheduled.")

    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    duration_mins = proc.standard_duration_minutes
    total_occupancy_mins = duration_mins + WASHROOM_BUFFER_MINUTES + CLEANING_BUFFER_MINUTES

    try:
        # Create agreement record
        agreement = ScheduleAgreement(
            course_id=course.id,
            patient_agreed=True,
            agreed_by_name=agreed_by_name,
            agreed_at=datetime.datetime.now(datetime.timezone.utc),
            chaperone_name=chaperone_name,
            notes=notes,
            is_demo=course.is_demo,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(agreement)

        # For each session, verify constraints and insert reservations
        for ses in course.sessions:
            checks, _ = check_session_constraints(
                db=db,
                patient_uhid=course.patient_uhid,
                procedure_code=course.procedure_code,
                session_date=ses.session_date,
                start_time=ses.start_time,
                room_id=ses.room_id,
                therapist_id=ses.therapist_id,
                equipment_id=ses.equipment_id,
                chaperone_name=chaperone_name,
                exclude_session_id=ses.id,
            )
            if not checks.all_passed:
                if not checks.occupancy_buffer_ok or any("occupied" in r.lower() or "reserved" in r.lower() for r in checks.reasons):
                    raise SlotConflictError("This slot was just taken by another user. Please reload and select an alternative.")
                raise SchedulingConstraintError(f"Sitting {ses.sitting_number} failed checks: {'; '.join(checks.reasons)}")

            start_dt = _to_ist_datetime(ses.session_date, ses.start_time)
            end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
            ses_room = db.get(Resource, ses.room_id) if ses.room_id else None
            ses_clean = getattr(ses_room, "cleaning_buffer_minutes", None) if ses_room else None
            eff_clean = ses_clean if (ses_clean is not None and ses_clean >= 0) else CLEANING_BUFFER_MINUTES
            room_end_dt = start_dt + datetime.timedelta(minutes=duration_mins + WASHROOM_BUFFER_MINUTES + eff_clean)

            # 1. Room reservation (full occupancy buffer: therapy + washroom + cleaning)
            res_room = Reservation(
                session_id=ses.id,
                resource_id=ses.room_id,
                patient_uhid=None,
                time_range=_build_tsrange_str(start_dt, room_end_dt),
                reservation_type="ROOM",
                is_demo=ses.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(res_room)

            # 2. Therapist reservation (therapy duration)
            res_ther = Reservation(
                session_id=ses.id,
                resource_id=ses.therapist_id,
                patient_uhid=None,
                time_range=_build_tsrange_str(start_dt, end_dt),
                reservation_type="THERAPIST",
                is_demo=ses.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(res_ther)

            # 3. Equipment reservation (if applicable)
            if ses.equipment_id:
                res_eq = Reservation(
                    session_id=ses.id,
                    resource_id=ses.equipment_id,
                    patient_uhid=None,
                    time_range=_build_tsrange_str(start_dt, end_dt),
                    reservation_type="EQUIPMENT",
                    is_demo=ses.is_demo,
                    created_by=user_id,
                    created_device=device_id,
                    updated_by=user_id,
                )
                db.add(res_eq)

            # 4. Patient reservation (double-booking exclusion)
            res_pat = Reservation(
                session_id=ses.id,
                resource_id=None,
                patient_uhid=course.patient_uhid,
                time_range=_build_tsrange_str(start_dt, end_dt),
                reservation_type="PATIENT",
                is_demo=ses.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(res_pat)

            # Update session status
            ses.status = "SCHEDULED"
            ses.updated_by = user_id

        # Update course status honestly (PARTIAL if not all sittings were scheduled)
        course.status = "PARTIAL" if len(course.sessions) < course.total_sittings else "SCHEDULED"
        course.approved_by = user_id
        course.approved_at = datetime.datetime.now(datetime.timezone.utc)
        course.updated_by = user_id

        # Commit transaction - PostgreSQL exclusion constraint will fire here if overlapping!
        db.commit()
        db.refresh(course)
        return course

    except IntegrityError as exc:
        db.rollback()
        # Check if exclusion constraint was violated
        orig = getattr(exc, "orig", None)
        pgcode = getattr(orig, "pgcode", None)
        if pgcode == EXCLUSION_VIOLATION:
            raise SlotConflictError("This slot was just taken by another user. Please reload and select an alternative.")
        raise
