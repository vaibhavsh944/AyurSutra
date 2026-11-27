"""Administration Endpoints for AyurSutra Hospital System.

Implements PRD Section 6.13:
- Users: create, disable, end date, reset PIN, list, update.
- Roles and permissions: view and edit role assignments.
- Devices: register, disable, list, last seen tracking.
- Settings: list and edit with audit logging.
- Event log viewer: search and pagination across audit log.
- Sync status per device: last seen, queue count, conflict counts.
"""

import secrets
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Annotated, Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.core.security import (
    generate_secure_token,
    hash_pin,
    validate_password_strength,
    validate_pin_rules,
)
from backend.app.models.device import Device
from backend.app.models.event_log import EventLog
from backend.app.models.login_session import LoginSession
from backend.app.models.permission import Permission, RolePermission
from backend.app.models.role import Role
from backend.app.models.setting import Setting
from backend.app.models.sync import SyncConflict
from backend.app.models.user import AppUser
from backend.app.schemas.admin import (
    AdminUserItem,
    BootstrapInitializeRequest,
    ChainVerificationResponse,
    DeviceListItem,
    DeviceSyncStatusItem,
    EventLogListResponse,
    EventLogSearchItem,
    PermissionItem,
    RolePermissionAssignRequest,
    RoleWithPermissions,
    SettingItem,
    StaffBulkImportRequest,
    StaffBulkImportResponse,
    StaffBulkImportRow,
    StaffCreateRequest,
    StaffDisableRequest,
    StaffResetPinRequest,
    UpdateSettingRequest,
    UpdateUserRequest,
)
from backend.app.schemas.auth import (
    CreateUserRequest,
    RegisterDeviceRequest,
    RegisterDeviceResponse,
    ResetPinRequest,
    UserResponse,
)
from backend.app.services.audit import sync_log_event, verify_event_chain
from backend.app.services.auth import disable_device, register_device, reset_user_pin
from backend.app.services.demo_service import ProductionReadinessGuard
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

router = APIRouter(prefix="/admin", tags=["Administration"])


# ─── 1. User Management (P0-AUTH-1, P0-AUTH-3, P0-AUTH-8) ────────────────────


@router.get("/users", response_model=list[AdminUserItem])
def list_users_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> list[AdminUserItem]:
    """List all user accounts in the hospital."""
    users = db.scalars(select(AppUser).order_by(AppUser.user_id)).all()
    return [
        AdminUserItem(
            id=str(u.id),
            user_id=u.user_id,
            staff_id=u.user_id,
            name=u.name,
            role_id=u.role_id,
            language=u.language,
            active=u.active,
            end_date=u.end_date,
            must_change_pin=u.must_change_pin,
            must_change_password=bool(getattr(u, "must_change_password", False) or u.must_change_pin),
            job_title=u.job_title,
            cadre=u.cadre,
            qualifications=u.qualifications,
            council_reg_number=u.council_reg_number,
            reg_valid_until=u.reg_valid_until,
            supervising_faculty_id=u.supervising_faculty_id,
            in_approval_group=bool(u.in_approval_group),
            department_id=u.department_id,
            consultation_room_id=u.consultation_room_id,
            therapist_gender=u.therapist_gender,
            max_sessions_per_shift=u.max_sessions_per_shift,
            attendance_status=u.attendance_status,
            is_bootstrap_default=bool(getattr(u, "is_bootstrap_default", False)),
            biometric_emp_code=u.biometric_emp_code,
            failed_count=u.failed_count,
            version=u.version,
            created_at=u.created_at,
            updated_at=u.updated_at,
        )
        for u in users
    ]


