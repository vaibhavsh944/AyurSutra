"""AyurSutra Patient Consent Management Service.

PRD Phase 1 Section 4.5, Section 8, Section 11 (WP1.5), Section 12:
- 4 Consents: General Treatment, Data Notice, Communication, Research & AI
- Version control: DRAFT, ACTIVE, RETIRED
- Append-only withdrawal (earlier row stays, latest row is current status)
- Research opt-out exclusion flag
- Production guard: refuses to run in production if any active version is TEST ONLY
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app.models.consent import ConsentFormVersion, ConsentRecord
from backend.app.services.audit import sync_log_event
from sqlalchemy import select
from sqlalchemy.orm import Session

REQUIRED_CONSENTS_FOR_CARE = ["GENERAL_TREATMENT", "DATA_NOTICE"]
OPTIONAL_CONSENTS = ["COMMUNICATION", "RESEARCH_AI"]
ALL_CONSENT_TYPES = REQUIRED_CONSENTS_FOR_CARE + OPTIONAL_CONSENTS


class ProductionConsentGuardError(Exception):
    """Raised when application starts in production mode with active TEST ONLY consent placeholders."""

    pass


def check_production_consent_guard(db: Session, is_production: bool = False) -> None:
    """Refuse to run in production mode if any active consent version is marked TEST ONLY.

    PRD Section 4.5 & Section 12:
    'Starting in production mode with a TEST ONLY consent version fails with a clear message.'
    """
    if not is_production:
        return

    stmt = select(ConsentFormVersion).where(
        ConsentFormVersion.status == "ACTIVE",
        ConsentFormVersion.is_test_only.is_(True),
        ConsentFormVersion.voided_at.is_(None),
    )
    test_only_forms = list(db.scalars(stmt).all())
    if test_only_forms:
        types_str = ", ".join(sorted({f.consent_type for f in test_only_forms}))
        raise ProductionConsentGuardError(
            f"Production start aborted: Active legal consent versions are marked TEST ONLY ({types_str}). "
            "KLE legal team approved text must be loaded before go-live (PRD Section 4.5 & Section 12)."
        )


def get_active_consent_forms(db: Session, language: str = "kn") -> list[ConsentFormVersion]:
    """Retrieve current ACTIVE consent form versions for all 4 consent types with language fallback."""
    forms: list[ConsentFormVersion] = []
    for c_type in ALL_CONSENT_TYPES:
        # First try target language
        stmt = select(ConsentFormVersion).where(
            ConsentFormVersion.consent_type == c_type,
            ConsentFormVersion.status == "ACTIVE",
            ConsentFormVersion.language == language,
            ConsentFormVersion.voided_at.is_(None),
        )
        form = db.scalars(stmt).first()
        if not form:
            # Fallback to English
            stmt_fb = select(ConsentFormVersion).where(
                ConsentFormVersion.consent_type == c_type,
                ConsentFormVersion.status == "ACTIVE",
                ConsentFormVersion.language == "en",
                ConsentFormVersion.voided_at.is_(None),
            )
            form = db.scalars(stmt_fb).first()
        if form:
            forms.append(form)
    return forms


def get_patient_consent_summary(db: Session, uhid: str) -> dict[str, Any]:
    """Compare patient's latest signed consent versions with current active versions.

    PRD Section 4.1 Step 6:
    'If any required consent is missing or older, the consent screen opens.'
    """
    active_forms = {f.consent_type: f for f in get_active_consent_forms(db, "en")}
    summary: dict[str, Any] = {
        "needs_consent_update": False,
        "missing_required": [],
        "older_versions": [],
        "current_statuses": {},
        "research_opt_out": False,
    }

    for c_type in ALL_CONSENT_TYPES:
        # Fetch latest record for this type
        stmt = (
            select(ConsentRecord)
            .where(
                ConsentRecord.patient_uhid == uhid,
                ConsentRecord.consent_type == c_type,
                ConsentRecord.voided_at.is_(None),
            )
            .order_by(ConsentRecord.signed_at.desc())
        )
        latest_rec = db.scalars(stmt).first()

        active_form = active_forms.get(c_type)
        if not latest_rec:
            summary["current_statuses"][c_type] = {"status": "MISSING", "granted": False}
            if c_type in REQUIRED_CONSENTS_FOR_CARE:
                summary["missing_required"].append(c_type)
                summary["needs_consent_update"] = True
        else:
            is_active = latest_rec.status == "ACTIVE" and latest_rec.granted
            summary["current_statuses"][c_type] = {
                "status": latest_rec.status,
                "granted": latest_rec.granted,
                "form_version_id": str(latest_rec.form_version_id),
                "signed_at": latest_rec.signed_at.isoformat(),
            }
            if (
                latest_rec.form_version
                and active_form
                and latest_rec.form_version.version_tag != active_form.version_tag
            ):
                summary["older_versions"].append(c_type)
                if c_type in REQUIRED_CONSENTS_FOR_CARE:
                    summary["needs_consent_update"] = True

            # Track research exclusion
            if c_type == "RESEARCH_AI" and (not is_active or latest_rec.status == "WITHDRAWN"):
                summary["research_opt_out"] = True

    return summary


def record_consent(
    db: Session,
    uhid: str,
    consent_type: str,
    form_version_id: uuid.UUID,
    language: str,
    granted: bool,
    given_by_name: str,
    relation: str,
    witness_user_id: str,
    device_id: str,
    representative_reason: str | None = None,
    signature_attachment_id: uuid.UUID | None = None,
) -> ConsentRecord:
    """Record patient consent grant or refusal."""
    record = ConsentRecord(
        patient_uhid=uhid,
        consent_type=consent_type,
        form_version_id=form_version_id,
        language=language,
        granted=granted,
        given_by_name=given_by_name,
        relation=relation,
        representative_reason=representative_reason,
        witness_user_id=witness_user_id,
        signature_attachment_id=signature_attachment_id,
        status="ACTIVE",
        created_by=witness_user_id,
        created_device=device_id,
        updated_by=witness_user_id,
    )
    db.add(record)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="consent_record",
        entity_id=str(record.id),
        action="consent_recorded",
        user_id=witness_user_id,
        device_id=device_id,
        new_value={
            "patient_uhid": uhid,
            "consent_type": consent_type,
            "granted": granted,
            "language": language,
            "given_by_name": given_by_name,
            "relation": relation,
        },
    )
    return record


def withdraw_consent(
    db: Session,
    uhid: str,
    consent_type: str,
    reason: str,
    witness_user_id: str,
    device_id: str,
) -> ConsentRecord:
    """Withdraw a previously granted consent.

    PRD Section 4.5 & Section 12:
    'A withdrawal adds a row, keeps the old row, and the status shows withdrawn.'
    """
    # Fetch latest record to preserve version
    stmt = (
        select(ConsentRecord)
        .where(
            ConsentRecord.patient_uhid == uhid,
            ConsentRecord.consent_type == consent_type,
            ConsentRecord.status == "ACTIVE",
            ConsentRecord.voided_at.is_(None),
        )
        .order_by(ConsentRecord.signed_at.desc())
    )
    latest = db.scalars(stmt).first()
    if not latest:
        raise ValueError(f"No active consent found for type '{consent_type}' to withdraw.")

    # Insert withdrawal row (append only)
    withdrawal = ConsentRecord(
        patient_uhid=uhid,
        consent_type=consent_type,
        form_version_id=latest.form_version_id,
        language=latest.language,
        granted=False,
        given_by_name=latest.given_by_name,
        relation=latest.relation,
        witness_user_id=witness_user_id,
        status="WITHDRAWN",
        withdrawn_at=datetime.now(UTC),
        withdrawn_reason=reason,
        created_by=witness_user_id,
        created_device=device_id,
        updated_by=witness_user_id,
    )
    db.add(withdrawal)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="consent_record",
        entity_id=str(withdrawal.id),
        action="consent_withdrawn",
        user_id=witness_user_id,
        device_id=device_id,
        new_value={
            "patient_uhid": uhid,
            "consent_type": consent_type,
            "status": "WITHDRAWN",
            "reason": reason,
        },
    )
    return withdrawal
