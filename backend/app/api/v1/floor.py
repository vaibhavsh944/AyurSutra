"""API endpoints for AyurSutra Floor Operations (PRD Phase 2 WP2.9, WP2.10, WP2.11)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.floor import AdverseEvent
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.schemas.floor import (
    AdverseEventCreate,
    AdverseEventDoctorReview,
    AdverseEventResponse,
    BoardTileItem,
    CloseoutCheckResponse,
    CloseoutSubmitRequest,
    ExtendBathRequest,
    OfflineSyncBatch,
    PrecheckRequest,
    PrecheckResponse,
    ProcedureConsentCreate,
    SessionEventCreate,
    TherapistProgressUpdateRequest,
)
from backend.app.services.floor_service import (
    commit_closeout,
    doctor_review_adverse_event,
    evaluate_floor_lifecycle_notifications,
    get_live_board_tiles,
    perform_precheck,
    raise_adverse_event,
    record_procedure_consent,
    record_session_tap,
    record_therapist_session_progress,
    run_closeout_check,
)
from backend.app.services.print_service import execute_print
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/floor", tags=["floor"])


@router.post("/sessions/{session_id}/precheck", response_model=PrecheckResponse)
def precheck_session(
    session_id: uuid.UUID,
    req: PrecheckRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("precheck:record")),
    x_device_id: str = Header("floor_tablet", alias="X-Device-Id"),
) -> PrecheckResponse:
    """Pre-procedure safety check performed by supervisor tablet (PRD Section 9.2)."""
    user, device, _ = auth
    return perform_precheck(
        db=db,
        session_id=session_id,
        identity_confirmed=req.identity_confirmed,
        last_meal_time=req.last_meal_time,
        last_meal_type=req.last_meal_type,
        consent_id=req.consent_id,
        vitals_id=req.vitals_id,
        notes=req.notes,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
        arrival_bp_sys=req.arrival_bp_sys,
        arrival_bp_dia=req.arrival_bp_dia,
        arrival_pulse=req.arrival_pulse,
        arrival_temp_c=req.arrival_temp_c,
        auto_confirm_consent=req.auto_confirm_consent,
    )


@router.post("/consents")
def create_procedure_consent(
    req: ProcedureConsentCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("consent:record_procedure")),
    x_device_id: str = Header("floor_tablet", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Record informed procedure consent prior to therapy commencement (PRD Section 9.2)."""
    user, device, _ = auth
    consent = record_procedure_consent(
        db=db,
        patient_uhid=req.patient_uhid,
        procedure_code=req.procedure_code,
        consent_text=req.consent_text,
        signer_name=req.signer_name,
        signer_relation=req.signer_relation,
        witness_name=req.witness_name,
        course_id=req.course_id,
        session_id=req.session_id,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
    )
    return {
        "status": "SUCCESS",
        "consent_id": str(consent.id),
        "signed_at": consent.signed_at.isoformat(),
    }


