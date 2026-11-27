"""Permission, Phone Masking, and Break-Glass Service.

PRD Section 5.2 (WP0.5):
- Roles are data, not code. Permissions in resource:action format.
- Deny-by-default permission checks.
- Phone masking helper: roles without full-phone permission see only last 4 digits.
- Break-glass emergency access for DOCTORs with tamper-evident audit logging.
"""

from datetime import datetime, timedelta, timezone

from backend.app.models.break_glass import BreakGlassLog
from backend.app.models.permission import RolePermission
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))


def get_permissions_for_role(session: Session, role_id: str) -> set[str]:
    """Retrieve all active permission codes granted to a role."""
    stmt = select(RolePermission.permission_code).where(
        RolePermission.role_id == role_id,
        RolePermission.voided_at.is_(None),
    )
    return set(session.scalars(stmt).all())


def has_permission(session: Session, role_id: str, permission_code: str) -> bool:
    """Check if role possesses a specific permission code."""
    stmt = select(RolePermission.id).where(
        RolePermission.role_id == role_id,
        RolePermission.permission_code == permission_code,
        RolePermission.voided_at.is_(None),
    )
    return session.scalars(stmt).first() is not None


def mask_phone(phone: str, has_full_permission: bool = False) -> str:
    """Mask phone number to only expose the last 4 digits unless caller has full-phone permission.

    PRD Section 5.2:
    - Any role without full-phone permission sees only the last 4 digits.
    - Example: '+919876543210' -> '+91******3210'
    - Example: '9876543210' -> '******3210'
    """
    if has_full_permission:
        return phone

    if not phone:
        return ""

    # If phone starts with +91 and has 13 chars (+91XXXXXXXXXX)
    if phone.startswith("+91") and len(phone) >= 7:
        prefix = "+91"
        national = phone[3:]
        if len(national) <= 4:
            return prefix + ("*" * len(national))
        masked_national = ("*" * (len(national) - 4)) + national[-4:]
        return prefix + masked_national

    # Generic masking: mask all but last 4 digits
    if len(phone) <= 4:
        return "*" * len(phone)

    return ("*" * (len(phone) - 4)) + phone[-4:]


def execute_break_glass(
    session: Session,
    doctor: AppUser,
    patient_id: str,
    reason: str,
    reason_code: str | None,
    device_id: str,
    request_id: str | None = None,
) -> BreakGlassLog:
    """Execute DOCTOR Emergency Access (break-glass) to a clinical record outside their list.

    PRD Section 5.2 & Section 11:
    - Restricted to DOCTOR role.
    - Mandatory reason recorded.
    - Logged to break_glass_log and tamper-evident event_log in the same transaction.
    """
    if not reason or not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_EMERGENCY_REASON",
                "message": "Emergency Access requires an explicit reason.",
            },
        )

    # Check caller has clinical:emergency_access permission
    if not has_permission(session, doctor.role_id, "clinical:emergency_access"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "BREAK_GLASS_RESTRICTED_TO_DOCTORS",
                "message": "Break-glass Emergency Access is restricted to medical doctors.",
            },
        )

    now = datetime.now(IST)
    log_entry = BreakGlassLog(
        doctor_id=doctor.user_id,
        patient_id=patient_id,
        reason=reason.strip(),
        reason_code=reason_code,
        device_id=device_id,
        accessed_at=now,
        created_by=doctor.user_id,
        created_device=device_id,
    )
    session.add(log_entry)
    session.flush()

    # Log to tamper-evident audit log
    sync_log_event(
        session=session,
        entity_type="patient",
        entity_id=patient_id,
        action="emergency_access",
        user_id=doctor.user_id,
        device_id=device_id,
        new_value={
            "break_glass_id": str(log_entry.id),
            "reason": reason.strip(),
            "reason_code": reason_code,
        },
        reason_code=reason_code or "EMERGENCY_ACCESS",
        request_id=request_id,
    )
    session.commit()
    return log_entry
