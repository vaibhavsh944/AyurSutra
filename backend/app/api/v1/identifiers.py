"""Identifier Service and QR Codec API Endpoints.

PRD Section 6.5 (P0-ID-1 to P0-ID-5):
- Single ID service for UHID, Visit ID, Token, Booking Ref, and Bill Numbers.
- QR codec with zero-PII contract (UHID and Visit ID only).
- Every non-public route declares its required permission (deny-by-default).
"""

from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.core.qr_codec import decode_qr_payload, encode_qr_payload
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.id_service import (
    generate_bill_number,
    generate_booking_reference,
    generate_prescription_id,
    generate_token,
    generate_uhid,
    generate_visit_id,
    validate_uhid,
)
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/identifiers", tags=["Identifiers"])


class GenerateUhidRequest(BaseModel):
    prefix: str = Field("AS-", max_length=8)
    is_downtime: bool = Field(False, description="True if reserving offline downtime range")


class GenerateUhidResponse(BaseModel):
    uhid: str
    is_valid: bool
    is_downtime: bool


class ValidateUhidRequest(BaseModel):
    uhid: str
    prefix: str = "AS-"


class GenerateTokenRequest(BaseModel):
    counter_id: str = Field("RECEPTION_1", max_length=32)


class QREncodeRequest(BaseModel):
    uhid: str = Field(..., min_length=5, max_length=32)
    visit_id: str = Field(..., min_length=5, max_length=32)

    model_config = {
        "extra": "forbid",  # P0-ID-5: Zero-PII contract: strictly forbid any extra field
    }


class QRDecodeRequest(BaseModel):
    payload: str = Field(..., min_length=10)


@router.post("/uhid", response_model=GenerateUhidResponse)
def create_uhid(
    payload: GenerateUhidRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:create")),
    db: Session = Depends(get_sync_db),
) -> GenerateUhidResponse:
    """Generate a new unique UHID with Verhoeff check digit (P0-ID-1)."""
    uhid = generate_uhid(session=db, prefix=payload.prefix, is_downtime=payload.is_downtime)
    is_valid = validate_uhid(uhid, expected_prefix=payload.prefix)
    return GenerateUhidResponse(
        uhid=uhid,
        is_valid=is_valid,
        is_downtime=payload.is_downtime,
    )


@router.post("/uhid/validate")
def verify_uhid(
    payload: ValidateUhidRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:search")),
) -> dict[str, Any]:
    """Validate a UHID string and its Verhoeff check digit (P0-ID-1)."""
    valid = validate_uhid(payload.uhid, expected_prefix=payload.prefix)
    return {
        "uhid": payload.uhid,
        "is_valid": valid,
    }


@router.post("/visit-id")
def create_visit_id(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:create")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Generate a daily Visit ID (V-YYMMDD-NNNN)."""
    visit_id = generate_visit_id(session=db)
    return {"visit_id": visit_id}


@router.post("/prescription-id")
def create_prescription_id(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("clinical:prescribe")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Generate a daily Prescription ID (RX-YYMMDD-NNNN)."""
    rx_id = generate_prescription_id(session=db)
    return {"prescription_id": rx_id}


@router.post("/booking-reference")
def create_booking_reference(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:create")),
) -> dict[str, str]:
    """Generate a 6-character random booking reference from unambiguous alphabet."""
    ref = generate_booking_reference()
    return {"booking_reference": ref}


@router.post("/token")
def create_token(
    payload: GenerateTokenRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:create")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Generate next daily integer token for the specified counter."""
    token = generate_token(session=db, counter_id=payload.counter_id)
    return {
        "counter_id": payload.counter_id,
        "token": token,
    }


@router.post("/bill-number")
def create_bill_number(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
    db: Session = Depends(get_sync_db),
) -> dict[str, str]:
    """Generate gap-free financial year bill number (P0-ID-4)."""
    bill_no = generate_bill_number(session=db)
    return {"bill_number": bill_no}


@router.post("/qr/encode")
def encode_qr_endpoint(
    payload: QREncodeRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
) -> dict[str, str]:
    """Encode UHID and Visit ID into a QR payload with checksum (P0-ID-5).

    Strict Zero-PII contract: Refuses any field other than UHID and Visit ID.
    """
    try:
        qr_str = encode_qr_payload(uhid=payload.uhid, visit_id=payload.visit_id)
        return {"payload": qr_str}
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ZERO_PII_VIOLATION", "message": str(err)},
        ) from err


@router.post("/qr/decode")
def decode_qr_endpoint(
    payload: QRDecodeRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("auth:session")),
) -> dict[str, str]:
    """Decode and verify QR payload checksum (P0-ID-5)."""
    try:
        decoded = decode_qr_payload(payload.payload)
        return decoded
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CORRUPTED_OR_TAMPERED_QR", "message": str(err)},
        ) from err
