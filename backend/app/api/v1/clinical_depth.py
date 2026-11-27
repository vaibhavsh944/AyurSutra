"""Phase 4 Clinical Depth API Endpoints (Milestone 4A).

PRD Section 4 & 5:
- Form Engine: import, validate, preview, approve
- Ayurvedic Examination: record, validate required, sign
- Procedure records: Vega entries, Basti entries, voids
- Post-procedure quick vitals & doctor alerts
- Shuddhi assessment, criteria, addendum, To Assess queue
- Printable OPD Panchakarma Chart and Basti Fitness Form
"""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.clinical_depth import (
    ExamRecord,
    FormAnswer,
    ShuddhiAssessment,
    ShuddhiCriteria,
)
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.rules_forms import FormDefinition
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    AdverseClearanceCreate,
    AdversePrecheckStatusResponse,
    AdverseReviewCreate,
    AdverseSecondReviewCreate,
    BastiEntryCreate,
    BastiEntryResponse,
    ExamRecordCreate,
    ExamRecordResponse,
    FormApproveRequest,
    FormImportRequest,
    FormImportResponse,
    OutcomeScoreCreate,
    OutcomeScoreResponse,
    PostProcedureVitalsCreate,
    PostProcedureVitalsResponse,
    ReviewConsultCreate,
    ReviewConsultResponse,
    RuleImportRequest,
    RuleOverrideCreate,
    RuleTestBenchRequest,
    RuleTestBenchResponse,
    ScaleImportRequest,
    ShuddhiAddendumCreate,
    ShuddhiAssessmentCreate,
    ShuddhiAssessmentResponse,
    VegaEntryCreate,
    VegaEntryResponse,
    VoidEntryRequest,
)
from backend.app.services.adverse_service import (
    check_session_adverse_clearance,
    get_adverse_event_register,
    record_adverse_clearance,
    record_adverse_review,
    record_adverse_second_review,
)
from backend.app.services.progress_service import (
    create_course_review_consultation,
    get_doctor_progress_summary,
)
from backend.app.services.rule_service import (
    approve_rule_version,
    compare_rule_versions,
    execute_rule_test_bench,
    get_rule_override_summary_report,
    import_rule_version,
    record_rule_override,
    retire_rule_version,
)
from backend.app.services.scale_service import (
    approve_scale_definition,
    get_mapped_scale_for_diagnoses,
    import_scale_definition,
    record_outcome_score,
)
from backend.app.services.form_engine import (
    approve_form_definition,
    get_active_form_definition,
    import_form_definition,
    record_examination,
)
from backend.app.services.print_service import execute_print
from backend.app.services.procedure_records import (
    add_basti_entry,
    add_shuddhi_addendum,
    add_vega_entry,
    get_session_vega_entries,
    get_to_assess_sessions,
    record_post_procedure_vitals,
    record_shuddhi_assessment,
    void_basti_entry,
    void_vega_entry,
)
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(tags=["Clinical Depth"])


# ==============================================================================
# 1. Form Engine Endpoints (WP4.1)
# ==============================================================================

@router.post("/forms/import", response_model=FormImportResponse)
def import_form(
    payload: FormImportRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("form:import")),
    db: Session = Depends(get_sync_db),
) -> FormImportResponse:
    """Import a versioned form definition. Fails closed with validation error list on any violation."""
    user, device, _ = auth
    return import_form_definition(
        session=db,
        req=payload,
        user_id=user.user_id,
        device_id=device.id,
    )


