"""Procedure Records Service: Vega, Basti, Post-Vitals, and Shuddhi Assessment (WP4.3 - WP4.5).

PRD Section 5:
- Vega Entry: running automatic vega_number, 1-3000 ml quantity, content chips, append-only with void reason.
- Basti Entry: Anuvasana / Niruha, given and evacuation timestamps, retention time calculation (0-1440 min).
- Post-Procedure Quick Vitals: limits checking, on-duty doctor alert on out-of-range values.
- Shuddhi Assessment: To Assess queue, KLE criteria display, advisory evaluation, doctor grading (PRAVARA, MADHYAMA, AVARA), addendum mechanism.
"""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from backend.app.models.clinical_depth import (
    BastiEntry,
    PostProcedureVitals,
    ShuddhiAssessment,
    ShuddhiCriteria,
    VegaEntry,
)
from backend.app.models.depth_scheduling import DoctorAlert
from backend.app.models.floor import SessionEvent
from backend.app.models.scheduling import Session as SchedSession
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    BastiEntryCreate,
    PostProcedureVitalsCreate,
    ShuddhiAddendumCreate,
    ShuddhiAssessmentCreate,
    VegaEntryCreate,
)
from backend.app.services.audit import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session


# ==============================================================================
# 1. Vega Entry (WP4.3)
# ==============================================================================

def add_vega_entry(
    session: Session,
    payload: VegaEntryCreate,
    user: AppUser,
    device_id: str,
) -> VegaEntry:
    """Record a vega entry with automatic running vega_number. Append-only."""
    # Verify session exists
    ses = session.get(SchedSession, payload.session_id)
    if not ses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Session not found."},
        )

    # Validate limits: 1 to 3000 ml
    if payload.quantity_ml < 1 or payload.quantity_ml > 3000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_VEGA_QUANTITY",
                "message": f"Vega quantity {payload.quantity_ml}ml is outside allowable range (1 - 3000 ml).",
            },
        )

    # Determine automatic vega_number (count of non-voided + 1)
    existing_count = session.scalars(
        select(func.count(VegaEntry.id)).where(
            VegaEntry.session_id == payload.session_id,
            VegaEntry.is_voided.is_(False),
            VegaEntry.voided_at.is_(None),
        )
    ).one()
    vega_num = existing_count + 1

    now = datetime.datetime.now(datetime.timezone.utc)
    entry = VegaEntry(
        session_id=payload.session_id,
        vega_number=vega_num,
        quantity_ml=payload.quantity_ml,
        content_chips=payload.content_chips,
        server_time=now,
        device_time=payload.device_time if payload.is_offline else None,
        is_offline=payload.is_offline,
        entered_by=user.user_id,
        is_voided=False,
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(entry)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="vega_entry",
        entity_id=str(entry.id),
        action="VEGA_RECORDED",
        user_id=user.user_id,
        device_id=device_id,
        new_value={
            "session_id": str(payload.session_id),
            "vega_number": vega_num,
            "quantity_ml": payload.quantity_ml,
        },
    )
    session.commit()
    return entry


def void_vega_entry(
    session: Session,
    vega_id: uuid.UUID,
    reason: str,
    user: AppUser,
    device_id: str,
) -> VegaEntry:
    """Void a vega entry with mandatory audit reason. The original row stays visible."""
    entry = session.get(VegaEntry, vega_id)
    if not entry or entry.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ENTRY_NOT_FOUND", "message": "Vega entry not found."},
        )

    if not reason or not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VOID_REASON_REQUIRED", "message": "A reason is required to void a vega entry."},
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    entry.is_voided = True
    entry.void_reason = reason.strip()
    entry.voided_at = now
    entry.voided_by = user.user_id
    entry.updated_by = user.user_id

    sync_log_event(
        session=session,
        entity_type="vega_entry",
        entity_id=str(entry.id),
        action="VEGA_VOIDED",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"session_id": str(entry.session_id), "vega_number": entry.vega_number, "reason": reason},
    )

    session.commit()
    return entry