@router.post("/users", response_model=AdminUserItem)
def create_user_endpoint(
    payload: StaffCreateRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> AdminUserItem:
    """Create a new named hospital staff member with credential profile (PRD Section 6.1)."""
    admin, device, _ = auth

    # Check role exists
    role = db.scalars(select(Role).where(Role.role_id == payload.role_id)).first()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_ROLE", "message": f"Role {payload.role_id} does not exist."},
        )

    # Check unique user_id
    existing = db.scalars(select(AppUser).where(AppUser.user_id == payload.user_id)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "USER_EXISTS", "message": f"Staff ID {payload.user_id} already exists."},
        )

    # Generate or validate temporary PIN
    temp_pin = payload.pin
    if not temp_pin:
        # Generate random 8-character temporary password
        temp_pin = f"Temp@{secrets.token_hex(3)}"

    valid, err = validate_pin_rules(temp_pin)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PIN_LENGTH", "message": err},
        )

    # Validate PG / Intern supervisor requirement (PRD Section 6.2)
    cadre_val = (payload.cadre or "").upper().replace(" ", "_")
    if cadre_val in ("PG_SCHOLAR", "INTERN"):
        if not payload.supervising_faculty_id or not payload.end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SUPERVISOR_REQUIRED",
                    "message": "A PG scholar or intern must have a supervising faculty and an account end date.",
                },
            )

    user = AppUser(
        user_id=payload.user_id,
        name=payload.name,
        role_id=payload.role_id,
        language=payload.language,
        active=True,
        end_date=payload.end_date,
        job_title=payload.job_title,
        cadre=payload.cadre,
        qualifications=payload.qualifications,
        council_reg_number=payload.council_reg_number,
        reg_valid_until=payload.reg_valid_until,
        supervising_faculty_id=payload.supervising_faculty_id,
        in_approval_group=payload.in_approval_group,
        department_id=payload.department_id,
        consultation_room_id=payload.consultation_room_id,
        therapist_gender=payload.therapist_gender,
        max_sessions_per_shift=payload.max_sessions_per_shift,
        attendance_status="PRESENT",
        biometric_emp_code=payload.biometric_emp_code,
        doctor_attributes=payload.doctor_attributes,
        pin_hash=hash_pin(temp_pin),
        must_change_password=True,
        must_change_pin=True,
        created_by=admin.user_id,
        created_device=device.id,
    )
    db.add(user)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="user",
        entity_id=user.user_id,
        action="create_staff",
        user_id=admin.user_id,
        device_id=device.id,
        new_value={
            "name": user.name,
            "role_id": user.role_id,
            "cadre": user.cadre,
            "job_title": user.job_title,
            "end_date": str(user.end_date),
        },
        source="live",
    )
    db.commit()

    return AdminUserItem(
        id=str(user.id),
        user_id=user.user_id,
        staff_id=user.user_id,
        name=user.name,
        role_id=user.role_id,
        language=user.language,
        active=user.active,
        end_date=user.end_date,
        must_change_pin=user.must_change_pin,
        must_change_password=user.must_change_password,
        job_title=user.job_title,
        cadre=user.cadre,
        qualifications=user.qualifications,
        council_reg_number=user.council_reg_number,
        reg_valid_until=user.reg_valid_until,
        supervising_faculty_id=user.supervising_faculty_id,
        in_approval_group=user.in_approval_group,
        department_id=user.department_id,
        consultation_room_id=user.consultation_room_id,
        therapist_gender=user.therapist_gender,
        max_sessions_per_shift=user.max_sessions_per_shift,
        attendance_status=user.attendance_status,
        biometric_emp_code=user.biometric_emp_code,
        failed_count=user.failed_count,
        version=user.version,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.put("/users/{user_id}", response_model=AdminUserItem)
def update_user_endpoint(
    user_id: str,
    payload: UpdateUserRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> AdminUserItem:
    """Update user details, role, end date, or active status (P0-AUTH-8 & PRD Section 6.1)."""
    admin, device, _ = auth
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": f"User {user_id} not found."},
        )

    old_vals = {
        "name": user.name,
        "role_id": user.role_id,
        "end_date": str(user.end_date),
        "active": user.active,
    }

    if payload.name is not None:
        user.name = payload.name
    if payload.role_id is not None:
        role = db.scalars(select(Role).where(Role.role_id == payload.role_id)).first()
        if not role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_ROLE", "message": f"Role {payload.role_id} not found."},
            )
        user.role_id = payload.role_id
    if payload.language is not None:
        user.language = payload.language
    if payload.end_date is not None:
        user.end_date = payload.end_date
    if payload.active is not None:
        user.active = payload.active
    if payload.job_title is not None:
        user.job_title = payload.job_title
    if payload.cadre is not None:
        user.cadre = payload.cadre
    if payload.qualifications is not None:
        user.qualifications = payload.qualifications
    if payload.council_reg_number is not None:
        user.council_reg_number = payload.council_reg_number
    if payload.reg_valid_until is not None:
        user.reg_valid_until = payload.reg_valid_until
    if payload.supervising_faculty_id is not None:
        user.supervising_faculty_id = payload.supervising_faculty_id
    if payload.in_approval_group is not None:
        user.in_approval_group = payload.in_approval_group
    if payload.department_id is not None:
        user.department_id = payload.department_id
    if payload.consultation_room_id is not None:
        user.consultation_room_id = payload.consultation_room_id
    if payload.therapist_gender is not None:
        user.therapist_gender = payload.therapist_gender
    if payload.max_sessions_per_shift is not None:
        user.max_sessions_per_shift = payload.max_sessions_per_shift
    if payload.attendance_status is not None:
        user.attendance_status = payload.attendance_status

    user.updated_at = datetime.now(UTC)
    user.updated_by = admin.user_id
    user.version = user.version + 1

    sync_log_event(
        session=db,
        entity_type="user",
        entity_id=user.user_id,
        action="update_staff",
        user_id=admin.user_id,
        device_id=device.id,
        old_value=old_vals,
        new_value={"name": user.name, "role_id": user.role_id, "active": user.active},
        source="live",
    )
    db.commit()

    return AdminUserItem(
        id=str(user.id),
        user_id=user.user_id,
        staff_id=user.user_id,
        name=user.name,
        role_id=user.role_id,
        language=user.language,
        active=user.active,
        end_date=user.end_date,
        must_change_pin=user.must_change_pin,
        must_change_password=bool(getattr(user, "must_change_password", False) or user.must_change_pin),
        job_title=user.job_title,
        cadre=user.cadre,
        qualifications=user.qualifications,
        council_reg_number=user.council_reg_number,
        reg_valid_until=user.reg_valid_until,
        supervising_faculty_id=user.supervising_faculty_id,
        in_approval_group=bool(user.in_approval_group),
        department_id=user.department_id,
        consultation_room_id=user.consultation_room_id,
        therapist_gender=user.therapist_gender,
        max_sessions_per_shift=user.max_sessions_per_shift,
        attendance_status=user.attendance_status,
        failed_count=user.failed_count,
        version=user.version,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.post("/users/{user_id}/reset-pin")
@router.patch("/users/{user_id}/reset-pin")
def reset_pin_endpoint(
    user_id: str,
    payload: StaffResetPinRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """In-person PIN/password reset with reason code; revokes open sessions (PRD Section 6.1)."""
    admin, device, _ = auth
    now_utc = datetime.now(UTC)

    # Validate reason code
    allowed_reasons = ["FORGOTTEN_PIN", "LOCKOUT_RECOVERY", "SUSPECTED_COMPROMISE"]
    reason = payload.reason_code.upper()
    if reason not in allowed_reasons:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_REASON_CODE",
                "message": f"Reason code must be one of: {', '.join(allowed_reasons)}",
            },
        )

    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": f"User {user_id} not found."},
        )

    # Generate or validate temporary PIN
    temp_pin = payload.temporary_pin or payload.new_pin
    if not temp_pin:
        temp_pin = f"Reset@{secrets.token_hex(3)}"

    valid, err = validate_pin_rules(temp_pin)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PIN_LENGTH", "message": err},
        )

    user.pin_hash = hash_pin(temp_pin)
    user.must_change_password = True
    user.must_change_pin = True
    user.failed_count = 0
    user.locked_until = None
    user.updated_at = now_utc
    user.updated_by = admin.user_id

    # Revoke all open sessions for this user immediately (PRD Section 6.1)
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user_id, LoginSession.ended.is_(None))
        .values(ended=now_utc, void_reason_code=f"RESET_{reason}")
    )

    sync_log_event(
        session=db,
        entity_type="user",
        entity_id=user.user_id,
        action="reset_credential",
        user_id=admin.user_id,
        device_id=device.id,
        reason_code=reason,
        new_value={"must_change_password": True, "reset_by": admin.user_id, "reason": reason},
        source="live",
    )
    db.commit()

    return {
        "message": f"Credential for staff {user_id} reset successfully with reason {reason}.",
        "temporary_credential": temp_pin,
        "must_change_password": True,
        "user_id": user_id,
    }


