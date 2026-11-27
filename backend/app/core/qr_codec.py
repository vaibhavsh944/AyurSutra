"""Zero-PII QR Codec with Cryptographic Checksum.

PRD Section 6.5 (P0-ID-5) & Section 11:
- The QR payload is UHID, Visit ID and a short checksum only.
- Never a name, age, phone or diagnosis.
- The encoder strictly refuses any field other than UHID, Visit ID and checksum.
- The decoder rejects any payload that fails its checksum or is tampered with.
"""

import hashlib
import hmac
from typing import Any

QR_SECRET_SALT = b"ayursutra_qr_salt_2026_foundation"
QR_HEADER = "AYUR"


def compute_qr_checksum(uhid: str, visit_id: str) -> str:
    """Compute 8-character hex HMAC checksum for UHID and Visit ID."""
    message = f"{uhid}:{visit_id}".encode()
    return hmac.new(QR_SECRET_SALT, message, hashlib.sha256).hexdigest()[:8]


def encode_qr_payload(uhid: str, visit_id: str, **extra_fields: Any) -> str:
    """Encode UHID and Visit ID into a compact QR payload with checksum.

    Enforces P0-ID-5: Zero Personal Identifiable Information (PII) Contract.
    If any extra field (e.g. name, age, phone, diagnosis) is passed, raises ValueError.
    """
    if extra_fields:
        forbidden_keys = list(extra_fields.keys())
        raise ValueError(
            f"Zero-PII Violation: The QR encoder refuses any field other than UHID and Visit ID. "
            f"Forbidden keys attempted: {forbidden_keys}"
        )

    if not uhid or not isinstance(uhid, str):
        raise ValueError("UHID must be a non-empty string.")

    if not visit_id or not isinstance(visit_id, str):
        raise ValueError("Visit ID must be a non-empty string.")

    checksum = compute_qr_checksum(uhid.strip(), visit_id.strip())
    return f"{QR_HEADER}:{uhid.strip()}:{visit_id.strip()}:{checksum}"


def decode_qr_payload(payload: str) -> dict[str, str]:
    """Decode and cryptographically verify QR payload.

    Returns:
        dict with keys 'uhid' and 'visit_id'.

    Raises:
        ValueError if the payload is malformed or the checksum fails.
    """
    if not payload or not isinstance(payload, str):
        raise ValueError("Payload must be a non-empty string.")

    parts = payload.strip().split(":")
    if len(parts) != 4 or parts[0] != QR_HEADER:
        raise ValueError("Invalid QR payload structure or missing header.")

    _, uhid, visit_id, checksum = parts

    expected_checksum = compute_qr_checksum(uhid, visit_id)
    if not hmac.compare_digest(checksum, expected_checksum):
        raise ValueError("QR payload checksum verification failed: corrupted or tampered data.")

    return {
        "uhid": uhid,
        "visit_id": visit_id,
    }