def get_session_vega_entries(session: Session, session_id: uuid.UUID) -> list[VegaEntry]:
    """Retrieve all vega entries for a session (including voided, clearly labelled)."""
    return list(
        session.scalars(
            select(VegaEntry)
            .where(VegaEntry.session_id == session_id)
            .order_by(VegaEntry.server_time.asc())
        ).all()
    )


# ==============================================================================
# 2. Basti Entry (WP4.3)
# ==============================================================================

def add_basti_entry(
    session: Session,
    payload: BastiEntryCreate,
    user: AppUser,
    device_id: str,
) -> BastiEntry:
    """Record Basti administration with automatic retention calculation from server times."""
    ses = session.get(SchedSession, payload.session_id)
    if not ses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Session not found."},
        )

    retention_mins = None
    if payload.evacuation_at:
        diff_seconds = (payload.evacuation_at - payload.given_at).total_seconds()
        if diff_seconds < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "NEGATIVE_RETENTION", "message": "Evacuation time cannot be before given time."},
            )
        retention_mins = int(diff_seconds // 60)
        if retention_mins > 1440:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "EXCESSIVE_RETENTION", "message": "Retention time exceeds 24 hours (1440 minutes)."},
            )

    now = datetime.datetime.now(datetime.timezone.utc)
    entry = BastiEntry(
        session_id=payload.session_id,
        basti_type=payload.basti_type,
        medicine_name=payload.medicine_name,
        quantity_ml=payload.quantity_ml,
        given_at=payload.given_at,
        evacuation_at=payload.evacuation_at,
        retention_minutes=retention_mins,
        evacuation_chips=payload.evacuation_chips,
        notes=payload.notes,
        server_time=now,
        device_time=payload.device_time if payload.is_offline else None,
        is_offline=payload.is_offline,
        entered_by=user.user_id,
        is_voided=False,
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(entry)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="basti_entry",
        entity_id=str(entry.id),
        action="BASTI_RECORDED",
        user_id=user.user_id,
        device_id=device_id,
        new_value={
            "session_id": str(payload.session_id),
            "basti_type": payload.basti_type,
            "retention_minutes": retention_mins,
        },
    )
    session.commit()
    return entry


def void_basti_entry(
    session: Session,
    basti_id: uuid.UUID,
    reason: str,
    user: AppUser,
    device_id: str,
) -> BastiEntry:
    """Void a basti entry with audit reason."""
    entry = session.get(BastiEntry, basti_id)
    if not entry or entry.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ENTRY_NOT_FOUND", "message": "Basti entry not found."},
        )

    if not reason or not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VOID_REASON_REQUIRED", "message": "A reason is required to void a basti entry."},
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    entry.is_voided = True
    entry.void_reason = reason.strip()
    entry.voided_at = now
    entry.voided_by = user.user_id
    entry.updated_by = user.user_id

    sync_log_event(
        session=session,
        entity_type="basti_entry",
        entity_id=str(entry.id),
        action="BASTI_VOIDED",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"session_id": str(entry.session_id), "reason": reason},
    )

    session.commit()
    return entry


# ==============================================================================
# 3. Post-Procedure Quick Vitals (WP4.4)
# ==============================================================================