@router.post("/users/{user_id}/disable")
@router.patch("/users/{user_id}/disable")
def disable_user_endpoint(
    user_id: str,
    payload: StaffDisableRequest = StaffDisableRequest(),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Disable staff account with reason code; revokes active tokens immediately (PRD Section 6.1)."""
    admin, device, _ = auth
    now_utc = datetime.now(UTC)

    allowed_reasons = ["RESIGNED", "TRANSFERRED", "SUSPENDED", "END_OF_ROTATION"]
    reason = payload.reason_code.upper()
    if reason not in allowed_reasons:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_REASON_CODE",
                "message": f"Reason code must be one of: {', '.join(allowed_reasons)}",
            },
        )

    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": f"User {user_id} not found."},
        )

    user.active = False
    user.void_reason_code = reason
    user.updated_at = now_utc
    user.updated_by = admin.user_id

    # Revoke all active sessions immediately
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user_id, LoginSession.ended.is_(None))
        .values(ended=now_utc, void_reason_code=f"DISABLED_{reason}")
    )

    sync_log_event(
        session=db,
        entity_type="user",
        entity_id=user_id,
        action="disable_staff",
        user_id=admin.user_id,
        device_id=device.id,
        reason_code=reason,
        new_value={"active": False, "reason": reason},
        source="live",
    )
    db.commit()
    return {"message": f"Staff account {user_id} disabled with reason {reason}. All active sessions revoked."}


@router.post("/users/bulk-import", response_model=StaffBulkImportResponse)
def bulk_import_staff_endpoint(
    payload: StaffBulkImportRequest,
    dry_run: bool | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> StaffBulkImportResponse:
    """Bulk CSV staff import with dry-run preview and duplicate checks (PRD Section 6.1)."""
    admin, device, _ = auth
    is_dry_run = dry_run if dry_run is not None else payload.dry_run

    rows_to_process = list(payload.rows)
    if payload.csv_content and not rows_to_process:
        import csv
        import io
        reader = csv.DictReader(io.StringIO(payload.csv_content.strip()))
        for r in reader:
            if not r or not r.get("user_id"):
                continue
            rows_to_process.append(
                StaffBulkImportRow(
                    user_id=r.get("user_id", "").strip(),
                    name=r.get("name", "").strip(),
                    role_id=r.get("role_id", "").strip(),
                    job_title=r.get("job_title") or None,
                    cadre=r.get("cadre") or None,
                    qualifications=r.get("qualifications") or None,
                    council_reg_number=r.get("council_reg_number") or None,
                    reg_valid_until=r.get("reg_valid_until") or None,
                    supervising_faculty_id=r.get("supervising_faculty_id") or None,
                    department_id=r.get("department_id") or None,
                    therapist_gender=r.get("therapist_gender") or None,
                    temporary_pin=r.get("pin") or r.get("temporary_pin") or None,
                )
            )

    existing_ids = set(db.scalars(select(AppUser.user_id)).all())
    seen_in_batch: set[str] = set()
    errors: list[dict[str, Any]] = []
    preview: list[dict[str, Any]] = []
    created_ids: list[str] = []

    for idx, row in enumerate(rows_to_process):
        row_num = idx + 1
        row_errors: list[str] = []

        # Check duplicate
        if row.user_id in existing_ids:
            row_errors.append(f"Staff ID '{row.user_id}' already exists in database.")
        if row.user_id in seen_in_batch:
            row_errors.append(f"Duplicate Staff ID '{row.user_id}' in import batch.")
        seen_in_batch.add(row.user_id)

        # Validate role
        role = db.scalars(select(Role).where(Role.role_id == row.role_id.upper())).first()
        if not role:
            row_errors.append(f"Invalid role '{row.role_id}'.")

        # Validate PG/intern rules
        cadre_val = (row.cadre or "").upper().replace(" ", "_")
        if cadre_val in ("PG_SCHOLAR", "INTERN") and not row.supervising_faculty_id:
            row_errors.append("PG scholar or intern requires supervising_faculty_id.")

        if row_errors:
            errors.append({"row": row_num, "user_id": row.user_id, "errors": row_errors, "error": "; ".join(row_errors)})
        else:
            temp_cred = row.temporary_pin or f"Temp@{secrets.token_hex(3)}"
            preview.append({
                "row": row_num,
                "user_id": row.user_id,
                "name": row.name,
                "role_id": row.role_id.upper(),
                "cadre": row.cadre,
                "job_title": row.job_title,
                "temporary_pin": temp_cred,
            })

            if not is_dry_run:
                new_user = AppUser(
                    user_id=row.user_id,
                    name=row.name,
                    role_id=row.role_id.upper(),
                    language=row.language or "en",
                    active=True,
                    job_title=row.job_title,
                    cadre=row.cadre,
                    qualifications=row.qualifications,
                    council_reg_number=row.council_reg_number,
                    reg_valid_until=row.reg_valid_until,
                    supervising_faculty_id=row.supervising_faculty_id,
                    department_id=row.department_id,
                    therapist_gender=row.therapist_gender,
                    pin_hash=hash_pin(temp_cred),
                    must_change_password=True,
                    must_change_pin=True,
                    created_by=admin.user_id,
                    created_device=device.id,
                )
                db.add(new_user)
                created_ids.append(row.user_id)

    if not is_dry_run and created_ids:
        sync_log_event(
            session=db,
            entity_type="user",
            entity_id="bulk_import",
            action="bulk_import_staff",
            user_id=admin.user_id,
            device_id=device.id,
            new_value={"created_count": len(created_ids), "staff_ids": created_ids},
            source="live",
        )
        db.commit()

    return StaffBulkImportResponse(
        total_rows=len(rows_to_process),
        valid_rows=len(preview),
        invalid_rows=len(errors),
        valid_count=len(preview),
        error_count=len(errors),
        created_count=len(created_ids),
        errors=errors,
        preview=preview,
        created_staff_ids=created_ids,
    )


@router.get("/users/expiring-soon")
def list_expiring_users_endpoint(
    days: int = Query(14, description="Lookahead window in days"),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """List staff accounts expiring within 14 days and expired registrations (PRD Section 6.1 & 6.2)."""
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(ist_tz).date()
    cutoff = today + timedelta(days=days)

    expiring_accounts = db.scalars(
        select(AppUser).where(
            AppUser.active.is_(True),
            AppUser.end_date.is_not(None),
            AppUser.end_date <= cutoff,
        )
    ).all()

    expired_registrations = db.scalars(
        select(AppUser).where(
            AppUser.active.is_(True),
            AppUser.reg_valid_until.is_not(None),
            AppUser.reg_valid_until <= cutoff,
        )
    ).all()

    accounts_list = [
        {
            "user_id": u.user_id,
            "name": u.name,
            "role_id": u.role_id,
            "end_date": u.end_date.isoformat() if u.end_date else None,
            "is_expired": bool(u.end_date and u.end_date < today),
            "days_remaining": (u.end_date - today).days if u.end_date else None,
        }
        for u in expiring_accounts
    ]
    regs_list = [
        {
            "user_id": u.user_id,
            "name": u.name,
            "council_reg_number": u.council_reg_number,
            "reg_valid_until": u.reg_valid_until.isoformat() if u.reg_valid_until else None,
            "is_expired": bool(u.reg_valid_until and u.reg_valid_until < today),
        }
        for u in expired_registrations
    ]

    return {
        "expiring_accounts": accounts_list,
        "expiring_users": accounts_list,
        "expired_registrations": regs_list,
        "count": len(accounts_list) + len(regs_list),
    }


@router.post("/jobs/expire-accounts")
def expire_accounts_job_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("user:manage", "admin:manage_users")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Nightly job at 00:00 IST to disable accounts past their end_date (PRD Section 6.1)."""
    admin, device, _ = auth
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(ist_tz).date()
    now_utc = datetime.now(UTC)

    expired_users = db.scalars(
        select(AppUser).where(
            AppUser.active.is_(True),
            AppUser.end_date.is_not(None),
            AppUser.end_date < today,
        )
    ).all()

    disabled_ids: list[str] = []
    for u in expired_users:
        u.active = False
        u.void_reason_code = "END_OF_ROTATION"
        u.updated_at = now_utc
        u.updated_by = admin.user_id

        # Invalidate sessions
        db.execute(
            update(LoginSession)
            .where(LoginSession.user_id == u.user_id, LoginSession.ended.is_(None))
            .values(ended=now_utc, void_reason_code="EXPIRED_ROTATION")
        )
        disabled_ids.append(u.user_id)

    db.commit()
    return {
        "message": f"Disabled {len(disabled_ids)} expired account(s).",
        "disabled_count": len(disabled_ids),
        "disabled_user_ids": disabled_ids,
    }


@router.post("/bootstrap/initialize")
def bootstrap_initialize_endpoint(
    payload: BootstrapInitializeRequest,
    request: Request,
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """First-run setup wizard: creates initial Administrator with strong password (PRD Section 5)."""
    # 1. Verify single-use setup token
    expected_token = getattr(request.app.state, "bootstrap_setup_token", None)
    if not expected_token or payload.setup_token != expected_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "INVALID_SETUP_TOKEN", "message": "Invalid or expired bootstrap setup token."},
        )

    # 2. Assert zero active ADMIN accounts exist
    admin_count = db.scalars(
        select(func.count(AppUser.id)).where(AppUser.role_id == "ADMIN", AppUser.active.is_(True))
    ).one()
    if admin_count > 0:
        request.app.state.bootstrap_setup_token = None
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SETUP_ALREADY_COMPLETED", "message": "System setup is already complete. Admin exists."},
        )

    # 3. Validate Administrator password strength (10+ chars, mixed case, digit, symbol)
    valid, err = validate_password_strength(payload.admin_password, role_id="ADMIN")
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "WEAK_ADMIN_PASSWORD", "message": err},
        )

    # 4. Create Master Administrator account
    admin_user = AppUser(
        user_id=payload.admin_user_id,
        name=payload.admin_name,
        role_id="ADMIN",
        language=payload.language or "en",
        active=True,
        job_title="Master Administrator",
        pin_hash=hash_pin(payload.admin_password),
        must_change_password=False,
        must_change_pin=False,
        is_bootstrap_default=False,
        created_by="bootstrap_wizard",
        created_device="localhost",
    )
    db.add(admin_user)

    # 5. Destroy setup token permanently (PRD Section 5: token is dead after step 1)
    request.app.state.bootstrap_setup_token = None
    db.commit()

    return {
        "message": "Master Administrator initialized successfully. Setup wizard route is now permanently locked.",
        "admin_user_id": payload.admin_user_id,
    }