@router.post("/forms/approve")
def approve_form(
    payload: FormApproveRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("form:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Approve a form definition version by authorized clinical approver."""
    user, device, _ = auth
    form_def = approve_form_definition(
        session=db,
        code=payload.code,
        version_number=payload.version_number,
        doctor=user,
        device_id=device.id,
        reason=payload.reason,
    )
    return {
        "code": form_def.code,
        "version_number": form_def.version_number,
        "status": form_def.status,
        "approved_by": form_def.approved_by,
        "approved_at": form_def.approved_at.isoformat() if form_def.approved_at else None,
    }


@router.get("/forms/{code}/active")
def get_active_form(
    code: str,
    allow_draft: bool = False,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Get currently active/approved form schema for rendering."""
    form_def = get_active_form_definition(session=db, code=code, allow_draft=allow_draft)
    if not form_def:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FORM_NOT_FOUND", "message": f"No active version found for form {code}."},
        )
    return {
        "code": form_def.code,
        "version_number": form_def.version_number,
        "title": form_def.title,
        "kind": form_def.kind,
        "status": form_def.status,
        "schema": json.loads(form_def.schema),
    }


@router.get("/forms/{code}/version/{version_number}")
def get_form_version(
    code: str,
    version_number: int,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Get exact form schema version for preview or historical answer re-rendering."""
    form_def = db.scalars(
        select(FormDefinition).where(
            FormDefinition.code == code,
            FormDefinition.version_number == version_number,
            FormDefinition.voided_at.is_(None),
        )
    ).first()
    if not form_def:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FORM_NOT_FOUND", "message": f"Form {code} v{version_number} not found."},
        )
    return {
        "code": form_def.code,
        "version_number": form_def.version_number,
        "title": form_def.title,
        "kind": form_def.kind,
        "status": form_def.status,
        "schema": json.loads(form_def.schema),
    }


# ==============================================================================
# 2. Ayurvedic Examination Endpoints (WP4.2)
# ==============================================================================

@router.post("/clinical/examination", response_model=ExamRecordResponse)
def submit_examination(
    payload: ExamRecordCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("exam:record")),
    db: Session = Depends(get_sync_db),
) -> ExamRecordResponse:
    """Record or sign structured Ayurvedic examination panel."""
    doctor, device, _ = auth
    exam = record_examination(
        session=db,
        consultation_id=payload.consultation_id,
        patient_uhid=payload.patient_uhid,
        form_code=payload.form_code,
        form_version=payload.form_version,
        answers=payload.answers,
        doctor=doctor,
        device_id=device.id,
        notes=payload.notes,
        sign=payload.sign,
    )

    answers = db.scalars(
        select(FormAnswer).where(FormAnswer.consultation_id == exam.consultation_id)
    ).all()

    return ExamRecordResponse(
        id=exam.id,
        consultation_id=exam.consultation_id,
        patient_uhid=exam.patient_uhid,
        form_code=exam.form_code,
        form_version=exam.form_version,
        doctor_id=exam.doctor_id,
        notes=exam.notes,
        status=exam.status,
        signed_at=exam.signed_at,
        answers=[
            {
                "field_code": a.field_code,
                "value_code": a.value_code,
                "value_text": a.value_text,
                "value_number": float(a.value_number) if a.value_number else None,
                "is_skipped": a.is_skipped,
                "skip_reason": a.skip_reason,
            }
            for a in answers
        ],
    )


@router.get("/clinical/examination/{consultation_id}", response_model=ExamRecordResponse)
def get_examination(
    consultation_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> ExamRecordResponse:
    """Retrieve recorded examination for consultation."""
    exam = db.scalars(
        select(ExamRecord).where(
            ExamRecord.consultation_id == consultation_id,
            ExamRecord.voided_at.is_(None),
        )
    ).first()
    if not exam:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EXAM_NOT_FOUND", "message": "Examination record not found."},
        )

    answers = db.scalars(
        select(FormAnswer).where(FormAnswer.consultation_id == exam.consultation_id)
    ).all()

    return ExamRecordResponse(
        id=exam.id,
        consultation_id=exam.consultation_id,
        patient_uhid=exam.patient_uhid,
        form_code=exam.form_code,
        form_version=exam.form_version,
        doctor_id=exam.doctor_id,
        notes=exam.notes,
        status=exam.status,
        signed_at=exam.signed_at,
        answers=[
            {
                "field_code": a.field_code,
                "value_code": a.value_code,
                "value_text": a.value_text,
                "value_number": float(a.value_number) if a.value_number else None,
                "is_skipped": a.is_skipped,
                "skip_reason": a.skip_reason,
            }
            for a in answers
        ],
    )


# ==============================================================================
# 3. Procedure Records: Vega & Basti (WP4.3)
# ==============================================================================

@router.post("/floor/vega", response_model=VegaEntryResponse)
def record_vega(
    payload: VegaEntryCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:record_vega")),
    db: Session = Depends(get_sync_db),
) -> VegaEntryResponse:
    """Record vega entry on supervisor tablet."""
    user, device, _ = auth
    entry = add_vega_entry(session=db, payload=payload, user=user, device_id=device.id)
    return VegaEntryResponse(
        id=entry.id,
        session_id=entry.session_id,
        vega_number=entry.vega_number,
        quantity_ml=entry.quantity_ml,
        content_chips=entry.content_chips,
        server_time=entry.server_time,
        device_time=entry.device_time,
        is_offline=entry.is_offline,
        entered_by=entry.entered_by,
        is_voided=entry.is_voided,
        void_reason=entry.void_reason,
    )


@router.post("/floor/vega/{vega_id}/void", response_model=VegaEntryResponse)
def void_vega(
    vega_id: uuid.UUID,
    payload: VoidEntryRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:record_vega")),
    db: Session = Depends(get_sync_db),
) -> VegaEntryResponse:
    """Void a vega entry with mandatory audit reason."""
    user, device, _ = auth
    entry = void_vega_entry(
        session=db,
        vega_id=vega_id,
        reason=payload.reason,
        user=user,
        device_id=device.id,
    )
    return VegaEntryResponse(
        id=entry.id,
        session_id=entry.session_id,
        vega_number=entry.vega_number,
        quantity_ml=entry.quantity_ml,
        content_chips=entry.content_chips,
        server_time=entry.server_time,
        device_time=entry.device_time,
        is_offline=entry.is_offline,
        entered_by=entry.entered_by,
        is_voided=entry.is_voided,
        void_reason=entry.void_reason,
    )


@router.get("/floor/vega/{session_id}", response_model=list[VegaEntryResponse])
def get_vega_entries(
    session_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> list[VegaEntryResponse]:
    """Retrieve all vega entries for session."""
    entries = get_session_vega_entries(session=db, session_id=session_id)
    return [
        VegaEntryResponse(
            id=e.id,
            session_id=e.session_id,
            vega_number=e.vega_number,
            quantity_ml=e.quantity_ml,
            content_chips=e.content_chips,
            server_time=e.server_time,
            device_time=e.device_time,
            is_offline=e.is_offline,
            entered_by=e.entered_by,
            is_voided=e.is_voided,
            void_reason=e.void_reason,
        )
        for e in entries
    ]


@router.post("/floor/basti", response_model=BastiEntryResponse)
def record_basti(
    payload: BastiEntryCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:record_basti")),
    db: Session = Depends(get_sync_db),
) -> BastiEntryResponse:
    """Record basti administration and retention times."""
    user, device, _ = auth
    entry = add_basti_entry(session=db, payload=payload, user=user, device_id=device.id)
    return BastiEntryResponse(
        id=entry.id,
        session_id=entry.session_id,
        basti_type=entry.basti_type,
        medicine_name=entry.medicine_name,
        quantity_ml=entry.quantity_ml,
        given_at=entry.given_at,
        evacuation_at=entry.evacuation_at,
        retention_minutes=entry.retention_minutes,
        evacuation_chips=entry.evacuation_chips,
        notes=entry.notes,
        server_time=entry.server_time,
        is_voided=entry.is_voided,
        void_reason=entry.void_reason,
    )


@router.post("/floor/basti/{basti_id}/void", response_model=BastiEntryResponse)
def void_basti(
    basti_id: uuid.UUID,
    payload: VoidEntryRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:record_basti")),
    db: Session = Depends(get_sync_db),
) -> BastiEntryResponse:
    """Void a basti entry with reason."""
    user, device, _ = auth
    entry = void_basti_entry(
        session=db,
        basti_id=basti_id,
        reason=payload.reason,
        user=user,
        device_id=device.id,
    )
    return BastiEntryResponse(
        id=entry.id,
        session_id=entry.session_id,
        basti_type=entry.basti_type,
        medicine_name=entry.medicine_name,
        quantity_ml=entry.quantity_ml,
        given_at=entry.given_at,
        evacuation_at=entry.evacuation_at,
        retention_minutes=entry.retention_minutes,
        evacuation_chips=entry.evacuation_chips,
        notes=entry.notes,
        server_time=entry.server_time,
        is_voided=entry.is_voided,
        void_reason=entry.void_reason,
    )


# ==============================================================================
# 4. Post-Procedure Quick Vitals (WP4.4)
# ==============================================================================

@router.post("/floor/post-vitals", response_model=PostProcedureVitalsResponse)
def submit_post_vitals(
    payload: PostProcedureVitalsCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:record_postvitals")),
    db: Session = Depends(get_sync_db),
) -> PostProcedureVitalsResponse:
    """Record post-procedure vitals and trigger alert on out-of-range values."""
    user, device, _ = auth
    vitals = record_post_procedure_vitals(
        session=db,
        payload=payload,
        user=user,
        device_id=device.id,
    )
    return PostProcedureVitalsResponse(
        id=vitals.id,
        session_id=vitals.session_id,
        bp_systolic=vitals.bp_systolic,
        bp_diastolic=vitals.bp_diastolic,
        pulse=vitals.pulse,
        temp_c=float(vitals.temp_c) if vitals.temp_c else None,
        spo2=vitals.spo2,
        therapist_notes=vitals.therapist_notes,
        post_chips=vitals.post_chips,
        is_out_of_range=vitals.is_out_of_range,
        alert_sent=vitals.alert_sent,
        entered_by=vitals.entered_by,
        entered_at=vitals.entered_at,
    )


# ==============================================================================
# 5. Shuddhi Assessment (WP4.5)
# ==============================================================================

@router.get("/clinical/shuddhi/to-assess")
def get_to_assess(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("shuddhi:assess")),
    db: Session = Depends(get_sync_db),
) -> list[dict[str, Any]]:
    """Retrieve completed Vamana/Virechana sessions requiring Shuddhi assessment."""
    return get_to_assess_sessions(session=db)


@router.post("/clinical/shuddhi/assess", response_model=ShuddhiAssessmentResponse)
def submit_shuddhi_assessment(
    payload: ShuddhiAssessmentCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("shuddhi:assess")),
    db: Session = Depends(get_sync_db),
) -> ShuddhiAssessmentResponse:
    """Record doctor Shuddhi grading (PRAVARA, MADHYAMA, AVARA)."""
    doctor, device, _ = auth
    assessment = record_shuddhi_assessment(
        session=db,
        payload=payload,
        doctor=doctor,
        device_id=device.id,
    )
    return ShuddhiAssessmentResponse(
        id=assessment.id,
        session_id=assessment.session_id,
        patient_uhid=assessment.patient_uhid,
        procedure_code=assessment.procedure_code,
        grade=assessment.grade,
        criteria_version=assessment.criteria_version,
        doctor_id=assessment.doctor_id,
        assessed_at=assessment.assessed_at,
        notes=assessment.notes,
        advisory_result=assessment.advisory_result,
        addendum_notes=assessment.addendum_notes,
        addendum_by=assessment.addendum_by,
        addendum_at=assessment.addendum_at,
    )


