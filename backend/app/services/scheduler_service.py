"""Scheduler engine implementing six constraints, auto-proposal, exclusion locks, and supervisor grid (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from backend.app.core.config import get_settings
from backend.app.models.clinical import Consultation
from backend.app.models.depth_scheduling import StaffNotification
from backend.app.models.patient import Patient
from backend.app.models.patient_app import PatientNotification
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
from backend.app.models.setting import Setting
from backend.app.schemas.scheduling import (
    ConstraintCheckResult,
    CourseProposalResponse,
    FeasibleSlotItem,
    ProposedSessionItem,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from fastapi import HTTPException, status
from psycopg2.errorcodes import EXCLUSION_VIOLATION
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

WASHROOM_BUFFER_MINUTES = 10
CLEANING_BUFFER_MINUTES = 10
GRID_STEP_MINUTES = 10
IST_TZ = ZoneInfo("Asia/Kolkata")
WEEKDAY_CODES = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def now_ist() -> datetime.datetime:
    return datetime.datetime.now(IST_TZ)


def today_ist() -> datetime.date:
    return now_ist().date()


def _parse_hhmm(val: str | None, fallback: datetime.time) -> datetime.time:
    if not val:
        return fallback
    s = str(val).strip()
    if s.upper() in ("NONE", "OFF", "DISABLED", ""):
        return fallback
    try:
        parts = s.split(":")
        return datetime.time(int(parts[0]), int(parts[1]))
    except Exception:
        return fallback


def resolve_hospital_timing_config(db: Session) -> dict[str, Any]:
    """Read dynamic Hospital Operating Hours, Break Window, Base Duration & Fixed Cleaning."""
    keys = [
        "hospital.open_time",
        "hospital.break_start",
        "hospital.break_end",
        "hospital.close_time",
        "panchakarma.default_duration_minutes",
        "panchakarma.fixed_cleaning_minutes",
        "panchakarma.default_bath_minutes",
        "cleaning_duration_minutes",
        "washroom_duration_minutes",
    ]
    rows = db.scalars(select(Setting).where(Setting.key.in_(keys))).all()
    kv = {r.key: r.value for r in rows}

    open_t = _parse_hhmm(kv.get("hospital.open_time"), datetime.time(8, 0))
    close_t = _parse_hhmm(kv.get("hospital.close_time"), datetime.time(18, 0))
    raw_bs = (kv.get("hospital.break_start") or "13:00").strip()
    raw_be = (kv.get("hospital.break_end") or "14:00").strip()
    break_disabled = raw_bs.upper() in ("NONE", "OFF", "") or raw_be.upper() in ("NONE", "OFF", "")
    break_start = None if break_disabled else _parse_hhmm(raw_bs, datetime.time(13, 0))
    break_end = None if break_disabled else _parse_hhmm(raw_be, datetime.time(14, 0))

    def _int_cfg(key: str, default: int, min_v: int = 0) -> int:
        try:
            return max(min_v, int(str(kv.get(key, default)).strip()))
        except Exception:
            return default

    return {
        "open_time": open_t,
        "break_start": break_start,
        "break_end": break_end,
        "close_time": close_t,
        "default_duration_minutes": _int_cfg("panchakarma.default_duration_minutes", 30, 10),
        "fixed_cleaning_minutes": _int_cfg(
            "panchakarma.fixed_cleaning_minutes",
            _int_cfg("cleaning_duration_minutes", CLEANING_BUFFER_MINUTES, 10),
            10,
        ),
        "default_bath_minutes": _int_cfg(
            "panchakarma.default_bath_minutes",
            _int_cfg("washroom_duration_minutes", WASHROOM_BUFFER_MINUTES, 0),
            0,
        ),
    }


def resolve_session_timings(
    db: Session,
    proc: Procedure,
    course: Course | None = None,
    session: SchedSession | None = None,
    duration_override: int | None = None,
    bath_override: int | None = None,
) -> tuple[int, int, int]:
    """Return (therapy_minutes, bath_minutes, fixed_cleaning_minutes) respecting manual overrides."""
    cfg = resolve_hospital_timing_config(db)
    therapy_mins = (
        duration_override
        if (duration_override is not None and duration_override > 0)
        else (
            getattr(session, "planned_duration_minutes", None)
            if (session is not None and (getattr(session, "planned_duration_minutes", None) or 0) > 0)
            else (
                getattr(course, "custom_duration_minutes", None)
                if (course is not None and (getattr(course, "custom_duration_minutes", None) or 0) > 0)
                else (proc.standard_duration_minutes or cfg["default_duration_minutes"])
            )
        )
    )
    bath_mins = (
        bath_override
        if (bath_override is not None and bath_override >= 0)
        else (
            (
                (getattr(session, "planned_bath_minutes", 0) or 0)
                + (getattr(session, "bath_extended_minutes", 0) or 0)
            )
            if session is not None and getattr(session, "planned_bath_minutes", None) is not None
            else (
                getattr(course, "custom_bath_minutes", None)
                if (course is not None and getattr(course, "custom_bath_minutes", None) is not None)
                else (
                    getattr(proc, "default_bath_minutes", None)
                    if getattr(proc, "default_bath_minutes", None) is not None
                    else cfg["default_bath_minutes"]
                )
            )
        )
    )
    clean_mins = cfg["fixed_cleaning_minutes"]
    return (int(therapy_mins), int(bath_mins), int(clean_mins))


def room_supports_procedure(room: Resource, proc: Procedure) -> bool:
    """Check whether room operationally supports the given procedure & washroom constraint."""
    if getattr(room, "status", "AVAILABLE") in ("OUT_OF_SERVICE", "MAINTENANCE", "DISABLED"):
        return False
    if getattr(proc, "requires_attached_washroom", False) and getattr(room, "washroom_type", "SHARED") != "ATTACHED":
        return False
    supported = getattr(room, "supported_procedures", None) or []
    if supported:
        return proc.code in supported
    return room.room_type == proc.room_type_needed


def create_patient_notification(
    db: Session,
    uhid: str,
    kind: str,
    title: str,
    message: str,
    course_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
    action_target: str | None = "panchakarma_schedule",
    user_id: str = "system",
    device_id: str = "system",
) -> PatientNotification:
    notif = PatientNotification(
        uhid=uhid,
        course_id=course_id,
        session_id=session_id,
        kind=kind[:48],
        title=title[:180],
        message=message[:1000],
        action_target=action_target,
        is_read=False,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(notif)
    return notif


def create_staff_notification(
    db: Session,
    kind: str,
    title: str,
    message: str,
    target_role: str = "SUPERVISOR",
    target_user_id: str | None = None,
    priority: str = "NORMAL",
    patient_uhid: str | None = None,
    course_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    next_session_id: uuid.UUID | None = None,
    action_type: str | None = None,
    action_payload: dict[str, Any] | None = None,
    dedup_key: str | None = None,
    user_id: str = "system",
    device_id: str = "system",
) -> StaffNotification:
    if dedup_key:
        existing = db.scalars(
            select(StaffNotification).where(
                StaffNotification.dedup_key == dedup_key,
                StaffNotification.voided_at.is_(None),
            )
        ).first()
        if existing:
            return existing
    notif = StaffNotification(
        target_role=target_role[:32],
        target_user_id=target_user_id,
        kind=kind[:48],
        priority=priority[:16],
        title=title[:200],
        message=message[:1000],
        patient_uhid=patient_uhid,
        course_id=course_id,
        session_id=session_id,
        room_id=room_id,
        next_session_id=next_session_id,
        action_type=action_type,
        action_payload=action_payload or {},
        dedup_key=dedup_key[:128] if dedup_key else None,
        is_read=False,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(notif)
    return notif


def get_active_patient_availability(db: Session, patient_uhid: str) -> PatientAvailability | None:
    return db.scalars(
        select(PatientAvailability)
        .where(PatientAvailability.patient_uhid == patient_uhid, PatientAvailability.voided_at.is_(None))
        .order_by(PatientAvailability.updated_at.desc(), PatientAvailability.created_at.desc())
    ).first()


def serialize_patient_availability(avail: PatientAvailability | None) -> dict[str, Any] | None:
    if not avail:
        return None
    return {
        "patient_uhid": avail.patient_uhid,
        "available_days": list(avail.available_days or []),
        "preferred_start_time": avail.preferred_start_time.strftime("%H:%M"),
        "preferred_end_time": avail.preferred_end_time.strftime("%H:%M"),
        "blocked_dates": sorted(list(set(avail.blocked_dates or []))),
        "notes": avail.notes,
        "submitted_via": avail.submitted_via,
        "updated_at": avail.updated_at.isoformat() if avail.updated_at else None,
    }


def date_matches_patient_availability(
    target_date: datetime.date,
    pat_avail: PatientAvailability | None,
) -> tuple[bool, str | None]:
    if not pat_avail:
        return True, None
    weekday_code = WEEKDAY_CODES[target_date.weekday()]
    allowed = [d.upper().strip() for d in (pat_avail.available_days or []) if d]
    if allowed and weekday_code not in allowed:
        return (
            False,
            f"Patient is not available on {weekday_code} ({target_date.isoformat()}). Allowed days: {', '.join(allowed)}.",
        )
    blocked = set(str(x).strip() for x in (pat_avail.blocked_dates or []) if x)
    if target_date.isoformat() in blocked:
        return False, f"Date {target_date.isoformat()} is marked unavailable by patient."
    return True, None


def session_fits_patient_availability(
    session_date: datetime.date,
    start_time: datetime.time,
    patient_stay_minutes: int,
    pat_avail: PatientAvailability | None,
) -> tuple[bool, str | None]:
    ok_day, day_reason = date_matches_patient_availability(session_date, pat_avail)
    if not ok_day:
        return False, day_reason
    if not pat_avail:
        return True, None
    start_dt = datetime.datetime.combine(session_date, start_time)
    end_dt = start_dt + datetime.timedelta(minutes=max(1, patient_stay_minutes))
    if end_dt.date() != session_date or start_time < pat_avail.preferred_start_time or end_dt.time() > pat_avail.preferred_end_time:
        return (
            False,
            f"Slot {start_time.strftime('%H:%M')}–{end_dt.strftime('%H:%M')} falls outside patient's preferred window ({pat_avail.preferred_start_time.strftime('%H:%M')}–{pat_avail.preferred_end_time.strftime('%H:%M')}).",
        )
    return True, None


def list_matching_dates_for_availability(
    pat_avail: PatientAvailability | None,
    from_date: datetime.date | None = None,
    count: int = 8,
    horizon_days: int = 180,
) -> list[dict[str, str]]:
    start_d = from_date or today_ist()
    out: list[dict[str, str]] = []
    for offset in range(horizon_days):
        d = start_d + datetime.timedelta(days=offset)
        ok, _ = date_matches_patient_availability(d, pat_avail)
        if ok:
            out.append({
                "date": d.isoformat(),
                "weekday": WEEKDAY_CODES[d.weekday()],
                "label": d.strftime("%a, %d %b %Y"),
            })
            if len(out) >= count:
                break
    return out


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
    duration_minutes_override: int | None = None,
    bath_minutes_override: int | None = None,
    ignore_patient_pref_window: bool = False,
) -> tuple[ConstraintCheckResult, datetime.time]:
    """Validate all six clinical & operational scheduling constraints plus break & closing rules.

    Returns (ConstraintCheckResult, calculated_therapy_end_time).
    """
    reasons: list[str] = []

    # 0. Procedure validity
    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code)).first()
    if not proc:
        raise SchedulingConstraintError(f"Procedure '{procedure_code}' does not exist.")

    existing_ses = db.get(SchedSession, exclude_session_id) if exclude_session_id else None
    existing_course = existing_ses.course if existing_ses else None
    duration_mins, bath_mins, fixed_clean_mins = resolve_session_timings(
        db=db,
        proc=proc,
        course=existing_course,
        session=existing_ses,
        duration_override=duration_minutes_override,
        bath_override=bath_minutes_override,
    )
    if duration_mins <= 0:
        raise SchedulingConstraintError(
            f"Procedure '{procedure_code}' has invalid therapy duration configuration and cannot be scheduled."
        )

    cfg = resolve_hospital_timing_config(db)
    start_dt = _to_ist_datetime(session_date, start_time)
    end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
    end_time = end_dt.time()

    # 1. Room capability + operational status + attached washroom rule
    room = db.scalars(select(Resource).where(Resource.id == room_id, Resource.type == "ROOM")).first()
    room_clean_mins = getattr(room, "cleaning_buffer_minutes", None) if room else None
    effective_clean_mins = max(
        fixed_clean_mins,
        room_clean_mins if (room_clean_mins is not None and room_clean_mins > 0) else fixed_clean_mins,
    )
    total_occupancy_mins = duration_mins + bath_mins + effective_clean_mins
    room_occupied_end_dt = start_dt + datetime.timedelta(minutes=total_occupancy_mins)

    room_type_ok = False
    if not room:
        reasons.append(f"Room with id '{room_id}' not found.")
    elif getattr(room, "status", "AVAILABLE") in ("OUT_OF_SERVICE", "MAINTENANCE", "DISABLED"):
        reasons.append(f"Room '{room.code}' is currently marked {room.status}.")
    elif getattr(proc, "requires_attached_washroom", False) and getattr(room, "washroom_type", "SHARED") != "ATTACHED":
        reasons.append(
            f"Procedure '{proc.code}' requires an attached private washroom, but room '{room.code}' has {getattr(room, 'washroom_type', 'SHARED')} washroom."
        )
    else:
        supported = getattr(room, "supported_procedures", None) or []
        if supported:
            if proc.code in supported:
                room_type_ok = True
            else:
                reasons.append(f"Room '{room.code}' is not configured to support procedure '{proc.code}'.")
        elif room.room_type == proc.room_type_needed:
            room_type_ok = True
        else:
            reasons.append(
                f"Room '{room.code}' ({room.room_type}) cannot accommodate procedure '{proc.code}' (requires '{proc.room_type_needed}')."
            )

    # 2. Session falls inside hospital hours, outside break window, room operating hours & patient availability
    time_window_ok = False
    window_start = cfg["open_time"]
    window_end = cfg["close_time"]
    if getattr(proc, "is_fitness_checked", False) and proc.allowed_time_window_end and proc.allowed_time_window_end < datetime.time(16, 0):
        window_end = min(window_end, proc.allowed_time_window_end)
    if proc.allowed_time_window_start and proc.allowed_time_window_start > window_start:
        window_start = proc.allowed_time_window_start
    if room:
        r_open = getattr(room, "open_time", None)
        r_close = getattr(room, "close_time", None)
        if r_open and r_open > window_start:
            window_start = r_open
        if r_close and r_close < window_end:
            window_end = r_close

    pat_avail = None if ignore_patient_pref_window else get_active_patient_availability(db, patient_uhid)
    if pat_avail:
        pat_stay_mins = duration_mins + bath_mins
        ok_pat, pat_reason = session_fits_patient_availability(
            session_date=session_date,
            start_time=start_time,
            patient_stay_minutes=pat_stay_mins,
            pat_avail=pat_avail,
        )
        if not ok_pat and pat_reason:
            reasons.append(pat_reason)

    occ_end_time = room_occupied_end_dt.time()
    crosses_midnight = room_occupied_end_dt.date() != session_date
    break_start = cfg["break_start"]
    break_end = cfg["break_end"]

    if crosses_midnight or start_time < window_start or occ_end_time > window_end:
        reasons.append(
            f"Session + bath + cleaning ({start_time.strftime('%H:%M')}-{occ_end_time.strftime('%H:%M')}) falls outside hospital hours ({window_start.strftime('%H:%M')}-{window_end.strftime('%H:%M')})."
        )
    elif break_start and break_end and break_start < break_end and (start_time < break_end and occ_end_time > break_start):
        reasons.append(
            f"Slot {start_time.strftime('%H:%M')}-{occ_end_time.strftime('%H:%M')} overlaps hospital break window ({break_start.strftime('%H:%M')}-{break_end.strftime('%H:%M')})."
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
        if sibling_ids and bath_mins > 0:
            my_wash_start = end_dt
            my_wash_end = end_dt + datetime.timedelta(minutes=bath_mins)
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
                o_proc = db.scalars(select(Procedure).where(Procedure.code == oses.course.procedure_code)).first()
                _, o_bath_mins, _ = resolve_session_timings(db, o_proc, oses.course, oses) if o_proc else (30, bath_mins, 10)
                if o_bath_mins <= 0:
                    continue
                other_wash_start = _to_ist_datetime(oses.session_date, oses.end_time)
                other_wash_end = other_wash_start + datetime.timedelta(minutes=o_bath_mins)
                if bath_mins > 0 and my_wash_start < other_wash_end and my_wash_end > other_wash_start:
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
    max_days_horizon: int = 180,
    preferred_window: str | None = None,
    preferred_therapist_id: uuid.UUID | None = None,
    exact_start_time: datetime.time | None = None,
    duration_minutes_override: int | None = None,
    bath_minutes_override: int | None = None,
    preferred_room_id: uuid.UUID | None = None,
) -> tuple[datetime.date, datetime.time, datetime.time, uuid.UUID, uuid.UUID, uuid.UUID | None] | None:
    """Scan candidate dates and grid slots for the earliest slot passing all constraints & break rules."""
    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code)).first()
    if not proc:
        return None

    therapy_mins, bath_mins, clean_mins = resolve_session_timings(
        db=db,
        proc=proc,
        duration_override=duration_minutes_override,
        bath_override=bath_minutes_override,
    )
    if therapy_mins <= 0:
        return None
    total_block_mins = therapy_mins + bath_mins + clean_mins
    cfg = resolve_hospital_timing_config(db)

    # Get compatible rooms using procedure capabilities + attached washroom rule
    all_rooms = db.scalars(
        select(Resource)
        .where(
            Resource.type == "ROOM",
            Resource.voided_at.is_(None),
        )
        .order_by(Resource.code)
    ).all()
    rooms = [r for r in all_rooms if room_supports_procedure(r, proc)]
    if preferred_room_id:
        rooms.sort(key=lambda r: (0 if r.id == preferred_room_id else 1, r.code))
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

    window_start = cfg["open_time"]
    window_end = cfg["close_time"]
    if proc.allowed_time_window_start and proc.allowed_time_window_start > window_start:
        window_start = proc.allowed_time_window_start
    if getattr(proc, "is_fitness_checked", False) and proc.allowed_time_window_end and proc.allowed_time_window_end < datetime.time(16, 0):
        window_end = min(window_end, proc.allowed_time_window_end)

    pat_avail = get_active_patient_availability(db, patient_uhid)
    if pat_avail:
        if pat_avail.preferred_start_time > window_start:
            window_start = pat_avail.preferred_start_time
        if pat_avail.preferred_end_time < window_end:
            window_end = pat_avail.preferred_end_time
    elif preferred_window:
        pref_u = preferred_window.upper().strip()
        if pref_u == "MORNING" and cfg["break_start"]:
            window_end = min(window_end, cfg["break_start"])
        elif pref_u == "MORNING":
            window_end = min(window_end, datetime.time(13, 0))
        elif pref_u == "AFTERNOON" and cfg["break_end"]:
            window_start = max(window_start, cfg["break_end"])
        elif pref_u == "AFTERNOON":
            window_start = max(window_start, datetime.time(13, 0))

    break_start = cfg["break_start"]
    break_end = cfg["break_end"]
    bs_min = break_start.hour * 60 + break_start.minute if break_start else None
    be_min = break_end.hour * 60 + break_end.minute if break_end else None

    cur_date = start_date
    days_checked = 0
    pat_stay_mins = therapy_mins + bath_mins

    while days_checked < max_days_horizon:
        if pat_avail:
            ok_day, _ = date_matches_patient_availability(cur_date, pat_avail)
            if not ok_day:
                cur_date += datetime.timedelta(days=1)
                days_checked += 1
                continue

        # Fast batch scan across all 6 rooms & therapists for cur_date (respects break & closing)
        batch = generate_bookable_slots(
            db=db,
            target_date=cur_date,
            procedure_code=procedure_code,
            duration_minutes=therapy_mins,
            bath_minutes=bath_mins,
            patient_uhid=patient_uhid,
            preferred_therapist_id=preferred_therapist_id,
            preferred_room_id=preferred_room_id,
            step_minutes=GRID_STEP_MINUTES,
        )
        raw_slots = batch.get("slots", [])

        # Order candidate time slots (prioritize exact_start_time if requested)
        ordered_slots: list[dict[str, Any]] = []
        if exact_start_time is not None:
            ex_str = exact_start_time.strftime("%H:%M")
            for s in raw_slots:
                if s["start_time"] == ex_str:
                    s_t = datetime.time(int(s["start_time"][:2]), int(s["start_time"][3:5]))
                    stay_end_dt = datetime.datetime.combine(cur_date, s_t) + datetime.timedelta(minutes=pat_stay_mins)
                    if s_t >= window_start and stay_end_dt.date() == cur_date and stay_end_dt.time() <= window_end:
                        ordered_slots.append(s)
        for s in raw_slots:
            s_t = datetime.time(int(s["start_time"][:2]), int(s["start_time"][3:5]))
            stay_end_dt = datetime.datetime.combine(cur_date, s_t) + datetime.timedelta(minutes=pat_stay_mins)
            if s_t < window_start or stay_end_dt.date() != cur_date or stay_end_dt.time() > window_end:
                continue
            if exact_start_time is not None and s["start_time"] == exact_start_time.strftime("%H:%M"):
                continue
            ordered_slots.append(s)

        for cand in ordered_slots:
            slot_time = datetime.time(int(cand["start_time"][:2]), int(cand["start_time"][3:5]))
            cand_room_ids = [uuid.UUID(r["id"]) for r in cand.get("eligible_rooms", [])]
            cand_ther_ids = [uuid.UUID(t["id"]) for t in cand.get("eligible_therapists", [])]
            for rid in cand_room_ids:
                for tid in cand_ther_ids:
                    for eq_id in eq_candidates:
                        res, end_t = check_session_constraints(
                            db=db,
                            patient_uhid=patient_uhid,
                            procedure_code=procedure_code,
                            session_date=cur_date,
                            start_time=slot_time,
                            room_id=rid,
                            therapist_id=tid,
                            equipment_id=eq_id,
                            chaperone_name=chaperone_name,
                            duration_minutes_override=therapy_mins,
                            bath_minutes_override=bath_mins,
                        )
                        if res.all_passed:
                            return (cur_date, slot_time, end_t, rid, tid, eq_id)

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
    force_regenerate: bool = False,
    raise_on_empty: bool = True,
) -> CourseProposalResponse:
    """Generate or retrieve proposed treatment course with 6-constraint checks, strict availability sync & partial honesty."""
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
            doctor_ordered_sittings=total_sittings if consultation_id else None,
            completed_sittings=0,
            status="PROPOSED",
            is_demo=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(course)
        db.flush()

    pat_avail = get_active_patient_availability(db, patient_uhid)
    therapy_mins, bath_mins, clean_mins = resolve_session_timings(db, proc, course)
    pat_stay_mins = therapy_mins + bath_mins

    # Invalidate & wipe stale PROPOSED sessions if PatientAvailability changed, sessions conflict with
    # patient availability/timings, Supervisor updated total_sittings, or force_regenerate=True.
    active_sessions = [s for s in course.sessions if s.status != "CANCELLED" and s.voided_at is None]
    proposed_only = [s for s in active_sessions if s.status == "PROPOSED"]
    locked_sessions = [s for s in active_sessions if s.status != "PROPOSED"]

    should_regen = force_regenerate
    if proposed_only and not locked_sessions and not should_regen:
        if len(proposed_only) != course.total_sittings:
            should_regen = True
        elif pat_avail:
            avail_ts = pat_avail.updated_at or pat_avail.created_at
            for ps in proposed_only:
                ok_fit, _ = session_fits_patient_availability(
                    ps.session_date, ps.start_time, pat_stay_mins, pat_avail
                )
                if not ok_fit:
                    should_regen = True
                    break
                if avail_ts and ps.updated_at and avail_ts > ps.updated_at:
                    should_regen = True
                    break

    if should_regen and proposed_only and not locked_sessions:
        p_ids = [s.id for s in proposed_only]
        db.execute(delete(Reservation).where(Reservation.session_id.in_(p_ids)))
        for s in list(proposed_only):
            db.delete(s)
        db.flush()
        db.expire(course, ["sessions"])
        active_sessions = []

    unscheduled_sittings: list[dict[str, Any]] = []
    if not active_sessions:
        today_d = today_ist()
        base_start = getattr(course, "preferred_start_date", None) or today_d
        if base_start < today_d:
            base_start = today_d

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
                duration_minutes_override=therapy_mins,
                bath_minutes_override=bath_mins,
            )
            if not slot:
                unscheduled_sittings.append({
                    "sitting_number": sitting_num,
                    "attempted_from": start_date.isoformat(),
                    "reason": (
                        f"No slot matching patient availability ({', '.join(pat_avail.available_days)} · "
                        f"{pat_avail.preferred_start_time.strftime('%H:%M')}–{pat_avail.preferred_end_time.strftime('%H:%M')}) "
                        f"found within 30 days from {start_date.isoformat()}."
                        if pat_avail
                        else f"No conflict-free slot found within 30 days from {start_date.isoformat()} satisfying room, therapist, break, closing, and availability rules."
                    ),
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
                planned_duration_minutes=therapy_mins,
                planned_bath_minutes=bath_mins,
                planned_cleaning_minutes=clean_mins,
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
        db.expire(course, ["sessions"])
        if created_count == 0 and unscheduled_sittings:
            course.availability_sync_status = "NEEDS_REPROPOSAL"
            course.availability_synced_at = datetime.datetime.now(datetime.timezone.utc)
            course.updated_by = user_id
            db.commit()
            db.refresh(course)
            if raise_on_empty:
                raise SchedulingConstraintError(
                    f"No feasible slot could be found for sitting 1 of {proc.code}: {unscheduled_sittings[0]['reason']}"
                )
        else:
            course.availability_sync_status = "SYNCED"
            course.availability_synced_at = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
            db.refresh(course)

    # Format output with 6 constraint checks
    session_items: list[ProposedSessionItem] = []
    all_feasible = True
    blocking_msg = None

    display_sessions = [s for s in course.sessions if s.status != "CANCELLED" and s.voided_at is None]
    for s in display_sessions:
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
        s_t, s_b, s_c = resolve_session_timings(db, proc, course, s)
        ok_pat, _ = session_fits_patient_availability(s.session_date, s.start_time, s_t + s_b, pat_avail)
        if not checks.all_passed or not ok_pat:
            all_feasible = False
            if not blocking_msg:
                blocking_msg = "; ".join(checks.reasons) if checks.reasons else "Outside patient availability window."

        session_items.append(
            ProposedSessionItem(
                id=s.id,
                sitting_number=s.sitting_number,
                session_date=s.session_date,
                weekday=WEEKDAY_CODES[s.session_date.weekday()],
                start_time=s.start_time.strftime("%H:%M"),
                end_time=s.end_time.strftime("%H:%M"),
                planned_duration_minutes=s_t,
                planned_bath_minutes=s_b,
                planned_cleaning_minutes=s_c,
                room_id=s.room_id,
                room_name=s.room.name if s.room else "Room",
                room_code=s.room.code if s.room else "",
                therapist_id=s.therapist_id,
                therapist_name=s.therapist.name if s.therapist else "Therapist",
                equipment_id=s.equipment_id,
                equipment_name=s.equipment.name if s.equipment else None,
                status=s.status,
                version=s.version,
                matches_patient_availability=ok_pat,
                checks=checks,
            )
        )

    scheduled_nums = {s.sitting_number for s in display_sessions}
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
        doctor_ordered_sittings=getattr(course, "doctor_ordered_sittings", None),
        frequency=(getattr(course, "frequency", "DAILY") or "DAILY").upper(),
        custom_duration_minutes=getattr(course, "custom_duration_minutes", None),
        effective_duration_minutes=therapy_mins,
        effective_bath_minutes=bath_mins,
        fixed_cleaning_minutes=clean_mins,
        booking_source=getattr(course, "booking_source", "DOCTOR_ORDER") or "DOCTOR_ORDER",
        availability_sync_status=getattr(course, "availability_sync_status", "SYNCED") or "SYNCED",
        patient_availability=serialize_patient_availability(pat_avail),
        next_matching_dates=list_matching_dates_for_availability(pat_avail, from_date=today_ist(), count=8),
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
    """Return all alternative slots passing all constraints (including break & closing rules) for editing one session."""
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    course = ses.course
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    all_rooms = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None)).order_by(Resource.code)
    ).all()
    rooms = [r for r in all_rooms if room_supports_procedure(r, proc)]
    therapists = db.scalars(
        select(Resource).where(Resource.type == "THERAPIST", Resource.voided_at.is_(None)).order_by(Resource.code)
    ).all()

    cfg = resolve_hospital_timing_config(db)
    therapy_mins, bath_mins, clean_mins = resolve_session_timings(db, proc, course, ses)
    total_block = therapy_mins + bath_mins + clean_mins
    window_start = cfg["open_time"]
    window_end = cfg["close_time"]
    break_start = cfg["break_start"]
    break_end = cfg["break_end"]
    bs_min = break_start.hour * 60 + break_start.minute if break_start else None
    be_min = break_end.hour * 60 + break_end.minute if break_end else None

    cur_min = window_start.hour * 60 + window_start.minute
    max_min = window_end.hour * 60 + window_end.minute - total_block

    feasible_slots: list[FeasibleSlotItem] = []

    while cur_min <= max_min:
        if bs_min is not None and be_min is not None and (cur_min < be_min and (cur_min + total_block) > bs_min):
            cur_min += GRID_STEP_MINUTES
            continue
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
            duration_mins, bath_mins, fixed_clean_mins = resolve_session_timings(db, proc, course, ses)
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
                duration_minutes_override=duration_mins,
                bath_minutes_override=bath_mins,
            )
            if not checks.all_passed:
                if not checks.occupancy_buffer_ok or any("occupied" in r.lower() or "reserved" in r.lower() for r in checks.reasons):
                    raise SlotConflictError("This slot was just taken by another user. Please reload and select an alternative.")
                raise SchedulingConstraintError(f"Sitting {ses.sitting_number} failed checks: {'; '.join(checks.reasons)}")

            start_dt = _to_ist_datetime(ses.session_date, ses.start_time)
            end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
            ses_room = db.get(Resource, ses.room_id) if ses.room_id else None
            ses_clean = getattr(ses_room, "cleaning_buffer_minutes", None) if ses_room else None
            eff_clean = max(fixed_clean_mins, ses_clean if (ses_clean is not None and ses_clean > 0) else fixed_clean_mins)
            room_end_dt = start_dt + datetime.timedelta(minutes=duration_mins + bath_mins + eff_clean)

            ses.planned_duration_minutes = duration_mins
            ses.planned_bath_minutes = bath_mins
            ses.planned_cleaning_minutes = eff_clean

            # 1. Room reservation (full occupancy buffer: therapy + bath + fixed 10m cleaning)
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

        ordered_ses = sorted([s for s in course.sessions if s.status == "SCHEDULED"], key=lambda x: (x.session_date, x.start_time))
        if ordered_ses:
            first_ses = ordered_ses[0]
            r_name = first_ses.room.name if first_ses.room else "Panchakarma Suite"
            next_msg = (
                f"Arrive 10 minutes before {first_ses.start_time.strftime('%H:%M')} on {first_ses.session_date.isoformat()} "
                f"at {r_name}. Wear comfortable cotton attire for {proc.name_en}."
            )
            course.next_step_summary = next_msg
            create_patient_notification(
                db=db,
                uhid=course.patient_uhid,
                kind="BOOKING_CONFIRMED",
                title=f"{proc.name_en} Schedule Confirmed ({len(ordered_ses)} sitting(s))",
                message=next_msg,
                course_id=course.id,
                session_id=first_ses.id,
                user_id=user_id,
                device_id=device_id,
            )

        # Commit transaction - PostgreSQL exclusion constraint will fire here if overlapping!
        db.commit()
        db.refresh(course)
        return course

    except IntegrityError as exc:
        db.rollback()
        orig = getattr(exc, "orig", None)
        pgcode = getattr(orig, "pgcode", None)
        if pgcode == EXCLUSION_VIOLATION:
            raise SlotConflictError("This slot was just taken by another user. Please reload and select an alternative.")
        raise


def _dt_to_utc_minutes(dt: datetime.datetime, target_date: datetime.date) -> int:
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.timezone.utc)
    else:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    day_zero = datetime.datetime.combine(target_date, datetime.time(0, 0), tzinfo=datetime.timezone.utc)
    return int((dt - day_zero).total_seconds() // 60)


def generate_bookable_slots(
    db: Session,
    target_date: datetime.date,
    procedure_code: str,
    duration_minutes: int | None = None,
    bath_minutes: int | None = None,
    patient_uhid: str | None = None,
    therapist_gender_pref: str | None = None,
    preferred_therapist_id: uuid.UUID | None = None,
    preferred_room_id: uuid.UUID | None = None,
    step_minutes: int | None = None,
) -> dict[str, Any]:
    """Fast 6-room slot discovery respecting hospital open/break/closing times, therapists & 10m cleaning."""
    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code, Procedure.voided_at.is_(None))).first()
    if not proc:
        raise HTTPException(status_code=404, detail=f"Procedure '{procedure_code}' not found.")

    cfg = resolve_hospital_timing_config(db)
    therapy_mins, bath_mins, clean_mins = resolve_session_timings(
        db=db,
        proc=proc,
        duration_override=duration_minutes,
        bath_override=bath_minutes,
    )
    total_room_block = therapy_mins + bath_mins + clean_mins

    all_rooms = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None)).order_by(Resource.code)
    ).all()
    rooms = [r for r in all_rooms if room_supports_procedure(r, proc)]
    if preferred_room_id:
        rooms = [r for r in rooms if r.id == preferred_room_id] or rooms

    all_therapists = db.scalars(
        select(Resource).where(Resource.type == "THERAPIST", Resource.voided_at.is_(None)).order_by(Resource.code)
    ).all()
    prof_map = {
        p.resource_id: p
        for p in db.scalars(select(TherapistProfile).where(TherapistProfile.voided_at.is_(None))).all()
    }

    pat_gender = "UNKNOWN"
    if patient_uhid:
        pat = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
        if pat and pat.gender:
            pat_gender = pat.gender.upper()

    req_gender = therapist_gender_pref.upper().strip() if therapist_gender_pref else None
    if pat_gender == "FEMALE" and not req_gender:
        req_gender = "FEMALE"

    eligible_therapists: list[tuple[Resource, TherapistProfile]] = []
    for t in all_therapists:
        p = prof_map.get(t.id)
        if not p:
            continue
        if getattr(p, "is_on_leave", False) and (not getattr(p, "leave_until", None) or target_date <= p.leave_until):
            continue
        quals = p.qualifications or []
        if "ALL" not in quals and proc.code not in quals:
            continue
        if req_gender and req_gender != "ANY" and (p.gender or "").upper() != req_gender:
            continue
        if preferred_therapist_id and t.id != preferred_therapist_id:
            continue
        eligible_therapists.append((t, p))

    day_start_dt = _to_ist_datetime(target_date, datetime.time(0, 0))
    day_end_dt = day_start_dt + datetime.timedelta(days=1)

    day_reservations = db.scalars(
        select(Reservation).where(
            Reservation.voided_at.is_(None),
            Reservation.time_range.op("&&")(_build_tsrange_str(day_start_dt, day_end_dt)),
        )
    ).all()

    room_busy: dict[uuid.UUID, list[tuple[int, int]]] = {r.id: [] for r in rooms}
    ther_busy: dict[uuid.UUID, list[tuple[int, int]]] = {t.id: [] for t, _ in eligible_therapists}
    pat_busy: list[tuple[int, int]] = []

    for resv in day_reservations:
        tr = resv.time_range
        if not tr or not tr.lower or not tr.upper:
            continue
        s_m = _dt_to_utc_minutes(tr.lower, target_date)
        e_m = _dt_to_utc_minutes(tr.upper, target_date)
        if resv.resource_id in room_busy:
            room_busy[resv.resource_id].append((s_m, e_m))
        if resv.resource_id in ther_busy:
            ther_busy[resv.resource_id].append((s_m, e_m))
        if patient_uhid and resv.patient_uhid == patient_uhid:
            pat_busy.append((s_m, e_m))

    day_maint = db.scalars(
        select(RoomMaintenance).where(
            RoomMaintenance.room_id.in_([r.id for r in rooms]) if rooms else False,
            RoomMaintenance.status.in_(["SCHEDULED", "ACTIVE"]),
            RoomMaintenance.voided_at.is_(None),
            RoomMaintenance.start_at < day_end_dt,
            RoomMaintenance.end_at > day_start_dt,
        )
    ).all() if rooms else []
    for m in day_maint:
        room_busy.setdefault(m.room_id, []).append(
            (_dt_to_utc_minutes(m.start_at, target_date), _dt_to_utc_minutes(m.end_at, target_date))
        )

    day_sessions = db.scalars(
        select(SchedSession).where(
            SchedSession.session_date == target_date,
            SchedSession.status.notin_(["CANCELLED", "MISSED"]),
            SchedSession.voided_at.is_(None),
        )
    ).all()
    ther_day_count: dict[uuid.UUID, int] = {}
    shared_wash_busy: dict[str, list[tuple[int, int]]] = {}
    room_by_id = {r.id: r for r in all_rooms}
    for s in day_sessions:
        ther_day_count[s.therapist_id] = ther_day_count.get(s.therapist_id, 0) + 1
        sr = room_by_id.get(s.room_id)
        sw_id = getattr(sr, "shared_washroom_id", None) if sr else None
        sb_mins = getattr(s, "planned_bath_minutes", None)
        if sw_id and sb_mins and sb_mins > 0:
            ws = s.end_time.hour * 60 + s.end_time.minute
            shared_wash_busy.setdefault(str(sw_id), []).append((ws, ws + sb_mins))

    hosp_open_m = cfg["open_time"].hour * 60 + cfg["open_time"].minute
    hosp_close_m = cfg["close_time"].hour * 60 + cfg["close_time"].minute
    bs_m = (cfg["break_start"].hour * 60 + cfg["break_start"].minute) if cfg["break_start"] else None
    be_m = (cfg["break_end"].hour * 60 + cfg["break_end"].minute) if cfg["break_end"] else None

    if proc.allowed_time_window_start:
        hosp_open_m = max(hosp_open_m, proc.allowed_time_window_start.hour * 60 + proc.allowed_time_window_start.minute)
    if getattr(proc, "is_fitness_checked", False) and proc.allowed_time_window_end and proc.allowed_time_window_end < datetime.time(16, 0):
        hosp_close_m = min(hosp_close_m, proc.allowed_time_window_end.hour * 60 + proc.allowed_time_window_end.minute)

    pat_avail = get_active_patient_availability(db, patient_uhid) if patient_uhid else None
    day_matches_pat, day_warning = (
        date_matches_patient_availability(target_date, pat_avail) if pat_avail else (True, None)
    )
    pat_stay_mins = therapy_mins + bath_mins

    # Step by full room block (therapy + bath + cleaning) by default so slots never overlap (e.g., 08:00-08:40, 08:40-09:20).
    effective_step = step_minutes if (step_minutes is not None and step_minutes > 0) else max(10, total_room_block)

    # Do not offer past slots for today (require >= 10 mins lead time in IST)
    now_local = now_ist()
    min_start_m = hosp_open_m
    if target_date == now_local.date():
        lead_m = now_local.hour * 60 + now_local.minute + 10
        offset = max(0, lead_m - hosp_open_m)
        step_idx = (offset + effective_step - 1) // effective_step
        min_start_m = hosp_open_m + step_idx * effective_step

    def _overlaps(intervals: list[tuple[int, int]], s: int, e: int) -> bool:
        return any(s < ie and e > is_ for is_, ie in intervals)

    slots: list[dict[str, Any]] = []
    max_start_m = hosp_close_m - total_room_block
    m = min_start_m
    while m <= max_start_m:
        therapy_end_m = m + therapy_mins
        room_end_m = m + total_room_block

        # Enforce hospital break rule — jump cleanly to break end so afternoon slots start right on time
        if bs_m is not None and be_m is not None and (m < be_m and room_end_m > bs_m):
            m = max(m + effective_step, be_m)
            continue

        # Check patient self-overlap
        if pat_busy and _overlaps(pat_busy, m, therapy_end_m):
            m += effective_step
            continue

        free_rooms: list[Resource] = []
        for r in rooms:
            ro = (r.open_time.hour * 60 + r.open_time.minute) if r.open_time else 0
            rc = (r.close_time.hour * 60 + r.close_time.minute) if r.close_time else 1440
            if m < ro or room_end_m > rc:
                continue
            r_clean = max(clean_mins, r.cleaning_buffer_minutes or clean_mins)
            r_occ_end = m + therapy_mins + bath_mins + r_clean
            if r_occ_end > hosp_close_m or (bs_m is not None and be_m is not None and m < be_m and r_occ_end > bs_m):
                continue
            if _overlaps(room_busy.get(r.id, []), m, r_occ_end):
                continue
            sw_id = getattr(r, "shared_washroom_id", None)
            if sw_id and bath_mins > 0 and _overlaps(shared_wash_busy.get(str(sw_id), []), therapy_end_m, therapy_end_m + bath_mins):
                continue
            free_rooms.append(r)

        if not free_rooms:
            m += effective_step
            continue

        free_therapists: list[Resource] = []
        for t, p in eligible_therapists:
            ts = p.shift_start.hour * 60 + p.shift_start.minute
            te = p.shift_end.hour * 60 + p.shift_end.minute
            if m < ts or therapy_end_m > te:
                continue
            if ther_day_count.get(t.id, 0) >= (p.max_sessions_per_day or 10):
                continue
            if _overlaps(ther_busy.get(t.id, []), m, therapy_end_m):
                continue
            free_therapists.append(t)

        if free_therapists:
            st_t = datetime.time(m // 60, m % 60)
            et_t = datetime.time(therapy_end_m // 60, therapy_end_m % 60)
            occ_t = datetime.time(room_end_m // 60, room_end_m % 60)
            matches_pref = True
            if pat_avail:
                matches_pref, _ = session_fits_patient_availability(target_date, st_t, pat_stay_mins, pat_avail)
            slots.append({
                "start_time": st_t.strftime("%H:%M"),
                "end_time": et_t.strftime("%H:%M"),
                "room_block_end_time": occ_t.strftime("%H:%M"),
                "period": "MORNING" if st_t < datetime.time(13, 0) else "AFTERNOON",
                "matches_patient_pref": matches_pref,
                "available_room_count": len(free_rooms),
                "available_therapist_count": len(free_therapists),
                "sample_room_id": str(free_rooms[0].id),
                "sample_room_name": free_rooms[0].name,
                "sample_therapist_id": str(free_therapists[0].id),
                "sample_therapist_name": free_therapists[0].name,
                "eligible_rooms": [{"id": str(r.id), "code": r.code, "name": r.name} for r in free_rooms],
                "eligible_therapists": [{"id": str(t.id), "code": t.code, "name": t.name} for t in free_therapists],
            })
        m += effective_step

    avail_span_mins = max(0, (hosp_close_m - hosp_open_m) - ((be_m - bs_m) if (bs_m is not None and be_m is not None and be_m > bs_m) else 0))
    theoretical_daily_capacity = len(all_rooms) * (avail_span_mins // max(1, total_room_block))

    return {
        "date": target_date.isoformat(),
        "date_matches_patient_availability": day_matches_pat,
        "availability_warning": day_warning,
        "patient_availability": serialize_patient_availability(pat_avail),
        "next_matching_dates": list_matching_dates_for_availability(pat_avail, from_date=today_ist(), count=8)
        if pat_avail
        else [],
        "hospital_timings": {
            "open_time": cfg["open_time"].strftime("%H:%M"),
            "break_start": cfg["break_start"].strftime("%H:%M") if cfg["break_start"] else None,
            "break_end": cfg["break_end"].strftime("%H:%M") if cfg["break_end"] else None,
            "close_time": cfg["close_time"].strftime("%H:%M"),
            "default_duration_minutes": cfg["default_duration_minutes"],
            "fixed_cleaning_minutes": cfg["fixed_cleaning_minutes"],
            "default_bath_minutes": cfg["default_bath_minutes"],
        },
        "procedure": {
            "code": proc.code,
            "name_en": proc.name_en,
            "allow_direct_booking": getattr(proc, "allow_direct_booking", True),
            "therapy_minutes": therapy_mins,
            "bath_minutes": bath_mins,
            "cleaning_minutes": clean_mins,
            "total_room_block_minutes": total_room_block,
        },
        "summary": {
            "total_rooms": len(all_rooms),
            "compatible_rooms": len(rooms),
            "theoretical_daily_capacity": theoretical_daily_capacity,
            "booked_sessions_today": len(day_sessions),
            "open_time_windows": len(slots),
        },
        "slots": slots,
    }


def reserve_direct_panchakarma_slot(
    db: Session,
    patient_uhid: str,
    procedure_code: str,
    session_date: datetime.date,
    start_time: datetime.time,
    sittings_count: int = 1,
    duration_minutes_override: int | None = None,
    therapist_gender_pref: str | None = None,
    preferred_room_id: uuid.UUID | None = None,
    preferred_therapist_id: uuid.UUID | None = None,
    course_id: str | None = None,
    booking_source: str = "DIRECT_PATIENT",
    notes: str | None = None,
    user_id: str = "patient_portal",
    device_id: str = "patient_web",
    auto_commit: bool = True,
) -> dict[str, Any]:
    """Atomically book 1..N Panchakarma slots directly across the 6 rooms (with PG exclusion lock)."""
    patient = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    proc = db.scalars(select(Procedure).where(Procedure.code == procedure_code, Procedure.voided_at.is_(None))).first()
    if not proc:
        raise HTTPException(status_code=404, detail=f"Procedure '{procedure_code}' not found.")

    if booking_source == "DIRECT_PATIENT" and not getattr(proc, "allow_direct_booking", True) and not course_id:
        raise SchedulingConstraintError(
            f"{proc.name_en} requires an Ayurvedic doctor screening before scheduling. Please book a Doctor Consultation first."
        )

    course = None
    if course_id:
        course = db.scalars(
            select(Course).where(Course.course_id == course_id, Course.patient_uhid == patient_uhid, Course.voided_at.is_(None))
        ).first()
        if not course:
            raise HTTPException(status_code=404, detail="Treatment course not found for this patient.")
    else:
        course = Course(
            course_id=generate_course_id(db),
            patient_uhid=patient_uhid,
            procedure_code=procedure_code,
            total_sittings=max(1, min(21, sittings_count)),
            completed_sittings=0,
            status="SCHEDULED",
            booking_source=booking_source,
            priority="ROUTINE",
            frequency="DAILY",
            preferred_start_date=session_date,
            preferred_window="MORNING" if start_time < datetime.time(13, 0) else "AFTERNOON",
            custom_duration_minutes=duration_minutes_override,
            supervisor_notes=notes,
            approved_by=user_id,
            approved_at=datetime.datetime.now(datetime.timezone.utc),
            patient_acknowledged=True,
            acknowledged_at=datetime.datetime.now(datetime.timezone.utc),
            is_demo=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(course)
        db.flush()

    therapy_mins, bath_mins, clean_mins = resolve_session_timings(
        db=db, proc=proc, course=course, duration_override=duration_minutes_override
    )

    all_rooms = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None)).order_by(Resource.code)).all()
    rooms = [r for r in all_rooms if room_supports_procedure(r, proc)]
    if preferred_room_id:
        rooms.sort(key=lambda r: (0 if r.id == preferred_room_id else 1, r.code))

    all_therapists = db.scalars(select(Resource).where(Resource.type == "THERAPIST", Resource.voided_at.is_(None)).order_by(Resource.code)).all()
    prof_map = {
        p.resource_id: p
        for p in db.scalars(select(TherapistProfile).where(TherapistProfile.voided_at.is_(None))).all()
    }
    req_g = therapist_gender_pref.upper().strip() if therapist_gender_pref else None
    if patient.gender and patient.gender.upper() == "FEMALE" and not req_g:
        req_g = "FEMALE"

    therapists = [
        t for t in all_therapists
        if (pr := prof_map.get(t.id)) is not None and (not req_g or req_g == "ANY" or (pr.gender or "").upper() == req_g)
    ]
    if preferred_therapist_id:
        therapists.sort(key=lambda t: (0 if t.id == preferred_therapist_id else 1, t.code))

    existing_max_sitting = max((s.sitting_number for s in course.sessions), default=0)
    target_count = 1 if course_id else max(1, min(21, sittings_count))
    rest_days = proc.rest_days_between or 0
    step_days = max(1, 1 + rest_days)
    pat_avail = get_active_patient_availability(db, patient_uhid)

    booked_sessions: list[SchedSession] = []
    next_candidate_date = session_date
    try:
        for idx in range(target_count):
            cur_date = next_candidate_date
            if idx > 0 and pat_avail:
                for _ in range(60):
                    ok_d, _ = date_matches_patient_availability(cur_date, pat_avail)
                    if ok_d:
                        break
                    cur_date += datetime.timedelta(days=1)
            placed = None
            last_reason = "No compatible room or therapist available at this time."
            for r in rooms:
                for t in therapists:
                    checks, end_t = check_session_constraints(
                        db=db,
                        patient_uhid=patient_uhid,
                        procedure_code=procedure_code,
                        session_date=cur_date,
                        start_time=start_time,
                        room_id=r.id,
                        therapist_id=t.id,
                        duration_minutes_override=therapy_mins,
                        bath_minutes_override=bath_mins,
                        ignore_patient_pref_window=True,
                    )
                    if checks.all_passed:
                        placed = (r, t, end_t)
                        break
                    elif checks.reasons:
                        last_reason = checks.reasons[0]
                if placed:
                    break

            if not placed:
                if idx == 0:
                    raise SlotConflictError(f"Selected slot {start_time.strftime('%H:%M')} on {cur_date.isoformat()} is no longer available: {last_reason}")
                # For subsequent multi-day sittings, auto-fallback to earliest open slot honoring patient availability
                fallback = find_earliest_feasible_slot(
                    db=db,
                    patient_uhid=patient_uhid,
                    procedure_code=procedure_code,
                    start_date=cur_date,
                    max_days_horizon=35,
                    duration_minutes_override=therapy_mins,
                    bath_minutes_override=bath_mins,
                    preferred_room_id=preferred_room_id,
                    preferred_therapist_id=preferred_therapist_id,
                )
                if not fallback:
                    break
                f_date, f_start, f_end, f_rid, f_tid, _ = fallback
                r = db.get(Resource, f_rid)
                t = db.get(Resource, f_tid)
                ses_date = f_date
                ses_start = f_start
                ses_end = f_end
            else:
                r, t, ses_end = placed
                ses_date = cur_date
                ses_start = start_time

            next_candidate_date = ses_date + datetime.timedelta(days=step_days)

            sitting_num = existing_max_sitting + idx + 1
            ses = SchedSession(
                session_id=generate_session_id(db, ses_date),
                course_id=course.id,
                sitting_number=sitting_num,
                session_date=ses_date,
                start_time=ses_start,
                end_time=ses_end,
                room_id=r.id,
                therapist_id=t.id,
                planned_duration_minutes=therapy_mins,
                planned_bath_minutes=bath_mins,
                planned_cleaning_minutes=clean_mins,
                status="SCHEDULED",
                patient_acknowledged=True,
                acknowledged_at=datetime.datetime.now(datetime.timezone.utc),
                patient_next_step=(
                    f"Arrive 10 mins before {ses_start.strftime('%H:%M')} at {r.name}. "
                    f"Duration: {therapy_mins}m therapy + {bath_mins}m bath + {clean_mins}m room sanitizing."
                ),
                version=1,
                is_demo=False,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(ses)
            db.flush()

            start_dt = _to_ist_datetime(ses_date, ses_start)
            end_dt = start_dt + datetime.timedelta(minutes=therapy_mins)
            eff_clean = max(clean_mins, r.cleaning_buffer_minutes or clean_mins)
            room_end_dt = start_dt + datetime.timedelta(minutes=therapy_mins + bath_mins + eff_clean)

            db.add(Reservation(
                session_id=ses.id, resource_id=r.id, patient_uhid=None,
                time_range=_build_tsrange_str(start_dt, room_end_dt),
                reservation_type="ROOM", is_demo=False, created_by=user_id, created_device=device_id, updated_by=user_id,
            ))
            db.add(Reservation(
                session_id=ses.id, resource_id=t.id, patient_uhid=None,
                time_range=_build_tsrange_str(start_dt, end_dt),
                reservation_type="THERAPIST", is_demo=False, created_by=user_id, created_device=device_id, updated_by=user_id,
            ))
            db.add(Reservation(
                session_id=ses.id, resource_id=None, patient_uhid=patient_uhid,
                time_range=_build_tsrange_str(start_dt, end_dt),
                reservation_type="PATIENT", is_demo=False, created_by=user_id, created_device=device_id, updated_by=user_id,
            ))
            booked_sessions.append(ses)

        if booked_sessions:
            first = booked_sessions[0]
            first_room = db.get(Resource, first.room_id)
            course.status = "SCHEDULED" if len(course.sessions) >= course.total_sittings else "PARTIAL"
            course.next_step_summary = (
                f"Next: Visit {first_room.name if first_room else 'Therapy Room'} on {first.session_date.isoformat()} "
                f"at {first.start_time.strftime('%H:%M')} for {proc.name_en} (Sitting #{first.sitting_number})."
            )
            create_patient_notification(
                db=db,
                uhid=patient_uhid,
                kind="BOOKING_CONFIRMED",
                title=f"Slot Booked: {proc.name_en} ({first.session_date.isoformat()} · {first.start_time.strftime('%H:%M')})",
                message=course.next_step_summary,
                course_id=course.id,
                session_id=first.id,
                user_id=user_id,
                device_id=device_id,
            )
            if booking_source == "DIRECT_PATIENT":
                create_staff_notification(
                    db=db,
                    kind="DIRECT_BOOKING_CREATED",
                    priority="NORMAL",
                    title=f"Direct Slot Booked: {patient.full_name} ({first_room.name if first_room else 'Suite'})",
                    message=(
                        f"{patient.full_name} ({patient_uhid}) booked {len(booked_sessions)} sitting(s) of {proc.name_en} "
                        f"starting {first.session_date.isoformat()} at {first.start_time.strftime('%H:%M')} "
                        f"in {first_room.name if first_room else 'Therapy Suite'}."
                    ),
                    target_role="SUPERVISOR",
                    patient_uhid=patient_uhid,
                    course_id=course.id,
                    session_id=first.id,
                    room_id=first.room_id,
                    action_type="OPEN_TIMELINE",
                    action_payload={"date": first.session_date.isoformat(), "course_id": course.course_id},
                    user_id=user_id,
                    device_id=device_id,
                )

        if auto_commit:
            db.commit()
            db.refresh(course)
        else:
            db.flush()
        return {
            "course_id": course.course_id,
            "booking_source": course.booking_source,
            "procedure_code": proc.code,
            "procedure_name": proc.name_en,
            "booked_count": len(booked_sessions),
            "sessions": [
                {
                    "id": str(s.id),
                    "session_code": s.session_id,
                    "sitting_number": s.sitting_number,
                    "session_date": s.session_date.isoformat(),
                    "start_time": s.start_time.strftime("%H:%M"),
                    "end_time": s.end_time.strftime("%H:%M"),
                    "room_id": str(s.room_id),
                    "room_name": (db.get(Resource, s.room_id).name if s.room_id else "Room"),
                    "therapist_name": (db.get(Resource, s.therapist_id).name if s.therapist_id else "Therapist"),
                    "planned_duration_minutes": s.planned_duration_minutes,
                    "planned_bath_minutes": s.planned_bath_minutes,
                    "planned_cleaning_minutes": s.planned_cleaning_minutes,
                    "status": s.status,
                    "next_step": s.patient_next_step,
                }
                for s in booked_sessions
            ],
        }
    except IntegrityError as exc:
        db.rollback()
        orig = getattr(exc, "orig", None)
        if getattr(orig, "pgcode", None) == EXCLUSION_VIOLATION:
            raise SlotConflictError("This slot was just reserved by someone else. Please pick another available slot.")
        raise


def sync_patient_availability_impact(
    db: Session,
    patient_uhid: str,
    avail: PatientAvailability,
    actor_id: str,
    device_id: str,
    notify_patient: bool = True,
    notify_supervisor: bool = True,
) -> dict[str, Any]:
    """Synchronize PatientAvailability changes across courses, stale proposals, booked sittings & notifications."""
    patient = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    pat_name = patient.full_name if patient else patient_uhid
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_d = today_ist()

    courses = db.scalars(
        select(Course).where(
            Course.patient_uhid == patient_uhid,
            Course.status.notin_(["COMPLETED", "CANCELLED"]),
            Course.voided_at.is_(None),
        )
    ).all()

    regenerated_courses: list[str] = []
    needs_manual_review_courses: list[str] = []
    conflicting_scheduled: list[dict[str, Any]] = []

    for c in courses:
        proc = db.scalars(select(Procedure).where(Procedure.code == c.procedure_code)).first()
        active_ses = [s for s in c.sessions if s.status != "CANCELLED" and s.voided_at is None]
        proposed_only = [s for s in active_ses if s.status == "PROPOSED"]
        booked_future = [s for s in active_ses if s.status == "SCHEDULED" and s.session_date >= today_d]

        # 1. Regenerate unreserved PROPOSED courses immediately so stale non-matching dates never linger
        if proposed_only and not any(s.status != "PROPOSED" for s in active_ses):
            try:
                prop = create_or_get_course_proposal(
                    db=db,
                    patient_uhid=patient_uhid,
                    procedure_code=c.procedure_code,
                    total_sittings=c.total_sittings,
                    consultation_id=c.consultation_id,
                    plan_id=c.plan_id,
                    user_id=actor_id,
                    device_id=device_id,
                    course_id=c.course_id,
                    force_regenerate=True,
                    raise_on_empty=False,
                )
                if prop.scheduled_count > 0:
                    regenerated_courses.append(c.course_id)
                else:
                    needs_manual_review_courses.append(c.course_id)
            except Exception:
                needs_manual_review_courses.append(c.course_id)
            continue

        # 2. Check already-SCHEDULED future sittings against new availability
        c_conflicts = 0
        for s in booked_future:
            t_m, b_m, _ = resolve_session_timings(db, proc, c, s) if proc else (30, 10, 10)
            ok_fit, reason = session_fits_patient_availability(s.session_date, s.start_time, t_m + b_m, avail)
            if not ok_fit:
                c_conflicts += 1
                conflicting_scheduled.append({
                    "course_id": c.course_id,
                    "session_id": str(s.id),
                    "sitting_number": s.sitting_number,
                    "session_date": s.session_date.isoformat(),
                    "start_time": s.start_time.strftime("%H:%M"),
                    "reason": reason,
                })
        c.availability_sync_status = "CONFLICT_WITH_AVAILABILITY" if c_conflicts > 0 else "SYNCED"
        c.availability_synced_at = now_utc
        c.updated_by = actor_id

    days_desc = ", ".join(avail.available_days or []) or "None"
    win_desc = f"{avail.preferred_start_time.strftime('%H:%M')}–{avail.preferred_end_time.strftime('%H:%M')}"
    blocked_desc = ", ".join((avail.blocked_dates or [])[:5]) + ("..." if len(avail.blocked_dates or []) > 5 else "")
    matching_dates = list_matching_dates_for_availability(avail, from_date=today_d, count=6)
    next_dates_str = ", ".join(m["label"] for m in matching_dates[:4]) or "None in next 6 months"

    if notify_supervisor:
        conflict_count = len(conflicting_scheduled)
        sup_kind = "AVAILABILITY_CONFLICT" if conflict_count > 0 else "PATIENT_AVAILABILITY_CHANGED"
        sup_prio = "HIGH" if conflict_count > 0 else "NORMAL"
        action_type = (
            "REALIGN_CONFLICTS"
            if conflict_count > 0
            else ("OPEN_NEEDS_SCHEDULING" if (courses or needs_manual_review_courses) else None)
        )
        summary_parts = [f"{pat_name} ({patient_uhid}) updated availability to {days_desc} · {win_desc}"]
        if blocked_desc:
            summary_parts.append(f"Unavailable dates: {blocked_desc}")
        if regenerated_courses:
            summary_parts.append(f"Auto-updated draft proposals for {', '.join(regenerated_courses)}")
        if needs_manual_review_courses:
            summary_parts.append(f"0 matching slots for {', '.join(needs_manual_review_courses)} — adjust sittings/duration")
        if conflict_count > 0:
            summary_parts.append(f"{conflict_count} booked sitting(s) now fall outside new availability — realign needed")

        first_conflict_course = None
        if conflicting_scheduled:
            first_conflict_cid = conflicting_scheduled[0]["course_id"]
            first_conflict_course = next((c for c in courses if c.course_id == first_conflict_cid), None)
        elif courses:
            first_conflict_course = courses[0]

        create_staff_notification(
            db=db,
            kind=sup_kind,
            priority=sup_prio,
            title=(
                f"Availability Conflict ({conflict_count}): {pat_name}"
                if conflict_count > 0
                else f"Availability Changed: {pat_name} ({days_desc} · {win_desc})"
            ),
            message=". ".join(summary_parts) + ".",
            target_role="SUPERVISOR",
            patient_uhid=patient_uhid,
            course_id=first_conflict_course.id if first_conflict_course else None,
            action_type=action_type,
            action_payload={
                "patient_uhid": patient_uhid,
                "available_days": avail.available_days,
                "preferred_start_time": avail.preferred_start_time.strftime("%H:%M"),
                "preferred_end_time": avail.preferred_end_time.strftime("%H:%M"),
                "blocked_dates": avail.blocked_dates,
                "regenerated_courses": regenerated_courses,
                "needs_manual_review_courses": needs_manual_review_courses,
                "conflicting_scheduled": conflicting_scheduled,
                "course_id": first_conflict_course.course_id if first_conflict_course else None,
            },
            user_id=actor_id,
            device_id=device_id,
        )

    if notify_patient:
        pat_title = f"Availability Saved: {days_desc} · {win_desc}"
        if conflicting_scheduled:
            pat_msg = (
                f"Your preferred schedule ({days_desc}, {win_desc}) was sent to the Panchakarma Supervisor. "
                f"{len(conflicting_scheduled)} existing booked sitting(s) fall outside your updated availability — "
                f"our Supervisor has been alerted to reschedule them."
            )
        elif regenerated_courses:
            pat_msg = (
                f"Your updated availability ({days_desc}, {win_desc}) was received by the Panchakarma Supervisor "
                f"and your pending sitting dates were updated cleanly. Next open matching dates: {next_dates_str}."
            )
        elif needs_manual_review_courses:
            pat_msg = (
                f"Your availability ({days_desc}, {win_desc}) was shared with the Panchakarma Supervisor. "
                f"Because no sittings fit inside that window yet, the Supervisor will review and adjust sittings or duration."
            )
        else:
            pat_msg = (
                f"Your therapy availability ({days_desc}, {win_desc}) is active and visible to the Panchakarma Supervisor. "
                f"Next matching dates: {next_dates_str}."
            )
        create_patient_notification(
            db=db,
            uhid=patient_uhid,
            kind="AVAILABILITY_UPDATED",
            title=pat_title,
            message=pat_msg,
            action_target="panchakarma_schedule",
            user_id=actor_id,
            device_id=device_id,
        )

    db.commit()
    return {
        "patient_uhid": patient_uhid,
        "matching_dates": matching_dates,
        "regenerated_courses": regenerated_courses,
        "needs_manual_review_courses": needs_manual_review_courses,
        "conflicting_scheduled_count": len(conflicting_scheduled),
        "conflicting_scheduled": conflicting_scheduled,
    }


def realign_course_sessions_to_availability(
    db: Session,
    course_id: str,
    user_id: str,
    device_id: str,
) -> dict[str, Any]:
    """Move future unstarted SCHEDULED sittings that violate PatientAvailability onto valid matching dates."""
    from backend.app.services.depth_scheduler_service import create_and_apply_change_set

    course = db.scalars(select(Course).where(Course.course_id == course_id, Course.voided_at.is_(None))).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    proc = db.scalars(select(Procedure).where(Procedure.code == course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    pat_avail = get_active_patient_availability(db, course.patient_uhid)
    if not pat_avail:
        return {"status": "NO_AVAILABILITY_SET", "course_id": course.course_id, "moved_count": 0}

    today_d = today_ist()
    future_sched = db.scalars(
        select(SchedSession).where(
            SchedSession.course_id == course.id,
            SchedSession.session_date >= today_d,
            SchedSession.status == "SCHEDULED",
            SchedSession.voided_at.is_(None),
        ).order_by(SchedSession.sitting_number.asc(), SchedSession.session_date.asc())
    ).all()

    conflicting: list[SchedSession] = []
    for s in future_sched:
        t_m, b_m, _ = resolve_session_timings(db, proc, course, s)
        ok_fit, _ = session_fits_patient_availability(s.session_date, s.start_time, t_m + b_m, pat_avail)
        if not ok_fit:
            conflicting.append(s)

    if not conflicting:
        course.availability_sync_status = "SYNCED"
        course.availability_synced_at = datetime.datetime.now(datetime.timezone.utc)
        db.commit()
        return {"status": "ALREADY_ALIGNED", "course_id": course.course_id, "moved_count": 0}

    t_m, b_m, _ = resolve_session_timings(db, proc, course, conflicting[0])
    # Clear old reservations for conflicting sessions first inside this transaction so new dates don't collide with self
    c_ids = [s.id for s in conflicting]
    db.execute(delete(Reservation).where(Reservation.session_id.in_(c_ids)))
    db.flush()

    rest_days = proc.rest_days_between or 0
    freq = (getattr(course, "frequency", "DAILY") or "DAILY").upper()
    freq_step = 7 if freq == "WEEKLY" else 2 if freq == "ALTERNATE_DAY" else 1
    step_days = max(freq_step, 1 + rest_days)

    cursor_date = max(today_d, getattr(course, "preferred_start_date", None) or today_d)
    items_data: list[dict[str, Any]] = []
    unmoved: list[int] = []

    for s in conflicting:
        slot = find_earliest_feasible_slot(
            db=db,
            patient_uhid=course.patient_uhid,
            procedure_code=course.procedure_code,
            start_date=cursor_date,
            max_days_horizon=35,
            preferred_window=course.preferred_window,
            preferred_therapist_id=course.preferred_therapist_id,
            duration_minutes_override=t_m,
            bath_minutes_override=b_m,
        )
        if not slot:
            unmoved.append(s.sitting_number)
            continue
        n_date, n_start, n_end, n_room_id, n_ther_id, _ = slot
        items_data.append({
            "session": s,
            "new_date": n_date,
            "new_start_time": n_start,
            "new_end_time": n_end,
            "new_room_id": n_room_id,
            "new_therapist_id": n_ther_id,
            "explanation": f"Realigned Sitting #{s.sitting_number} to match updated patient availability ({', '.join(pat_avail.available_days)}).",
        })
        cursor_date = n_date + datetime.timedelta(days=step_days)

    if not items_data:
        db.rollback()
        raise SchedulingConstraintError(
            f"Could not find replacement slots matching {', '.join(pat_avail.available_days)} · {pat_avail.preferred_start_time.strftime('%H:%M')}–{pat_avail.preferred_end_time.strftime('%H:%M')}."
        )

    cs = create_and_apply_change_set(
        db=db,
        change_type="AVAILABILITY_REALIGN",
        explanation=f"Realigned {len(items_data)} sitting(s) of {course.course_id} to updated patient availability.",
        items_data=items_data,
        user_id=user_id,
        device_id=device_id,
        is_demo=course.is_demo,
    )

    course.availability_sync_status = "NEEDS_REPROPOSAL" if unmoved else "SYNCED"
    course.availability_synced_at = datetime.datetime.now(datetime.timezone.utc)
    if items_data:
        first_item = items_data[0]
        first_room = db.get(Resource, first_item["new_room_id"])
        msg = (
            f"{len(items_data)} sitting(s) of {proc.name_en} were updated to match your availability: "
            f"next on {first_item['new_date'].isoformat()} at {first_item['new_start_time'].strftime('%H:%M')} "
            f"in {first_room.name if first_room else 'Therapy Suite'}."
        )
        course.next_step_summary = msg
        create_patient_notification(
            db=db,
            uhid=course.patient_uhid,
            kind="BOOKING_CONFIRMED",
            title=f"Schedule Updated for Your Availability · {proc.name_en}",
            message=msg,
            course_id=course.id,
            session_id=first_item["session"].id,
            user_id=user_id,
            device_id=device_id,
        )

    # Resolve open availability notifications for this patient/course
    open_notifs = db.scalars(
        select(StaffNotification).where(
            StaffNotification.patient_uhid == course.patient_uhid,
            StaffNotification.kind.in_(["AVAILABILITY_CONFLICT", "PATIENT_AVAILABILITY_CHANGED"]),
            StaffNotification.resolved_at.is_(None),
            StaffNotification.voided_at.is_(None),
        )
    ).all()
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    for n in open_notifs:
        n.resolved_at = now_utc
        n.resolved_by = user_id
        n.is_read = True
        n.read_at = n.read_at or now_utc

    db.commit()
    return {
        "status": "REALIGNED",
        "course_id": course.course_id,
        "change_set_id": cs.change_set_id,
        "moved_count": len(items_data),
        "unmoved_sittings": unmoved,
    }