@router.post("/sessions/{session_id}/tap")
def session_tap(
    session_id: uuid.UUID,
    req: SessionEventCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:tap", "schedule:edit")),
    x_device_id: str = Header("therapist_tablet", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Record therapist/supervisor floor actions with strict state machine enforcement (PRD Section 9.1 & 9.3)."""
    user, device, _ = auth
    updated_session = record_session_tap(
        db=db,
        session_id=session_id,
        event_type=req.event_type,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
        notes=req.notes,
        device_time=req.device_time,
        is_offline_sync=False,
    )
    return {
        "status": "SUCCESS",
        "session_id": str(updated_session.id),
        "session_status": updated_session.status,
        "event_type": req.event_type,
    }


@router.post("/sessions/{session_id}/extend-bath")
def extend_session_bath(
    session_id: uuid.UUID,
    req: ExtendBathRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:tap", "schedule:edit")),
    x_device_id: str = Header("therapist_tablet", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Therapist reports patient taking extended bath; preserves 10m cleaning & shifts/transfers colliding downstream slots."""
    from backend.app.services.depth_scheduler_service import cascade_room_overrun

    user, device, _ = auth
    dev_id = device.id if device else x_device_id
    return cascade_room_overrun(
        db=db,
        session_id=session_id,
        extra_minutes=req.extra_minutes,
        reason=req.reason,
        is_bath_overrun=True,
        apply_downstream=True,
        user_id=user.user_id,
        device_id=dev_id,
    )


@router.post("/sessions/{session_id}/progress")
def update_session_progress(
    session_id: uuid.UUID,
    req: TherapistProgressUpdateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:tap", "schedule:edit")),
    x_device_id: str = Header("therapist_tablet", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Therapist records sitting progress notes and patient 'What To Do Next' guidance."""
    user, device, _ = auth
    dev_id = device.id if device else x_device_id
    return record_therapist_session_progress(
        db=db,
        session_id=session_id,
        progress_rating=req.progress_rating,
        therapist_progress_notes=req.therapist_progress_notes,
        patient_next_step=req.patient_next_step,
        actual_bath_minutes=req.actual_bath_minutes,
        user_id=user.user_id,
        device_id=dev_id,
    )


@router.post("/sessions/{session_id}/adverse-events", response_model=AdverseEventResponse)
def report_adverse_event(
    session_id: uuid.UUID,
    req: AdverseEventCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:tap", "schedule:edit")),
    x_device_id: str = Header("therapist_tablet", alias="X-Device-Id"),
) -> AdverseEventResponse:
    """Raise adverse event on floor (PRD Section 9.3). Alerts doctors and supervisor."""
    user, device, _ = auth
    return raise_adverse_event(
        db=db,
        session_id=session_id,
        symptoms=req.symptoms,
        severity=req.severity,
        notes=req.notes,
        user_id=user.user_id,
        device_id=device.id or x_device_id,
    )


@router.post("/adverse-events/{ae_id}/review", response_model=AdverseEventResponse)
def review_adverse_event(
    ae_id: uuid.UUID,
    req: AdverseEventDoctorReview,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:review")),
) -> AdverseEventResponse:
    """Doctor reviews and closes adverse event (PRD Section 9.3 & Section 15)."""
    user, _, _ = auth
    return doctor_review_adverse_event(
        db=db,
        adverse_event_id=ae_id,
        review_notes=req.review_notes,
        doctor_id=user.user_id,
    )


@router.post("/sync-events")
def sync_offline_events(
    batch: OfflineSyncBatch,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("session:tap", "schedule:edit")),
    x_device_id: str = Header("therapist_tablet", alias="X-Device-Id"),
) -> dict[str, Any]:
    """Sync offline tablet session events maintaining chronological order and idempotency (PRD Section 9.4 & Section 15)."""
    user, device, _ = auth
    synced_count = 0
    sorted_events = sorted(
        batch.events,
        key=lambda e: e.device_time or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc),
    )

    for ev in sorted_events:
        try:
            record_session_tap(
                db=db,
                session_id=ev.session_id,
                event_type=ev.event_type,
                user_id=user.user_id,
                device_id=device.id or x_device_id,
                notes=ev.notes,
                device_time=ev.device_time,
                is_offline_sync=True,
            )
            synced_count += 1
        except Exception:
            continue

    return {"status": "SUCCESS", "synced_events_count": synced_count}


@router.get("/board", response_model=list[BoardTileItem])
def get_board(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("board:view")),
) -> list[BoardTileItem]:
    """Read-only wall screen board at /board. Zero-PII: Token and first name only (PRD Section 9.4)."""
    evaluate_floor_lifecycle_notifications(db)
    return get_live_board_tiles(db)


@router.get("/closeout/check", response_model=CloseoutCheckResponse)
def check_closeout(
    closeout_date: datetime.date = Query(default_factory=datetime.date.today),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("closeout:run")),
) -> CloseoutCheckResponse:
    """Check whether day closeout can proceed (PRD Section 9.5)."""
    return run_closeout_check(db, closeout_date)


@router.post("/closeout/commit")
def commit_day_closeout(
    req: CloseoutSubmitRequest,
    closeout_date: datetime.date = Query(default_factory=datetime.date.today),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("closeout:run")),
) -> dict[str, Any]:
    """Commit day closeout (PRD Section 9.5)."""
    user, _, _ = auth
    cl = commit_closeout(
        db=db,
        closeout_date=closeout_date,
        notes=req.notes,
        user_id=user.user_id,
        override_reason=req.override_reason,
    )
    return {
        "status": "SUCCESS",
        "closeout_id": str(cl.id),
        "closeout_date": str(cl.closeout_date),
        "closed_at": cl.closed_at.isoformat(),
    }


@router.get("/registers/daily")
def get_daily_procedure_register(
    register_date: datetime.date = Query(default_factory=datetime.date.today),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("register:print")),
    x_device_id: str = Header("supervisor_console", alias="X-Device-Id"),
) -> Response:
    """Generate and download Daily Procedure Register PDF A4 landscape (PRD Section 9.5 & Section 15)."""
    user, device, _ = auth
    sessions = db.scalars(
        select(SchedSession).where(
            SchedSession.session_date == register_date,
            SchedSession.voided_at.is_(None),
        ).order_by(SchedSession.sitting_number.asc())
    ).all()

    sessions_data = []
    for s in sessions:
        pat = db.scalars(select(Patient).where(Patient.uhid == s.course.patient_uhid)).first()
        proc = db.scalars(select(Procedure).where(Procedure.code == s.course.procedure_code)).first()
        ae = db.scalars(select(AdverseEvent).where(AdverseEvent.session_id == s.id)).first()

        sessions_data.append(
            {
                "token": s.sitting_number,
                "uhid": s.course.patient_uhid,
                "patient_name": pat.full_name if pat else "Unknown",
                "procedure": proc.name_en if proc else s.course.procedure_code,
                "room": s.room.name if s.room else "Room",
                "therapist": s.therapist.name if s.therapist else "Therapist",
                "start": s.start_time.strftime("%H:%M"),
                "end": s.end_time.strftime("%H:%M"),
                "state": s.status,
                "has_ae": ae is not None,
            }
        )

    data = {
        "date": str(register_date),
        "sessions": sessions_data,
    }

    print_result = execute_print(
        session=db,
        user=user,
        device_id=device.id or x_device_id,
        template_name="daily_procedure_register",
        document_type="a4_pdf",
        language="en",
        context_reference=f"register:{register_date}",
        data=data,
    )

    return Response(
        content=print_result.pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=register_{register_date}.pdf"},
    )
