"""FastAPI Authentication and Context Dependencies.

PRD Section 6.3:
- Enforces device token headers (X-Device-Id, X-Device-Token).
- Validates session cookies and binds session to registered device.
- Provides current_user, current_device, and current_session.
"""

from collections.abc import Generator
from typing import Annotated

from backend.app.db.session import SyncSessionLocal
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.auth import (
    authenticate_device,
    validate_session_and_device,
)
from backend.app.services.permission import has_permission
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session


def get_sync_db() -> Generator[Session, None, None]:
    """Dependency providing a synchronous database session."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_current_device(
    x_device_id: Annotated[str | None, Header()] = None,
    x_device_token: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_sync_db),
) -> Device:
    """Dependency validating the calling device token headers."""
    if not x_device_id or not x_device_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "MISSING_DEVICE_HEADERS",
                "message": "Both X-Device-Id and X-Device-Token headers are required.",
            },
        )
    return authenticate_device(db, x_device_id, x_device_token)


def get_current_auth(
    x_device_id: Annotated[str | None, Header()] = None,
    x_device_token: Annotated[str | None, Header()] = None,
    ayursutra_session: Annotated[str | None, Cookie()] = None,
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_sync_db),
) -> tuple[AppUser, Device, LoginSession]:
    """Dependency validating both session cookie/header and registered device token."""
    token = ayursutra_session
    if not token and authorization and authorization.startswith("Bearer "):
        token = authorization[7:]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "NOT_AUTHENTICATED",
                "message": "Authentication cookie or token required.",
            },
        )

    if not x_device_id or not x_device_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "MISSING_DEVICE_HEADERS",
                "message": "Device identification headers required.",
            },
        )

    return validate_session_and_device(
        session=db,
        session_token=token,
        device_id=x_device_id,
        device_token=x_device_token,
    )


def get_current_user(
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
) -> AppUser:
    """Dependency providing the authenticated AppUser."""
    return auth[0]


def require_admin(
    user: AppUser = Depends(get_current_user),
) -> AppUser:
    """Dependency asserting caller has ADMIN role."""
    if user.role_id != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Action requires ADMIN role."},
        )
    return user


class PermissionChecker:
    """Callable dependency that validates role possesses the specified permission(s)."""

    def __init__(self, *permission_codes: str):
        self.permission_codes = permission_codes
        self.permission_code = permission_codes[0] if permission_codes else ""

    def __call__(
        self,
        auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
        db: Session = Depends(get_sync_db),
    ) -> tuple[AppUser, Device, LoginSession]:
        user, _, _ = auth
        if not any(has_permission(db, user.role_id, code) for code in self.permission_codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN",
                    "permission_required": self.permission_code,
                    "message": f"Action requires permission '{self.permission_code}'.",
                },
            )
        return auth


def require_permission(*permission_codes: str) -> PermissionChecker:
    """Dependency factory enforcing deny-by-default permission checks."""
    return PermissionChecker(*permission_codes)