@router.post("/clinical/shuddhi/{assessment_id}/addendum", response_model=ShuddhiAssessmentResponse)
def add_assessment_addendum(
    assessment_id: uuid.UUID,
    payload: ShuddhiAddendumCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("shuddhi:assess")),
    db: Session = Depends(get_sync_db),
) -> ShuddhiAssessmentResponse:
    """Modify Shuddhi assessment via dated addendum."""
    doctor, device, _ = auth
    assessment = add_shuddhi_addendum(
        session=db,
        assessment_id=assessment_id,
        payload=payload,
        doctor=doctor,
        device_id=device.id,
    )
    return ShuddhiAssessmentResponse(
        id=assessment.id,
        session_id=assessment.session_id,
        patient_uhid=assessment.patient_uhid,
        procedure_code=assessment.procedure_code,
        grade=assessment.grade,
        criteria_version=assessment.criteria_version,
        doctor_id=assessment.doctor_id,
        assessed_at=assessment.assessed_at,
        notes=assessment.notes,
        advisory_result=assessment.advisory_result,
        addendum_notes=assessment.addendum_notes,
        addendum_by=assessment.addendum_by,
        addendum_at=assessment.addendum_at,
    )


# ==============================================================================
# 6. Printable Clinical Forms (WP4.6)
# ==============================================================================

