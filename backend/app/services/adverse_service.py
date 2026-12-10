"""Adverse Event Review, Clearance Hard Stop, and Adverse Register Service (WP4.7, WP4.8).

PRD Phase 4 Sections 6.1, 6.2, 6.3 & Section 13:
- Moderate/severe adverse events require doctor review and a second faculty review before closing.
- Moderate/severe adverse events place subsequent sessions into Doctor clearance needed (Hard stop on pre-check).
- Mild adverse events display an informational banner and do not block.
- Previous event banner displayed on next session pre-check and therapist tablet.
- Register reporting: ADMIN sees counts only (zero PII), DOCTOR sees full clinical details.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.db.session import SyncSessionLocal
from backend.app.models.floor import AdverseEvent
from backend.app.models.clinical_depth import (
    AdverseClearance,
    AdverseReview,
    AdverseSecondReview,
)
from backend.app.models.scheduling import Course, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    AdverseClearanceCreate,
    AdversePrecheckStatusResponse,
    AdverseReviewCreate,
    AdverseSecondReviewCreate,
)
from backend.app.services.sync_service import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def check_session_adverse_clearance(session: Session, session_id: uuid.UUID) -> AdversePrecheckStatusResponse:
    """Check if subsequent session is blocked by uncleared moderate/severe adverse event."""
    ses = session.get(SchedSession, session_id)
    if not ses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Session not found."},
        )

    pat_uhid = ses.course.patient_uhid if ses.course else None
    if not pat_uhid:
        return AdversePrecheckStatusResponse(is_blocked=False)

    # 1. Look for the most recent adverse event for the patient banner
    latest_event = session.scalars(
        select(AdverseEvent)
        .join(SchedSession, AdverseEvent.session_id == SchedSession.id)
        .join(Course, SchedSession.course_id == Course.id)
        .where(Course.patient_uhid == pat_uhid)
        .order_by(AdverseEvent.reported_at.desc())
    ).first()

    previous_banner = None
    if latest_event:
        chip_str = ", ".join(latest_event.event_chips) if latest_event.event_chips else (latest_event.symptoms or ["event"])[0]
        previous_banner = f"Previous event: {chip_str}, {latest_event.severity}"

    # 2. Look for any moderate or severe events that require clearance
    critical_events = session.scalars(
        select(AdverseEvent)
        .join(SchedSession, AdverseEvent.session_id == SchedSession.id)
        .join(Course, SchedSession.course_id == Course.id)
        .where(
            Course.patient_uhid == pat_uhid,
            AdverseEvent.severity.in_(["MODERATE", "SEVERE"]),
        )
        .order_by(AdverseEvent.reported_at.desc())
    ).all()

    for evt in critical_events:
        # Check if cleared
        clearance = session.scalars(
            select(AdverseClearance).where(AdverseClearance.adverse_event_id == evt.id)
        ).first()

        if not clearance or clearance.decision != "CONTINUE":
            # Check if second review is pending
            sec_rev = session.scalars(
                select(AdverseSecondReview).where(AdverseSecondReview.adverse_event_id == evt.id)
            ).first()

            chip_summary = ", ".join(evt.event_chips) if evt.event_chips else "Critical Adverse Event"
            return AdversePrecheckStatusResponse(
                is_blocked=True,
                reason_code="DOCTOR_CLEARANCE_NEEDED",
                event_summary=chip_summary,
                previous_event_banner=previous_banner,
                second_review_pending=(sec_rev is None),
            )

    return AdversePrecheckStatusResponse(
        is_blocked=False,
        previous_event_banner=previous_banner,
    )


def record_adverse_review(
    session: Session,
    event_id: uuid.UUID,
    payload: AdverseReviewCreate,
    doctor: AppUser,
    device_id: str,
) -> AdverseReview:
    """Doctor records initial clinical review of an adverse floor event."""
    evt = session.get(AdverseEvent, event_id)
    if not evt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVENT_NOT_FOUND", "message": "Adverse event not found."},
        )

    # Check if review already exists
    existing = session.scalars(
        select(AdverseReview).where(AdverseReview.adverse_event_id == event_id)
    ).first()
    if existing:
        existing.actions_taken = payload.actions_taken
        existing.outcome = payload.outcome
        existing.relation = payload.relation
        existing.follow_up_needed = payload.follow_up_needed
        existing.notes = payload.notes
        existing.doctor_id = doctor.user_id
        session.commit()
        return existing

    review = AdverseReview(
        adverse_event_id=event_id,
        doctor_id=doctor.user_id,
        actions_taken=payload.actions_taken,
        outcome=payload.outcome,
        relation=payload.relation,
        follow_up_needed=payload.follow_up_needed,
        notes=payload.notes,
        is_demo=evt.is_demo,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(review)

    # If mild, review closes the event
    if evt.severity == "MILD":
        evt.is_closed = True

    session.flush()

    sync_log_event(
        session=session,
        entity_type="ADVERSE_REVIEW",
        entity_id=review.id,
        action="CREATE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"event_id": str(event_id), "outcome": payload.outcome},
    )
    session.commit()
    return review


def record_adverse_second_review(
    session: Session,
    event_id: uuid.UUID,
    payload: AdverseSecondReviewCreate,
    doctor: AppUser,
    device_id: str,
) -> AdverseSecondReview:
    """Mandatory second faculty review for moderate and severe adverse events."""
    evt = session.get(AdverseEvent, event_id)
    if not evt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVENT_NOT_FOUND", "message": "Adverse event not found."},
        )

    # Verify first review exists
    first_review = session.scalars(
        select(AdverseReview).where(AdverseReview.adverse_event_id == event_id)
    ).first()
    if not first_review:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PRIMARY_REVIEW_REQUIRED", "message": "Primary doctor review required before second review."},
        )

    # Enforce distinct Senior Faculty second reviewer (cannot be same clinician or PG/Intern)
    if first_review.doctor_id == doctor.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "DISTINCT_FACULTY_REQUIRED",
                "message": "Second review must be performed by a different Senior Faculty physician.",
            },
        )
    if (doctor.doctor_attributes or {}).get("is_pg_or_intern"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SENIOR_FACULTY_REQUIRED",
                "message": "PG Scholars / Interns cannot sign second faculty adverse clearance.",
            },
        )

    sec_review = AdverseSecondReview(
        adverse_event_id=event_id,
        faculty_doctor_id=doctor.user_id,
        agreement_status=payload.agreement_status,
        notes=payload.notes,
        is_demo=evt.is_demo,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(sec_review)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="ADVERSE_SECOND_REVIEW",
        entity_id=sec_review.id,
        action="CREATE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"event_id": str(event_id), "status": payload.agreement_status},
    )
    session.commit()
    return sec_review


def record_adverse_clearance(
    session: Session,
    event_id: uuid.UUID,
    payload: AdverseClearanceCreate,
    doctor: AppUser,
    device_id: str,
) -> AdverseClearance:
    """Doctor records clearance decision releasing the pre-check hard-stop."""
    evt = session.get(AdverseEvent, event_id)
    if not evt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVENT_NOT_FOUND", "message": "Adverse event not found."},
        )

    # If moderate or severe, require second review before clearance
    if evt.severity in ["MODERATE", "SEVERE"]:
        sec_rev = session.scalars(
            select(AdverseSecondReview).where(AdverseSecondReview.adverse_event_id == event_id)
        ).first()
        if not sec_rev:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SECOND_REVIEW_REQUIRED", "message": "Second faculty review required before clearance."},
            )

    clearance = AdverseClearance(
        adverse_event_id=event_id,
        patient_uhid=evt.patient_uhid,
        doctor_id=doctor.user_id,
        decision=payload.decision,
        reason=payload.reason,
        is_demo=evt.is_demo,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(clearance)
    evt.is_closed = True
    # Release HOLD on session when cleared to continue
    if evt.session and evt.session.status == "HOLD":
        if payload.decision == "CONTINUE":
            evt.session.status = "ARRIVED" if evt.session.actual_start_time else "SCHEDULED"
            evt.session.hold_reason = None
        elif payload.decision == "STOP_COURSE":
            evt.session.status = "CANCELLED"
            evt.session.hold_reason = f"Stopped by Doctor Clearance: {payload.reason}"
        evt.session.updated_by = doctor.user_id
    session.flush()

    sync_log_event(
        session=session,
        entity_type="ADVERSE_CLEARANCE",
        entity_id=clearance.id,
        action="CREATE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"event_id": str(event_id), "decision": payload.decision},
    )
    session.commit()
    return clearance


def clear_adverse_event_for_session(
    session: Session,
    session_id: uuid.UUID,
    decision: str,
    reason: str,
    doctor: AppUser,
    device_id: str,
) -> AdverseClearance:
    """Convenience helper to clear the blocking adverse event directly from session view."""
    ses = session.get(SchedSession, session_id)
    if not ses or not ses.course:
        raise HTTPException(status_code=404, detail="Session or course not found.")

    critical_event = session.scalars(
        select(AdverseEvent)
        .join(SchedSession, AdverseEvent.session_id == SchedSession.id)
        .join(Course, SchedSession.course_id == Course.id)
        .where(
            Course.patient_uhid == ses.course.patient_uhid,
            AdverseEvent.severity.in_(["MODERATE", "SEVERE"]),
            AdverseEvent.is_closed.is_(False),
        )
        .order_by(AdverseEvent.reported_at.desc())
    ).first()

    if not critical_event:
        raise HTTPException(status_code=400, detail="No active unclosed adverse event requiring clearance.")

    return record_adverse_clearance(
        session=session,
        event_id=critical_event.id,
        payload=AdverseClearanceCreate(decision=decision, reason=reason),
        doctor=doctor,
        device_id=device_id,
    )


def get_adverse_event_register(
    session: Session,
    user: AppUser,
    month: str | None = None,
    procedure_code: str | None = None,
    severity: str | None = None,
) -> dict[str, Any]:
    """Adverse event register. ADMIN sees counts only; DOCTOR sees full clinical details."""
    query = select(AdverseEvent).join(SchedSession, AdverseEvent.session_id == SchedSession.id).join(Course, SchedSession.course_id == Course.id)
    if procedure_code:
        query = query.where(Course.procedure_code == procedure_code)
    if severity:
        query = query.where(AdverseEvent.severity == severity)

    events = session.scalars(query.order_by(AdverseEvent.reported_at.desc())).all()

    # Calculate severity aggregates
    counts_by_severity = {
        "MILD": sum(1 for e in events if e.severity == "MILD"),
        "MODERATE": sum(1 for e in events if e.severity == "MODERATE"),
        "SEVERE": sum(1 for e in events if e.severity == "SEVERE"),
    }

    counts_by_procedure: dict[str, int] = {}
    for e in events:
        p_code = e.procedure_code or "GENERAL"
        counts_by_procedure[p_code] = counts_by_procedure.get(p_code, 0) + 1

    # ADMIN: Strictly return counts and zero clinical PII
    if user.role_id == "ADMIN":
        return {
            "total_count": len(events),
            "counts_by_severity": counts_by_severity,
            "counts_by_procedure": counts_by_procedure,
            "events": None,
        }

    # DOCTOR / SUPERVISOR: Return detailed clinical list with reviews & clearance
    details = []
    for e in events:
        rev = session.scalars(select(AdverseReview).where(AdverseReview.adverse_event_id == e.id)).first()
        sec_rev = session.scalars(select(AdverseSecondReview).where(AdverseSecondReview.adverse_event_id == e.id)).first()
        clearance = session.scalars(select(AdverseClearance).where(AdverseClearance.adverse_event_id == e.id)).first()

        time_to_review_min = None
        if rev and rev.reviewed_at and e.occurred_at:
            time_to_review_min = int((rev.reviewed_at - e.occurred_at).total_seconds() / 60)

        details.append({
            "id": str(e.id),
            "session_id": str(e.session_id),
            "patient_uhid": e.patient_uhid,
            "procedure_code": e.procedure_code,
            "severity": e.severity,
            "event_chips": e.event_chips,
            "description": e.notes,
            "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
            "reported_by": e.reported_by,
            "is_closed": e.is_closed,
            "time_to_review_minutes": time_to_review_min,
            "review": {
                "doctor_id": rev.doctor_id,
                "outcome": rev.outcome,
                "relation": rev.relation,
                "actions_taken": rev.actions_taken,
                "notes": rev.notes,
            } if rev else None,
            "second_review": {
                "faculty_doctor_id": sec_rev.faculty_doctor_id,
                "agreement_status": sec_rev.agreement_status,
                "notes": sec_rev.notes,
            } if sec_rev else None,
            "clearance": {
                "doctor_id": clearance.doctor_id,
                "decision": clearance.decision,
                "reason": clearance.reason,
            } if clearance else None,
        })

    return {
        "total_count": len(events),
        "counts_by_severity": counts_by_severity,
        "counts_by_procedure": counts_by_procedure,
        "events": details,
    }
