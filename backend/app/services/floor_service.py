"""Floor operations service: precheck, session states, therapist tablet, adverse events, offline sync, board, closeout (PRD Phase 2 WP2.9, WP2.10, WP2.11)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.core.config import get_settings
from backend.app.models.clinical import Vitals
from backend.app.models.floor import (
    AdverseEvent,
    Closeout,
    DailyRegisterLog,
    Hold,
    Precheck,
    ProcedureConsent,
    SessionEvent,
)
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Resource, Session as SchedSession
from backend.app.models.setting import Setting
from backend.app.schemas.floor import (
    AdverseEventResponse,
    BoardTileItem,
    CloseoutCheckResponse,
    PrecheckResponse,
)
from backend.app.services.audit import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

CASUALTY_DESK_DEFAULT = "Ext: 108 / +91-831-2404000"


def record_procedure_consent(
    db: Session,
    patient_uhid: str,
    procedure_code: str,
    consent_text: str,
    signer_name: str,
    signer_relation: str,
    witness_name: str,
    course_id: uuid.UUID | None,
    session_id: uuid.UUID | None,
    user_id: str,
    device_id: str,
) -> ProcedureConsent:
    """Record informed procedure consent prior to therapy commencement (PRD Section 9.2)."""
    consent = ProcedureConsent(
        patient_uhid=patient_uhid,
        procedure_code=procedure_code,
        course_id=course_id,
        session_id=session_id,
        consent_text=consent_text,
        signer_name=signer_name,
        signer_relation=signer_relation,
        witness_name=witness_name,
        signed_at=datetime.datetime.now(datetime.timezone.utc),
        is_demo=False,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(consent)
    db.commit()
    db.refresh(consent)
    return consent


def perform_precheck(
    db: Session,
    session_id: uuid.UUID,
    identity_confirmed: bool,
    last_meal_time: datetime.datetime,
    last_meal_type: str,
    consent_id: uuid.UUID | None,
    vitals_id: uuid.UUID | None,
    notes: str | None,
    user_id: str,
    device_id: str,
    arrival_bp_sys: int | None = None,
    arrival_bp_dia: int | None = None,
    arrival_pulse: int | None = None,
    arrival_temp_c: float | None = None,
    auto_confirm_consent: bool = False,
) -> PrecheckResponse:
    """Pre-procedure check by supervisor (PRD Section 9.2).

    If out-of-range vitals, recent meal outside window, missing checklist or missing consent:
    puts patient on HOLD and alerts the doctor.
    """
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    proc = db.scalars(select(Procedure).where(Procedure.code == ses.course.procedure_code)).first()
    if not proc:
        raise HTTPException(status_code=404, detail="Procedure not found.")

    failure_reasons: list[str] = []

    # 1. Identity confirmed check
    if not identity_confirmed:
        failure_reasons.append("Patient identity could not be confirmed.")

    # 2. Meal window check
    now = datetime.datetime.now(datetime.timezone.utc)
    if last_meal_time.tzinfo is None:
        last_meal_time = last_meal_time.replace(tzinfo=datetime.timezone.utc)
    elapsed_meal_hours = (now - last_meal_time).total_seconds() / 3600.0

    if last_meal_type == "HEAVY" and elapsed_meal_hours < 4.0:
        failure_reasons.append(
            f"Heavy meal was consumed {elapsed_meal_hours:.1f} hours ago (minimum 4.0 hours required for {proc.code})."
        )
    elif last_meal_type == "LIGHT" and elapsed_meal_hours < 2.0:
        failure_reasons.append(
            f"Light meal was consumed {elapsed_meal_hours:.1f} hours ago (minimum 2.0 hours required for {proc.code})."
        )

    # 3. Procedure consent check
    consent = None
    if consent_id:
        consent = db.scalars(select(ProcedureConsent).where(ProcedureConsent.id == consent_id)).first()
    else:
        consent = db.scalars(
            select(ProcedureConsent).where(
                ProcedureConsent.patient_uhid == ses.course.patient_uhid,
                ProcedureConsent.procedure_code == proc.code,
                ProcedureConsent.voided_at.is_(None),
            )
        ).first()

    if not consent and auto_confirm_consent and not proc.is_fitness_checked and identity_confirmed:
        pat = db.scalars(select(Patient).where(Patient.uhid == ses.course.patient_uhid)).first()
        consent = ProcedureConsent(
            patient_uhid=ses.course.patient_uhid,
            procedure_code=proc.code,
            course_id=ses.course_id,
            session_id=ses.id,
            consent_text=f"Informed consent confirmed at Panchakarma room check-in for {proc.name_en}.",
            signer_name=pat.full_name if pat else ses.course.patient_uhid,
            signer_relation="SELF",
            witness_name=user_id,
            signed_at=now,
            is_demo=ses.is_demo,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(consent)
        db.flush()

    if not consent:
        failure_reasons.append(f"Signed informed procedure consent is missing for {proc.code}.")

    # 4. Vitals check (OPD Vitals OR Direct-Arrival Floor Baseline Vitals)
    from backend.app.models.clinical_depth import PostProcedureVitals

    vitals = None
    has_floor_vitals = False
    if vitals_id:
        vitals = db.scalars(select(Vitals).where(Vitals.id == vitals_id)).first()
    else:
        # Check for vitals recorded today for this patient
        today_start = datetime.datetime.combine(datetime.date.today(), datetime.time.min).replace(tzinfo=datetime.timezone.utc)
        vitals = db.scalars(
            select(Vitals).where(
                Vitals.patient_uhid == ses.course.patient_uhid,
                Vitals.created_at >= today_start,
                Vitals.voided_at.is_(None),
            ).order_by(Vitals.created_at.desc())
        ).first()

    if not vitals and (arrival_bp_sys is not None or arrival_pulse is not None or arrival_temp_c is not None):
        floor_v = PostProcedureVitals(
            session_id=ses.id,
            bp_systolic=arrival_bp_sys,
            bp_diastolic=arrival_bp_dia,
            pulse=arrival_pulse,
            temp_c=arrival_temp_c,
            therapist_notes="Arrival baseline vitals captured during Panchakarma pre-check",
            post_chips=["ARRIVAL_BASELINE"],
            is_out_of_range=False,
            alert_sent=False,
            entered_by=user_id,
            entered_at=now,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(floor_v)
        db.flush()
        has_floor_vitals = True

    if not vitals and not has_floor_vitals:
        # Allow non-fitness-checked wellness/external therapies (e.g., Abhyanga) to proceed without blocking on vitals.
        if getattr(proc, "is_fitness_checked", False):
            failure_reasons.append("Current vitals are required before starting this fitness-checked procedure.")
    elif proc.is_fitness_checked:
        # Check vital limits for fitness-checked procedure
        limit_key = f"vital_limits.{proc.code.lower()}"
        setting = db.scalars(select(Setting).where(Setting.key == limit_key)).first()
        if not setting or not setting.value:
            failure_reasons.append(f"Vital limits configuration missing for {proc.code} (fail-closed).")
        else:
            import json
            limits = json.loads(setting.value)
            if vitals.systolic_bp and (vitals.systolic_bp < limits["systolic_min"] or vitals.systolic_bp > limits["systolic_max"]):
                failure_reasons.append(
                    f"Systolic BP {vitals.systolic_bp} is outside allowed limits ({limits['systolic_min']}-{limits['systolic_max']})."
                )
            if vitals.diastolic_bp and (vitals.diastolic_bp < limits["diastolic_min"] or vitals.diastolic_bp > limits["diastolic_max"]):
                failure_reasons.append(
                    f"Diastolic BP {vitals.diastolic_bp} is outside allowed limits ({limits['diastolic_min']}-{limits['diastolic_max']})."
                )

    passed = len(failure_reasons) == 0

    precheck = Precheck(
        session_id=ses.id,
        identity_confirmed=identity_confirmed,
        last_meal_time=last_meal_time,
        last_meal_type=last_meal_type,
        consent_id=consent.id if consent else None,
        vitals_id=vitals.id if vitals else None,
        passed=passed,
        failure_reasons=failure_reasons if not passed else None,
        performed_by=user_id,
        performed_at=now,
        is_demo=ses.is_demo,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(precheck)

    if not passed:
        # Place session on HOLD and record hold event
        old_status = ses.status
        ses.status = "HOLD"
        ses.hold_reason = "; ".join(failure_reasons)
        ses.updated_by = user_id

        hold_rec = Hold(
            session_id=ses.id,
            reason=ses.hold_reason,
            hold_started_at=now,
            hold_expires_at=now + datetime.timedelta(minutes=15),
            is_demo=ses.is_demo,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(hold_rec)

        db.add(
            SessionEvent(
                session_id=ses.id,
                from_status=old_status,
                to_status="HOLD",
                event_type="HOLD",
                notes=ses.hold_reason,
                user_id=user_id,
                device_id=device_id,
                server_time=now,
                is_demo=ses.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
        )
        db.commit()
        return PrecheckResponse(
            session_id=ses.id,
            passed=False,
            failure_reasons=failure_reasons,
            action_taken="PLACED_ON_HOLD",
        )
    else:
        # Precheck passed cleanly
        db.commit()
        return PrecheckResponse(
            session_id=ses.id,
            passed=True,
            failure_reasons=[],
            action_taken="PRECHECK_PASSED",
        )


def record_session_tap(
    db: Session,
    session_id: uuid.UUID,
    event_type: str,
    user_id: str,
    device_id: str,
    notes: str | None = None,
    device_time: datetime.datetime | None = None,
    is_offline_sync: bool = False,
) -> SchedSession:
    """Record therapist/supervisor floor actions with strict state machine and precheck enforcement."""
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    now = datetime.datetime.now(datetime.timezone.utc)
    old_status = ses.status
    new_status = old_status

    if event_type == "ARRIVED":
        new_status = "ARRIVED"

    elif event_type == "START":
        # Acceptance test: Start stays disabled until pre-procedure check is complete
        precheck = db.scalars(
            select(Precheck).where(
                Precheck.session_id == ses.id,
                Precheck.passed.is_(True),
                Precheck.voided_at.is_(None),
            )
        ).first()
        if not precheck:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot start procedure: Pre-procedure safety check is not completed or failed.",
            )
        new_status = "IN_PROCEDURE"
        ses.actual_start_time = now

    elif event_type == "WRONG_PATIENT":
        # Acceptance test: Wrong Patient cancels the start and logs an incident
        new_status = "ARRIVED"  # Cancel start, return to arrived state
        ses.actual_start_time = None
        sync_log_event(
            session=db,
            entity_type="session",
            entity_id=str(ses.id),
            action="WRONG_PATIENT_ALERT",
            user_id=user_id,
            device_id=device_id,
            old_value={"status": old_status},
            new_value={"incident": "Therapist tapped Wrong Patient; start cancelled", "notes": notes},
            source="live",
        )

    elif event_type == "NEED_HELP":
        # Does not change session status, logs incident and alerts supervisor
        pass

    elif event_type == "END":
        new_status = "CLEANING"
        ses.actual_end_time = now
        ses.cleaning_started_at = now

    elif event_type == "WASHROOM_IN":
        new_status = "WASHROOM"

    elif event_type == "WASHROOM_OUT":
        new_status = "CLEANING"
        ses.cleaning_started_at = now
        wash_in_ev = db.scalars(
            select(SessionEvent).where(
                SessionEvent.session_id == ses.id,
                SessionEvent.event_type == "WASHROOM_IN",
                SessionEvent.voided_at.is_(None),
            ).order_by(SessionEvent.server_time.desc())
        ).first()
        if wash_in_ev and wash_in_ev.server_time:
            wi_t = wash_in_ev.server_time
            if wi_t.tzinfo is None:
                wi_t = wi_t.replace(tzinfo=datetime.timezone.utc)
            ses.actual_bath_minutes = max(1, int((now - wi_t).total_seconds() // 60))

    elif event_type == "CLEANING_START":
        new_status = "CLEANING"
        ses.cleaning_started_at = now

    elif event_type == "CLEANING_DONE":
        new_status = "ROOM_READY"
        ses.cleaning_completed_at = now

    elif event_type == "ROOM_READY":
        from backend.app.services.scheduler_service import create_patient_notification, create_staff_notification

        new_status = "COMPLETED"
        ses.cleaning_completed_at = ses.cleaning_completed_at or now
        ses.course.completed_sittings += 1
        if ses.course.completed_sittings >= ses.course.total_sittings:
            ses.course.status = "COMPLETED"
        proc = db.scalars(select(Procedure).where(Procedure.code == ses.course.procedure_code)).first()
        proc_name = proc.name_en if proc else ses.course.procedure_code
        next_ses = db.scalars(
            select(SchedSession).where(
                SchedSession.course_id == ses.course_id,
                SchedSession.sitting_number > ses.sitting_number,
                SchedSession.status.in_(["PROPOSED", "SCHEDULED"]),
                SchedSession.voided_at.is_(None),
            ).order_by(SchedSession.sitting_number.asc())
        ).first()
        if ses.patient_next_step:
            next_msg = ses.patient_next_step
        elif next_ses:
            nxt_r = db.get(Resource, next_ses.room_id)
            next_msg = (
                f"Sitting #{ses.sitting_number} of {ses.course.total_sittings} completed! "
                f"Next: Sitting #{next_ses.sitting_number} on {next_ses.session_date.isoformat()} at "
                f"{next_ses.start_time.strftime('%H:%M')} in {nxt_r.name if nxt_r else 'Panchakarma Suite'}. "
                f"Drink warm water and avoid cold breeze after therapy."
            )
        else:
            next_msg = (
                f"Course Complete! All {ses.course.total_sittings} sitting(s) of {proc_name} finished. "
                f"Follow warm diet & rest guidance, or book a follow-up check if advised."
            )
        ses.patient_next_step = next_msg
        ses.course.next_step_summary = next_msg
        create_patient_notification(
            db=db,
            uhid=ses.course.patient_uhid,
            kind="SESSION_COMPLETED",
            title=f"{proc_name} Sitting #{ses.sitting_number} Completed",
            message=next_msg,
            course_id=ses.course_id,
            session_id=ses.id,
            user_id=user_id,
            device_id=device_id,
        )

        # Notify Supervisor & Next Patient in Room Queue that cleaning is done
        cur_room = db.get(Resource, ses.room_id)
        nxt_room_ses, nxt_pat, _mk = find_next_available_patient_for_room(
            db, ses.room_id, ses.session_date, exclude_session_id=ses.id
        )
        if nxt_room_ses and nxt_pat:
            create_staff_notification(
                db=db,
                kind="CLEANING_DONE_QUEUE_NEXT",
                priority="HIGH",
                title=f"Cleaning Done · {cur_room.name if cur_room else 'Suite'} Ready for Next Patient",
                message=(
                    f"{proc_name} & cleaning done in {cur_room.name if cur_room else 'Suite'}. "
                    f"Queue next patient: {nxt_pat.full_name} ({nxt_room_ses.course.patient_uhid}) — "
                    f"Sitting #{nxt_room_ses.sitting_number} at {nxt_room_ses.start_time.strftime('%H:%M')}."
                ),
                target_role="SUPERVISOR",
                patient_uhid=nxt_room_ses.course.patient_uhid,
                course_id=nxt_room_ses.course_id,
                session_id=ses.id,
                room_id=ses.room_id,
                next_session_id=nxt_room_ses.id,
                action_type="QUEUE_NEXT_PATIENT",
                action_payload={"room_id": str(ses.room_id), "next_session_id": str(nxt_room_ses.id)},
                dedup_key=f"CLEAN_DONE:{ses.id}",
                user_id=user_id,
                device_id=device_id,
            )
            create_patient_notification(
                db=db,
                uhid=nxt_room_ses.course.patient_uhid,
                kind="ROOM_READY_NEXT",
                title=f"Room Clean & Ready: {cur_room.name if cur_room else 'Therapy Suite'}",
                message=(
                    f"{cur_room.name if cur_room else 'Your Panchakarma suite'} is sanitized and ready for Sitting "
                    f"#{nxt_room_ses.sitting_number} ({nxt_room_ses.start_time.strftime('%H:%M')}). Please proceed to the suite."
                ),
                course_id=nxt_room_ses.course_id,
                session_id=nxt_room_ses.id,
                user_id=user_id,
                device_id=device_id,
            )
        else:
            create_staff_notification(
                db=db,
                kind="CLEANING_DONE_QUEUE_NEXT",
                priority="NORMAL",
                title=f"Cleaning Done · {cur_room.name if cur_room else 'Suite'} Now Free",
                message=f"{proc_name} & 10m cleaning finished in {cur_room.name if cur_room else 'Suite'}. Suite is open for incoming patients.",
                target_role="SUPERVISOR",
                room_id=ses.room_id,
                session_id=ses.id,
                action_type="OPEN_TIMELINE",
                dedup_key=f"CLEAN_DONE:{ses.id}",
                user_id=user_id,
                device_id=device_id,
            )

    elif event_type == "HOLD":
        new_status = "HOLD"
        ses.hold_reason = notes

    elif event_type == "RESUME":
        new_status = "ARRIVED"
        ses.hold_reason = None

    elif event_type in ("MISSED", "CANCELLED"):
        new_status = event_type
        ses.hold_reason = notes

    ses.status = new_status
    ses.updated_by = user_id

    # Append-only session_event
    event = SessionEvent(
        session_id=ses.id,
        from_status=old_status,
        to_status=new_status,
        event_type=event_type,
        notes=notes,
        user_id=user_id,
        device_id=device_id,
        server_time=now,
        device_time=device_time,
        is_offline_sync=is_offline_sync,
        is_demo=ses.is_demo,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(event)
    db.commit()
    db.refresh(ses)
    return ses


def raise_adverse_event(
    db: Session,
    session_id: uuid.UUID,
    symptoms: list[str],
    severity: str,
    notes: str | None,
    user_id: str,
    device_id: str,
) -> AdverseEventResponse:
    """Raise adverse event on floor (PRD Section 9.3). Cannot be closed without doctor review."""
    ses = db.scalars(select(SchedSession).where(SchedSession.id == session_id)).first()
    if not ses:
        raise HTTPException(status_code=404, detail="Session not found.")

    if ses.status == "SCHEDULED":
        raise HTTPException(
            status_code=422,
            detail="Adverse event cannot be raised before patient arrival (session is still SCHEDULED).",
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    ae = AdverseEvent(
        session_id=ses.id,
        symptoms=symptoms,
        severity=severity.upper(),
        notes=notes,
        reported_by=user_id,
        reported_at=now,
        is_closed=False,
        is_demo=ses.is_demo,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(ae)

    # Moderate/Severe adverse events halt session immediately (HOLD) pending Doctor & Faculty clearance
    old_status = ses.status
    if severity.upper() in ("MODERATE", "SEVERE"):
        ses.status = "HOLD"
        ses.hold_reason = f"Ayush Suraksha ({severity.upper()}): {', '.join(symptoms)}"
        ses.updated_by = user_id

    # Append session event
    db.add(
        SessionEvent(
            session_id=ses.id,
            from_status=old_status,
            to_status=ses.status,
            event_type="ADVERSE_EVENT",
            notes=f"Severity: {severity.upper()}, Symptoms: {', '.join(symptoms)}",
            user_id=user_id,
            device_id=device_id,
            server_time=now,
            is_demo=ses.is_demo,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
    )

    emergency_phone = None
    if severity.upper() == "SEVERE":
        st = db.scalars(select(Setting).where(Setting.key == "facility.casualty_phone")).first()
        emergency_phone = st.value if st and st.value else CASUALTY_DESK_DEFAULT

    db.commit()
    db.refresh(ae)

    return AdverseEventResponse(
        id=ae.id,
        session_id=ae.session_id,
        symptoms=ae.symptoms,
        severity=ae.severity,
        notes=ae.notes,
        reported_by=ae.reported_by,
        reported_at=ae.reported_at,
        is_closed=ae.is_closed,
        emergency_contact=emergency_phone,
    )


def doctor_review_adverse_event(
    db: Session,
    adverse_event_id: uuid.UUID,
    review_notes: str,
    doctor_id: str,
) -> AdverseEventResponse:
    """Doctor reviews and closes adverse event (PRD Section 9.3 & Section 15)."""
    ae = db.scalars(select(AdverseEvent).where(AdverseEvent.id == adverse_event_id)).first()
    if not ae:
        raise HTTPException(status_code=404, detail="Adverse event not found.")

    ae.is_closed = True
    ae.reviewed_by_doctor_id = doctor_id
    ae.reviewed_at = datetime.datetime.now(datetime.timezone.utc)
    ae.review_notes = review_notes
    ae.updated_by = doctor_id

    db.commit()
    db.refresh(ae)

    return AdverseEventResponse(
        id=ae.id,
        session_id=ae.session_id,
        symptoms=ae.symptoms,
        severity=ae.severity,
        notes=ae.notes,
        reported_by=ae.reported_by,
        reported_at=ae.reported_at,
        is_closed=ae.is_closed,
        reviewed_by_doctor_id=ae.reviewed_by_doctor_id,
        reviewed_at=ae.reviewed_at,
    )


def get_live_board_tiles(db: Session) -> list[BoardTileItem]:
    """Read-only wall screen board at /board (PRD Section 9.4).

    Shows token and first name only (Strict Zero-PII) plus live cleaning/therapy countdowns.
    """
    from backend.app.services.scheduler_service import resolve_session_timings, today_ist

    rooms = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None)).order_by(Resource.code)).all()
    today = today_ist()
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    tiles: list[BoardTileItem] = []

    for room in rooms:
        # Find active session in this room
        active_session = db.scalars(
            select(SchedSession).where(
                SchedSession.room_id == room.id,
                SchedSession.session_date == today,
                SchedSession.status.in_(["ARRIVED", "IN_PROCEDURE", "WASHROOM", "CLEANING", "ROOM_READY", "HOLD"]),
                SchedSession.voided_at.is_(None),
            )
        ).first()

        current_token = None
        current_first_name = None
        elapsed_mins = None
        cleaning_rem_sec = None
        therapy_rem_sec = None
        proc_name = None
        ther_name = None
        has_ae = False
        display_status = "AVAILABLE"

        if active_session:
            display_status = active_session.status
            current_token = active_session.sitting_number
            pat = active_session.course.patient_uhid
            patient_rec = db.scalars(select(Patient).where(Patient.uhid == pat)).first()
            if patient_rec:
                # Zero-PII: First name only!
                parts = patient_rec.full_name.split()
                current_first_name = parts[0] if parts else "Patient"

            proc = db.scalars(select(Procedure).where(Procedure.code == active_session.course.procedure_code)).first()
            proc_name = proc.name_en if proc else active_session.course.procedure_code
            ther_name = active_session.therapist.name if active_session.therapist else None
            t_dur, _b_dur, c_dur = resolve_session_timings(db, proc, active_session.course, active_session) if proc else (30, 10, 10)

            if active_session.actual_start_time:
                st_time = active_session.actual_start_time
                if st_time.tzinfo is None:
                    st_time = st_time.replace(tzinfo=datetime.timezone.utc)
                elapsed_secs = max(0, int((now_utc - st_time).total_seconds()))
                elapsed_mins = elapsed_secs // 60
                if active_session.status == "IN_PROCEDURE":
                    therapy_rem_sec = max(0, (t_dur * 60) - elapsed_secs)

            if active_session.status in ("CLEANING", "ROOM_READY"):
                c_start = getattr(active_session, "cleaning_started_at", None) or active_session.actual_end_time
                if c_start:
                    if c_start.tzinfo is None:
                        c_start = c_start.replace(tzinfo=datetime.timezone.utc)
                    clean_elapsed = max(0, int((now_utc - c_start).total_seconds()))
                    cleaning_rem_sec = max(0, (c_dur * 60) - clean_elapsed)

            # Check adverse event
            ae = db.scalars(
                select(AdverseEvent).where(
                    AdverseEvent.session_id == active_session.id,
                    AdverseEvent.is_closed.is_(False),
                )
            ).first()
            has_ae = ae is not None

        # Next patient for this room (or compatible waiting lobby patient if room is free/clean)
        next_session, next_pat, _mk = find_next_available_patient_for_room(
            db, room.id, today, exclude_session_id=active_session.id if active_session else None
        )

        next_token = None
        next_first_name = None
        next_time = None
        if next_session:
            next_token = next_session.sitting_number
            next_time = next_session.start_time.strftime("%H:%M")
            if next_pat:
                parts = next_pat.full_name.split()
                next_first_name = parts[0] if parts else "Patient"

        tiles.append(
            BoardTileItem(
                room_id=str(room.id),
                room_code=room.code,
                room_name=room.name,
                status=display_status,
                elapsed_minutes=elapsed_mins,
                cleaning_remaining_seconds=cleaning_rem_sec,
                therapy_remaining_seconds=therapy_rem_sec,
                current_token=current_token,
                current_patient_first_name=current_first_name,
                procedure_name=proc_name,
                therapist_name=ther_name,
                has_adverse_event=has_ae,
                next_session_id=str(next_session.id) if next_session else None,
                next_patient_token=next_token,
                next_patient_first_name=next_first_name,
                next_patient_time=next_time,
            )
        )

    return tiles


def run_closeout_check(db: Session, closeout_date: datetime.date) -> CloseoutCheckResponse:
    """Check day closeout criteria: unfinished sessions and unreviewed adverse events (PRD Section 9.5)."""
    blockers: list[str] = []

    # Unfinished sessions (not COMPLETED, CANCELLED, or MISSED)
    unfinished_sessions = db.scalars(
        select(SchedSession).where(
            SchedSession.session_date == closeout_date,
            SchedSession.status.notin_(["COMPLETED", "CANCELLED", "MISSED"]),
            SchedSession.voided_at.is_(None),
        )
    ).all()
    unfinished_count = len(unfinished_sessions)
    if unfinished_count > 0:
        blockers.append(f"{unfinished_count} session(s) have not reached a terminal status (COMPLETED/CANCELLED/MISSED).")

    # Unreviewed adverse events
    unreviewed_aes = db.scalars(
        select(AdverseEvent).join(SchedSession).where(
            SchedSession.session_date == closeout_date,
            AdverseEvent.is_closed.is_(False),
            AdverseEvent.voided_at.is_(None),
        )
    ).all()
    unreviewed_count = len(unreviewed_aes)
    if unreviewed_count > 0:
        blockers.append(f"{unreviewed_count} adverse event(s) have not been reviewed by a doctor.")

    return CloseoutCheckResponse(
        closeout_date=closeout_date,
        can_close=len(blockers) == 0,
        unfinished_sessions_count=unfinished_count,
        unreviewed_adverse_events_count=unreviewed_count,
        blockers=blockers,
    )


def commit_closeout(
    db: Session,
    closeout_date: datetime.date,
    notes: str | None,
    user_id: str,
    override_reason: str | None = None,
) -> Closeout:
    """Commit day closeout (PRD Section 9.5)."""
    check = run_closeout_check(db, closeout_date)
    if not check.can_close and not override_reason:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot close out day with open items: {'; '.join(check.blockers)}. Supervisor override reason required.",
        )

    existing = db.scalars(select(Closeout).where(Closeout.closeout_date == closeout_date)).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Day closeout for {closeout_date} has already been completed.")

    closeout = Closeout(
        closeout_date=closeout_date,
        closed_at=datetime.datetime.now(datetime.timezone.utc),
        closed_by=user_id,
        unfinished_sessions_count=check.unfinished_sessions_count,
        unreviewed_adverse_events_count=check.unreviewed_adverse_events_count,
        notes=f"{notes or ''} [Override: {override_reason}]" if override_reason else notes,
        is_demo=False,
        created_by=user_id,
        created_device="system",
        updated_by=user_id,
    )
    db.add(closeout)
    db.commit()
    db.refresh(closeout)
    return closeout


def record_therapist_session_progress(
    db: Session,
    session_id: uuid.UUID,
    progress_rating: str,
    therapist_progress_notes: str | None,
    patient_next_step: str | None,
    actual_bath_minutes: int | None,
    user_id: str,
    device_id: str,
) -> dict[str, Any]:
    """Save therapist sitting progress notes, rating & 'What Patient Should Do Next' guidance."""
    from backend.app.services.scheduler_service import create_patient_notification

    ses = db.get(SchedSession, session_id)
    if not ses or ses.voided_at is not None:
        raise HTTPException(status_code=404, detail="Session not found.")

    ses.progress_rating = progress_rating
    if therapist_progress_notes is not None:
        ses.therapist_progress_notes = therapist_progress_notes.strip() or None
        ses.course.latest_progress_note = ses.therapist_progress_notes
    if patient_next_step is not None:
        ses.patient_next_step = patient_next_step.strip() or None
        if ses.patient_next_step:
            ses.course.next_step_summary = ses.patient_next_step
    if actual_bath_minutes is not None:
        ses.actual_bath_minutes = actual_bath_minutes
    ses.updated_by = user_id

    proc = db.scalars(select(Procedure).where(Procedure.code == ses.course.procedure_code)).first()
    proc_name = proc.name_en if proc else ses.course.procedure_code

    msg = ses.patient_next_step or ses.therapist_progress_notes or f"Progress recorded for {proc_name} Sitting #{ses.sitting_number}."
    create_patient_notification(
        db=db,
        uhid=ses.course.patient_uhid,
        kind="NEXT_STEP",
        title=f"Therapist Update · {proc_name} (#{ses.sitting_number})",
        message=msg,
        course_id=ses.course_id,
        session_id=ses.id,
        user_id=user_id,
        device_id=device_id,
    )

    sync_log_event(
        session=db,
        entity_type="session",
        entity_id=str(ses.id),
        action="THERAPIST_PROGRESS_RECORDED",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "progress_rating": progress_rating,
            "therapist_progress_notes": ses.therapist_progress_notes,
            "patient_next_step": ses.patient_next_step,
            "actual_bath_minutes": ses.actual_bath_minutes,
        },
        source="live",
    )
    db.commit()
    return {
        "session_id": str(ses.id),
        "progress_rating": ses.progress_rating,
        "therapist_progress_notes": ses.therapist_progress_notes,
        "patient_next_step": ses.patient_next_step,
        "actual_bath_minutes": ses.actual_bath_minutes,
    }


def find_next_available_patient_for_room(
    db: Session,
    room_id: uuid.UUID,
    target_date: datetime.date,
    exclude_session_id: uuid.UUID | None = None,
) -> tuple[SchedSession | None, Patient | None, str | None]:
    """Find next scheduled/arrived patient for this room today (or compatible arrived patient in lobby)."""
    from backend.app.services.scheduler_service import room_supports_procedure

    room_q = select(SchedSession).where(
        SchedSession.room_id == room_id,
        SchedSession.session_date == target_date,
        SchedSession.status.in_(["ARRIVED", "SCHEDULED"]),
        SchedSession.voided_at.is_(None),
    )
    if exclude_session_id:
        room_q = room_q.where(SchedSession.id != exclude_session_id)
    room_candidates = db.scalars(room_q.order_by(SchedSession.start_time.asc(), SchedSession.sitting_number.asc())).all()
    if room_candidates:
        # Prioritize an already ARRIVED waiting patient in that room first
        chosen = next((c for c in room_candidates if c.status == "ARRIVED"), room_candidates[0])
        pat = db.scalars(select(Patient).where(Patient.uhid == chosen.course.patient_uhid)).first()
        return chosen, pat, "ROOM_QUEUE"

    # Fallback: check if an ARRIVED/waiting compatible patient today can be pulled into this open clean suite
    room = db.get(Resource, room_id)
    if not room:
        return None, None, None
    lobby_q = select(SchedSession).where(
        SchedSession.session_date == target_date,
        SchedSession.status == "ARRIVED",
        SchedSession.room_id != room_id,
        SchedSession.voided_at.is_(None),
    )
    if exclude_session_id:
        lobby_q = lobby_q.where(SchedSession.id != exclude_session_id)
    for cand in db.scalars(lobby_q.order_by(SchedSession.start_time.asc())).all():
        proc = db.scalars(select(Procedure).where(Procedure.code == cand.course.procedure_code)).first()
        if proc and room_supports_procedure(room, proc):
            pat = db.scalars(select(Patient).where(Patient.uhid == cand.course.patient_uhid)).first()
            return cand, pat, "LOBBY_ELIGIBLE"

    return None, None, None


def evaluate_floor_lifecycle_notifications(db: Session) -> dict[str, int]:
    """Idempotent floor timer sweep detecting therapy time over, bath overrun, and 10m cleaning completion."""
    from backend.app.models.patient_app import PatientNotification
    from backend.app.services.scheduler_service import (
        create_patient_notification,
        create_staff_notification,
        resolve_session_timings,
        today_ist,
    )

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_d = today_ist()

    active_sessions = db.scalars(
        select(SchedSession).where(
            SchedSession.session_date == today_d,
            SchedSession.status.in_(["IN_PROCEDURE", "WASHROOM", "CLEANING", "ROOM_READY"]),
            SchedSession.voided_at.is_(None),
        )
    ).all()

    created_alerts = 0
    dirty = False

    for ses in active_sessions:
        proc = db.scalars(select(Procedure).where(Procedure.code == ses.course.procedure_code)).first()
        proc_name = proc.name_en if proc else ses.course.procedure_code
        t_dur, b_dur, c_dur = resolve_session_timings(db, proc, ses.course, ses) if proc else (30, 10, 10)
        room = db.get(Resource, ses.room_id)
        room_name = room.name if room else "Suite"
        pat = db.scalars(select(Patient).where(Patient.uhid == ses.course.patient_uhid)).first()
        pat_name = pat.full_name if pat else ses.course.patient_uhid
        ext_b = getattr(ses, "bath_extended_minutes", 0) or 0

        if ses.status == "IN_PROCEDURE" and ses.actual_start_time:
            st = ses.actual_start_time
            if st.tzinfo is None:
                st = st.replace(tzinfo=datetime.timezone.utc)
            elapsed_secs = (now_utc - st).total_seconds()
            if elapsed_secs >= t_dur * 60:
                dk = f"TREAT_OVER:{ses.id}"
                notif = create_staff_notification(
                    db=db,
                    kind="TREATMENT_TIME_OVER",
                    priority="HIGH",
                    title=f"Treatment Time Over · {room_name}",
                    message=(
                        f"{proc_name} for {pat_name} ({ses.course.patient_uhid}) has reached {t_dur}m in {room_name}. "
                        f"Begin washroom/cleaning phase or extend session."
                    ),
                    target_role="SUPERVISOR",
                    patient_uhid=ses.course.patient_uhid,
                    course_id=ses.course_id,
                    session_id=ses.id,
                    room_id=ses.room_id,
                    action_type="OPEN_TIMELINE",
                    action_payload={"room_id": str(ses.room_id), "session_id": str(ses.id)},
                    dedup_key=dk,
                )
                if notif.id is None:
                    created_alerts += 1
                    dirty = True

        elif ses.status == "WASHROOM" and ses.actual_start_time:
            st = ses.actual_start_time
            if st.tzinfo is None:
                st = st.replace(tzinfo=datetime.timezone.utc)
            elapsed_mins = (now_utc - st).total_seconds() / 60.0
            if elapsed_mins > (t_dur + b_dur + ext_b + 2):
                dk = f"BATH_OVER:{ses.id}:{ext_b}"
                notif = create_staff_notification(
                    db=db,
                    kind="LONG_BATH_OVERRUN",
                    priority="URGENT",
                    title=f"Long Bath Overrun · {room_name}",
                    message=(
                        f"{pat_name} is still in bath phase in {room_name} (+{max(1, int(elapsed_mins - (t_dur + b_dur + ext_b)))}m). "
                        f"Extend & shift/transfer next patient while preserving {c_dur}m cleaning."
                    ),
                    target_role="SUPERVISOR",
                    patient_uhid=ses.course.patient_uhid,
                    course_id=ses.course_id,
                    session_id=ses.id,
                    room_id=ses.room_id,
                    action_type="APPROVE_OVERRUN",
                    action_payload={"room_id": str(ses.room_id), "session_id": str(ses.id)},
                    dedup_key=dk,
                )
                if notif.id is None:
                    created_alerts += 1
                    dirty = True

        elif ses.status in ("CLEANING", "ROOM_READY"):
            clean_start = getattr(ses, "cleaning_started_at", None) or ses.actual_end_time
            if clean_start is None:
                cl_ev = db.scalars(
                    select(SessionEvent).where(
                        SessionEvent.session_id == ses.id,
                        SessionEvent.to_status == "CLEANING",
                        SessionEvent.voided_at.is_(None),
                    ).order_by(SessionEvent.server_time.desc())
                ).first()
                clean_start = cl_ev.server_time if cl_ev else None
            if clean_start is not None:
                if clean_start.tzinfo is None:
                    clean_start = clean_start.replace(tzinfo=datetime.timezone.utc)
                if (now_utc - clean_start).total_seconds() >= (c_dur * 60):
                    if getattr(ses, "cleaning_completed_at", None) is None:
                        ses.cleaning_completed_at = now_utc
                        dirty = True
                    nxt_ses, nxt_pat, _mk = find_next_available_patient_for_room(
                        db, ses.room_id, today_d, exclude_session_id=ses.id
                    )
                    dk = f"CLEAN_DONE:{ses.id}"
                    if nxt_ses and nxt_pat:
                        notif = create_staff_notification(
                            db=db,
                            kind="CLEANING_DONE_QUEUE_NEXT",
                            priority="HIGH",
                            title=f"Cleaning Done · {room_name}: Queue Next Patient ({nxt_pat.full_name})",
                            message=(
                                f"{proc_name} & {c_dur}m cleaning finished in {room_name}! "
                                f"Next patient available: {nxt_pat.full_name} ({nxt_ses.course.patient_uhid}) — "
                                f"Sitting #{nxt_ses.sitting_number} at {nxt_ses.start_time.strftime('%H:%M')}."
                            ),
                            target_role="SUPERVISOR",
                            patient_uhid=nxt_ses.course.patient_uhid,
                            course_id=nxt_ses.course_id,
                            session_id=ses.id,
                            room_id=ses.room_id,
                            next_session_id=nxt_ses.id,
                            action_type="QUEUE_NEXT_PATIENT",
                            action_payload={"room_id": str(ses.room_id), "completed_session_id": str(ses.id), "next_session_id": str(nxt_ses.id)},
                            dedup_key=dk,
                        )
                        if notif.id is None:
                            created_alerts += 1
                            dirty = True
                        existing_pat_ready = db.scalars(
                            select(PatientNotification.id).where(
                                PatientNotification.session_id == nxt_ses.id,
                                PatientNotification.kind == "ROOM_READY_NEXT",
                                PatientNotification.voided_at.is_(None),
                            )
                        ).first()
                        if not existing_pat_ready:
                            create_patient_notification(
                                db=db,
                                uhid=nxt_ses.course.patient_uhid,
                                kind="ROOM_READY_NEXT",
                                title=f"Room Clean & Ready: {room_name}",
                                message=(
                                    f"{room_name} is sanitized and ready for Sitting #{nxt_ses.sitting_number} "
                                    f"at {nxt_ses.start_time.strftime('%H:%M')}. Please proceed to the suite."
                                ),
                                course_id=nxt_ses.course_id,
                                session_id=nxt_ses.id,
                            )
                            dirty = True
                    else:
                        notif = create_staff_notification(
                            db=db,
                            kind="CLEANING_DONE_QUEUE_NEXT",
                            priority="NORMAL",
                            title=f"Cleaning Done · {room_name} Open",
                            message=f"{proc_name} & {c_dur}m cleaning finished in {room_name}. Suite is sanitized and ready for the next patient.",
                            target_role="SUPERVISOR",
                            room_id=ses.room_id,
                            session_id=ses.id,
                            action_type="OPEN_TIMELINE",
                            action_payload={"room_id": str(ses.room_id), "completed_session_id": str(ses.id)},
                            dedup_key=dk,
                        )
                        if notif.id is None:
                            created_alerts += 1
                            dirty = True

    if dirty:
        db.commit()
    return {"checked_sessions": len(active_sessions), "created_alerts": created_alerts}


def queue_next_patient_for_room(
    db: Session,
    room_id: uuid.UUID,
    completed_session_id: uuid.UUID | None = None,
    next_session_id: uuid.UUID | None = None,
    notes: str | None = None,
    user_id: str = "system",
    device_id: str = "supervisor_console",
) -> dict[str, Any]:
    """Finalize any cleaned session in room_id and mark next available patient ARRIVED / ready for suite."""
    from backend.app.models.depth_scheduling import StaffNotification
    from backend.app.services.scheduler_service import create_patient_notification, today_ist

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_d = today_ist()
    room = db.get(Resource, room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")

    completed_sid: str | None = None
    # 1. Finalize open CLEANING / ROOM_READY session in this room
    open_prev = (
        db.get(SchedSession, completed_session_id)
        if completed_session_id
        else db.scalars(
            select(SchedSession).where(
                SchedSession.room_id == room_id,
                SchedSession.session_date == today_d,
                SchedSession.status.in_(["CLEANING", "ROOM_READY"]),
                SchedSession.voided_at.is_(None),
            ).order_by(SchedSession.start_time.asc())
        ).first()
    )
    if open_prev and open_prev.status in ("CLEANING", "ROOM_READY"):
        old_st = open_prev.status
        open_prev.status = "COMPLETED"
        open_prev.cleaning_completed_at = open_prev.cleaning_completed_at or now_utc
        open_prev.course.completed_sittings += 1
        if open_prev.course.completed_sittings >= open_prev.course.total_sittings:
            open_prev.course.status = "COMPLETED"
        open_prev.updated_by = user_id
        db.add(
            SessionEvent(
                session_id=open_prev.id,
                from_status=old_st,
                to_status="COMPLETED",
                event_type="ROOM_READY",
                notes=notes or "Completed & queued next patient",
                user_id=user_id,
                device_id=device_id,
                server_time=now_utc,
                is_demo=open_prev.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
        )
        completed_sid = str(open_prev.id)

    # 2. Pick next eligible patient for this room
    if next_session_id:
        nxt = db.get(SchedSession, next_session_id)
        nxt_pat = db.scalars(select(Patient).where(Patient.uhid == nxt.course.patient_uhid)).first() if nxt else None
    else:
        nxt, nxt_pat, _mk = find_next_available_patient_for_room(
            db, room_id, today_d, exclude_session_id=open_prev.id if open_prev else None
        )

    queued_summary: dict[str, Any] | None = None
    if nxt:
        old_n_st = nxt.status
        if nxt.room_id != room_id:
            nxt.room_id = room_id
            nxt.is_changed = True
        if nxt.status == "SCHEDULED":
            nxt.status = "ARRIVED"
        nxt.updated_by = user_id
        proc = db.scalars(select(Procedure).where(Procedure.code == nxt.course.procedure_code)).first()
        proc_name = proc.name_en if proc else nxt.course.procedure_code
        pat_name = nxt_pat.full_name if nxt_pat else nxt.course.patient_uhid
        msg = (
            f"Room Ready! Please proceed now to {room.name} for your {proc_name} "
            f"(Sitting #{nxt.sitting_number} · Therapist: {nxt.therapist.name if nxt.therapist else 'Assigned Therapist'})."
        )
        nxt.patient_next_step = msg
        nxt.course.next_step_summary = msg
        db.add(
            SessionEvent(
                session_id=nxt.id,
                from_status=old_n_st,
                to_status=nxt.status,
                event_type="ARRIVED",
                notes=notes or f"Queued into {room.name} after cleaning completion",
                user_id=user_id,
                device_id=device_id,
                server_time=now_utc,
                is_demo=nxt.is_demo,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
        )
        create_patient_notification(
            db=db,
            uhid=nxt.course.patient_uhid,
            kind="YOUR_TURN_ROOM_READY",
            title=f"Your Turn Now · {room.name} Ready",
            message=msg,
            course_id=nxt.course_id,
            session_id=nxt.id,
            user_id=user_id,
            device_id=device_id,
        )
        queued_summary = {
            "session_id": str(nxt.id),
            "sitting_number": nxt.sitting_number,
            "patient_uhid": nxt.course.patient_uhid,
            "patient_name": pat_name,
            "start_time": nxt.start_time.strftime("%H:%M"),
            "status": nxt.status,
            "room_name": room.name,
        }

    # Resolve open floor turnover alerts for this room
    open_notifs = db.scalars(
        select(StaffNotification).where(
            StaffNotification.room_id == room_id,
            StaffNotification.kind.in_(["CLEANING_DONE_QUEUE_NEXT", "TREATMENT_TIME_OVER"]),
            StaffNotification.resolved_at.is_(None),
            StaffNotification.voided_at.is_(None),
        )
    ).all()
    for n in open_notifs:
        n.resolved_at = now_utc
        n.resolved_by = user_id
        n.is_read = True
        n.read_at = n.read_at or now_utc

    db.commit()
    return {
        "status": "QUEUED" if queued_summary else "ROOM_OPEN",
        "room_id": str(room.id),
        "room_name": room.name,
        "completed_session_id": completed_sid,
        "queued_patient": queued_summary,
    }
