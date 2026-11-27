"""Authentication API Endpoints.

PRD Section 6.3:
- /login: Authenticates against Argon2id PIN, enforces 5-try 10-min lockout, sets HttpOnly cookie.
- /logout: Invalidates session, logs logout event, clears cookie.
- /me: Returns current user, role, and active device for UI header (P0-AUTH-6).
- /change-pin: Allows user to change PIN (clears must_change_pin).
"""

from typing import Annotated, Any

from backend.app.api.deps import (
    get_current_device,
    get_sync_db,
    require_permission,
)
from backend.app.core.security import hash_pin, validate_password_strength
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.schemas.auth import (
    ChangePasswordRequest,
    ChangePinRequest,
    LoginRequest,
    LoginResponse,
    UserResponse,
)
from backend.app.services.audit import sync_log_event
from backend.app.services.auth import (
    COOKIE_NAME,
    change_user_pin,
    login_user,
    logout_user,
)
from backend.app.services.permission import get_permissions_for_role
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_sync_db),
    x_request_id: Annotated[str | None, Header()] = None,
) -> LoginResponse:
    """Authenticate staff member and establish an HttpOnly cookie session."""
    user, session_obj, raw_token = login_user(
        session=db,
        user_id=payload.user_id,
        pin=payload.pin,
        device=device,
        request_id=x_request_id,
    )

    # Set secure, HTTP-only cookie (P0-AUTH-9)
    response.set_cookie(
        key=COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=86400,  # 24 hours
    )

    perms = sorted(get_permissions_for_role(db, user.role_id))
    must_change = bool(getattr(user, "must_change_password", False) or user.must_change_pin)
    return LoginResponse(
        user=UserResponse(
            user_id=user.user_id,
            staff_id=user.user_id,
            name=user.name,
            role_id=user.role_id,
            language=user.language,
            must_change_pin=user.must_change_pin,
            must_change_password=must_change,
            active=user.active,
            end_date=user.end_date,
            job_title=user.job_title,
            cadre=user.cadre,
            qualifications=user.qualifications,
            council_reg_number=user.council_reg_number,
            supervising_faculty_id=user.supervising_faculty_id,
            in_approval_group=bool(user.in_approval_group),
            department_id=user.department_id,
            therapist_gender=user.therapist_gender,
            doctor_attributes=user.doctor_attributes,
            permissions=perms,
        ),
        device_id=device.id,
        device_name=device.name,
        device_type=device.type,
        idle_timeout_seconds=session_obj.idle_timeout_seconds,
        session_id=str(session_obj.id),
        must_change_password=must_change,
    )


@router.post("/logout")
def logout(
    response: Response,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Terminate the current user session and clear authentication cookie."""
    _, _, login_session = auth
    logout_user(session=db, login_session=login_session, reason="manual")
    response.delete_cookie(key=COOKIE_NAME, path="/")
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=dict[str, Any])
def get_current_user_profile(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retrieve logged-in user and device info for UI header (P0-AUTH-6)."""
    user, device, session_obj = auth
    perms = sorted(get_permissions_for_role(db, user.role_id))
    return {
        "user": {
            "user_id": user.user_id,
            "staff_id": user.user_id,
            "name": user.name,
            "role_id": user.role_id,
            "language": user.language,
            "must_change_pin": user.must_change_pin,
            "must_change_password": bool(getattr(user, "must_change_password", False) or user.must_change_pin),
            "active": user.active,
            "end_date": user.end_date.isoformat() if user.end_date else None,
            "job_title": user.job_title,
            "cadre": user.cadre,
            "qualifications": user.qualifications,
            "council_reg_number": user.council_reg_number,
            "supervising_faculty_id": user.supervising_faculty_id,
            "in_approval_group": bool(user.in_approval_group),
            "department_id": user.department_id,
            "therapist_gender": user.therapist_gender,
            "permissions": perms,
        },
        "device": {
            "device_id": device.id,
            "name": device.name,
            "type": device.type,
            "location": device.location,
        },
        "session": {
            "session_id": str(session_obj.id),
            "idle_timeout_seconds": session_obj.idle_timeout_seconds,
            "started": session_obj.started.isoformat(),
        },
    }


@router.post("/change-pin")
def change_pin_endpoint(
    payload: ChangePinRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Update current user PIN (P0-AUTH-3)."""
    user, device, _ = auth
    change_user_pin(session=db, user=user, new_pin=payload.new_pin, device_id=device.id)
    return {"message": "PIN updated successfully"}


@router.post("/change-password")
def change_password_endpoint(
    payload: ChangePasswordRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Mandatory or self-service password update with strength rules (PRD Section 6.1)."""
    user, device, _ = auth
    is_tablet = device.type == "tablet"
    new_cred = payload.new_password or payload.new_pin
    if not new_cred:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "MISSING_PASSWORD", "message": "New password or PIN is required."},
        )
    valid, err = validate_password_strength(new_cred, role_id=user.role_id, is_tablet_pin=is_tablet)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "WEAK_PASSWORD", "message": err},
        )

    user.pin_hash = hash_pin(new_cred)
    user.must_change_password = False
    user.must_change_pin = False

    sync_log_event(
        session=db,
        entity_type="user",
        entity_id=user.user_id,
        action="change_password",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"must_change_password": False},
        source="live",
    )
    db.commit()
    return {"message": "Password changed successfully"}