@router.post("/print/opd-panchakarma-chart")
def print_opd_chart(
    payload: dict[str, Any],
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Print OPD Panchakarma Chart in patient's language."""
    user, device, _ = auth
    lang = payload.get("language", "en")
    res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="opd_panchakarma_chart",
        document_type="a4_pdf",
        language=lang,
        context_reference=payload.get("uhid", "UHID-DEMO-001"),
        data=payload,
        is_reprint_requested=payload.get("is_reprint", False),
    )
    return {
        "print_id": str(res.print_log.id),
        "is_reprint": res.print_log.is_reprint,
        "reprint_count": res.print_log.reprint_count,
        "pdf_base64": res.pdf_base64,
    }


# ==============================================================================
# 7. Adverse Event Review, Clearance, and Register (WP4.7, WP4.8)
# ==============================================================================

@router.get("/adverse/sessions/{session_id}/precheck", response_model=AdversePrecheckStatusResponse)
def get_precheck_status(
    session_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:view")),
    db: Session = Depends(get_sync_db),
) -> AdversePrecheckStatusResponse:
    """Pre-procedure clearance check on floor tablet. Blocks next session if moderate/severe event uncleared."""
    return check_session_adverse_clearance(db, session_id)


@router.post("/adverse/events/{event_id}/review")
def review_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseReviewCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:review")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor clinical review of floor adverse event."""
    doctor, device, _ = auth
    rev = record_adverse_review(db, event_id, payload, doctor, device.id)
    return {"id": str(rev.id), "event_id": str(rev.adverse_event_id), "outcome": rev.outcome}


