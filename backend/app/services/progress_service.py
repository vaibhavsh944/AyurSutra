"""Course Review Consultation and Doctor Progress Summary Services (WP4.10, WP4.11).

PRD Phase 4 Section 8 & Section 13:
- Reception can check in a patient mid-course for Course Review; consent version is verified.
- Doctor review tracks individual complaint status changes (BETTER, SAME, WORSE), vitals, adverse alerts.
- Progress summary screen aggregates sessions completed/missed, vitals trend, complaint trends,
  outcome scores, adverse events, procedure records (vegas, bastis, shuddhi grades).
- Opening progress summary is strictly audited and logged as a clinical record view.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.models.floor import AdverseEvent
from backend.app.models.clinical_depth import (
    BastiEntry,
    ComplaintChange,
    OutcomeScore,
    PostProcedureVitals,
    ReviewConsult,
    ShuddhiAssessment,
    VegaEntry,
)
from backend.app.models.patient import Patient
from backend.app.models.scheduling import Course, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical_depth import ReviewConsultCreate
from backend.app.services.sync_service import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def create_course_review_consultation(
    session: Session,
    payload: ReviewConsultCreate,
    doctor: AppUser,
    device_id: str,
) -> ReviewConsult:
    """Doctor conducts and signs a short course review consultation."""
    visit = session.get(Visit, payload.visit_id)
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VISIT_NOT_FOUND", "message": "Visit not found."},
        )

    signed_now = None
    stat = "DRAFT"
    if payload.sign or payload.status == "SIGNED":
        stat = "SIGNED"
        signed_now = datetime.datetime.now(datetime.timezone.utc)

    review = ReviewConsult(
        visit_id=payload.visit_id,
        patient_uhid=payload.patient_uhid,
        doctor_id=doctor.user_id,
        course_id=payload.course_id,
        vitals_id=payload.vitals_id,
        notes=payload.notes,
        status=stat,
        signed_at=signed_now,
        is_demo=False,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(review)
    session.flush()

    # Store individual complaint trend evaluations
    complaint_items = payload.complaint_changes or payload.complaints or []
    for item in complaint_items:
        change = ComplaintChange(
            review_consult_id=review.id,
            complaint_id=item.complaint_id,
            complaint_name=item.complaint_name,
            status_change=item.status_change,
            notes=item.notes,
            is_demo=False,
            created_by=doctor.user_id,
            created_device=device_id,
            updated_by=doctor.user_id,
        )
        session.add(change)

    sync_log_event(
        session=session,
        entity_type="REVIEW_CONSULT",
        entity_id=review.id,
        action="SIGN" if stat == "SIGNED" else "CREATE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"patient_uhid": payload.patient_uhid, "status": stat},
    )
    session.commit()
    return review


def get_doctor_progress_summary(
    session: Session,
    patient_uhid: str,
    doctor: AppUser,
    device_id: str,
) -> dict[str, Any]:
    """Assemble single comprehensive doctor progress summary and audit clinical record view."""
    pat = session.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    if not pat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PATIENT_NOT_FOUND", "message": "Patient not found."},
        )

    # 1. Fetch courses and sessions
    courses = session.scalars(
        select(Course).where(Course.patient_uhid == patient_uhid).order_by(Course.created_at.desc())
    ).all()

    course_data = []
    session_ids = []
    for c in courses:
        ses_list = session.scalars(
            select(SchedSession).where(SchedSession.course_id == c.id).order_by(SchedSession.sitting_number)
        ).all()
        ses_items = []
        for s in ses_list:
            session_ids.append(s.id)
            ses_items.append({
                "session_id": str(s.id),
                "sitting_number": s.sitting_number,
                "session_date": s.session_date.isoformat(),
                "status": s.status,
                "delay_minutes": s.delay_minutes,
                "missed_reason": s.missed_reason,
            })
        course_data.append({
            "course_id": str(c.id),
            "procedure_code": c.procedure_code,
            "total_sittings": c.total_sittings,
            "completed_sittings": c.completed_sittings,
            "status": c.status,
            "sessions": ses_items,
        })

    # 2. Vitals trend
    vitals_records = session.scalars(
        select(PostProcedureVitals)
        .where(PostProcedureVitals.session_id.in_(session_ids))
        .order_by(PostProcedureVitals.entered_at)
    ).all() if session_ids else []

    vitals_trend = [{
        "session_id": str(v.session_id),
        "bp": f"{v.bp_systolic}/{v.bp_diastolic}" if v.bp_systolic and v.bp_diastolic else None,
        "pulse": v.pulse,
        "spo2": v.spo2,
        "is_out_of_range": v.is_out_of_range,
        "recorded_at": v.entered_at.isoformat(),
    } for v in vitals_records]

    # 3. Complaint changes across review visits
    complaint_changes = session.scalars(
        select(ComplaintChange)
        .join(ReviewConsult, ComplaintChange.review_consult_id == ReviewConsult.id)
        .where(ReviewConsult.patient_uhid == patient_uhid)
        .order_by(ComplaintChange.created_at)
    ).all()

    complaint_trends = [{
        "complaint_name": cc.complaint_name,
        "status_change": cc.status_change,
        "notes": cc.notes,
        "date": cc.created_at.isoformat() if cc.created_at else None,
    } for cc in complaint_changes]

    # 4. Outcome scores
    scores = session.scalars(
        select(OutcomeScore)
        .where(OutcomeScore.patient_uhid == patient_uhid)
        .order_by(OutcomeScore.recorded_at)
    ).all()

    score_items = [{
        "scale_code": sc.scale_code,
        "scale_version": sc.scale_version,
        "time_point": sc.time_point,
        "raw_score": float(sc.raw_score) if sc.raw_score is not None else None,
        "band": sc.band,
        "respondent": sc.respondent,
        "is_skipped": sc.is_skipped,
        "skip_reason": sc.skip_reason,
        "recorded_at": sc.recorded_at.isoformat(),
    } for sc in scores]

    # 5. Adverse floor events
    adv_events = session.scalars(
        select(AdverseEvent)
        .join(SchedSession, AdverseEvent.session_id == SchedSession.id)
        .join(Course, SchedSession.course_id == Course.id)
        .where(Course.patient_uhid == patient_uhid)
        .order_by(AdverseEvent.reported_at.desc())
    ).all()

    adverse_list = [{
        "id": str(ae.id),
        "severity": ae.severity,
        "event_chips": ae.event_chips,
        "occurred_at": ae.occurred_at.isoformat() if ae.occurred_at else None,
        "is_closed": ae.is_closed,
    } for ae in adv_events]

    # 6. Key procedure values (vegas, bastis, shuddhi assessments)
    vegas = session.scalars(
        select(VegaEntry)
        .where(VegaEntry.session_id.in_(session_ids), VegaEntry.is_voided.is_(False))
        .order_by(VegaEntry.vega_number)
    ).all() if session_ids else []

    bastis = session.scalars(
        select(BastiEntry)
        .where(BastiEntry.session_id.in_(session_ids), BastiEntry.is_voided.is_(False))
        .order_by(BastiEntry.given_at)
    ).all() if session_ids else []

    shuddhis = session.scalars(
        select(ShuddhiAssessment)
        .where(ShuddhiAssessment.patient_uhid == patient_uhid)
        .order_by(ShuddhiAssessment.assessed_at.desc())
    ).all()

    procedure_values = {
        "vega_count": len(vegas),
        "total_vega_ml": sum(v.quantity_ml for v in vegas),
        "basti_count": len(bastis),
        "latest_retention_minutes": bastis[-1].retention_minutes if bastis else None,
        "shuddhi_grade": shuddhis[0].grade if shuddhis else None,
        "shuddhi_notes": shuddhis[0].notes if shuddhis else None,
    }

    # 7. Audit log: record clinical record view (Zero-PII compliance & clinical audit)
    view_log_id = uuid.uuid4()
    sync_log_event(
        session=session,
        entity_type="CLINICAL_RECORD_VIEW",
        entity_id=view_log_id,
        action="VIEW",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"patient_uhid": patient_uhid, "viewer_role": doctor.role_id},
    )
    session.commit()

    return {
        "patient": {
            "uhid": pat.uhid,
            "name": pat.name_original or pat.name_latin,
            "gender": pat.gender,
            "dob": pat.dob.isoformat() if pat.dob else None,
        },
        "courses": course_data,
        "vitals_trend": vitals_trend,
        "complaint_trends": complaint_trends,
        "outcome_scores": score_items,
        "adverse_events": adverse_list,
        "procedure_values": procedure_values,
        "clinical_record_view_logged": True,
    }
