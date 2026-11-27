"""Security Utilities: Argon2id Hashing, Token Generation, and Verification.

PRD Section 6.3:
- P0-AUTH-2: PIN or password rules: at least 6 characters, hashed with Argon2id.
- P0-AUTH-4 & P0-AUTH-9: Cryptographically secure tokens for devices and sessions.
"""

import hashlib
import secrets

import argon2
from argon2.exceptions import VerifyMismatchError

# Initialize Argon2id password hasher (Type.ID: Argon2id)
_ph = argon2.PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    type=argon2.Type.ID,
)

MIN_PIN_LENGTH = 6
MIN_STAFF_PASSWORD_LENGTH = 8
MIN_ADMIN_PASSWORD_LENGTH = 10


def validate_pin_rules(pin: str) -> tuple[bool, str | None]:
    """Validate PIN or password meets the minimum requirements (P0-AUTH-2)."""
    if not pin or len(pin) < MIN_PIN_LENGTH:
        return False, f"PIN or password must be at least {MIN_PIN_LENGTH} characters."
    return True, None


def validate_password_strength(
    password: str,
    role_id: str = "STAFF",
    is_tablet_pin: bool = False,
) -> tuple[bool, str | None]:
    """Validate password according to PRD Section 1 & Section 5 rules.

    - Master Administrator: 10+ characters with mixed case, digit, and symbol.
    - Desktop staff: 8+ characters.
    - Room tablet PIN: 6+ characters.
    """
    if not password:
        return False, "Password cannot be empty."

    if role_id == "ADMIN":
        if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
            return (
                False,
                f"Administrator password must be at least {MIN_ADMIN_PASSWORD_LENGTH} characters long.",
            )
        has_upper = any(c.isupper() for c in password)
        has_lower = any(c.islower() for c in password)
        has_digit = any(c.isdigit() for c in password)
        has_symbol = any(not c.isalnum() for c in password)
        if not (has_upper and has_lower and has_digit and has_symbol):
            return (
                False,
                "Administrator password must contain uppercase, lowercase, digit, and a special symbol.",
            )
        return True, None

    if is_tablet_pin or role_id == "THERAPIST":
        if len(password) < MIN_PIN_LENGTH:
            return False, f"Tablet PIN must be at least {MIN_PIN_LENGTH} characters."
        return True, None

    # Standard desktop staff
    if len(password) < MIN_STAFF_PASSWORD_LENGTH:
        return (
            False,
            f"Staff password must be at least {MIN_STAFF_PASSWORD_LENGTH} characters.",
        )
    return True, None


def hash_pin(pin: str) -> str:
    """Hash PIN or password using Argon2id."""
    valid, err = validate_pin_rules(pin)
    if not valid:
        raise ValueError(err)
    return _ph.hash(pin)


def verify_pin(pin: str, pin_hash: str) -> bool:
    """Verify PIN against stored Argon2id hash."""
    try:
        return _ph.verify(pin_hash, pin)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Compute SHA-256 hex digest of a token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
