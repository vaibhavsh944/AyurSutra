"""Authentication and Device Management Service.

PRD Section 6.3 (P0-AUTH-1 to P0-AUTH-9):
- P0-AUTH-1: Account management.
- P0-AUTH-2: Argon2id, 5 failed attempts lock for 10 minutes.
- P0-AUTH-3: In-person PIN reset forces change at next login.
- P0-AUTH-4: Device registration with token hash and status.
- P0-AUTH-5: Idle timeouts: 2 min tablet (120s), 10 min desktop (600s).
- P0-AUTH-6: User and role identification.
- P0-AUTH-7: Disabled device blocks login/sync; 1-click disable with audit log.
- P0-AUTH-8: Automatic end date enforcement.
- P0-AUTH-9: Stolen cookie protection via device token binding.
"""

from datetime import datetime, timedelta, timezone

from backend.app.core.security import (
    generate_secure_token,
    hash_pin,
    hash_token,
    validate_pin_rules,
    verify_pin,
)
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))
LOCKOUT_MINUTES = 10
MAX_FAILED_ATTEMPTS = 5
COOKIE_NAME = "ayursutra_session"


def get_user_by_user_id(session: Session, user_id: str) -> AppUser | None:
    """Find an AppUser by user_id string."""
    return session.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()


def authenticate_device(session: Session, device_id: str, device_token: str) -> Device:
    """Validate device exists, token matches SHA-256 hash, and status is active (P0-AUTH-4, P0-AUTH-7)."""
    if not device_id or not device_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "MISSING_DEVICE_CREDENTIALS",
                "message": "Both X-Device-Id and X-Device-Token headers are required.",
            },
        )

    device = session.get(Device, device_id)
    if device is None or device.token_hash != hash_token(device_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNREGISTERED_DEVICE",
                "message": "Device is not registered or device token is invalid.",
            },
        )

    if device.status == "disabled":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "DEVICE_DISABLED",
                "message": "This device has been disabled and cannot be used.",
            },
        )

    # Update last seen timestamp
    device.last_seen = datetime.now(IST)
    session.flush()
    return device


def login_user(
    session: Session,
    user_id: str,
    pin: str,
    device: Device,
    request_id: str | None = None,
) -> tuple[AppUser, LoginSession, str]:
    """Authenticate user with Argon2id PIN and lockout rules (P0-AUTH-2, P0-AUTH-8)."""
    now = datetime.now(IST)

    user = get_user_by_user_id(session, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Invalid user ID or PIN.",
            },
        )

    # Automatic end date enforcement (P0-AUTH-8)
    if (user.end_date is not None and user.end_date < now.date()) or user.void_reason_code == "END_OF_ROTATION":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_EXPIRED",
                "message": "Account has reached its end date and is no longer valid.",
            },
        )

    if not user.active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_INACTIVE",
                "message": "This account is inactive.",
            },
        )

    # Check active lockout (P0-AUTH-2)
    if user.locked_until is not None:
        if user.locked_until > now:
            remaining_seconds = int((user.locked_until - now).total_seconds())
            remaining_minutes = max(
                1, remaining_seconds // 60 + (1 if remaining_seconds % 60 else 0)
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ACCOUNT_LOCKED",
                    "remaining_minutes": remaining_minutes,
                    "message": f"Account locked due to 5 wrong tries. Try again in {remaining_minutes} minute(s).",
                },
            )
        else:
            # Lockout expired
            user.locked_until = None
            user.failed_count = 0

    # Verify PIN
    if not verify_pin(pin, user.pin_hash):
        user.failed_count += 1
        sync_log_event(
            session=session,
            entity_type="user",
            entity_id=user.user_id,
            action="failed_login",
            user_id=user.user_id,
            device_id=device.id,
            new_value={"failed_count": user.failed_count},
            request_id=request_id,
        )

        if user.failed_count >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            sync_log_event(
                session=session,
                entity_type="user",
                entity_id=user.user_id,
                action="lock",
                user_id=user.user_id,
                device_id=device.id,
                new_value={
                    "locked_until": user.locked_until.isoformat(),
                    "reason": "5_failed_attempts",
                },
                request_id=request_id,
            )
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ACCOUNT_LOCKED",
                    "remaining_minutes": LOCKOUT_MINUTES,
                    "message": f"Account locked for {LOCKOUT_MINUTES} minutes due to 5 consecutive wrong tries.",
                },
            )

        session.commit()
        remaining_attempts = MAX_FAILED_ATTEMPTS - user.failed_count
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "remaining_attempts": remaining_attempts,
                "message": f"Invalid PIN. {remaining_attempts} attempt(s) remaining before 10-minute lockout.",
            },
        )

    # Successful login: reset failed counters
    user.failed_count = 0
    user.locked_until = None

    # Generate session token and determine idle timeout (P0-AUTH-5)
    raw_session_token = generate_secure_token(32)
    session_token_hash = hash_token(raw_session_token)

    idle_timeout = 120 if device.type == "tablet" else 600

    login_session = LoginSession(
        user_id=user.user_id,
        device_id=device.id,
        session_token_hash=session_token_hash,
        started=now,
        last_activity=now,
        idle_timeout_seconds=idle_timeout,
    )
    session.add(login_session)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="session",
        entity_id=str(login_session.id),
        action="login",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"idle_timeout_seconds": idle_timeout, "device_type": device.type},
        request_id=request_id,
    )

    session.commit()
    return user, login_session, raw_session_token