@router.get("/remediation")
def get_remediation_status(
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retrieve production readiness status and plain language blocker messages (PRD Section 4.2)."""
    return ProductionReadinessGuard.verify(db)


# ─── 2. Roles and Permissions Management ────────────────────────────────────


@router.get("/roles", response_model=list[RoleWithPermissions])
def list_roles_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_roles")),
    db: Session = Depends(get_sync_db),
) -> list[RoleWithPermissions]:
    """List all roles and their assigned permissions."""
    roles = db.scalars(select(Role).order_by(Role.role_id)).all()
    results = []
    for r in roles:
        perms = db.scalars(
            select(RolePermission.permission_code).where(RolePermission.role_id == r.role_id)
        ).all()
        results.append(
            RoleWithPermissions(
                role_id=r.role_id,
                name=r.name,
                description=r.description,
                permissions=sorted(perms),
            )
        )
    return results


@router.get("/permissions", response_model=list[PermissionItem])
def list_permissions_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_roles")),
    db: Session = Depends(get_sync_db),
) -> list[PermissionItem]:
    """List all system permissions."""
    perms = db.scalars(select(Permission).order_by(Permission.code)).all()
    return [PermissionItem(code=p.code, description=p.description or "") for p in perms]


@router.post("/roles/{role_id}/permissions")
def assign_role_permission_endpoint(
    role_id: str,
    payload: RolePermissionAssignRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_roles")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Assign a permission to a role."""
    admin, device, _ = auth

    # Check permission exists
    p = db.scalars(select(Permission).where(Permission.code == payload.permission_code)).first()
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PERMISSION_NOT_FOUND",
                "message": f"Permission {payload.permission_code} not found.",
            },
        )

    # Check already assigned
    existing = db.scalars(
        select(RolePermission).where(
            RolePermission.role_id == role_id,
            RolePermission.permission_code == payload.permission_code,
        )
    ).first()
    if existing:
        return {"message": "Permission already assigned."}

    rp = RolePermission(role_id=role_id, permission_code=payload.permission_code)
    db.add(rp)
    sync_log_event(
        session=db,
        entity_type="role_permission",
        entity_id=f"{role_id}:{payload.permission_code}",
        action="assign_permission",
        user_id=admin.user_id,
        device_id=device.id,
        new_value={"role_id": role_id, "permission_code": payload.permission_code},
        source="live",
    )
    db.commit()
    return {"message": f"Permission '{payload.permission_code}' assigned to role '{role_id}'."}


