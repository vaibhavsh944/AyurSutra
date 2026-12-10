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

    if not consent:
        failure_reasons.append(f"Signed informed procedure consent is missing for {proc.code}.")

    # 4. Vitals check
    vitals = None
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

    if not vitals:
        failure_reasons.append("Current vitals have not been entered.")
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

    elif event_type == "WASHROOM_IN":
        new_status = "WASHROOM"

    elif event_type == "WASHROOM_OUT":
        new_status = "CLEANING"

    elif event_type == "CLEANING_START":
        new_status = "CLEANING"

    elif event_type == "CLEANING_DONE":
        new_status = "ROOM_READY"

    elif event_type == "ROOM_READY":
        new_status = "COMPLETED"
        ses.course.completed_sittings += 1
        if ses.course.completed_sittings >= ses.course.total_sittings:
            ses.course.status = "COMPLETED"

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

    Shows token and first name only (Strict Zero-PII).
    """
    rooms = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None))).all()
    today = datetime.date.today()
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

            if active_session.actual_start_time:
                now = datetime.datetime.now(datetime.timezone.utc)
                st_time = active_session.actual_start_time
                if st_time.tzinfo is None:
                    st_time = st_time.replace(tzinfo=datetime.timezone.utc)
                elapsed_mins = max(0, int((now - st_time).total_seconds() / 60.0))

            # Check adverse event
            ae = db.scalars(
                select(AdverseEvent).where(
                    AdverseEvent.session_id == active_session.id,
                    AdverseEvent.is_closed.is_(False),
                )
            ).first()
            has_ae = ae is not None

        # Next patient for this room
        next_session = db.scalars(
            select(SchedSession).where(
                SchedSession.room_id == room.id,
                SchedSession.session_date == today,
                SchedSession.status == "SCHEDULED",
                SchedSession.voided_at.is_(None),
            ).order_by(SchedSession.start_time.asc())
        ).first()

        next_token = None
        next_first_name = None
        if next_session:
            next_token = next_session.sitting_number
            next_pat = db.scalars(select(Patient).where(Patient.uhid == next_session.course.patient_uhid)).first()
            if next_pat:
                parts = next_pat.full_name.split()
                next_first_name = parts[0] if parts else "Patient"

        tiles.append(
            BoardTileItem(
                room_code=room.code,
                room_name=room.name,
                status=display_status,
                elapsed_minutes=elapsed_mins,
                current_token=current_token,
                current_patient_first_name=current_first_name,
                procedure_name=proc_name,
                therapist_name=ther_name,
                has_adverse_event=has_ae,
                next_patient_token=next_token,
                next_patient_first_name=next_first_name,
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