def record_post_procedure_vitals(
    session: Session,
    payload: PostProcedureVitalsCreate,
    user: AppUser,
    device_id: str,
) -> PostProcedureVitals:
    """Record post-procedure vitals and trigger doctor alert on out-of-range values."""
    ses = session.get(SchedSession, payload.session_id)
    if not ses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Session not found."},
        )

    # Check alert vitals configuration
    is_out = False
    alert_setting = session.scalars(select(Setting).where(Setting.key == "alert_vitals")).first()
    alert_limits = {
        "bp_systolic_high": 140, "bp_systolic_low": 90,
        "bp_diastolic_high": 90, "bp_diastolic_low": 60,
        "pulse_high": 110, "pulse_low": 50,
        "temp_high_c": 38.0, "spo2_low": 94
    }
    if alert_setting and alert_setting.value:
        try:
            parsed = json.loads(alert_setting.value) if isinstance(alert_setting.value, str) else alert_setting.value
            if isinstance(parsed, dict):
                alert_limits.update(parsed)
        except Exception:
            pass

    if payload.bp_systolic is not None and (
        payload.bp_systolic > alert_limits.get("bp_systolic_high", 140)
        or payload.bp_systolic < alert_limits.get("bp_systolic_low", 90)
    ):
        is_out = True
    if payload.bp_diastolic is not None and (
        payload.bp_diastolic > alert_limits.get("bp_diastolic_high", 90)
        or payload.bp_diastolic < alert_limits.get("bp_diastolic_low", 60)
    ):
        is_out = True
    if payload.pulse is not None and (
        payload.pulse > alert_limits.get("pulse_high", 110)
        or payload.pulse < alert_limits.get("pulse_low", 50)
    ):
        is_out = True
    if payload.spo2 is not None and payload.spo2 < alert_limits.get("spo2_low", 94):
        is_out = True

    now = datetime.datetime.now(datetime.timezone.utc)
    vitals = PostProcedureVitals(
        session_id=payload.session_id,
        bp_systolic=payload.bp_systolic,
        bp_diastolic=payload.bp_diastolic,
        pulse=payload.pulse,
        temp_c=payload.temp_c,
        spo2=payload.spo2,
        therapist_notes=payload.therapist_notes,
        post_chips=payload.post_chips,
        is_out_of_range=is_out,
        alert_sent=is_out,
        entered_by=user.user_id,
        entered_at=now,
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(vitals)

    if is_out:
        # Create DoctorAlert for on-duty doctor (P0-ALERT)
        on_duty_doc = session.scalars(
            select(AppUser).where(AppUser.role_id == "DOCTOR", AppUser.on_duty.is_(True), AppUser.active.is_(True))
        ).first()
        doc_id = on_duty_doc.user_id if on_duty_doc else "doc_faculty"
        pat_uhid = ses.course.patient_uhid if ses.course else "UNKNOWN"

        alert = DoctorAlert(
            doctor_id=doc_id,
            patient_uhid=pat_uhid,
            alert_type="OUT_OF_RANGE_POST_VITALS",
            message=f"Post-procedure vitals out of range for session {ses.id} (BP: {payload.bp_systolic}/{payload.bp_diastolic}, Pulse: {payload.pulse}, SpO2: {payload.spo2}%). Immediate review recommended.",
            status="OPEN",
            created_by=user.user_id,
            created_device=device_id,
            updated_by=user.user_id,
        )
        session.add(alert)

    session.flush()

    sync_log_event(
        session=session,
        entity_type="post_procedure_vitals",
        entity_id=str(vitals.id),
        action="POST_VITALS_RECORDED",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"session_id": str(payload.session_id), "is_out_of_range": is_out},
    )
    session.commit()
    return vitals


# ==============================================================================
# 4. Shuddhi Assessment (WP4.5)
# ==============================================================================