def validate_session_and_device(
    session: Session,
    session_token: str,
    device_id: str,
    device_token: str,
) -> tuple[AppUser, Device, LoginSession]:
    """Validate session token, check idle timeout, and verify device token binding (P0-AUTH-9, P0-AUTH-5)."""
    now = datetime.now(IST)

    # 1. Device authentication
    device = authenticate_device(session, device_id, device_token)

    # 2. Session lookup
    token_hash = hash_token(session_token)
    stmt = select(LoginSession).where(
        LoginSession.session_token_hash == token_hash,
        LoginSession.ended.is_(None),
    )
    login_session = session.scalars(stmt).first()
    if login_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_SESSION",
                "message": "Session is expired or invalid.",
            },
        )

    # 3. Stolen cookie check (P0-AUTH-9): session must match the device token header
    if login_session.device_id != device.id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "STOLEN_COOKIE_OR_UNREGISTERED_DEVICE",
                "message": "Session is bound to another registered device token.",
            },
        )

    # 4. Idle timeout check (P0-AUTH-5)
    idle_seconds = (now - login_session.last_activity).total_seconds()
    if idle_seconds > login_session.idle_timeout_seconds:
        login_session.ended = now
        login_session.reason = "idle_timeout"
        sync_log_event(
            session=session,
            entity_type="session",
            entity_id=str(login_session.id),
            action="logout",
            user_id=login_session.user_id,
            device_id=device.id,
            reason_code="IDLE_TIMEOUT",
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "SESSION_EXPIRED_IDLE",
                "message": f"Session timed out after {login_session.idle_timeout_seconds // 60} minutes of inactivity.",
            },
        )

    # 5. User active & end date check (P0-AUTH-8)
    user = get_user_by_user_id(session, login_session.user_id)
    if user is None or not user.active:
        login_session.ended = now
        login_session.reason = "user_inactive"
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_INACTIVE", "message": "Account is inactive."},
        )

    if user.end_date is not None and user.end_date < now.date():
        login_session.ended = now
        login_session.reason = "account_expired"
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_EXPIRED", "message": "Account end date has passed."},
        )

    # Advance last_activity timestamp
    login_session.last_activity = now
    session.commit()

    return user, device, login_session


def logout_user(
    session: Session,
    login_session: LoginSession,
    reason: str = "manual",
) -> None:
    """End a login session and record audit event."""
    now = datetime.now(IST)
    login_session.ended = now
    login_session.reason = reason
    sync_log_event(
        session=session,
        entity_type="session",
        entity_id=str(login_session.id),
        action="logout",
        user_id=login_session.user_id,
        device_id=login_session.device_id,
        reason_code=reason,
    )
    session.commit()


def reset_user_pin(
    session: Session,
    user_id: str,
    temporary_pin: str,
    admin_user_id: str,
    admin_device_id: str,
) -> AppUser:
    """Admin resets user PIN in person, forcing new PIN at next login (P0-AUTH-3)."""
    valid, err = validate_pin_rules(temporary_pin)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PIN_LENGTH", "message": err},
        )

    user = get_user_by_user_id(session, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": f"User {user_id} not found."},
        )

    user.pin_hash = hash_pin(temporary_pin)
    user.must_change_pin = True
    user.failed_count = 0
    user.locked_until = None

    sync_log_event(
        session=session,
        entity_type="user",
        entity_id=user.user_id,
        action="pin_reset",
        user_id=admin_user_id,
        device_id=admin_device_id,
        new_value={"must_change_pin": True, "reset_by": admin_user_id},
    )
    session.commit()
    return user


def change_user_pin(
    session: Session,
    user: AppUser,
    new_pin: str,
    device_id: str,
) -> None:
    """Change user PIN and clear must_change_pin flag (P0-AUTH-3)."""
    valid, err = validate_pin_rules(new_pin)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PIN_LENGTH", "message": err},
        )

    user.pin_hash = hash_pin(new_pin)
    user.must_change_pin = False

    sync_log_event(
        session=session,
        entity_type="user",
        entity_id=user.user_id,
        action="change_pin",
        user_id=user.user_id,
        device_id=device_id,
        new_value={"must_change_pin": False},
    )
    session.commit()


def disable_device(
    session: Session,
    device_id: str,
    admin_user_id: str,
    admin_device_id: str,
) -> Device:
    """Disable a device in one click and revoke its active sessions (P0-AUTH-7)."""
    now = datetime.now(IST)
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DEVICE_NOT_FOUND", "message": f"Device {device_id} not found."},
        )

    device.status = "disabled"

    # Terminate all active sessions on this device immediately
    stmt = (
        update(LoginSession)
        .where(
            LoginSession.device_id == device_id,
            LoginSession.ended.is_(None),
        )
        .values(ended=now, reason="disabled_device")
    )
    session.execute(stmt)

    sync_log_event(
        session=session,
        entity_type="device",
        entity_id=device_id,
        action="disable_device",
        user_id=admin_user_id,
        device_id=admin_device_id,
        new_value={"status": "disabled"},
    )
    session.commit()
    return device


def register_device(
    session: Session,
    device_id: str,
    name: str,
    device_type: str,
    location: str,
    admin_user_id: str,
    admin_device_id: str,
) -> tuple[Device, str]:
    """Register a new device by ADMIN and generate its secret token (P0-AUTH-4)."""
    existing = session.get(Device, device_id)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DEVICE_EXISTS",
                "message": f"Device with ID {device_id} already exists.",
            },
        )

    raw_token = generate_secure_token(32)
    token_h = hash_token(raw_token)

    device = Device(
        id=device_id,
        name=name,
        type=device_type,
        location=location,
        status="active",
        token_hash=token_h,
        created_by=admin_user_id,
        created_device=admin_device_id,
    )
    session.add(device)
    session.flush()

    sync_log_event(
        session=session,
        entity_type="device",
        entity_id=device_id,
        action="create",
        user_id=admin_user_id,
        device_id=admin_device_id,
        new_value={"name": name, "type": device_type, "location": location},
    )
    session.commit()
    return device, raw_token