@router.delete("/roles/{role_id}/permissions/{permission_code}")
def revoke_role_permission_endpoint(
    role_id: str,
    permission_code: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_roles")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Revoke a permission from a role."""
    admin, device, _ = auth
    rp = db.scalars(
        select(RolePermission).where(
            RolePermission.role_id == role_id,
            RolePermission.permission_code == permission_code,
        )
    ).first()
    if not rp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ASSIGNMENT_NOT_FOUND", "message": "Permission not assigned to role."},
        )

    db.delete(rp)
    sync_log_event(
        session=db,
        entity_type="role_permission",
        entity_id=f"{role_id}:{permission_code}",
        action="revoke_permission",
        user_id=admin.user_id,
        device_id=device.id,
        old_value={"role_id": role_id, "permission_code": permission_code},
        source="live",
    )
    db.commit()
    return {"message": f"Permission '{permission_code}' revoked from role '{role_id}'."}


# ─── 3. Device Management (P0-AUTH-4, P0-AUTH-7) ───────────────────────────


@router.get("/devices", response_model=list[DeviceListItem])
def list_devices_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_devices")
    ),
    db: Session = Depends(get_sync_db),
) -> list[DeviceListItem]:
    """List all registered devices and their status."""
    devices = db.scalars(select(Device).order_by(Device.id)).all()
    return [
        DeviceListItem(
            id=d.id,
            name=d.name,
            type=d.type,
            location=d.location,
            status=d.status,
            last_seen=d.last_seen,
            queue_count=d.queue_count,
        )
        for d in devices
    ]


