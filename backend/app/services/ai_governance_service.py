"""Milestone 5A: AI Governance Gating Service.

Implements PRD Phase 5 Section 4:
- Mandatory governance record verification gating all export, training, and approval operations
- Refuses execution and names the exact missing item if any governance requirement is unmet
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.models.ai_governance import GovernanceRecord
from backend.app.schemas.ai_governance import GovernanceRecordCreate
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def get_active_governance_record(db: Session) -> GovernanceRecord | None:
    """Retrieve the active governance record."""
    stmt = (
        select(GovernanceRecord)
        .where(GovernanceRecord.is_active.is_(True), GovernanceRecord.voided_at.is_(None))
        .order_by(GovernanceRecord.created_at.desc())
    )
    return db.scalars(stmt).first()


def create_or_update_governance_record(
    db: Session,
    record_in: GovernanceRecordCreate,
    user_id: str,
    device_id: str,
) -> GovernanceRecord:
    """Create a new active governance record, deactivating previous ones."""
    # Deactivate existing
    existing = db.scalars(select(GovernanceRecord).where(GovernanceRecord.is_active.is_(True))).all()
    for rec in existing:
        rec.is_active = False

    gov = GovernanceRecord(
        ethics_approval_ref=record_in.ethics_approval_ref,
        ethics_scope=record_in.ethics_scope,
        ethics_start_date=record_in.ethics_start_date,
        ethics_end_date=record_in.ethics_end_date,
        consent_basis_ref=record_in.consent_basis_ref,
        consent_basis_type=record_in.consent_basis_type,
        intended_use_prakriti=record_in.intended_use_prakriti,
        intended_use_rag=record_in.intended_use_rag,
        legal_device_decision=record_in.legal_device_decision,
        icmr_dpdp_review_date=record_in.icmr_dpdp_review_date,
        icmr_dpdp_reviewer=record_in.icmr_dpdp_reviewer,
        model_owners=record_in.model_owners,
        approval_quorum=record_in.approval_quorum,
        metric_floors=record_in.metric_floors or {
            "prakriti_macro_f1": 0.65,
            "prakriti_subgroup_max_gap": 0.15,
            "prakriti_baseline_margin": 0.05,
            "rag_citation_validity": 1.0,
            "rag_fallback_precision": 0.95,
            "rag_fallback_recall": 0.95,
        },
        rollback_plan=record_in.rollback_plan or {
            "prakriti_ann": "Restore v1.0 or clinical rule scoring fallback",
            "rag_assistant": "Restore previous index snapshot or show guidelines only",
        },
        is_active=record_in.is_active,
        is_demo=record_in.is_demo,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(gov)
    db.commit()
    db.refresh(gov)
    return gov


def assert_governance_valid(db: Session, command_name: str) -> GovernanceRecord:
    """Validate that an active governance record exists and satisfies all PRD Section 4 requirements.

    If any item is missing or invalid, raises an HTTPException naming the specific missing item.
    """
    gov = get_active_governance_record(db)
    if not gov:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Governance Gate Refusal: No active governance record found for '{command_name}'. "
                "Institutional Ethics approval and legal governance must be recorded before real clinical data is accessed."
            ),
        )

    # 1. Ethics approval ref and dates
    if not gov.ethics_approval_ref or not gov.ethics_approval_ref.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'ethics_approval_ref' for command '{command_name}'.",
        )
    today = datetime.date.today()
    if gov.ethics_start_date > today or gov.ethics_end_date < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Governance Gate Refusal: Ethics approval is outside valid period "
                f"({gov.ethics_start_date} to {gov.ethics_end_date}) for command '{command_name}'."
            ),
        )

    # 2. Consent basis
    if not gov.consent_basis_ref or not gov.consent_basis_ref.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'consent_basis_ref' for command '{command_name}'.",
        )

    # 3. Intended use statements
    if not gov.intended_use_prakriti or not gov.intended_use_prakriti.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'intended_use_prakriti' statement for command '{command_name}'.",
        )
    if not gov.intended_use_rag or not gov.intended_use_rag.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'intended_use_rag' statement for command '{command_name}'.",
        )

    # 4. Medical-device software decision
    if not gov.legal_device_decision or not gov.legal_device_decision.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'legal_device_decision' from KLE Legal for command '{command_name}'.",
        )

    # 5. ICMR & DPDP review
    if not gov.icmr_dpdp_reviewer or not gov.icmr_dpdp_reviewer.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'icmr_dpdp_reviewer' for command '{command_name}'.",
        )

    # 6. Model owners
    if not gov.model_owners or not isinstance(gov.model_owners, dict) or not gov.model_owners.get("prakriti_ann"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing named model owner for 'prakriti_ann' for command '{command_name}'.",
        )

    # 7. Approval quorum
    if gov.approval_quorum < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Invalid approval quorum ({gov.approval_quorum}) for command '{command_name}'.",
        )

    # 8. Metric floors
    if not gov.metric_floors or not isinstance(gov.metric_floors, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'metric_floors' for command '{command_name}'.",
        )

    # 9. Rollback plan
    if not gov.rollback_plan or not isinstance(gov.rollback_plan, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Governance Gate Refusal: Missing 'rollback_plan' for command '{command_name}'.",
        )

    return gov
