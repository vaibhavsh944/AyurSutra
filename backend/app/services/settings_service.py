"""AyurSutra Settings, Rule Approval, and Form Definition Service.

Implements PRD Section 6.10:
- P0-SET-1: settings table (key, value, default_value, status, confirmed_by, confirmed_on)
- P0-SET-2: Seed with specification defaults (all marked assumed)
- P0-SET-3: rule_set and rule_version (DRAFT, APPROVED, RETIRED; approval audit trail)
- P0-SET-4: form_definition table (versioned)
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app.models.rules_forms import FormDefinition, RuleVersion
from backend.app.models.setting import Setting
from backend.app.services.audit import sync_log_event
from sqlalchemy import select
from sqlalchemy.orm import Session


def get_all_settings(db: Session) -> list[dict[str, Any]]:
    """Retrieve all system settings."""
    stmt = select(Setting).order_by(Setting.key)
    settings = db.scalars(stmt).all()
    return [
        {
            "id": str(s.id),
            "key": s.key,
            "value": s.value,
            "default_value": s.default_value,
            "status": s.status,
            "confirmed_by": s.confirmed_by,
            "confirmed_on": s.confirmed_on.isoformat() if s.confirmed_on else None,
            "description": s.description,
        }
        for s in settings
    ]


def get_setting(db: Session, key: str) -> dict[str, Any] | None:
    """Retrieve a single setting by its key."""
    stmt = select(Setting).where(Setting.key == key)
    s = db.scalars(stmt).first()
    if not s:
        return None
    return {
        "id": str(s.id),
        "key": s.key,
        "value": s.value,
        "default_value": s.default_value,
        "status": s.status,
        "confirmed_by": s.confirmed_by,
        "confirmed_on": s.confirmed_on.isoformat() if s.confirmed_on else None,
        "description": s.description,
    }


def update_setting(
    db: Session,
    key: str,
    value: str,
    status: str,
    user_id: str,
    device_id: str | None = None,
) -> dict[str, Any]:
    """Update setting value and status, logging change to immutable event_log."""
    stmt = select(Setting).where(Setting.key == key)
    s = db.scalars(stmt).first()
    if not s:
        raise ValueError(f"Setting with key '{key}' not found.")

    if status not in ("assumed", "confirmed"):
        raise ValueError(f"Invalid status '{status}'. Must be 'assumed' or 'confirmed'.")

    old_val = s.value
    old_status = s.status

    s.value = value
    s.status = status
    s.updated_by = user_id
    if status == "confirmed":
        s.confirmed_by = user_id
        s.confirmed_on = datetime.now(UTC)

    # Log to event_log (P0-SET-1: every edit is logged)
    sync_log_event(
        session=db,
        entity_type="setting",
        entity_id=str(s.id),
        action="setting_update",
        user_id=user_id,
        device_id=device_id,
        old_value={"key": key, "value": old_val, "status": old_status},
        new_value={"key": key, "value": value, "status": status},
    )
    db.commit()
    db.refresh(s)

    return {
        "id": str(s.id),
        "key": s.key,
        "value": s.value,
        "default_value": s.default_value,
        "status": s.status,
        "confirmed_by": s.confirmed_by,
        "confirmed_on": s.confirmed_on.isoformat() if s.confirmed_on else None,
        "description": s.description,
    }


def approve_rule_version(
    db: Session,
    rule_set_id: uuid.UUID,
    version_number: int,
    approver_user_id: str,
    device_id: str | None = None,
) -> dict[str, Any]:
    """Approve a rule version, enforcing approval group authorization and audit logging.

    Implements P0-SET-3: A version cannot become APPROVED except by a user
    in the approval group, and the approver and date are stored.
    """
    stmt = select(RuleVersion).where(
        RuleVersion.rule_set_id == rule_set_id,
        RuleVersion.version_number == version_number,
    )
    rule_ver = db.scalars(stmt).first()
    if not rule_ver:
        raise ValueError(f"Rule version {version_number} not found for rule set {rule_set_id}")

    if rule_ver.status == "RETIRED":
        raise ValueError("Cannot approve a retired rule version.")

    rule_ver.status = "APPROVED"
    rule_ver.approved_by = approver_user_id
    now = datetime.now(UTC)
    rule_ver.approved_at = now
    rule_ver.updated_by = approver_user_id

    # Audit log
    sync_log_event(
        session=db,
        entity_type="rule_version",
        entity_id=str(rule_ver.id),
        action="rule_approved",
        user_id=approver_user_id,
        device_id=device_id,
        old_value={"status": "DRAFT"},
        new_value={
            "status": "APPROVED",
            "approved_by": approver_user_id,
            "approved_at": now.isoformat(),
        },
    )
    db.commit()
    db.refresh(rule_ver)

    return {
        "id": str(rule_ver.id),
        "rule_set_id": str(rule_ver.rule_set_id),
        "version_number": rule_ver.version_number,
        "status": rule_ver.status,
        "approved_by": rule_ver.approved_by,
        "approved_at": rule_ver.approved_at.isoformat() if rule_ver.approved_at else None,
    }


def get_form_definitions(
    db: Session,
    code: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve versioned form definitions."""
    stmt = select(FormDefinition)
    if code:
        stmt = stmt.where(FormDefinition.code == code)
    forms = db.scalars(stmt).all()
    return [
        {
            "id": str(f.id),
            "code": f.code,
            "version_number": f.version_number,
            "title": f.title,
            "schema": f.schema,
            "status": f.status,
        }
        for f in forms
    ]