@router.post("/devices", response_model=RegisterDeviceResponse)
def register_device_endpoint(
    payload: RegisterDeviceRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_devices")
    ),
    db: Session = Depends(get_sync_db),
) -> RegisterDeviceResponse:
    """Register a new device before use and generate its token (P0-AUTH-4)."""
    admin, admin_device, _ = auth
    device, raw_token = register_device(
        session=db,
        device_id=payload.device_id,
        name=payload.name,
        device_type=payload.type,
        location=payload.location,
        admin_user_id=admin.user_id,
        admin_device_id=admin_device.id,
    )
    return RegisterDeviceResponse(
        device_id=device.id,
        name=device.name,
        type=device.type,
        location=device.location,
        device_token=raw_token,
    )


@router.post("/devices/{device_id}/disable")
def disable_device_endpoint(
    device_id: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_devices")
    ),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Disable a device in one click and revoke its active sessions (P0-AUTH-7)."""
    admin, admin_device, _ = auth
    disable_device(
        session=db,
        device_id=device_id,
        admin_user_id=admin.user_id,
        admin_device_id=admin_device.id,
    )
    return {"message": f"Device {device_id} disabled successfully."}


# ─── 4. Settings Management (P0-SET-1, P0-SET-2) ───────────────────────────


@router.get("/settings", response_model=list[SettingItem])
def list_settings_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_settings")
    ),
    db: Session = Depends(get_sync_db),
) -> list[SettingItem]:
    """List all hospital settings and confirmation status (assumed vs confirmed)."""
    settings = db.scalars(select(Setting).order_by(Setting.key)).all()
    return [
        SettingItem(
            key=s.key,
            value=s.value,
            default=s.default_value,
            status=s.status,
            confirmed_by=s.confirmed_by,
            confirmed_on=s.confirmed_on,
        )
        for s in settings
    ]


@router.put("/settings/{key}", response_model=SettingItem)
def update_setting_endpoint(
    key: str,
    payload: UpdateSettingRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_settings")
    ),
    db: Session = Depends(get_sync_db),
) -> SettingItem:
    """Edit setting value and mark confirmed/assumed with full audit log (P0-SET-1)."""
    admin, device, _ = auth
    setting = db.scalars(select(Setting).where(Setting.key == key)).first()
    if setting is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SETTING_NOT_FOUND", "message": f"Setting '{key}' not found."},
        )

    old_val = {"value": setting.value, "status": setting.status}
    now_utc = datetime.now(UTC)

    setting.value = payload.value
    setting.status = payload.status
    if payload.status == "confirmed":
        setting.confirmed_by = admin.user_id
        setting.confirmed_on = now_utc
    setting.updated_at = now_utc
    setting.updated_by = admin.user_id
    setting.version = setting.version + 1

    sync_log_event(
        session=db,
        entity_type="setting",
        entity_id=setting.key,
        action="update_setting",
        user_id=admin.user_id,
        device_id=device.id,
        old_value=old_val,
        new_value={"value": setting.value, "status": setting.status},
        source="live",
    )
    db.commit()

    return SettingItem(
        key=setting.key,
        value=setting.value,
        default=setting.default_value,
        status=setting.status,
        confirmed_by=setting.confirmed_by,
        confirmed_on=setting.confirmed_on,
    )


# ─── 5. Event Log Viewer (P0-LOG-1) ─────────────────────────────────────────


@router.get("/events", response_model=EventLogListResponse)
def list_event_log_endpoint(
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    entity_type: Annotated[str | None, Query()] = None,
    action: Annotated[str | None, Query()] = None,
    user_id: Annotated[str | None, Query()] = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:view_audit_log")
    ),
    db: Session = Depends(get_sync_db),
) -> EventLogListResponse:
    """Paginated search across the tamper-evident event log."""
    query = select(EventLog)
    count_query = select(func.count(EventLog.sequence_num))

    if entity_type:
        query = query.where(EventLog.entity_type == entity_type)
        count_query = count_query.where(EventLog.entity_type == entity_type)
    if action:
        query = query.where(EventLog.action == action)
        count_query = count_query.where(EventLog.action == action)
    if user_id:
        query = query.where(EventLog.user_id == user_id)
        count_query = count_query.where(EventLog.user_id == user_id)

    total = db.scalar(count_query) or 0
    events = db.scalars(
        query.order_by(EventLog.sequence_num.desc()).offset(offset).limit(limit)
    ).all()

    items = [
        EventLogSearchItem(
            sequence_num=e.sequence_num,
            event_id=e.event_id,
            server_time=e.server_time,
            user_id=e.user_id,
            device_id=e.device_id,
            entity_type=e.entity_type,
            entity_id=e.entity_id,
            action=e.action,
            old_value=e.old_value,
            new_value=e.new_value,
            reason_code=e.reason_code,
            source=e.source,
            row_hash=e.row_hash,
        )
        for e in events
    ]
    return EventLogListResponse(events=items, total_count=total)


@router.get("/event-log/verify", response_model=ChainVerificationResponse)
def verify_event_log_endpoint(
    start_sequence_num: int = Query(1, ge=1),
    end_sequence_num: int | None = Query(None, ge=1),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:view_audit_log")
    ),
    db: Session = Depends(get_sync_db),
) -> ChainVerificationResponse:
    """Re-walk the SHA-256 hash chain and report the first break (P0-LOG-5)."""
    result = verify_event_chain(
        db,
        start_sequence_num=start_sequence_num,
        end_sequence_num=end_sequence_num,
    )
    return ChainVerificationResponse(
        is_valid=result.is_valid,
        total_events_checked=result.total_events_checked,
        first_sequence_num=result.first_sequence_num,
        last_sequence_num=result.last_sequence_num,
        last_hash=result.last_hash,
        error_type=result.error_type,
        failed_sequence_num=result.failed_sequence_num,
        failed_event_id=str(result.failed_event_id) if result.failed_event_id else None,
        message=result.message,
    )


# ─── 6. Sync Status per Device (P0-LIVE-3, P0-LIVE-4) ───────────────────────


@router.get("/sync-status", response_model=list[DeviceSyncStatusItem])
def list_sync_status_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("admin:manage_devices")
    ),
    db: Session = Depends(get_sync_db),
) -> list[DeviceSyncStatusItem]:
    """Overview of synchronization status and pending conflicts per device."""
    devices = db.scalars(select(Device).order_by(Device.id)).all()
    results = []
    for d in devices:
        pending_conflicts = (
            db.scalar(
                select(func.count(SyncConflict.id)).where(
                    SyncConflict.device_id == d.id,
                    SyncConflict.status == "PENDING",
                )
            )
            or 0
        )
        results.append(
            DeviceSyncStatusItem(
                device_id=d.id,
                device_name=d.name,
                device_type=d.type,
                status=d.status,
                last_seen=d.last_seen,
                queue_count=d.queue_count,
                pending_conflicts=pending_conflicts,
            )
        )
    return results


# ==============================================================================
# PHASE 2 DEMO MODE & PRODUCTION GUARD ENDPOINTS (WP2.1)
# ==============================================================================

from backend.app.services.demo_service import (
    get_app_mode,
    reset_phase2_demo_data,
    seed_phase2_demo_data,
    set_app_mode,
    verify_production_readiness,
)


@router.get("/demo/status", summary="Get demo mode and production readiness status")
def demo_status_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_settings")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Check application mode and production readiness blockers (PRD Section 3 & Section 15)."""
    mode = get_app_mode(db)
    readiness = verify_production_readiness(db)
    return {
        "app_mode": mode,
        "is_ready_for_production": readiness["is_ready"],
        "production_blockers": readiness["blockers"],
    }