def get_to_assess_sessions(session: Session) -> list[dict[str, Any]]:
    """Retrieve completed Vamana/Virechana/Basti sessions requiring Shuddhi assessment."""
    from backend.app.models.patient import Patient
    from backend.app.models.scheduling import Course

    stmt = (
        select(SchedSession)
        .join(Course, SchedSession.course_id == Course.id)
        .where(
            SchedSession.status == "COMPLETED",
            Course.procedure_code.in_(["VAMANA", "VIRECHANA", "BASTI", "NIRUHA_BASTI"]),
            SchedSession.voided_at.is_(None),
        )
        .order_by(SchedSession.session_date.asc())
    )
    sessions = session.scalars(stmt).all()
    results = []

    for s in sessions:
        # Check if already assessed
        assessment = session.scalars(
            select(ShuddhiAssessment).where(
                ShuddhiAssessment.session_id == s.id,
                ShuddhiAssessment.voided_at.is_(None),
            )
        ).first()

        if not assessment:
            vega_count = session.scalars(
                select(func.count(VegaEntry.id)).where(
                    VegaEntry.session_id == s.id,
                    VegaEntry.is_voided.is_(False),
                )
            ).one()
            total_qty = session.scalars(
                select(func.coalesce(func.sum(VegaEntry.quantity_ml), 0)).where(
                    VegaEntry.session_id == s.id,
                    VegaEntry.is_voided.is_(False),
                )
            ).one()
            pat = session.scalars(select(Patient).where(Patient.uhid == s.course.patient_uhid)).first()

            results.append({
                "session_id": str(s.id),
                "patient_uhid": s.course.patient_uhid,
                "patient_name": pat.full_name if pat else s.course.patient_uhid,
                "procedure_code": s.course.procedure_code,
                "sitting_number": s.sitting_number,
                "scheduled_date": s.session_date.isoformat(),
                "vega_count": vega_count,
                "total_quantity_ml": total_qty,
                "status": "PENDING_ASSESSMENT",
            })

    return results


def calculate_shuddhi_advisory(
    criteria: ShuddhiCriteria | None,
    vega_count: int,
    total_ml: int,
) -> str:
    """Calculate deterministic advisory line based on KLE criteria rules."""
    if not criteria or not criteria.numeric_rules:
        return "NO_CRITERIA"

    # Example criteria rule evaluation
    for rule in criteria.numeric_rules:
        metric = rule.get("metric")
        op_code = rule.get("op")
        val = rule.get("value")
        grade = rule.get("grade")

        target_val = vega_count if metric == "vega_count" else total_ml
        if op_code == ">=" and target_val >= val:
            return f"Meets criteria for {grade}"
        elif op_code == "<=" and target_val <= val:
            return f"Meets criteria for {grade}"

    return "Does not meet standard thresholds (advisory only)"


def record_shuddhi_assessment(
    session: Session,
    payload: ShuddhiAssessmentCreate,
    doctor: AppUser,
    device_id: str,
) -> ShuddhiAssessment:
    """Record doctor Shuddhi grading (PRAVARA, MADHYAMA, AVARA).

    Advisory line is calculated from approved criteria, but final grade is always doctor's choice.
    """
    ses = session.get(SchedSession, payload.session_id)
    if not ses:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SESSION_NOT_FOUND", "message": "Session not found."},
        )

    # Check for existing assessment
    existing = session.scalars(
        select(ShuddhiAssessment).where(
            ShuddhiAssessment.session_id == payload.session_id,
            ShuddhiAssessment.voided_at.is_(None),
        )
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ALREADY_ASSESSED",
                "message": "Session already assessed. Use addendum to modify assessment.",
            },
        )

    pat_uhid = ses.course.patient_uhid if ses.course else "UNKNOWN"
    proc_code = ses.course.procedure_code if ses.course else "VAMANA"

    # Fetch approved criteria for procedure
    crit = session.scalars(
        select(ShuddhiCriteria)
        .where(
            ShuddhiCriteria.procedure_code == proc_code,
            ShuddhiCriteria.status == "APPROVED",
            ShuddhiCriteria.voided_at.is_(None),
        )
        .order_by(ShuddhiCriteria.version_number.desc())
    ).first()

    # Calculate advisory
    vega_count = session.scalars(
        select(func.count(VegaEntry.id)).where(
            VegaEntry.session_id == ses.id,
            VegaEntry.is_voided.is_(False),
        )
    ).one()
    total_qty = session.scalars(
        select(func.coalesce(func.sum(VegaEntry.quantity_ml), 0)).where(
            VegaEntry.session_id == ses.id,
            VegaEntry.is_voided.is_(False),
        )
    ).one()

    advisory = calculate_shuddhi_advisory(crit, vega_count, total_qty)

    now = datetime.datetime.now(datetime.timezone.utc)
    assessment = ShuddhiAssessment(
        session_id=ses.id,
        patient_uhid=pat_uhid,
        procedure_code=proc_code,
        grade=payload.grade,
        criteria_version=crit.version_number if crit else 1,
        criteria_id=crit.id if crit else None,
        doctor_id=doctor.user_id,
        assessed_at=now,
        notes=payload.notes,
        advisory_result=advisory,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(assessment)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="shuddhi_assessment",
        entity_id=str(assessment.id),
        action="SHUDDHI_ASSESSED",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={
            "session_id": str(ses.id),
            "grade": payload.grade,
            "criteria_version": assessment.criteria_version,
            "doctor_id": doctor.user_id,
        },
    )
    session.commit()
    return assessment


