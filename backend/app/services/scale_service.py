"""Outcome Scales Engine, Mapping, and Deterministic Scoring (WP4.9).

PRD Phase 4 Section 7 & Section 13:
- A scale is a form definition with kind 'scale' and a deterministic scoring rule written by KLE.
- Evaluated against example answer sets during import. A scale whose tests fail cannot be approved.
- Mapping table links diagnosis groups to scales and time points (BASELINE).
- Tracked diagnosis forces baseline scale before Sign & Finish; skipped only with mandatory reason.
- Stored: patient, scale, version, time point, raw score, band, respondent (patient/attendant).
"""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from backend.app.models.clinical_depth import (
    OutcomeScore,
    ScaleDefinition,
    ScaleMapping,
)
from backend.app.models.user import AppUser
from backend.app.schemas.clinical_depth import (
    OutcomeScoreCreate,
    ScaleImportRequest,
    ScaleTestCaseItem,
)
from backend.app.services.sync_service import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def compute_scale_score(
    scoring_rule: dict[str, Any],
    answers: dict[str, Any],
) -> tuple[float, str | None]:
    """Deterministically compute raw score and band from answers using supplied scoring rule."""
    method = scoring_rule.get("method", "sum")
    weights = scoring_rule.get("weights", {})
    bands = scoring_rule.get("bands", [])

    total = 0.0
    for field_code, raw_val in answers.items():
        try:
            val = float(raw_val)
        except (ValueError, TypeError):
            val = 0.0

        weight = float(weights.get(field_code, 1.0))
        if method == "weighted_sum":
            total += val * weight
        else:
            total += val

    # Determine band
    matched_band = None
    for b in bands:
        b_min = float(b.get("min", float("-inf")))
        b_max = float(b.get("max", float("inf")))
        if b_min <= total <= b_max:
            matched_band = b.get("band")
            break

    return round(total, 2), matched_band


def import_scale_definition(
    session: Session,
    payload: ScaleImportRequest,
    user: AppUser,
    device_id: str,
) -> ScaleDefinition:
    """Import an outcome scale definition and validate it against its example test cases."""
    # 1. Run example test cases
    failed_tests = []
    for tc in payload.example_test_cases:
        tc_name = tc.name if isinstance(tc, ScaleTestCaseItem) else tc.get("name", "Unnamed")
        tc_answers = tc.answers if isinstance(tc, ScaleTestCaseItem) else tc.get("answers", {})
        expected_score = tc.expected_score if isinstance(tc, ScaleTestCaseItem) else tc.get("expected_score")
        expected_band = tc.expected_band if isinstance(tc, ScaleTestCaseItem) else tc.get("expected_band")

        computed_score, computed_band = compute_scale_score(payload.scoring_rule, tc_answers)

        if expected_score is not None and abs(computed_score - float(expected_score)) > 0.01:
            failed_tests.append(f"{tc_name} (computed score {computed_score} != expected {expected_score})")
        elif expected_band is not None and computed_band != expected_band:
            failed_tests.append(f"{tc_name} (computed band '{computed_band}' != expected '{expected_band}')")

    if failed_tests:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SCALE_TESTS_FAILED",
                "message": f"Scale example test cases failed: {'; '.join(failed_tests)}",
                "failures": failed_tests,
            },
        )

    # 2. Store ScaleDefinition
    existing = session.scalars(
        select(ScaleDefinition).where(
            ScaleDefinition.code == payload.code,
            ScaleDefinition.version_number == payload.version_number,
        )
    ).first()

    schema_str = json.dumps(payload.schema_definition or {})

    if existing:
        existing.title = payload.title
        existing.description = payload.description
        existing.schema = schema_str
        existing.scoring_rule = payload.scoring_rule
        existing.example_test_cases = [tc.model_dump() if hasattr(tc, "model_dump") else tc for tc in payload.example_test_cases]
        existing.status = "DRAFT"
        session.commit()
        return existing

    scale = ScaleDefinition(
        code=payload.code,
        version_number=payload.version_number,
        title=payload.title,
        description=payload.description,
        schema=schema_str,
        scoring_rule=payload.scoring_rule,
        example_test_cases=[tc.model_dump() if hasattr(tc, "model_dump") else tc for tc in payload.example_test_cases],
        status="DRAFT",
        is_demo=False,
        created_by=user.user_id,
        created_device=device_id,
        updated_by=user.user_id,
    )
    session.add(scale)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="SCALE_DEFINITION",
        entity_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{payload.code}_{payload.version_number}"),
        action="IMPORT",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"code": payload.code, "version": payload.version_number},
    )
    session.commit()
    return scale