@router.post("/demo/seed", summary="Seed Phase 2 demo data")
def demo_seed_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_settings")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Seed comprehensive Phase 2 demo data (logins, procedures, checklists, vitals, formulary)."""
    user, _, _ = auth
    stats = seed_phase2_demo_data(db, user_id=user.user_id)
    return {
        "status": "success",
        "message": "Demo data seeded successfully.",
        "stats": stats,
    }


@router.post("/demo/reset", summary="Wipe all Phase 2 demo data")
def demo_reset_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_settings")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Wipe all demo rows across tables."""
    user, _, _ = auth
    deleted = reset_phase2_demo_data(db, user_id=user.user_id)
    return {
        "status": "success",
        "message": f"Demo data wiped successfully ({deleted} rows deleted).",
        "rows_deleted": deleted,
    }


class SetModeRequest(BaseModel):
    mode: str = Field(..., description="'DEMO' or 'PRODUCTION'")


@router.post("/system/mode", summary="Set application mode (DEMO or PRODUCTION)")
def set_app_mode_endpoint(
    payload: SetModeRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("admin:manage_settings")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Set application mode. Fails closed with 400 if PRODUCTION requested and guard finds blockers."""
    user, _, _ = auth
    try:
        new_mode = set_app_mode(db, payload.mode, user_id=user.user_id)
        return {
            "status": "success",
            "app_mode": new_mode,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