def add_shuddhi_addendum(
    session: Session,
    assessment_id: uuid.UUID,
    payload: ShuddhiAddendumCreate,
    doctor: AppUser,
    device_id: str,
) -> ShuddhiAssessment:
    """Add a dated addendum to an existing Shuddhi assessment."""
    assessment = session.get(ShuddhiAssessment, assessment_id)
    if not assessment or assessment.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ASSESSMENT_NOT_FOUND", "message": "Shuddhi assessment not found."},
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    date_str = now.strftime("%Y-%m-%d %H:%M:%S UTC")
    prev_notes = assessment.addendum_notes or ""
    new_entry = f"[{date_str} by Dr. {doctor.name}]: {payload.addendum_notes}"

    if payload.grade:
        new_entry += f" (Grade changed from {assessment.grade} to {payload.grade})"
        assessment.grade = payload.grade

    assessment.addendum_notes = f"{prev_notes}\n{new_entry}".strip()
    assessment.addendum_by = doctor.user_id
    assessment.addendum_at = now
    assessment.updated_by = doctor.user_id

    sync_log_event(
        session=session,
        entity_type="shuddhi_assessment",
        entity_id=str(assessment.id),
        action="SHUDDHI_ADDENDUM_ADDED",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"new_grade": assessment.grade, "addendum": payload.addendum_notes},
    )

    session.commit()
    return assessment



def get_shuddhi_assessments(session: Session, patient_uhid: str | None = None) -> list[dict[str, Any]]:
    """List recorded Shuddhi assessments enriched with patient and doctor names."""
    from backend.app.models.patient import Patient

    stmt = (
        select(ShuddhiAssessment)
        .where(ShuddhiAssessment.voided_at.is_(None))
        .order_by(ShuddhiAssessment.assessed_at.desc())
    )
    if patient_uhid:
        stmt = stmt.where(ShuddhiAssessment.patient_uhid == patient_uhid)

    rows = session.scalars(stmt).all()
    pat_map = (
        {
            p.uhid: p.full_name
            for p in session.scalars(select(Patient).where(Patient.uhid.in_({r.patient_uhid for r in rows}))).all()
        }
        if rows
        else {}
    )
    doc_map = (
        {
            u.user_id: u.name
            for u in session.scalars(select(AppUser).where(AppUser.user_id.in_({r.doctor_id for r in rows}))).all()
        }
        if rows
        else {}
    )

    return [
        {
            "id": str(r.id),
            "session_id": str(r.session_id),
            "patient_uhid": r.patient_uhid,
            "patient_name": pat_map.get(r.patient_uhid, r.patient_uhid),
            "procedure_code": r.procedure_code,
            "grade": r.grade,
            "criteria_version": r.criteria_version,
            "doctor_id": r.doctor_id,
            "doctor_name": doc_map.get(r.doctor_id, r.doctor_id),
            "assessed_at": r.assessed_at.isoformat() if r.assessed_at else None,
            "notes": r.notes,
            "advisory_result": r.advisory_result,
            "addendum_notes": r.addendum_notes,
            "addendum_by": r.addendum_by,
            "addendum_at": r.addendum_at.isoformat() if r.addendum_at else None,
        }
        for r in rows
    ]