def approve_scale_definition(
    session: Session,
    code: str,
    version_number: int,
    doctor: AppUser,
    device_id: str,
) -> ScaleDefinition:
    """Doctor approves a scale definition version making it active for clinical use."""
    scale = session.scalars(
        select(ScaleDefinition).where(
            ScaleDefinition.code == code,
            ScaleDefinition.version_number == version_number,
        )
    ).first()
    if not scale:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SCALE_NOT_FOUND", "message": "Scale definition not found."},
        )

    scale.status = "APPROVED"
    scale.approved_by = doctor.user_id
    scale.approved_at = datetime.datetime.now(datetime.timezone.utc)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="SCALE_DEFINITION",
        entity_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{code}_{version_number}"),
        action="APPROVE",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={"code": code, "version": version_number, "approved_by": doctor.user_id},
    )
    session.commit()
    return scale


def get_mapped_scale_for_diagnoses(
    session: Session,
    diagnosis_codes: list[str],
) -> ScaleMapping | None:
    """Find active scale mapping for any of the given diagnosis codes or groups."""
    if not diagnosis_codes:
        return None

    mapping = session.scalars(
        select(ScaleMapping).where(
            ScaleMapping.diagnosis_group_code.in_(diagnosis_codes),
            ScaleMapping.is_active.is_(True),
        ).order_by(ScaleMapping.created_at.desc())
    ).first()
    return mapping


def record_outcome_score(
    session: Session,
    payload: OutcomeScoreCreate,
    doctor: AppUser,
    device_id: str,
) -> OutcomeScore:
    """Record patient outcome score (BASELINE, MID, or FINAL)."""
    if payload.is_skipped:
        if not payload.skip_reason or not payload.skip_reason.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SKIP_REASON_REQUIRED", "message": "Reason is required when skipping an outcome score."},
            )
        score_val = None
        band_val = None
    else:
        # Fetch scale definition to compute deterministic score
        scale_def = session.scalars(
            select(ScaleDefinition).where(
                ScaleDefinition.code == payload.scale_code,
                ScaleDefinition.version_number == payload.scale_version,
            )
        ).first()
        if not scale_def:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "SCALE_NOT_FOUND", "message": f"Scale {payload.scale_code} v{payload.scale_version} not found."},
            )

        score_val, band_val = compute_scale_score(scale_def.scoring_rule, payload.answers)

    outcome_score = OutcomeScore(
        patient_uhid=payload.patient_uhid,
        consultation_id=payload.consultation_id,
        scale_code=payload.scale_code,
        scale_version=payload.scale_version,
        time_point=payload.time_point,
        raw_score=score_val,
        band=band_val,
        answers=payload.answers,
        respondent=payload.respondent,
        is_skipped=payload.is_skipped,
        skip_reason=payload.skip_reason,
        doctor_id=doctor.user_id,
        is_demo=False,
        created_by=doctor.user_id,
        created_device=device_id,
        updated_by=doctor.user_id,
    )
    session.add(outcome_score)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="OUTCOME_SCORE",
        entity_id=outcome_score.id,
        action="RECORD",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={
            "patient_uhid": payload.patient_uhid,
            "scale_code": payload.scale_code,
            "raw_score": score_val,
            "band": band_val,
        },
    )
    session.commit()
    return outcome_score