@router.post("/adverse/events/{event_id}/second-review")
def second_review_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseSecondReviewCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:review")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Faculty second review for moderate and severe adverse events."""
    doctor, device, _ = auth
    sec_rev = record_adverse_second_review(db, event_id, payload, doctor, device.id)
    return {"id": str(sec_rev.id), "event_id": str(sec_rev.adverse_event_id), "status": sec_rev.agreement_status}


@router.post("/adverse/events/{event_id}/clearance")
def clear_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseClearanceCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:clear_continue")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor clearance decision (CONTINUE, MODIFY_PLAN, STOP_COURSE) releasing pre-check hard-stop."""
    doctor, device, _ = auth
    clearance = record_adverse_clearance(db, event_id, payload, doctor, device.id)
    return {"id": str(clearance.id), "event_id": str(clearance.adverse_event_id), "decision": clearance.decision}


@router.get("/adverse/register")
def get_adverse_register(
    month: str | None = None,
    procedure_code: str | None = None,
    severity: str | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Adverse event register. ADMIN sees counts only (Zero PII); DOCTOR sees clinical details."""
    user, _, _ = auth
    return get_adverse_event_register(db, user, month, procedure_code, severity)


# ==============================================================================
# 8. Outcome Scales Engine & Baseline Scoring (WP4.9)
# ==============================================================================

@router.post("/scales/import")
def import_scale(
    payload: ScaleImportRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("scale:import")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Import an outcome scale with example test cases. Refused if any test case fails."""
    user, device, _ = auth
    scale = import_scale_definition(db, payload, user, device.id)
    return {"code": scale.code, "version": scale.version_number, "status": scale.status}


@router.post("/scales/{code}/versions/{version}/approve")
def approve_scale(
    code: str,
    version: int,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Approve an outcome scale version for active clinical diagnosis tracking."""
    doctor, device, _ = auth
    scale = approve_scale_definition(db, code, version, doctor, device.id)
    return {"code": scale.code, "version": scale.version_number, "status": scale.status, "approved_by": scale.approved_by}


@router.get("/scales/mapped")
def get_mapped_scale(
    diagnoses: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Get active outcome scale mapped to selected diagnosis codes."""
    codes = [d.strip() for d in diagnoses.split(",") if d.strip()]
    mapping = get_mapped_scale_for_diagnoses(db, codes)
    if not mapping:
        return {"scale": None}
    return {
        "scale": {
            "code": mapping.scale_code,
            "version": mapping.scale_version,
            "diagnosis_group": mapping.diagnosis_group_code,
        }
    }


@router.post("/scales/scores", response_model=OutcomeScoreResponse)
def record_score(
    payload: OutcomeScoreCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("score:record")),
    db: Session = Depends(get_sync_db),
) -> OutcomeScoreResponse:
    """Record patient outcome score (BASELINE, MID, or FINAL). Mandatory before Finish if tracked condition signed."""
    doctor, device, _ = auth
    score = record_outcome_score(db, payload, doctor, device.id)
    return OutcomeScoreResponse(
        id=score.id,
        patient_uhid=score.patient_uhid,
        scale_code=score.scale_code,
        scale_version=score.scale_version,
        time_point=score.time_point,
        raw_score=float(score.raw_score) if score.raw_score is not None else None,
        band=score.band,
        respondent=score.respondent,
        is_skipped=score.is_skipped,
        skip_reason=score.skip_reason,
        doctor_id=score.doctor_id,
        recorded_at=score.recorded_at,
    )


# ==============================================================================
# 9. Review Consultation & Progress Summary (WP4.10, WP4.11)
# ==============================================================================

@router.post("/consultations/course-review")
def record_course_review(
    payload: ReviewConsultCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("review:consult")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor conducts and signs course review consultation tracking complaint changes."""
    doctor, device, _ = auth
    review = create_course_review_consultation(db, payload, doctor, device.id)
    return {
        "id": str(review.id),
        "status": review.status,
        "signed_at": review.signed_at.isoformat() if review.signed_at else None,
    }


@router.get("/patients/{patient_uhid}/progress-summary")
def get_progress_summary(
    patient_uhid: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("progress:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Single-screen comprehensive progress summary. Access is strictly audited as a clinical record view."""
    doctor, device, _ = auth
    return get_doctor_progress_summary(db, patient_uhid, doctor, device.id)


# ==============================================================================
# 10. Rules Engine, Test Bench, and Override Reports (WP4.12, WP4.13)
# ==============================================================================

@router.post("/rules/import")
def import_rule(
    payload: RuleImportRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:import")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Import a versioned rule set with minimum 3 test cases."""
    user, device, _ = auth
    rv = import_rule_version(db, payload, user, device.id)
    return {"id": str(rv.id), "rule_code": payload.code or payload.rule_set_code, "version": rv.version_number, "status": rv.status}


@router.post("/rules/versions/{version_id}/approve")
def approve_rule(
    version_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Approve tested rule version."""
    doctor, device, _ = auth
    rv = approve_rule_version(db, version_id, doctor, device.id)
    return {"id": str(rv.id), "status": rv.status, "approved_by": rv.approved_by}


@router.post("/rules/versions/{version_id}/retire")
def retire_rule(
    version_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retire an older rule version."""
    user, device, _ = auth
    rv = retire_rule_version(db, version_id, user, device.id)
    return {"id": str(rv.id), "status": rv.status}


@router.post("/rules/{rule_code}/versions/{version}/test-bench", response_model=RuleTestBenchResponse)
def run_test_bench(
    rule_code: str,
    version: int,
    payload: RuleTestBenchRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:test")),
    db: Session = Depends(get_sync_db),
) -> RuleTestBenchResponse:
    """Test bench allowing doctor to simulate inputs without touching patient records."""
    sample = payload.sample_input or payload.input_data or {}
    return execute_rule_test_bench(db, rule_code, version, sample)


@router.get("/rules/{rule_code}/compare")
def compare_rules(
    rule_code: str,
    version_a: int = 1,
    version_b: int = 2,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:test")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Compare two rule versions side by side."""
    return compare_rule_versions(db, rule_code, version_a, version_b)


@router.post("/rules/override")
def override_rule(
    payload: RuleOverrideCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:sign")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Override contraindication rule. Absolute contraindications require a second faculty approver."""
    doctor, device, _ = auth
    sec_approver = None
    if payload.second_approver_id:
        sec_approver = db.get(AppUser, payload.second_approver_id)

    log = record_rule_override(
        session=db,
        rule_code=payload.rule_code,
        rule_version=payload.rule_version,
        patient_uhid=payload.patient_uhid,
        contraindication_type=payload.contraindication_type,
        justification=payload.justification,
        approver_1=doctor,
        approver_2=sec_approver,
        device_id=device.id,
        consultation_id=payload.consultation_id,
        session_id=payload.session_id,
    )
    return {"id": str(log.id), "rule_code": log.rule_code, "type": log.contraindication_type}


@router.get("/rules/overrides/report")
def get_override_report(
    rule_code: str | None = None,
    month: str | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Monthly override review report for clinical audit."""
    return get_rule_override_summary_report(db, rule_code, month)


@router.post("/print/basti-fitness-form")
def print_basti_form(
    payload: dict[str, Any],
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Print Basti Pre-Procedure Fitness & Administration Form in patient's language."""
    user, device, _ = auth
    lang = payload.get("language", "en")
    res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="basti_fitness_form",
        document_type="a4_pdf",
        language=lang,
        context_reference=payload.get("uhid", "UHID-DEMO-001"),
        data=payload,
        is_reprint_requested=payload.get("is_reprint", False),
    )
    return {
        "print_id": str(res.print_log.id),
        "is_reprint": res.print_log.is_reprint,
        "reprint_count": res.print_log.reprint_count,
        "pdf_base64": res.pdf_base64,
    }


# ==============================================================================
# 7. Adverse Event Review, Clearance, and Register (WP4.7, WP4.8)
# ==============================================================================

@router.get("/adverse/sessions/{session_id}/precheck", response_model=AdversePrecheckStatusResponse)
def get_precheck_status(
    session_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("procedure:view")),
    db: Session = Depends(get_sync_db),
) -> AdversePrecheckStatusResponse:
    """Pre-procedure clearance check on floor tablet. Blocks next session if moderate/severe event uncleared."""
    return check_session_adverse_clearance(db, session_id)


@router.post("/adverse/events/{event_id}/review")
def review_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseReviewCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:review")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor clinical review of floor adverse event."""
    doctor, device, _ = auth
    rev = record_adverse_review(db, event_id, payload, doctor, device.id)
    return {"id": str(rev.id), "event_id": str(rev.adverse_event_id), "outcome": rev.outcome}


@router.post("/adverse/events/{event_id}/second-review")
def second_review_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseSecondReviewCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:review")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Faculty second review for moderate and severe adverse events."""
    doctor, device, _ = auth
    sec_rev = record_adverse_second_review(db, event_id, payload, doctor, device.id)
    return {"id": str(sec_rev.id), "event_id": str(sec_rev.adverse_event_id), "status": sec_rev.agreement_status}


@router.post("/adverse/events/{event_id}/clearance")
def clear_adverse_event(
    event_id: uuid.UUID,
    payload: AdverseClearanceCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:clear_continue")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor clearance decision (CONTINUE, MODIFY_PLAN, STOP_COURSE) releasing pre-check hard-stop."""
    doctor, device, _ = auth
    clearance = record_adverse_clearance(db, event_id, payload, doctor, device.id)
    return {"id": str(clearance.id), "event_id": str(clearance.adverse_event_id), "decision": clearance.decision}


@router.get("/adverse/register")
def get_adverse_register(
    month: str | None = None,
    procedure_code: str | None = None,
    severity: str | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("adverse:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Adverse event register. ADMIN sees counts only (Zero PII); DOCTOR sees clinical details."""
    user, _, _ = auth
    return get_adverse_event_register(db, user, month, procedure_code, severity)


# ==============================================================================
# 8. Outcome Scales Engine & Baseline Scoring (WP4.9)
# ==============================================================================

@router.post("/scales/import")
def import_scale(
    payload: ScaleImportRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("scale:import")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Import an outcome scale with example test cases. Refused if any test case fails."""
    user, device, _ = auth
    scale = import_scale_definition(db, payload, user, device.id)
    return {"code": scale.code, "version": scale.version_number, "status": scale.status}


@router.post("/scales/{code}/versions/{version}/approve")
def approve_scale(
    code: str,
    version: int,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Approve an outcome scale version for active clinical diagnosis tracking."""
    doctor, device, _ = auth
    scale = approve_scale_definition(db, code, version, doctor, device.id)
    return {"code": scale.code, "version": scale.version_number, "status": scale.status, "approved_by": scale.approved_by}


@router.get("/scales/mapped")
def get_mapped_scale(
    diagnoses: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Get active outcome scale mapped to selected diagnosis codes."""
    codes = [d.strip() for d in diagnoses.split(",") if d.strip()]
    mapping = get_mapped_scale_for_diagnoses(db, codes)
    if not mapping:
        return {"scale": None}
    return {
        "scale": {
            "code": mapping.scale_code,
            "version": mapping.scale_version,
            "diagnosis_group": mapping.diagnosis_group_code,
        }
    }


@router.post("/scales/scores", response_model=OutcomeScoreResponse)
def record_score(
    payload: OutcomeScoreCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("score:record")),
    db: Session = Depends(get_sync_db),
) -> OutcomeScoreResponse:
    """Record patient outcome score (BASELINE, MID, or FINAL). Mandatory before Finish if tracked condition signed."""
    doctor, device, _ = auth
    score = record_outcome_score(db, payload, doctor, device.id)
    return OutcomeScoreResponse(
        id=score.id,
        patient_uhid=score.patient_uhid,
        scale_code=score.scale_code,
        scale_version=score.scale_version,
        time_point=score.time_point,
        raw_score=float(score.raw_score) if score.raw_score is not None else None,
        band=score.band,
        respondent=score.respondent,
        is_skipped=score.is_skipped,
        skip_reason=score.skip_reason,
        doctor_id=score.doctor_id,
        recorded_at=score.recorded_at,
    )


# ==============================================================================
# 9. Review Consultation & Progress Summary (WP4.10, WP4.11)
# ==============================================================================

@router.post("/consultations/course-review")
def record_course_review(
    payload: ReviewConsultCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("review:consult")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Doctor conducts and signs course review consultation tracking complaint changes."""
    doctor, device, _ = auth
    review = create_course_review_consultation(db, payload, doctor, device.id)
    return {
        "id": str(review.id),
        "status": review.status,
        "signed_at": review.signed_at.isoformat() if review.signed_at else None,
    }


@router.get("/patients/{patient_uhid}/progress-summary")
def get_progress_summary(
    patient_uhid: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("progress:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Single-screen comprehensive progress summary. Access is strictly audited as a clinical record view."""
    doctor, device, _ = auth
    return get_doctor_progress_summary(db, patient_uhid, doctor, device.id)


# ==============================================================================
# 10. Rules Engine, Test Bench, and Override Reports (WP4.12, WP4.13)
# ==============================================================================

@router.post("/rules/import")
def import_rule(
    payload: RuleImportRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:import")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Import a versioned rule set with minimum 3 test cases."""
    user, device, _ = auth
    rv = import_rule_version(db, payload, user, device.id)
    return {"id": str(rv.id), "rule_code": payload.code or payload.rule_set_code, "version": rv.version_number, "status": rv.status}


@router.post("/rules/versions/{version_id}/approve")
def approve_rule(
    version_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Approve tested rule version."""
    doctor, device, _ = auth
    rv = approve_rule_version(db, version_id, doctor, device.id)
    return {"id": str(rv.id), "status": rv.status, "approved_by": rv.approved_by}


@router.post("/rules/versions/{version_id}/retire")
def retire_rule(
    version_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:approve")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retire an older rule version."""
    user, device, _ = auth
    rv = retire_rule_version(db, version_id, user, device.id)
    return {"id": str(rv.id), "status": rv.status}


@router.post("/rules/{rule_code}/versions/{version}/test-bench", response_model=RuleTestBenchResponse)
def run_test_bench(
    rule_code: str,
    version: int,
    payload: RuleTestBenchRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:test")),
    db: Session = Depends(get_sync_db),
) -> RuleTestBenchResponse:
    """Test bench allowing doctor to simulate inputs without touching patient records."""
    sample = payload.sample_input or payload.input_data or {}
    return execute_rule_test_bench(db, rule_code, version, sample)


@router.get("/rules/{rule_code}/compare")
def compare_rules(
    rule_code: str,
    version_a: int = 1,
    version_b: int = 2,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("rule:test")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Compare two rule versions side by side."""
    return compare_rule_versions(db, rule_code, version_a, version_b)


@router.post("/rules/override")
def override_rule(
    payload: RuleOverrideCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:sign")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Override contraindication rule. Absolute contraindications require a second faculty approver."""
    doctor, device, _ = auth
    sec_approver = None
    if payload.second_approver_id:
        sec_approver = db.get(AppUser, payload.second_approver_id)

    log = record_rule_override(
        session=db,
        rule_code=payload.rule_code,
        rule_version=payload.rule_version,
        patient_uhid=payload.patient_uhid,
        contraindication_type=payload.contraindication_type,
        justification=payload.justification,
        approver_1=doctor,
        approver_2=sec_approver,
        device_id=device.id,
        consultation_id=payload.consultation_id,
        session_id=payload.session_id,
    )
    return {"id": str(log.id), "rule_code": log.rule_code, "type": log.contraindication_type}


@router.get("/rules/overrides/report")
def get_override_report(
    rule_code: str | None = None,
    month: str | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:view")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Monthly override review report for clinical audit."""
    return get_rule_override_summary_report(db, rule_code, month)
