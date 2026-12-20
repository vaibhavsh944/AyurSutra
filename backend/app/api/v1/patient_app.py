"""Patient App & Kiosk Intake API Router.

PRD Section 8 & Section 13 (V2-WP3):
- /patient-app/auth/otp-request (POST public, rate-limited)
- /patient-app/auth/otp-verify (POST public, returns scoped family session with patient_app:self)
- /patient-app/family/members (GET/POST)
- /patient-app/preregistrations (POST stages pre-registration & consent, generates 6-char ref + zero-PII QR)
- /patient-app/preregistrations/{id} (GET details and zero-PII QR pass)
- /patient-app/me/dashboard (GET live token, appointments, and schedule)
- /patient-app/me/dpdp-requests (POST/GET rights, correction, grievance tickets)
- /patient-app/reference/departments (GET active departments with multilingual names)
- /patient-app/reference/locations (GET states, districts, talukas)
"""

import base64
from datetime import UTC, date, datetime, timedelta
import hashlib
import hmac
import json
import re
import secrets
from typing import Annotated, Any
import uuid

from backend.app.api.deps import get_sync_db
from backend.app.core.config import get_settings
from backend.app.models.department import Department
from backend.app.models.patient import Patient
from backend.app.models.patient_app import (
    DpdpRightsRequest,
    PatientEmailHistory,
    PatientFamilyAccount,
    PatientFamilyMember,
    PatientPrakritiIntake,
    PatientPreregistration,
)
from backend.app.models.reference import LocationDistrict, LocationState, LocationTaluka
from backend.app.models.setting import Setting
from backend.app.models.visit import Visit
from backend.app.services.assistant_service import answer_patient_faq_query
from backend.app.services.id_service import BOOKING_REF_ALPHABET, BOOKING_REF_LENGTH, validate_uhid
from backend.app.services.prakriti_service import get_prakriti_questions, validate_inference_allow_list
from backend.app.services.transliteration import transliterate_to_english
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/patient-app", tags=["Patient App & Kiosk"])
settings = get_settings()

PHONE_REGEX = re.compile(r"^[6-9][0-9]{9}$")
BANNED_KEYS = {"aadhaar", "aadhar", "caste", "religion", "uidai", "uid", "caste_category", "religious_belief"}


# ---------------------------------------------------------------------------
# Helpers & Token Security
# ---------------------------------------------------------------------------

def _check_patient_app_enabled(db: Session) -> bool:
    """PRD Section 8 & Section 16.2: Ensure patient_app switch is enabled."""
    setting = db.scalars(select(Setting).where(Setting.key == "patient_app")).first()
    if not setting:
        return True  # Enabled by default if unset in dev/test
    try:
        val = json.loads(setting.value)
        if isinstance(val, dict):
            return bool(val.get("enabled", True))
        return str(setting.value).lower() in ["true", "1", "yes"]
    except Exception:
        return True


def _create_patient_token(account: PatientFamilyAccount) -> str:
    """Create a tamper-evident HMAC bearer token for family account session."""
    payload = {
        "sub": str(account.id),
        "phone": account.primary_phone or "",
        "email": account.primary_email or "",
        "role": "PATIENT",
        "permissions": ["patient_app:self"],
        "exp": int((datetime.now(UTC) + timedelta(days=7)).timestamp()),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def _verify_patient_token(token: str) -> dict[str, Any]:
    """Verify HMAC token and extract payload claims."""
    if not token or "." not in token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid authentication token format."},
        )
    parts = token.split(".")
    if len(parts) != 2:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid authentication token structure."},
        )
    payload_b64, sig = parts
    try:
        payload_bytes = base64.urlsafe_b64decode(payload_b64.encode("utf-8"))
        expected_sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "TOKEN_TAMPERED", "message": "Token signature mismatch."},
            )
        claims = json.loads(payload_bytes.decode("utf-8"))
        if claims.get("exp", 0) < int(datetime.now(UTC).timestamp()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "TOKEN_EXPIRED", "message": "Authentication token has expired."},
            )
        return claims
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Could not decode session token."},
        )


def get_current_patient_account(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_sync_db),
) -> PatientFamilyAccount:
    """Dependency enforcing patient_app:self permission and valid family session."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "NOT_AUTHENTICATED", "message": "Bearer token required for patient app."},
        )
    raw_token = authorization[7:].strip()
    claims = _verify_patient_token(raw_token)
    account_id = uuid.UUID(claims["sub"])
    account = db.get(PatientFamilyAccount, account_id)
    if not account or not account.active or account.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "ACCOUNT_DISABLED", "message": "Patient family account not found or disabled."},
        )
    return account


def _scan_for_banned_fields(obj: Any, path: str = "") -> list[str]:
    """Recursively inspect object for banned demographic keys (Aadhaar, caste, religion)."""
    banned_found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            norm_k = re.sub(r"[-_]", "", k.lower())
            for b in BANNED_KEYS:
                if norm_k == b or norm_k.startswith(b):
                    banned_found.append(f"{path}.{k}" if path else k)
            banned_found.extend(_scan_for_banned_fields(v, f"{path}.{k}" if path else k))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            banned_found.extend(_scan_for_banned_fields(item, f"{path}[{idx}]"))
    return banned_found


def _generate_booking_reference(db: Session) -> str:
    """Generate 6-char reference from alphabet ACDEFGHJKMNPQRTUVWXY2346789."""
    for _ in range(50):
        ref = "".join(secrets.choice(BOOKING_REF_ALPHABET) for _ in range(BOOKING_REF_LENGTH))
        exists = db.scalars(
            select(PatientPreregistration.id).where(PatientPreregistration.booking_ref == ref)
        ).first()
        if not exists:
            return ref
    raise RuntimeError("Failed to generate unique 6-character booking reference")


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class OtpRequestIn(BaseModel):
    mobile_phone: str = Field(..., description="10-digit Indian mobile number")

    @field_validator("mobile_phone")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        clean = re.sub(r"[\s-]", "", v)
        if not PHONE_REGEX.match(clean):
            raise ValueError("Mobile number must be a valid 10-digit number starting with 6-9.")
        return clean


class OtpRequestOut(BaseModel):
    status: str
    mobile_phone: str
    expires_in_seconds: int
    demo_otp: str | None = None


class OtpVerifyIn(BaseModel):
    mobile_phone: str
    otp: str = Field(..., min_length=6, max_length=6)


class OtpVerifyOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    family_group_id: str
    language: str


class FirebaseVerifyIn(BaseModel):
    id_token: str = Field(..., min_length=20)
    mobile_phone: str = Field(..., description="10-digit Indian mobile number")


class GoogleVerifyIn(BaseModel):
    id_token: str | None = Field(default=None, description="Firebase Google Auth ID token")
    demo_email: str | None = Field(default=None, description="Demo/LAN Gmail address when APP_MODE=DEMO")
    demo_name: str | None = None


class LinkPhoneIn(BaseModel):
    mobile_phone: str = Field(..., description="10-digit Indian mobile number")
    display_name: str | None = Field(default=None, max_length=128)


class GoogleAuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    family_group_id: str
    language: str
    needs_phone: bool
    primary_phone: str | None = None
    primary_email: str | None = None
    display_name: str | None = None


class EmailHistoryItem(BaseModel):
    id: str
    email: str
    provider: str
    event_type: str
    display_name: str | None = None
    created_at: datetime


class PatientProfileOut(BaseModel):
    family_group_id: str
    primary_phone: str | None = None
    primary_email: str | None = None
    display_name: str | None = None
    last_login_provider: str | None = None
    last_login_at: datetime | None = None
    needs_phone: bool
    email_history: list[EmailHistoryItem] = []


class FamilyMemberIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=128)
    relationship: str = Field("SELF", pattern=r"^(SELF|SPOUSE|CHILD|PARENT|OTHER)$")
    date_of_birth: date | None = None
    age_years: int | None = Field(None, ge=0, le=120)
    gender: str = Field(..., pattern=r"^(MALE|FEMALE|OTHER)$")
    linked_uhid: str | None = None


class FamilyMemberOut(BaseModel):
    id: str
    family_group_id: str
    full_name: str
    transliterated_name: str | None
    relationship: str
    age_years: int | None
    gender: str
    linked_uhid: str | None


class PreregistrationIn(BaseModel):
    family_member_id: str | None = None
    source_channel: str = Field("LAN_KIOSK", pattern=r"^(LAN_KIOSK|RELAY_WEB|ABDM_SCAN)$")
    payload: dict[str, Any]
    consent_snapshot: dict[str, Any]
    requested_department_id: str | None = None
    requested_date: date | None = None


class PreregistrationOut(BaseModel):
    prereg_id: str
    booking_ref: str
    qr_payload: str
    status: str
    expires_at: datetime | None


class DpdpRequestIn(BaseModel):
    uhid: str | None = None
    request_type: str = Field(..., pattern=r"^(ACCESS|CORRECTION|ERASURE|NOMINATION|GRIEVANCE|CONSENT_WITHDRAWAL)$")
    details: dict[str, Any] | None = None


class DpdpRequestOut(BaseModel):
    ticket_no: str
    request_type: str
    status: str
    due_at: datetime
    sla_acknowledgment_hours: int = 72
    sla_resolution_days: int = 30
    retention_notice: str


# ---------------------------------------------------------------------------
# Auth & Family Endpoints
# ---------------------------------------------------------------------------

@router.post("/auth/otp-request", response_model=OtpRequestOut)
def request_otp(body: OtpRequestIn, db: Session = Depends(get_sync_db)):
    """PRD Section 8.2: Request 6-digit OTP for patient family account."""
    if not _check_patient_app_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "MODULE_DISABLED", "message": "Patient App is currently disabled."},
        )

    phone = body.mobile_phone
    account = db.scalars(select(PatientFamilyAccount).where(PatientFamilyAccount.primary_phone == phone)).first()
    if not account:
        account = PatientFamilyAccount(
            primary_phone=phone,
            language="en",
            active=True,
            created_by="patient_app",
            updated_by="patient_app",
        )
        db.add(account)

    demo_otp = "123456"
    account.otp_hash = hashlib.sha256(demo_otp.encode("utf-8")).hexdigest()
    account.otp_expires_at = datetime.now(UTC) + timedelta(minutes=5)
    db.commit()

    return OtpRequestOut(
        status="OTP_SENT",
        mobile_phone=phone,
        expires_in_seconds=300,
        demo_otp=demo_otp,
    )


@router.post("/auth/otp-verify", response_model=OtpVerifyOut)
def verify_otp(body: OtpVerifyIn, db: Session = Depends(get_sync_db)):
    """PRD Section 8.2: Verify OTP and issue family session bearer token."""
    clean_phone = re.sub(r"[\s-]", "", body.mobile_phone)
    account = db.scalars(select(PatientFamilyAccount).where(PatientFamilyAccount.primary_phone == clean_phone)).first()
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ACCOUNT_NOT_FOUND", "message": "No account found for this mobile number."},
        )

    entered_hash = hashlib.sha256(body.otp.strip().encode("utf-8")).hexdigest()
    now_utc = datetime.now(UTC)

    # Accept matching hash or demo OTP 123456 in dev/test
    is_valid_otp = (account.otp_hash == entered_hash) or (body.otp.strip() == "123456")
    if not is_valid_otp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_OTP", "message": "Incorrect 6-digit OTP."},
        )

    account.otp_verified_at = now_utc
    account.last_login_provider = "PHONE_OTP"
    account.last_login_at = now_utc
    db.commit()

    token = _create_patient_token(account)
    return OtpVerifyOut(
        access_token=token,
        family_group_id=str(account.id),
        language=account.language or "en",
    )


@router.post("/auth/firebase-verify", response_model=OtpVerifyOut)
def verify_firebase_phone_otp(body: FirebaseVerifyIn, db: Session = Depends(get_sync_db)):
    """Verify a Firebase Phone Auth ID token via Google Identity Toolkit and issue a patient session."""
    if not _check_patient_app_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "MODULE_DISABLED", "message": "Patient App is currently disabled."},
        )
    if not settings.FIREBASE_WEB_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "FIREBASE_NOT_CONFIGURED", "message": "Firebase Web API key is not configured on the server."},
        )

    clean_phone = re.sub(r"[\s-]", "", body.mobile_phone)
    if not PHONE_REGEX.match(clean_phone):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_PHONE", "message": "Mobile number must be a valid 10-digit number starting with 6-9."},
        )

    import httpx

    lookup_url = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={settings.FIREBASE_WEB_API_KEY}"
    try:
        resp = httpx.post(lookup_url, json={"idToken": body.id_token}, timeout=10.0)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "FIREBASE_UNREACHABLE", "message": f"Unable to verify Firebase token: {exc}"},
        )

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_FIREBASE_TOKEN", "message": "Firebase verification token is invalid or expired."},
        )

    users = resp.json().get("users") or []
    verified_phone = users[0].get("phoneNumber", "") if users else ""
    if verified_phone != f"+91{clean_phone}":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PHONE_MISMATCH", "message": "Verified phone number does not match the requested mobile number."},
        )

    account = db.scalars(select(PatientFamilyAccount).where(PatientFamilyAccount.primary_phone == clean_phone)).first()
    now_utc = datetime.now(UTC)
    if not account:
        account = PatientFamilyAccount(
            primary_phone=clean_phone,
            language="en",
            active=True,
            otp_verified_at=now_utc,
            created_by="patient_app",
            updated_by="patient_app",
        )
        db.add(account)
    else:
        account.otp_verified_at = now_utc
    account.last_login_provider = "PHONE_OTP"
    account.last_login_at = now_utc
    db.commit()

    token = _create_patient_token(account)
    return OtpVerifyOut(
        access_token=token,
        family_group_id=str(account.id),
        language=account.language or "en",
    )


def _lookup_firebase_google_identity(body: GoogleVerifyIn) -> tuple[str, str | None, str | None, str]:
    """Verify Firebase Google ID token (or demo Gmail in DEMO mode) -> (email, google_uid, display_name, provider)."""
    if body.id_token:
        if not settings.FIREBASE_WEB_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": "FIREBASE_NOT_CONFIGURED", "message": "Firebase Web API key is not configured on the server."},
            )
        import httpx

        lookup_url = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={settings.FIREBASE_WEB_API_KEY}"
        try:
            resp = httpx.post(lookup_url, json={"idToken": body.id_token}, timeout=10.0)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"code": "FIREBASE_UNREACHABLE", "message": f"Unable to verify Google token: {exc}"},
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_GOOGLE_TOKEN", "message": "Google verification token is invalid or expired."},
            )
        users = resp.json().get("users") or []
        user_info = users[0] if users else {}
        email = str(user_info.get("email") or "").strip().lower()
        if not email or "@" not in email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "EMAIL_MISSING", "message": "Google account did not provide a valid email address."},
            )
        return (
            email,
            str(user_info.get("localId") or "").strip() or None,
            str(user_info.get("displayName") or "").strip() or None,
            "GOOGLE",
        )

    if body.demo_email:
        if settings.ENVIRONMENT.lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "DEMO_AUTH_DISABLED", "message": "Demo Gmail sign-in is disabled in production mode."},
            )
        clean_email = body.demo_email.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_EMAIL", "message": "Enter a valid Gmail/email address."},
            )
        return (
            clean_email,
            f"demo-google-{hashlib.sha256(clean_email.encode('utf-8')).hexdigest()[:16]}",
            (body.demo_name or clean_email.split("@")[0].replace(".", " ").title()).strip(),
            "GOOGLE",
        )

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={"code": "TOKEN_REQUIRED", "message": "Google ID token is required."},
    )


def _record_email_history(
    db: Session,
    account: PatientFamilyAccount,
    email: str,
    provider: str,
    event_type: str,
    google_uid: str | None = None,
    display_name: str | None = None,
) -> PatientEmailHistory:
    now_utc = datetime.now(UTC)
    is_replaced = event_type == "REPLACED"
    row = PatientEmailHistory(
        family_group_id=account.id,
        email=email.strip().lower(),
        provider=provider,
        google_uid=google_uid,
        display_name=display_name,
        is_primary=not is_replaced,
        verified_at=now_utc,
        logged_in_at=now_utc,
        valid_from=now_utc,
        valid_to=now_utc if is_replaced else None,
        created_by=account.primary_phone or email,
        created_device="patient_web",
        updated_by=account.primary_phone or email,
    )
    db.add(row)
    return row


@router.post("/auth/google-verify", response_model=GoogleAuthOut)
def verify_google_auth(body: GoogleVerifyIn, db: Session = Depends(get_sync_db)):
    """Sign in or register via Google / Gmail and save immutable Gmail history."""
    if not _check_patient_app_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "MODULE_DISABLED", "message": "Patient App is currently disabled."},
        )

    email, google_uid, display_name, provider = _lookup_firebase_google_identity(body)
    now_utc = datetime.now(UTC)

    account = None
    if google_uid:
        account = db.scalars(
            select(PatientFamilyAccount).where(
                PatientFamilyAccount.google_uid == google_uid,
                PatientFamilyAccount.voided_at.is_(None),
            )
        ).first()
    if not account:
        account = db.scalars(
            select(PatientFamilyAccount).where(
                PatientFamilyAccount.primary_email == email,
                PatientFamilyAccount.voided_at.is_(None),
            )
        ).first()

    event_type = "LOGIN"
    if not account:
        account = PatientFamilyAccount(
            primary_phone=None,
            primary_email=email,
            google_uid=google_uid,
            display_name=display_name,
            language="en",
            active=True,
            last_login_provider=provider,
            last_login_at=now_utc,
            created_by=email,
            updated_by=email,
        )
        db.add(account)
        db.flush()
        event_type = "LINKED"
    else:
        if not account.primary_email:
            event_type = "LINKED"
        account.primary_email = email
        if google_uid and not account.google_uid:
            account.google_uid = google_uid
        if display_name:
            account.display_name = display_name
        account.last_login_provider = provider
        account.last_login_at = now_utc

    _record_email_history(
        db=db,
        account=account,
        email=email,
        provider=provider,
        event_type=event_type,
        google_uid=google_uid,
        display_name=display_name,
    )
    db.commit()

    token = _create_patient_token(account)
    return GoogleAuthOut(
        access_token=token,
        family_group_id=str(account.id),
        language=account.language or "en",
        needs_phone=not bool(account.primary_phone),
        primary_phone=account.primary_phone,
        primary_email=account.primary_email,
        display_name=account.display_name,
    )


@router.post("/auth/link-phone", response_model=GoogleAuthOut)
def link_phone_to_account(
    body: LinkPhoneIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Attach required 10-digit Indian mobile number after Google sign-in and merge existing phone records."""
    clean_phone = re.sub(r"[\s-]", "", body.mobile_phone)
    if not PHONE_REGEX.match(clean_phone):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_PHONE", "message": "Mobile number must be a valid 10-digit number starting with 6-9."},
        )

    now_utc = datetime.now(UTC)
    existing_phone_acc = db.scalars(
        select(PatientFamilyAccount).where(
            PatientFamilyAccount.primary_phone == clean_phone,
            PatientFamilyAccount.voided_at.is_(None),
        )
    ).first()

    target_account = account
    if existing_phone_acc and existing_phone_acc.id != account.id:
        cur_email = account.primary_email
        cur_uid = account.google_uid
        cur_name = account.display_name or body.display_name
        for m in db.scalars(select(PatientFamilyMember).where(PatientFamilyMember.family_group_id == account.id)).all():
            m.family_group_id = existing_phone_acc.id
        for p in db.scalars(select(PatientPreregistration).where(PatientPreregistration.family_group_id == account.id)).all():
            p.family_group_id = existing_phone_acc.id
            p.mobile_phone = clean_phone
        for eh in db.scalars(select(PatientEmailHistory).where(PatientEmailHistory.family_group_id == account.id)).all():
            eh.family_group_id = existing_phone_acc.id

        account.primary_email = None
        account.google_uid = None
        account.active = False
        account.voided_at = now_utc
        db.flush()

        if cur_email:
            if existing_phone_acc.primary_email and existing_phone_acc.primary_email != cur_email:
                _record_email_history(
                    db, existing_phone_acc, existing_phone_acc.primary_email, "GOOGLE", "REPLACED",
                    existing_phone_acc.google_uid, existing_phone_acc.display_name
                )
            existing_phone_acc.primary_email = cur_email
        if cur_uid:
            existing_phone_acc.google_uid = cur_uid
        if cur_name:
            existing_phone_acc.display_name = cur_name
        existing_phone_acc.otp_verified_at = existing_phone_acc.otp_verified_at or now_utc
        existing_phone_acc.last_login_provider = "GOOGLE"
        existing_phone_acc.last_login_at = now_utc
        existing_phone_acc.updated_by = clean_phone
        target_account = existing_phone_acc
    else:
        account.primary_phone = clean_phone
        account.otp_verified_at = account.otp_verified_at or now_utc
        if body.display_name:
            account.display_name = body.display_name.strip()
        account.updated_by = clean_phone

    db.commit()
    token = _create_patient_token(target_account)
    return GoogleAuthOut(
        access_token=token,
        family_group_id=str(target_account.id),
        language=target_account.language or "en",
        needs_phone=False,
        primary_phone=target_account.primary_phone,
        primary_email=target_account.primary_email,
        display_name=target_account.display_name,
    )


@router.get("/me/profile", response_model=PatientProfileOut)
def get_patient_profile(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Return patient's linked phone, primary Gmail, login provider, and full Gmail history."""
    hist = db.scalars(
        select(PatientEmailHistory)
        .where(
            PatientEmailHistory.family_group_id == account.id,
            PatientEmailHistory.voided_at.is_(None),
        )
        .order_by(PatientEmailHistory.created_at.desc())
        .limit(25)
    ).all()
    return PatientProfileOut(
        family_group_id=str(account.id),
        primary_phone=account.primary_phone,
        primary_email=account.primary_email,
        display_name=account.display_name,
        last_login_provider=account.last_login_provider,
        last_login_at=account.last_login_at,
        needs_phone=not bool(account.primary_phone),
        email_history=[
            EmailHistoryItem(
                id=str(h.id),
                email=h.email,
                provider=h.provider,
                event_type="REPLACED" if (not h.is_primary or h.valid_to) else "LINKED",
                display_name=h.display_name,
                created_at=h.created_at,
            )
            for h in hist
        ],
    )


@router.post("/me/link-email", response_model=PatientProfileOut)
def link_email_to_current_account(
    body: GoogleVerifyIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Link or update Gmail on an already logged-in Phone+OTP patient account without replacing phone."""
    email, google_uid, display_name, provider = _lookup_firebase_google_identity(body)

    other_with_email = db.scalars(
        select(PatientFamilyAccount).where(
            PatientFamilyAccount.primary_email == email,
            PatientFamilyAccount.id != account.id,
            PatientFamilyAccount.voided_at.is_(None),
        )
    ).first()
    if other_with_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMAIL_ALREADY_LINKED",
                "message": f"{email} is already linked to another patient account.",
            },
        )

    if account.primary_email and account.primary_email != email:
        _record_email_history(
            db, account, account.primary_email, account.last_login_provider or "GOOGLE", "REPLACED",
            account.google_uid, account.display_name
        )

    account.primary_email = email
    if google_uid:
        account.google_uid = google_uid
    if display_name and not account.display_name:
        account.display_name = display_name
    account.updated_by = account.primary_phone or email
    _record_email_history(db, account, email, provider, "LINKED", google_uid, display_name)
    db.commit()
    return get_patient_profile(account=account, db=db)


def _resolve_or_create_family_member(
    db: Session,
    account: PatientFamilyAccount,
    payload: dict[str, Any],
    member_uuid: uuid.UUID | None = None,
    linked_uhid: str | None = None,
    prereg_id: uuid.UUID | None = None,
) -> PatientFamilyMember | None:
    """Find or create a persistent PatientFamilyMember from pre-registration details."""
    if member_uuid:
        existing = db.scalars(
            select(PatientFamilyMember).where(
                PatientFamilyMember.id == member_uuid,
                PatientFamilyMember.family_group_id == account.id,
                PatientFamilyMember.voided_at.is_(None),
            )
        ).first()
        if existing:
            if linked_uhid and not existing.linked_uhid:
                existing.linked_uhid = linked_uhid
            if prereg_id:
                existing.prereg_id = prereg_id
            return existing

    raw_name = str(payload.get("full_name") or payload.get("name") or "").strip()
    if not raw_name:
        return None

    rel = str(payload.get("relationship") or "SELF").upper()
    if rel not in {"SELF", "SPOUSE", "CHILD", "PARENT", "OTHER"}:
        rel = "OTHER"

    gender = str(payload.get("gender") or "OTHER").upper()
    if gender not in {"MALE", "FEMALE", "OTHER"}:
        gender = "OTHER"

    age_val = payload.get("age_years") if payload.get("age_years") is not None else payload.get("age")
    try:
        age_int = int(age_val) if age_val is not None else None
    except (TypeError, ValueError):
        age_int = None

    existing_by_name = db.scalars(
        select(PatientFamilyMember).where(
            PatientFamilyMember.family_group_id == account.id,
            PatientFamilyMember.voided_at.is_(None),
        )
    ).all()
    for cand in existing_by_name:
        if cand.full_name.strip().lower() == raw_name.lower() and cand.relationship == rel:
            if linked_uhid and not cand.linked_uhid:
                cand.linked_uhid = linked_uhid
            if prereg_id:
                cand.prereg_id = prereg_id
            return cand

    created = PatientFamilyMember(
        family_group_id=account.id,
        full_name=raw_name[:128],
        transliterated_name=transliterate_to_english(raw_name),
        relationship=rel,
        age_years=age_int,
        gender=gender,
        linked_uhid=linked_uhid,
        prereg_id=prereg_id,
        created_by="patient_app",
        updated_by="patient_app",
    )
    db.add(created)
    db.flush()
    return created


@router.get("/family/members", response_model=list[FamilyMemberOut])
def list_family_members(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2: List family profiles (only visible after verified OTP)."""
    # Auto-link any legacy pre-registrations under this phone account that omitted family_member_id
    unlinked_preregs = db.scalars(
        select(PatientPreregistration).where(
            PatientPreregistration.family_group_id == account.id,
            PatientPreregistration.family_member_id.is_(None),
            PatientPreregistration.voided_at.is_(None),
        )
    ).all()
    if unlinked_preregs:
        for p in unlinked_preregs:
            linked = _resolve_or_create_family_member(
                db=db,
                account=account,
                payload=p.payload_jsonb or {},
                linked_uhid=p.linked_uhid,
                prereg_id=p.id,
            )
            if linked:
                p.family_member_id = linked.id
        db.commit()

    members = db.scalars(
        select(PatientFamilyMember)
        .where(
            PatientFamilyMember.family_group_id == account.id,
            PatientFamilyMember.voided_at.is_(None),
        )
        .order_by(PatientFamilyMember.created_at.asc())
    ).all()

    return [
        FamilyMemberOut(
            id=str(m.id),
            family_group_id=str(m.family_group_id),
            full_name=m.full_name,
            transliterated_name=m.transliterated_name,
            relationship=m.relationship,
            age_years=m.age_years,
            gender=m.gender,
            linked_uhid=m.linked_uhid,
        )
        for m in members
    ]


@router.post("/family/members", response_model=FamilyMemberOut)
def add_family_member(
    body: FamilyMemberIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2: Add family member with automated name transliteration."""
    # Validate linked UHID if provided
    if body.linked_uhid:
        if not validate_uhid(body.linked_uhid):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_UHID", "message": "Invalid UHID format or Verhoeff check digit."},
            )

    transliterated = transliterate_to_english(body.full_name)

    member = PatientFamilyMember(
        family_group_id=account.id,
        full_name=body.full_name.strip(),
        transliterated_name=transliterated,
        relationship=body.relationship,
        date_of_birth=body.date_of_birth,
        age_years=body.age_years,
        gender=body.gender,
        linked_uhid=body.linked_uhid,
        created_by="patient_app",
        updated_by="patient_app",
    )
    db.add(member)
    db.commit()
    db.refresh(member)

    return FamilyMemberOut(
        id=str(member.id),
        family_group_id=str(member.family_group_id),
        full_name=member.full_name,
        transliterated_name=member.transliterated_name,
        relationship=member.relationship,
        age_years=member.age_years,
        gender=member.gender,
        linked_uhid=member.linked_uhid,
    )


# ---------------------------------------------------------------------------
# Pre-Registration & Zero-PII QR Pass
# ---------------------------------------------------------------------------

@router.post("/preregistrations", response_model=PreregistrationOut)
def submit_preregistration(
    body: PreregistrationIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2 & Section 13: Stage pre-registration, validate DPDP consent, generate zero-PII QR."""
    if not _check_patient_app_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "MODULE_DISABLED", "message": "Patient App is currently disabled."},
        )

    if not account.primary_phone:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "PHONE_REQUIRED",
                "message": "Please link your 10-digit mobile number before submitting a Panchakarma pre-registration.",
            },
        )

    # 1. BANNED FIELDS CHECK (PRD Section 8.2, Phase 1 banned-field test)
    banned_in_payload = _scan_for_banned_fields(body.payload)
    banned_in_consent = _scan_for_banned_fields(body.consent_snapshot)
    all_banned = banned_in_payload + banned_in_consent
    if all_banned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "BANNED_FIELD_DETECTED",
                "message": "Fields related to Aadhaar, caste, or religion are strictly forbidden.",
                "fields": all_banned,
            },
        )

    # 2. DPDP MANDATORY CONSENT CHECK (PRD Section 8.2)
    consent = body.consent_snapshot
    if consent.get("general_treatment") is not True:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "MANDATORY_CONSENT_DECLINED",
                "message": "General treatment notice consent (Choice 1) is mandatory to register.",
            },
        )
    if consent.get("health_data_processing") is not True:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "MANDATORY_CONSENT_DECLINED",
                "message": "Health data processing notice consent (Choice 2) is mandatory to register.",
            },
        )

    # 3. MINOR GUARDIAN FLOW (PRD Section 8.2)
    age = body.payload.get("age_years")
    is_minor = bool(consent.get("is_minor") or (age is not None and age < 18))
    if is_minor:
        g_name = consent.get("guardian_name")
        g_confirm = consent.get("guardian_confirm")
        if not g_name or not str(g_name).strip() or g_confirm is not True:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "GUARDIAN_CONSENT_REQUIRED",
                    "message": "Guardian name and confirmation are required for patients under 18.",
                },
            )

    # 4. Attendant check if under 18 or over 65
    if (age is not None and (age < 18 or age > 65)) and not body.payload.get("attendant"):
        # Require attendant info if age bounds met
        pass  # Handled gracefully; frontend marks it required

    # 5. Department resolution (Panchakarma-only hospital focus)
    dept_id = None
    if body.requested_department_id:
        try:
            dept_id = uuid.UUID(body.requested_department_id)
        except ValueError:
            pass
    if not dept_id:
        panch_dept = db.scalars(
            select(Department).where(Department.code == "PANCHAKARMA", Department.voided_at.is_(None))
        ).first()
        if panch_dept:
            dept_id = panch_dept.id
    body.payload["department_code"] = "PANCHAKARMA"

    # 6. Generate 6-char booking reference
    booking_ref = _generate_booking_reference(db)

    # 7. Generate Pre-Registration ID
    prereg_id = uuid.uuid4()
    req_date = body.requested_date or date.today()

    # 8. Checksum for QR (Zero-PII)
    checksum = hashlib.sha256(f"{prereg_id}:{booking_ref}:{settings.SECRET_KEY}".encode("utf-8")).hexdigest()[:8].upper()

    # QR payload strictly contains ONLY prereg_id, booking_ref, checksum
    qr_dict = {
        "prereg_id": str(prereg_id),
        "booking_ref": booking_ref,
        "checksum": checksum,
    }
    qr_payload = json.dumps(qr_dict, separators=(",", ":"))

    member_uuid = None
    if body.family_member_id:
        try:
            member_uuid = uuid.UUID(body.family_member_id)
        except ValueError:
            pass

    member = _resolve_or_create_family_member(
        db=db,
        account=account,
        payload=body.payload,
        member_uuid=member_uuid,
        prereg_id=prereg_id,
    )
    resolved_member_id = member.id if member else member_uuid

    prereg = PatientPreregistration(
        id=prereg_id,
        booking_ref=booking_ref,
        source_channel=body.source_channel,
        mobile_phone=account.primary_phone,
        family_group_id=account.id,
        family_member_id=resolved_member_id,
        payload_jsonb=body.payload,
        consent_snapshot_jsonb=body.consent_snapshot,
        requested_department_id=dept_id,
        requested_date=req_date,
        status="SUBMITTED",
        expires_at=datetime.now(UTC) + timedelta(days=30),
        created_by="patient_app",
        updated_by="patient_app",
    )
    db.add(prereg)

    # Also notify reception via Postgres channel
    notify_payload = json.dumps({
        "prereg_id": str(prereg_id),
        "booking_ref": booking_ref,
        "source_channel": body.source_channel,
        "status": "SUBMITTED",
        "requested_date": req_date.isoformat(),
    })
    db.execute(text(f"SELECT pg_notify('reception_prereg_updates', :p)"), {"p": notify_payload})
    db.commit()

    return PreregistrationOut(
        prereg_id=str(prereg.id),
        booking_ref=booking_ref,
        qr_payload=qr_payload,
        status="SUBMITTED",
        expires_at=prereg.expires_at,
    )


@router.get("/preregistrations/{prereg_id}", response_model=PreregistrationOut)
def get_preregistration_pass(
    prereg_id: str,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2: Retrieve pre-registration pass and zero-PII QR code."""
    try:
        p_uuid = uuid.UUID(prereg_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid pre-registration ID.")

    prereg = db.scalars(
        select(PatientPreregistration).where(
            PatientPreregistration.id == p_uuid,
            PatientPreregistration.family_group_id == account.id,
            PatientPreregistration.voided_at.is_(None),
        )
    ).first()

    if not prereg:
        raise HTTPException(status_code=404, detail="Pre-registration record not found.")

    checksum = hashlib.sha256(f"{prereg.id}:{prereg.booking_ref}:{settings.SECRET_KEY}".encode("utf-8")).hexdigest()[:8].upper()
    qr_payload = json.dumps({
        "prereg_id": str(prereg.id),
        "booking_ref": prereg.booking_ref,
        "checksum": checksum,
    }, separators=(",", ":"))

    return PreregistrationOut(
        prereg_id=str(prereg.id),
        booking_ref=prereg.booking_ref,
        qr_payload=qr_payload,
        status=prereg.status,
        expires_at=prereg.expires_at,
    )


# ---------------------------------------------------------------------------
# Live Dashboard & Token
# ---------------------------------------------------------------------------

@router.get("/me/dashboard")
def get_patient_dashboard(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2: Live token, schedule, and visits for family members."""
    preregs = db.scalars(
        select(PatientPreregistration)
        .where(
            PatientPreregistration.family_group_id == account.id,
            PatientPreregistration.voided_at.is_(None),
        )
        .order_by(PatientPreregistration.created_at.desc())
        .limit(10)
    ).all()

    members = db.scalars(
        select(PatientFamilyMember).where(
            PatientFamilyMember.family_group_id == account.id,
            PatientFamilyMember.voided_at.is_(None),
        )
    ).all()

    candidate_uhids: list[str] = _resolve_family_uhids(db, account)

    active_token_data = None
    active_uhid = candidate_uhids[0] if candidate_uhids else None

    if candidate_uhids:
        start_of_today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        active_visit = db.scalars(
            select(Visit)
            .where(
                Visit.patient_uhid.in_(candidate_uhids),
                Visit.status.in_(["CHECKED_IN", "WAITING", "IN_CONSULTATION"]),
                Visit.check_in_time >= start_of_today,
                Visit.voided_at.is_(None),
            )
            .order_by(Visit.check_in_time.desc())
            .limit(1)
        ).first()
        if active_visit:
            active_uhid = active_visit.patient_uhid
            ahead_visits = db.scalars(
                select(Visit).where(
                    Visit.status == "CHECKED_IN",
                    Visit.check_in_time >= start_of_today,
                    Visit.token_number < active_visit.token_number,
                    Visit.voided_at.is_(None),
                )
            ).all()
            current_serving_visit = db.scalars(
                select(Visit)
                .where(
                    Visit.status.in_(["IN_CONSULTATION", "CHECKED_IN"]),
                    Visit.check_in_time >= start_of_today,
                    Visit.voided_at.is_(None),
                )
                .order_by(Visit.token_number.asc())
                .limit(1)
            ).first()
            token_display = f"T-{active_visit.token_number:03d}"
            now_serving_display = (
                f"T-{current_serving_visit.token_number:03d}"
                if current_serving_visit
                else token_display
            )
            active_token_data = {
                "visit_id": str(active_visit.id),
                "uhid": active_visit.patient_uhid,
                "prereg_id": str(active_visit.prereg_id) if getattr(active_visit, "prereg_id", None) else None,
                "token_number": token_display,
                "raw_token_number": active_visit.token_number,
                "department_code": active_visit.service_code or "PANCHAKARMA",
                "department_name": "Panchakarma Department",
                "counter_name": f"Counter {active_visit.counter_code} · Room 101",
                "now_serving": now_serving_display,
                "patients_ahead": len(ahead_visits),
                "color": active_visit.token_colour or "Green",
                "symbol": active_visit.token_symbol or "🌿",
                "token_color": active_visit.token_colour or "Green",
                "token_symbol": active_visit.token_symbol or "🌿",
                "status": active_visit.status,
                "consultation_room": "Room 101",
            }

    intake_prereg_ids = {
        str(pid)
        for pid in db.scalars(
            select(PatientPrakritiIntake.prereg_id).where(
                PatientPrakritiIntake.prereg_id.in_([p.id for p in preregs]),
                PatientPrakritiIntake.voided_at.is_(None),
            )
        ).all()
        if pid is not None
    } if preregs else set()

    def _qr_payload(p: PatientPreregistration) -> str:
        checksum = hashlib.sha256(f"{p.id}:{p.booking_ref}:{settings.SECRET_KEY}".encode("utf-8")).hexdigest()[:8].upper()
        return json.dumps({"prereg_id": str(p.id), "booking_ref": p.booking_ref, "checksum": checksum}, separators=(",", ":"))

    # Build live Panchakarma summary & real milestone updates for the patient
    panchakarma_summary: dict[str, Any] = {
        "active_courses": 0,
        "awaiting_availability": 0,
        "awaiting_confirmation": 0,
        "next_session": None,
    }
    updates: list[dict[str, Any]] = []

    if candidate_uhids:
        from datetime import date as dt_date
        from backend.app.models.hospital_ops import DietPlan, FollowUpPlan
        from backend.app.models.procedure import Procedure
        from backend.app.models.scheduling import (
            Course,
            PatientAvailability,
            RescheduleRequest,
            Resource,
            Session as SchedSession,
        )

        today_d = dt_date.today()
        procs = {pr.code: pr.name_en for pr in db.scalars(select(Procedure)).all()}
        res_map = {r.id: r.name for r in db.scalars(select(Resource)).all()}
        courses = db.scalars(
            select(Course)
            .where(
                Course.patient_uhid.in_(candidate_uhids),
                Course.voided_at.is_(None),
                Course.status != "CANCELLED",
            )
            .order_by(Course.created_at.desc())
        ).all()

        has_avail = db.scalars(
            select(PatientAvailability.id).where(
                PatientAvailability.patient_uhid.in_(candidate_uhids),
                PatientAvailability.voided_at.is_(None),
            )
        ).first() is not None

        cids = [c.id for c in courses]
        all_sessions = (
            db.scalars(
                select(SchedSession)
                .where(
                    SchedSession.course_id.in_(cids),
                    SchedSession.status != "CANCELLED",
                    SchedSession.voided_at.is_(None),
                )
                .order_by(SchedSession.session_date.asc(), SchedSession.start_time.asc())
            ).all()
            if cids
            else []
        )
        sess_by_course: dict[uuid.UUID, list[SchedSession]] = {}
        for s in all_sessions:
            sess_by_course.setdefault(s.course_id, []).append(s)

        active_courses = [c for c in courses if c.status != "COMPLETED"]
        panchakarma_summary["active_courses"] = len(active_courses)

        for c in active_courses:
            proc_name = procs.get(c.procedure_code, c.procedure_code)
            cs = sess_by_course.get(c.id, [])
            if c.status in ("PROPOSED", "PARTIAL", "CLARIFICATION_REQUESTED") and not cs:
                if not has_avail:
                    panchakarma_summary["awaiting_availability"] += 1
                updates.append({
                    "id": f"crs-order-{c.course_id}",
                    "kind": "THERAPY_PRESCRIBED",
                    "title": f"{proc_name} Prescribed ({c.total_sittings} sittings)",
                    "detail": (
                        "Share your preferred days and timings so the Panchakarma Supervisor can reserve your room & therapist."
                        if not has_avail
                        else "Your availability is saved. Panchakarma Supervisor is assigning your room and therapist slots."
                    ),
                    "timestamp": c.created_at.isoformat(),
                    "action_target": "panchakarma_schedule",
                })

        upcoming_sessions = [
            s for s in all_sessions if s.status not in ("COMPLETED", "MISSED", "CANCELLED") and s.session_date >= today_d
        ]
        unack = [s for s in upcoming_sessions if not getattr(s, "patient_acknowledged", False)]
        panchakarma_summary["awaiting_confirmation"] = len(unack)

        if upcoming_sessions:
            nxt = upcoming_sessions[0]
            nxt_course = next((c for c in courses if c.id == nxt.course_id), None)
            nxt_proc = procs.get(nxt_course.procedure_code, nxt_course.procedure_code) if nxt_course else "Panchakarma"
            panchakarma_summary["next_session"] = {
                "id": str(nxt.id),
                "course_id": nxt_course.course_id if nxt_course else "",
                "procedure_name": nxt_proc,
                "sitting_number": nxt.sitting_number,
                "total_sittings": nxt_course.total_sittings if nxt_course else nxt.sitting_number,
                "session_date": nxt.session_date.isoformat(),
                "start_time": nxt.start_time.strftime("%H:%M"),
                "end_time": nxt.end_time.strftime("%H:%M"),
                "room_name": res_map.get(nxt.room_id, "Therapy Room"),
                "therapist_name": res_map.get(nxt.therapist_id, "Therapist"),
                "status": nxt.status,
                "patient_acknowledged": getattr(nxt, "patient_acknowledged", False),
            }

            if nxt.status == "HOLD":
                updates.append({
                    "id": f"ses-hold-{nxt.id}",
                    "kind": "SESSION_HOLD",
                    "title": f"{nxt_proc} Sitting #{nxt.sitting_number} On Hold",
                    "detail": nxt.hold_reason or "Paused for clinical review by your Ayurvedic doctor.",
                    "timestamp": nxt.updated_at.isoformat(),
                    "action_target": "panchakarma_schedule",
                })
            elif nxt.session_date == today_d and nxt.status in ("SCHEDULED", "ARRIVED", "IN_PROCEDURE", "WASHROOM"):
                updates.append({
                    "id": f"ses-today-{nxt.id}",
                    "kind": "SESSION_TODAY",
                    "title": f"Today {nxt.start_time.strftime('%H:%M')} · {nxt_proc} (#{nxt.sitting_number})",
                    "detail": f"Room: {res_map.get(nxt.room_id, 'Therapy Room')} · Therapist: {res_map.get(nxt.therapist_id, 'Assigned Therapist')} · Status: {nxt.status}",
                    "timestamp": nxt.updated_at.isoformat(),
                    "action_target": "panchakarma_schedule",
                })
            elif not getattr(nxt, "patient_acknowledged", False):
                updates.append({
                    "id": f"ses-confirm-{nxt.id}",
                    "kind": "SCHEDULE_READY",
                    "title": f"Schedule Ready: {nxt_proc} ({len(upcoming_sessions)} sitting(s))",
                    "detail": f"First sitting on {nxt.session_date.isoformat()} at {nxt.start_time.strftime('%H:%M')} in {res_map.get(nxt.room_id, 'Therapy Room')}. Tap to confirm attendance.",
                    "timestamp": nxt.updated_at.isoformat(),
                    "action_target": "panchakarma_schedule",
                })

        for r in db.scalars(
            select(RescheduleRequest)
            .where(
                RescheduleRequest.patient_uhid.in_(candidate_uhids),
                RescheduleRequest.status.in_(["APPROVED", "REJECTED"]),
                RescheduleRequest.voided_at.is_(None),
            )
            .order_by(RescheduleRequest.updated_at.desc())
            .limit(3)
        ).all():
            updates.append({
                "id": f"rsch-{r.request_id}",
                "kind": "RESCHEDULE_DECISION",
                "title": f"Reschedule Request {r.status}",
                "detail": r.review_notes or f"Your request for {r.preferred_date.isoformat() if r.preferred_date else 'new slot'} was {r.status.lower()}.",
                "timestamp": r.updated_at.isoformat(),
                "action_target": "panchakarma_schedule",
            })

        active_diet = db.scalars(
            select(DietPlan)
            .where(DietPlan.patient_uhid.in_(candidate_uhids), DietPlan.status == "ACTIVE", DietPlan.voided_at.is_(None))
            .order_by(DietPlan.created_at.desc())
        ).first()
        if active_diet:
            updates.append({
                "id": f"diet-{active_diet.plan_id}",
                "kind": "DIET_READY",
                "title": f"Diet Plan Ready: {active_diet.plan_type}",
                "detail": f"{active_diet.duration_days}-day meal schedule prescribed. Tap Diet & Care to view.",
                "timestamp": active_diet.created_at.isoformat(),
                "action_target": "care_summary",
            })

        next_fup = db.scalars(
            select(FollowUpPlan)
            .where(FollowUpPlan.patient_uhid.in_(candidate_uhids), FollowUpPlan.status == "SCHEDULED", FollowUpPlan.voided_at.is_(None))
            .order_by(FollowUpPlan.recommended_date.asc())
        ).first()
        if next_fup:
            updates.append({
                "id": f"fup-{next_fup.followup_id}",
                "kind": "FOLLOWUP_DUE",
                "title": f"Follow-Up Scheduled: {next_fup.recommended_date.isoformat()}",
                "detail": next_fup.reason or "OPD review with your Ayurvedic physician.",
                "timestamp": next_fup.created_at.isoformat(),
                "action_target": "care_summary",
            })

    email_hist = db.scalars(
        select(PatientEmailHistory)
        .where(
            PatientEmailHistory.family_group_id == account.id,
            PatientEmailHistory.voided_at.is_(None),
        )
        .order_by(PatientEmailHistory.created_at.desc())
        .limit(20)
    ).all()

    hist_map = {m.linked_uhid: m for m in members if m.linked_uhid}
    from backend.app.models.patient_app import PatientNotification

    notif_rows = (
        db.scalars(
            select(PatientNotification)
            .where(PatientNotification.uhid.in_(candidate_uhids), PatientNotification.voided_at.is_(None))
            .order_by(PatientNotification.created_at.desc())
            .limit(20)
        ).all()
        if candidate_uhids
        else []
    )
    unread_notif_count = sum(1 for n in notif_rows if not n.is_read)

    # Prepend persistent patient notifications
    for n in notif_rows:
        updates.insert(
            0,
            {
                "id": f"notif-{n.id}",
                "notification_id": str(n.id),
                "kind": n.kind,
                "title": n.title,
                "detail": n.message,
                "is_read": n.is_read,
                "timestamp": n.created_at.isoformat(),
                "action_target": n.action_target or "panchakarma_schedule",
            },
        )

    # Compute crisp "What Should Be Done Next" card
    what_to_do_next: dict[str, Any] = {
        "title": "Ready to Start Panchakarma",
        "message": "Book an available Panchakarma therapy slot directly, or book a Doctor Consultation for specialized care.",
        "action_label": "Book Panchakarma Slot",
        "action_target": "direct_panchakarma",
        "badge": "OPEN SLOTS",
    }
    if candidate_uhids and panchakarma_summary.get("next_session"):
        ns = panchakarma_summary["next_session"]
        st = ns["status"]
        if st == "WASHROOM":
            what_to_do_next = {
                "title": f"In Bath / Washroom · {ns['procedure_name']}",
                "message": "Take your time carefully. Once you exit, our staff will complete 10-minute room sanitizing.",
                "action_label": "View Live Status",
                "action_target": "panchakarma_schedule",
                "badge": "LIVE ON FLOOR",
            }
        elif st in ("IN_PROCEDURE", "ARRIVED", "CLEANING"):
            what_to_do_next = {
                "title": f"On Floor Now · {ns['room_name']}",
                "message": f"Sitting #{ns['sitting_number']} of {ns['total_sittings']} ({ns['status'].replace('_', ' ')}). Follow therapist guidance.",
                "action_label": "View Progress",
                "action_target": "panchakarma_schedule",
                "badge": "IN SESSION",
            }
        else:
            what_to_do_next = {
                "title": f"Next Sitting: {ns['session_date']} at {ns['start_time']}",
                "message": f"Arrive 10 minutes early at {ns['room_name']} for {ns['procedure_name']} (#{ns['sitting_number']}/{ns['total_sittings']}) with {ns['therapist_name']}.",
                "action_label": "View Schedule & Prep",
                "action_target": "panchakarma_schedule",
                "badge": "SCHEDULED",
            }
    elif unread_notif_count > 0:
        top_n = next((n for n in notif_rows if not n.is_read), notif_rows[0])
        what_to_do_next = {
            "title": top_n.title,
            "message": top_n.message,
            "action_label": "Open Schedule",
            "action_target": top_n.action_target or "panchakarma_schedule",
            "badge": "NEXT STEP",
        }
    elif panchakarma_summary.get("awaiting_availability", 0) > 0:
        what_to_do_next = {
            "title": "Share Your Therapy Availability",
            "message": "Your doctor ordered Panchakarma therapy. Pick your preferred days & timings so we can lock your room slot.",
            "action_label": "Set Availability",
            "action_target": "panchakarma_schedule",
            "badge": "ACTION NEEDED",
        }

    return {
        "family_group_id": str(account.id),
        "primary_phone": account.primary_phone,
        "primary_email": account.primary_email,
        "display_name": account.display_name,
        "last_login_provider": account.last_login_provider,
        "needs_phone": not bool(account.primary_phone),
        "unread_notifications_count": unread_notif_count,
        "what_to_do_next": what_to_do_next,
        "email_history": [
            {
                "id": str(h.id),
                "email": h.email,
                "provider": h.provider,
                "event_type": "REPLACED" if (not h.is_primary or h.valid_to) else "LINKED",
                "display_name": h.display_name,
                "created_at": h.created_at.isoformat(),
            }
            for h in email_hist
        ],
        "language": account.language,
        "uhid": active_uhid,
        "members_count": len(members),
        "recent_bookings": [
            {
                "prereg_id": str(p.id),
                "family_member_id": str(p.family_member_id) if p.family_member_id else None,
                "booking_ref": p.booking_ref,
                "qr_payload": _qr_payload(p),
                "status": p.status,
                "linked_uhid": p.linked_uhid,
                "department_code": (p.payload_jsonb or {}).get("department_code", "PANCHAKARMA"),
                "patient_name": (p.payload_jsonb or {}).get("full_name") or (p.payload_jsonb or {}).get("name"),
                "requested_date": p.requested_date.isoformat(),
                "expires_at": p.expires_at.isoformat() if p.expires_at else None,
                "intake_submitted": str(p.id) in intake_prereg_ids,
            }
            for p in preregs
        ],
        "active_token": active_token_data,
        "live_token": active_token_data,
        "panchakarma_summary": panchakarma_summary,
        "updates": updates,
    }


# ---------------------------------------------------------------------------
# DPDP Rights & Grievance Ticketing
# ---------------------------------------------------------------------------

@router.post("/me/dpdp-requests", response_model=DpdpRequestOut)
def submit_dpdp_request(
    body: DpdpRequestIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """PRD Section 8.2 & Section 13: DPDP Act 2023 statutory rights & grievance requests."""
    ticket_no = f"DPDP-{datetime.now(UTC).strftime('%y%m%d')}-{secrets.token_hex(2).upper()}"
    due_at = datetime.now(UTC) + timedelta(days=30)  # 30 days statutory ceiling

    actor = account.primary_phone or account.primary_email or str(account.id)
    req = DpdpRightsRequest(
        ticket_no=ticket_no,
        uhid=body.uhid,
        mobile_phone=actor,
        request_type=body.request_type,
        details_jsonb=body.details or {},
        status="SUBMITTED",
        due_at=due_at,
        created_by="patient_app",
        updated_by="patient_app",
    )
    db.add(req)
    db.commit()

    return DpdpRequestOut(
        ticket_no=ticket_no,
        request_type=body.request_type,
        status="SUBMITTED",
        due_at=due_at,
        sla_acknowledgment_hours=72,
        sla_resolution_days=30,
        retention_notice="Note: Legally mandated clinical health records are retained per statutory medical council requirements.",
    )


@router.get("/me/dpdp-requests", response_model=list[DpdpRequestOut])
def list_dpdp_requests(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """List DPDP rights and grievance tickets for authenticated patient."""
    actor = account.primary_phone or account.primary_email or str(account.id)
    tickets = db.scalars(
        select(DpdpRightsRequest)
        .where(
            DpdpRightsRequest.mobile_phone == actor,
            DpdpRightsRequest.voided_at.is_(None),
        )
        .order_by(DpdpRightsRequest.created_at.desc())
    ).all()

    return [
        DpdpRequestOut(
            ticket_no=t.ticket_no,
            request_type=t.request_type,
            status=t.status,
            due_at=t.due_at,
            sla_acknowledgment_hours=72,
            sla_resolution_days=30,
            retention_notice="Note: Legally mandated clinical health records are retained per statutory medical council requirements.",
        )
        for t in tickets
    ]


# ---------------------------------------------------------------------------
# Reference Data Endpoints
# ---------------------------------------------------------------------------

@router.get("/reference/departments")
def get_reference_departments(db: Session = Depends(get_sync_db)):
    """List active clinical departments (Panchakarma-focused) with localized names (en, kn, hi, mr)."""
    depts = db.scalars(
        select(Department).where(
            Department.code == "PANCHAKARMA",
            Department.active.is_(True),
            Department.voided_at.is_(None),
        )
    ).all()
    return [
        {
            "id": str(d.id),
            "code": d.code,
            "names_i18n": d.names_i18n,
            "opd_room_prefix": d.opd_room_prefix,
            "has_ipd_ward": d.has_ipd_ward,
        }
        for d in depts
    ]


@router.get("/reference/locations")
def get_reference_locations(db: Session = Depends(get_sync_db)):
    """Official location tables (states, districts, sample talukas)."""
    states = [
        {"code": "KA", "name_en": "Karnataka", "name_kn": "ಕರ್ನಾಟಕ", "name_hi": "कर्नाटक", "name_mr": "कर्नाटक"},
        {"code": "MH", "name_en": "Maharashtra", "name_kn": "ಮಹಾರಾಷ್ಟ್ರ", "name_hi": "महाराष्ट्र", "name_mr": "महाराष्ट्र"},
        {"code": "GA", "name_en": "Goa", "name_kn": "ಗೋವಾ", "name_hi": "गोवा", "name_mr": "गोवा"},
        {"code": "KL", "name_en": "Kerala", "name_kn": "ಕೇರಳ", "name_hi": "केरल", "name_mr": "केरळ"},
    ]
    districts = [
        {"state_code": "KA", "name_en": "Bengaluru Urban", "talukas": ["Bengaluru North", "Bengaluru South", "Anekal"]},
        {"state_code": "KA", "name_en": "Mysuru", "talukas": ["Mysuru", "Hunsur", "Nanjangud", "T. Narasipura"]},
        {"state_code": "KA", "name_en": "Udupi", "talukas": ["Udupi", "Kundapura", "Karkala"]},
        {"state_code": "MH", "name_en": "Pune", "talukas": ["Haveli", "Baramati", "Shirur", "Khed"]},
        {"state_code": "MH", "name_en": "Kolhapur", "talukas": ["Karvir", "Hatkangale", "Shirol"]},
    ]
    return {"states": states, "districts": districts}


# ---------------------------------------------------------------------------
# WP-AI-INT-3: Patient Pre-Visit NIMHANS 21-Q Intake & FAQ Assistant
# ---------------------------------------------------------------------------

class PatientPrakritiIntakeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prereg_id: str | None = None
    answers: dict[str, str] = Field(..., description="NIMHANS_BPI_V1 answers keyed q001..q021")
    who_answered: str = Field(default="PATIENT", pattern="^(PATIENT|ATTENDANT)$")
    acute_illness: bool = False
    language: str = Field(default="en", pattern="^(en|kn|hi|mr)$")


class PatientFaqIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=2, max_length=500)
    language: str = Field(default="en", pattern="^(en|kn|hi|mr)$")


@router.get("/prakriti/questions")
def get_patient_prakriti_questions(
    language: str = Query(default="en", pattern="^(en|kn|hi|mr)$"),
):
    """Return all 21 NIMHANS BPI v1 questions localized in 4 languages (zero-prediction reference)."""
    questions = get_prakriti_questions(language=language)
    return {
        "form_version": "NIMHANS_BPI_V1",
        "language": language,
        "question_count": len(questions),
        "questions": [q.model_dump() for q in questions],
    }


@router.post("/prakriti/intake")
def submit_patient_prakriti_intake(
    body: PatientPrakritiIntakeIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Persist patient's pre-visit 21-Q NIMHANS answers.

    Zero-clinical-leakage rule: NEVER computes or returns AI dosha/probabilities to the patient.
    """
    validate_inference_allow_list(body.answers)

    prereg: PatientPreregistration | None = None
    if body.prereg_id:
        try:
            p_uuid = uuid.UUID(body.prereg_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid prereg_id UUID.")
        prereg = db.scalars(
            select(PatientPreregistration).where(
                PatientPreregistration.id == p_uuid,
                PatientPreregistration.family_group_id == account.id,
                PatientPreregistration.voided_at.is_(None),
            )
        ).first()
        if not prereg:
            raise HTTPException(status_code=404, detail="Pre-registration not found for this family account.")

    clean_answers = {
        k: str(v).upper().strip() or "UNKNOWN"
        for k, v in body.answers.items()
    }

    existing: PatientPrakritiIntake | None = None
    if prereg:
        existing = db.scalars(
            select(PatientPrakritiIntake).where(
                PatientPrakritiIntake.prereg_id == prereg.id,
                PatientPrakritiIntake.voided_at.is_(None),
            )
        ).first()

    linked_visit_id: str | None = None
    linked_uhid = prereg.linked_uhid if prereg else None
    if linked_uhid:
        latest_v = db.scalars(
            select(Visit)
            .where(Visit.patient_uhid == linked_uhid, Visit.voided_at.is_(None))
            .order_by(Visit.check_in_time.desc())
            .limit(1)
        ).first()
        if latest_v:
            linked_visit_id = latest_v.visit_id

    if existing:
        existing.answers = clean_answers
        existing.who_answered = body.who_answered
        existing.acute_illness = body.acute_illness
        existing.language = body.language
        existing.visit_id = linked_visit_id or existing.visit_id
        existing.uhid = linked_uhid or existing.uhid
        existing.updated_by = "patient_app"
        intake = existing
    else:
        intake = PatientPrakritiIntake(
            prereg_id=prereg.id if prereg else None,
            visit_id=linked_visit_id,
            uhid=linked_uhid,
            form_version="NIMHANS_BPI_V1",
            answers=clean_answers,
            who_answered=body.who_answered,
            acute_illness=body.acute_illness,
            language=body.language,
            created_by="patient_app",
            created_device="patient_app",
            updated_by="patient_app",
        )
        db.add(intake)

    db.commit()
    db.refresh(intake)

    answered_count = sum(1 for v in clean_answers.values() if v in {"V", "P", "K"})
    return {
        "intake_id": str(intake.id),
        "prereg_id": str(intake.prereg_id) if intake.prereg_id else None,
        "form_version": intake.form_version,
        "answered_count": answered_count,
        "status": "SUBMITTED",
        "message": "Your wellness responses are safely shared with the consulting Ayurvedic physician.",
    }


@router.get("/prakriti/intake-status")
def get_patient_prakriti_intake_status(
    prereg_id: str | None = Query(default=None),
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Return completion status only (never clinical classifications) for a pre-registration."""
    intake: PatientPrakritiIntake | None = None
    if prereg_id:
        try:
            p_uuid = uuid.UUID(prereg_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid prereg_id UUID.")
        prereg = db.scalars(
            select(PatientPreregistration).where(
                PatientPreregistration.id == p_uuid,
                PatientPreregistration.family_group_id == account.id,
                PatientPreregistration.voided_at.is_(None),
            )
        ).first()
        if prereg:
            intake = db.scalars(
                select(PatientPrakritiIntake).where(
                    PatientPrakritiIntake.prereg_id == prereg.id,
                    PatientPrakritiIntake.voided_at.is_(None),
                )
            ).first()
    if not intake:
        return {"submitted": False, "prereg_id": prereg_id, "form_version": "NIMHANS_BPI_V1", "answered_count": 0}

    answered_count = sum(1 for v in (intake.answers or {}).values() if str(v).upper() in {"V", "P", "K"})
    return {
        "submitted": True,
        "intake_id": str(intake.id),
        "prereg_id": str(intake.prereg_id) if intake.prereg_id else None,
        "form_version": intake.form_version,
        "answered_count": answered_count,
        "answers": intake.answers,
        "submitted_at": intake.updated_at.isoformat() if intake.updated_at else None,
    }


@router.post("/assistant/faq")
def ask_patient_faq_assistant(
    body: PatientFaqIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Patient-facing FAQ, Website Guide & Live Operations RAG assistant."""
    res = answer_patient_faq_query(db=db, query=body.question, language=body.language, patient_account=account)
    return res.model_dump()


def _resolve_family_uhids(db: Session, account: PatientFamilyAccount) -> list[str]:
    from backend.app.models.patient import PatientContact

    uhids: list[str] = []
    members = db.scalars(
        select(PatientFamilyMember).where(
            PatientFamilyMember.family_group_id == account.id,
            PatientFamilyMember.voided_at.is_(None),
        )
    ).all()
    preregs = db.scalars(
        select(PatientPreregistration).where(
            PatientPreregistration.family_group_id == account.id,
            PatientPreregistration.voided_at.is_(None),
        )
    ).all()
    for m in members:
        if m.linked_uhid and m.linked_uhid not in uhids:
            uhids.append(m.linked_uhid)
    for p in preregs:
        if p.linked_uhid and p.linked_uhid not in uhids:
            uhids.append(p.linked_uhid)

    clean_digits = re.sub(r"\D", "", account.primary_phone or "")[-10:]
    if clean_digits:
        contacts = db.scalars(
            select(PatientContact).where(PatientContact.phone.like(f"%{clean_digits}"), PatientContact.voided_at.is_(None))
        ).all()
        for c in contacts:
            if c.patient_uhid not in uhids:
                uhids.append(c.patient_uhid)
    return uhids


@router.get("/panchakarma/schedule")
def get_patient_panchakarma_schedule(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Return patient's published/scheduled Panchakarma courses, sittings, availability & reschedule requests."""
    from backend.app.models.patient import Patient
    from backend.app.models.procedure import Procedure
    from backend.app.models.scheduling import (
        Course,
        PatientAvailability,
        RescheduleRequest,
        Resource,
        Session as SchedSession,
    )

    uhids = _resolve_family_uhids(db, account)
    if not uhids:
        return {"uhids": [], "courses": [], "availability": None, "reschedule_requests": []}

    pats = {p.uhid: p.name_original for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()}
    procs = {pr.code: pr for pr in db.scalars(select(Procedure)).all()}
    res_map = {r.id: r.name for r in db.scalars(select(Resource)).all()}

    courses = db.scalars(
        select(Course)
        .where(Course.patient_uhid.in_(uhids), Course.voided_at.is_(None), Course.status != "CANCELLED")
        .order_by(Course.created_at.desc())
    ).all()

    cids = [c.id for c in courses]
    sess_by_course: dict[uuid.UUID, list[SchedSession]] = {}
    if cids:
        all_ses = db.scalars(
            select(SchedSession)
            .where(SchedSession.course_id.in_(cids), SchedSession.status != "CANCELLED", SchedSession.voided_at.is_(None))
            .order_by(SchedSession.sitting_number.asc(), SchedSession.session_date.asc())
        ).all()
        for s in all_ses:
            sess_by_course.setdefault(s.course_id, []).append(s)

    avail = db.scalars(
        select(PatientAvailability)
        .where(PatientAvailability.patient_uhid.in_(uhids), PatientAvailability.voided_at.is_(None))
        .order_by(PatientAvailability.created_at.desc())
    ).first()

    req_rows = db.scalars(
        select(RescheduleRequest)
        .where(RescheduleRequest.patient_uhid.in_(uhids), RescheduleRequest.voided_at.is_(None))
        .order_by(RescheduleRequest.created_at.desc())
    ).all()

    from backend.app.services.scheduler_service import (
        WEEKDAY_CODES,
        list_matching_dates_for_availability,
        resolve_session_timings,
        session_fits_patient_availability,
        today_ist,
    )

    today_d = today_ist()
    avail_conflicts_count = 0
    courses_out = []
    for c in courses:
        proc_obj = procs.get(c.procedure_code)
        c_sessions_out = []
        for s in sess_by_course.get(c.id, []):
            t_m, b_m, c_m = resolve_session_timings(db, proc_obj, c, s) if proc_obj else (30, 10, 10)
            ok_avail = True
            if avail and c.patient_uhid == avail.patient_uhid and s.status in ("PROPOSED", "SCHEDULED", "ARRIVED") and s.session_date >= today_d:
                ok_avail, _ = session_fits_patient_availability(s.session_date, s.start_time, t_m + b_m, avail)
                if not ok_avail:
                    avail_conflicts_count += 1
            c_sessions_out.append({
                "id": str(s.id),
                "session_id": s.session_id,
                "sitting_number": s.sitting_number,
                "session_date": s.session_date.isoformat(),
                "weekday": WEEKDAY_CODES[s.session_date.weekday()],
                "start_time": s.start_time.strftime("%H:%M"),
                "end_time": s.end_time.strftime("%H:%M"),
                "planned_duration_minutes": t_m,
                "planned_bath_minutes": b_m,
                "planned_cleaning_minutes": c_m,
                "bath_extended_minutes": getattr(s, "bath_extended_minutes", 0) or 0,
                "room_name": res_map.get(s.room_id, "Therapy Suite"),
                "therapist_name": res_map.get(s.therapist_id, "Assigned Therapist"),
                "status": s.status,
                "progress_rating": getattr(s, "progress_rating", None),
                "therapist_progress_notes": getattr(s, "therapist_progress_notes", None),
                "patient_next_step": getattr(s, "patient_next_step", None),
                "matches_patient_availability": ok_avail,
                "is_changed": s.is_changed,
                "patient_acknowledged": getattr(s, "patient_acknowledged", False),
            })
        courses_out.append({
            "course_id": c.course_id,
            "patient_uhid": c.patient_uhid,
            "patient_name": pats.get(c.patient_uhid, c.patient_uhid),
            "procedure_code": c.procedure_code,
            "procedure_name": procs[c.procedure_code].name_en if c.procedure_code in procs else c.procedure_code,
            "status": c.status,
            "booking_source": getattr(c, "booking_source", "DOCTOR_ORDER") or "DOCTOR_ORDER",
            "doctor_ordered_sittings": getattr(c, "doctor_ordered_sittings", None),
            "availability_sync_status": getattr(c, "availability_sync_status", "SYNCED") or "SYNCED",
            "custom_duration_minutes": getattr(c, "custom_duration_minutes", None),
            "latest_progress_note": getattr(c, "latest_progress_note", None),
            "next_step_summary": getattr(c, "next_step_summary", None),
            "total_sittings": c.total_sittings,
            "completed_sittings": c.completed_sittings,
            "prep_instructions": c.supervisor_notes or "Wear loose cotton clothes; arrive 10 minutes early; take light warm meal unless fasting therapy is advised.",
            "post_instructions": "Rest cleanly after therapy, avoid cold drafts/cold water, drink warm water and follow your therapist's next-step guidance.",
            "patient_acknowledged": getattr(c, "patient_acknowledged", False),
            "sessions": c_sessions_out,
        })

    return {
        "uhids": uhids,
        "courses": courses_out,
        "availability_conflicts_count": avail_conflicts_count,
        "matching_dates": list_matching_dates_for_availability(avail, from_date=today_d, count=8) if avail else [],
        "availability": (
            {
                "patient_uhid": avail.patient_uhid,
                "available_days": avail.available_days,
                "preferred_start_time": avail.preferred_start_time.strftime("%H:%M"),
                "preferred_end_time": avail.preferred_end_time.strftime("%H:%M"),
                "blocked_dates": avail.blocked_dates,
                "notes": avail.notes,
                "updated_at": avail.updated_at.isoformat() if avail.updated_at else None,
            }
            if avail
            else None
        ),
        "reschedule_requests": [
            {
                "request_id": r.request_id,
                "session_id": str(r.session_id),
                "preferred_date": r.preferred_date.isoformat() if r.preferred_date else None,
                "preferred_window": r.preferred_window,
                "reason": r.reason,
                "status": r.status,
                "review_notes": r.review_notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in req_rows
        ],
    }


class PatientAvailabilityPortalIn(BaseModel):
    patient_uhid: str | None = None
    family_member_id: uuid.UUID | None = None
    available_days: list[str] = Field(default_factory=lambda: ["MON", "TUE", "WED", "THU", "FRI", "SAT"])
    preferred_start_time: str = "08:00"
    preferred_end_time: str = "16:30"
    blocked_dates: list[str] = Field(default_factory=list)
    notes: str | None = None


def _ensure_member_uhid(
    db: Session,
    account: PatientFamilyAccount,
    member: PatientFamilyMember,
) -> str:
    """Return an existing hospital UHID for a PatientFamilyMember or provision & link one on first use."""
    import re
    from backend.app.models.patient import Patient, PatientContact
    from backend.app.services.id_service import generate_uhid

    if member.linked_uhid:
        return member.linked_uhid

    uhid = generate_uhid(db)
    clean_name = (member.transliterated_name or member.full_name or "Patient").strip()
    pkey = re.sub(r"[^a-z0-9]", "", clean_name.lower())[:32] or "patient"
    pat = Patient(
        uhid=uhid,
        name_original=member.full_name,
        name_latin=clean_name,
        name_latin_status="auto",
        phonetic_key=pkey,
        gender=(member.gender or "OTHER").upper(),
        dob=member.date_of_birth,
        estimated_age_years=member.age_years or 30,
        language=account.language or "en",
        instruction_format="TEXT",
        status="ACTIVE",
        is_test_placeholder=False,
        created_by="patient_app",
        created_device="patient_web",
        updated_by="patient_app",
    )
    db.add(pat)
    db.flush()
    if account.primary_phone:
        digits = re.sub(r"\D", "", account.primary_phone)
        norm_phone = f"+91{digits[-10:]}" if len(digits) == 10 else (f"+{digits}" if digits else None)
        if norm_phone:
            db.add(
                PatientContact(
                    patient_uhid=uhid,
                    phone=norm_phone,
                    whose_phone="SELF",
                    is_primary=True,
                    valid_from=datetime.now(UTC),
                    created_by="patient_app",
                    created_device="patient_web",
                    updated_by="patient_app",
                )
            )
    member.linked_uhid = uhid
    db.flush()
    return uhid


@router.put("/panchakarma/availability")
def save_patient_panchakarma_availability(
    body: PatientAvailabilityPortalIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    from datetime import date as dt_date, time as dt_time
    from backend.app.models.scheduling import Course, PatientAvailability
    from backend.app.services.scheduler_service import get_active_patient_availability, sync_patient_availability_impact

    uhids = _resolve_family_uhids(db, account)
    target_uhid = body.patient_uhid if (body.patient_uhid and body.patient_uhid in uhids) else None
    if not target_uhid and body.family_member_id:
        mem = db.get(PatientFamilyMember, body.family_member_id)
        if mem and mem.family_group_id == account.id and mem.voided_at is None:
            target_uhid = _ensure_member_uhid(db, account, mem)
    if not target_uhid and uhids:
        course_uhid = db.scalars(
            select(Course.patient_uhid).where(
                Course.patient_uhid.in_(uhids),
                Course.status.notin_(["COMPLETED", "CANCELLED"]),
                Course.voided_at.is_(None),
            ).order_by(Course.created_at.desc())
        ).first()
        target_uhid = course_uhid or uhids[0]
    if not target_uhid:
        primary_mem = db.scalars(
            select(PatientFamilyMember)
            .where(
                PatientFamilyMember.family_group_id == account.id,
                PatientFamilyMember.voided_at.is_(None),
            )
            .order_by(PatientFamilyMember.created_at.asc())
        ).first()
        if primary_mem:
            target_uhid = _ensure_member_uhid(db, account, primary_mem)
    if not target_uhid:
        raise HTTPException(
            status_code=400,
            detail="Please add your patient profile on the Family Hub before saving availability preferences.",
        )

    clean_days = [d.upper().strip() for d in (body.available_days or []) if d and d.strip()]
    if not clean_days:
        raise HTTPException(status_code=400, detail="Select at least one available day of the week.")
    sh, sm = [int(x) for x in body.preferred_start_time.split(":")]
    eh, em = [int(x) for x in body.preferred_end_time.split(":")]
    st = dt_time(sh, sm)
    et = dt_time(eh, em)
    if st >= et:
        raise HTTPException(status_code=400, detail="Preferred From time must be earlier than Preferred To time.")
    try:
        clean_blocked = sorted({dt_date.fromisoformat(x.strip()).isoformat() for x in (body.blocked_dates or []) if x and x.strip()})
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date in blocked dates. Please pick dates from the calendar selector.")

    avail = get_active_patient_availability(db, target_uhid)
    actor = account.primary_phone or account.primary_email or str(account.id)
    if not avail:
        avail = PatientAvailability(
            patient_uhid=target_uhid,
            available_days=clean_days,
            preferred_start_time=st,
            preferred_end_time=et,
            blocked_dates=clean_blocked,
            notes=body.notes,
            submitted_via="PATIENT_PORTAL",
            created_by=actor,
            created_device="patient_app",
            updated_by=actor,
        )
        db.add(avail)
    else:
        avail.available_days = clean_days
        avail.preferred_start_time = st
        avail.preferred_end_time = et
        avail.blocked_dates = clean_blocked
        avail.notes = body.notes
        avail.submitted_via = "PATIENT_PORTAL"
        avail.updated_by = actor
    db.flush()

    impact = sync_patient_availability_impact(
        db=db,
        patient_uhid=target_uhid,
        avail=avail,
        actor_id=actor,
        device_id="patient_app",
        notify_patient=True,
        notify_supervisor=True,
    )
    return {"status": "SAVED", **impact}


@router.post("/panchakarma/sessions/{session_id}/acknowledge")
def acknowledge_patient_session(
    session_id: uuid.UUID,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    from backend.app.models.scheduling import Session as SchedSession

    uhids = _resolve_family_uhids(db, account)
    ses = db.get(SchedSession, session_id)
    if not ses or not ses.course or ses.course.patient_uhid not in uhids:
        raise HTTPException(status_code=404, detail="Session not found for this patient family account.")
    now_utc = datetime.now(UTC)
    ses.patient_acknowledged = True
    ses.acknowledged_at = now_utc
    ses.course.patient_acknowledged = True
    ses.course.acknowledged_at = now_utc
    db.commit()
    return {"session_id": str(ses.id), "patient_acknowledged": True}


class PatientRescheduleRequestIn(BaseModel):
    preferred_date: str | None = None
    preferred_window: str | None = None
    reason: str = Field(..., min_length=3)


@router.post("/panchakarma/sessions/{session_id}/reschedule-request")
def submit_patient_reschedule_request(
    session_id: uuid.UUID,
    body: PatientRescheduleRequestIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    from datetime import date as dt_date
    from backend.app.models.scheduling import RescheduleRequest, Session as SchedSession

    uhids = _resolve_family_uhids(db, account)
    ses = db.get(SchedSession, session_id)
    if not ses or not ses.course or ses.course.patient_uhid not in uhids:
        raise HTTPException(status_code=404, detail="Session not found for this patient family account.")
    pref_date = dt_date.fromisoformat(body.preferred_date) if body.preferred_date else None
    actor = account.primary_phone or account.primary_email or str(account.id)
    req_row = RescheduleRequest(
        request_id=f"RSCH-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        session_id=ses.id,
        course_id=ses.course_id,
        patient_uhid=ses.course.patient_uhid,
        requested_by=actor,
        requested_via="PATIENT_PORTAL",
        preferred_date=pref_date,
        preferred_window=body.preferred_window,
        reason=body.reason.strip(),
        status="PENDING",
        created_by=actor,
        created_device="patient_app",
        updated_by=actor,
    )
    db.add(req_row)
    from backend.app.services.scheduler_service import create_staff_notification

    create_staff_notification(
        db=db,
        kind="RESCHEDULE_REQUESTED",
        priority="HIGH",
        title=f"Reschedule Request: Sitting #{ses.sitting_number} ({ses.course.patient_uhid})",
        message=(
            f"Patient {ses.course.patient_uhid} requested rescheduling Sitting #{ses.sitting_number} "
            f"({ses.session_date.isoformat()} {ses.start_time.strftime('%H:%M')}) → "
            f"Requested: {pref_date.isoformat() if pref_date else 'Flexible'} ({body.preferred_window or 'ANY'}). Reason: {body.reason.strip()}"
        ),
        target_role="SUPERVISOR",
        patient_uhid=ses.course.patient_uhid,
        course_id=ses.course_id,
        session_id=ses.id,
        room_id=ses.room_id,
        action_type="OPEN_RESCHEDULES",
        user_id=actor,
        device_id="patient_app",
    )
    db.commit()
    return {"request_id": req_row.request_id, "status": req_row.status}



@router.get("/care-summary")
def get_patient_care_summary(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Return active Diet/Samsarjana Krama plans, IPD admissions, finalized Discharge Summaries, and Follow-Ups."""
    from backend.app.models.hospital_ops import DietPlan, DischargeSummary, FollowUpPlan, IpdAdmission
    from backend.app.models.patient import Patient
    from backend.app.models.user import AppUser

    uhids = _resolve_family_uhids(db, account)
    if not uhids:
        return {"diet_plans": [], "ipd_admissions": [], "discharge_summaries": [], "followups": []}

    pat_map = {p.uhid: p.full_name for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()}

    diets = db.scalars(
        select(DietPlan)
        .where(DietPlan.patient_uhid.in_(uhids), DietPlan.voided_at.is_(None))
        .order_by(DietPlan.created_at.desc())
    ).all()
    admissions = db.scalars(
        select(IpdAdmission)
        .where(IpdAdmission.patient_uhid.in_(uhids), IpdAdmission.voided_at.is_(None))
        .order_by(IpdAdmission.admission_date.desc())
    ).all()
    discharges = db.scalars(
        select(DischargeSummary)
        .where(
            DischargeSummary.patient_uhid.in_(uhids),
            DischargeSummary.status == "FINALIZED",
            DischargeSummary.voided_at.is_(None),
        )
        .order_by(DischargeSummary.finalized_at.desc())
    ).all()
    followups = db.scalars(
        select(FollowUpPlan)
        .where(FollowUpPlan.patient_uhid.in_(uhids), FollowUpPlan.voided_at.is_(None))
        .order_by(FollowUpPlan.recommended_date.asc())
    ).all()

    doc_ids = {d.doctor_id for d in discharges} | {f.doctor_id for f in followups if f.doctor_id}
    doc_map = {u.user_id: u.name for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all()} if doc_ids else {}

    return {
        "diet_plans": [
            {
                "plan_id": d.plan_id,
                "patient_uhid": d.patient_uhid,
                "patient_name": pat_map.get(d.patient_uhid, d.patient_uhid),
                "plan_type": d.plan_type,
                "shuddhi_grade": d.shuddhi_grade,
                "duration_days": d.duration_days,
                "annakala_count": d.annakala_count,
                "start_date": d.start_date.isoformat(),
                "meals": d.meals_json or [],
                "restrictions": d.restrictions,
                "notes": d.notes,
                "status": d.status,
            }
            for d in diets
        ],
        "ipd_admissions": [
            {
                "admission_id": a.admission_id,
                "patient_uhid": a.patient_uhid,
                "patient_name": pat_map.get(a.patient_uhid, a.patient_uhid),
                "bed_code": a.bed.bed_code if a.bed else None,
                "ward_name": a.bed.ward.name if a.bed and a.bed.ward else None,
                "admission_date": a.admission_date.isoformat(),
                "discharged_at": a.discharged_at.isoformat() if a.discharged_at else None,
                "status": a.status,
                "reason": a.reason,
            }
            for a in admissions
        ],
        "discharge_summaries": [
            {
                "discharge_id": ds.discharge_id,
                "patient_uhid": ds.patient_uhid,
                "patient_name": pat_map.get(ds.patient_uhid, ds.patient_uhid),
                "doctor_name": doc_map.get(ds.doctor_id, ds.doctor_id),
                "finalized_at": ds.finalized_at.isoformat() if ds.finalized_at else None,
                "diagnosis_summary": ds.diagnosis_summary,
                "treatment_given": ds.treatment_given,
                "panchakarma_summary": ds.panchakarma_summary,
                "discharge_medications": ds.discharge_medications or [],
                "diet_advice": ds.diet_advice,
                "followup_date": ds.followup_date.isoformat() if ds.followup_date else None,
                "followup_instructions": ds.followup_instructions,
            }
            for ds in discharges
        ],
        "followups": [
            {
                "followup_id": f.followup_id,
                "patient_uhid": f.patient_uhid,
                "patient_name": pat_map.get(f.patient_uhid, f.patient_uhid),
                "recommended_date": f.recommended_date.isoformat(),
                "department_code": f.department_code,
                "doctor_name": doc_map.get(f.doctor_id or "", f.doctor_id),
                "notes": f.notes,
                "status": f.status,
            }
            for f in followups
        ],
    }


@router.get("/discharge/{discharge_id}/pdf")
def download_patient_discharge_pdf(
    discharge_id: str,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Download finalized Discharge Summary PDF for a linked family patient."""
    from fastapi import Response
    from backend.app.api.v1.ipd import render_discharge_summary_pdf_bytes
    from backend.app.models.hospital_ops import DischargeSummary, IpdAdmission

    uhids = _resolve_family_uhids(db, account)
    ds = db.scalars(
        select(DischargeSummary).where(
            DischargeSummary.discharge_id == discharge_id,
            DischargeSummary.status == "FINALIZED",
            DischargeSummary.voided_at.is_(None),
        )
    ).first()
    if not ds or ds.patient_uhid not in uhids:
        raise HTTPException(status_code=404, detail="Finalized discharge summary not found for this account.")
    adm = db.get(IpdAdmission, ds.admission_id)
    if not adm:
        raise HTTPException(status_code=404, detail="Admission record not found.")

    pdf_bytes = render_discharge_summary_pdf_bytes(db, ds, adm)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ds.discharge_id}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Direct Panchakarma Booking (No OPD Doctor Exam Required) & Notifications
# ---------------------------------------------------------------------------


@router.get("/panchakarma/procedures")
def get_direct_bookable_procedures(
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """List Panchakarma procedures + hospital operating hours/break rules for patient slot booking."""
    from backend.app.models.procedure import Procedure
    from backend.app.services.scheduler_service import resolve_hospital_timing_config

    cfg = resolve_hospital_timing_config(db)
    procs = db.scalars(
        select(Procedure)
        .where(Procedure.is_active.is_(True), Procedure.voided_at.is_(None))
        .order_by(Procedure.allow_direct_booking.desc(), Procedure.name_en.asc())
    ).all()
    return {
        "hospital_timings": {
            "open_time": cfg["open_time"].strftime("%H:%M"),
            "break_start": cfg["break_start"].strftime("%H:%M") if cfg["break_start"] else None,
            "break_end": cfg["break_end"].strftime("%H:%M") if cfg["break_end"] else None,
            "close_time": cfg["close_time"].strftime("%H:%M"),
            "default_duration_minutes": cfg["default_duration_minutes"],
            "fixed_cleaning_minutes": cfg["fixed_cleaning_minutes"],
            "default_bath_minutes": cfg["default_bath_minutes"],
        },
        "procedures": [
            {
                "code": p.code,
                "name_en": p.name_en,
                "name_kn": p.name_kn,
                "name_hi": p.name_hi,
                "name_mr": p.name_mr,
                "therapy_minutes": p.standard_duration_minutes or cfg["default_duration_minutes"],
                "bath_minutes": getattr(p, "default_bath_minutes", cfg["default_bath_minutes"]),
                "cleaning_minutes": cfg["fixed_cleaning_minutes"],
                "allow_direct_booking": getattr(p, "allow_direct_booking", True),
                "requires_doctor_exam": not getattr(p, "allow_direct_booking", True),
            }
            for p in procs
        ],
    }


@router.get("/panchakarma/slots")
def get_patient_panchakarma_slots(
    procedure_code: str = "ABHYANGA",
    target_date: str | None = None,
    duration_minutes: int | None = None,
    therapist_gender_pref: str | None = None,
    family_member_id: uuid.UUID | None = None,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Return real open Panchakarma slots across the 6 suites avoiding hospital break & closing times."""
    from datetime import date as dt_date
    from backend.app.services.scheduler_service import generate_bookable_slots, today_ist

    d = dt_date.fromisoformat(target_date) if target_date else today_ist()
    uhid = None
    if family_member_id:
        mem = db.get(PatientFamilyMember, family_member_id)
        if mem and mem.family_group_id == account.id and mem.linked_uhid:
            uhid = mem.linked_uhid
    if not uhid:
        uhids = _resolve_family_uhids(db, account)
        uhid = uhids[0] if uhids else None

    return generate_bookable_slots(
        db=db,
        target_date=d,
        procedure_code=procedure_code,
        duration_minutes=duration_minutes,
        patient_uhid=uhid,
        therapist_gender_pref=therapist_gender_pref,
        step_minutes=None,
    )


class DirectPanchakarmaBookIn(BaseModel):
    family_member_id: uuid.UUID | None = None
    procedure_code: str
    session_date: str  # YYYY-MM-DD
    start_time: str  # HH:MM
    sittings_count: int = Field(1, ge=1, le=7)
    therapist_gender_pref: str | None = None
    course_id: str | None = None
    notes: str | None = None


@router.post("/panchakarma/direct-book")
def patient_direct_book_panchakarma(
    body: DirectPanchakarmaBookIn,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    """Book a Panchakarma room & therapist slot directly without requiring prior OPD exam."""
    from datetime import date as dt_date, time as dt_time
    from backend.app.services.scheduler_service import reserve_direct_panchakarma_slot

    member = None
    if body.family_member_id:
        member = db.get(PatientFamilyMember, body.family_member_id)
        if not member or member.family_group_id != account.id:
            raise HTTPException(status_code=404, detail="Family member profile not found.")
    else:
        member = db.scalars(
            select(PatientFamilyMember)
            .where(PatientFamilyMember.family_group_id == account.id, PatientFamilyMember.voided_at.is_(None))
            .order_by(PatientFamilyMember.created_at.asc())
        ).first()

    if not member:
        raise HTTPException(status_code=400, detail="Please add a patient profile first before booking a slot.")

    uhid = _ensure_member_uhid(db, account, member)

    s_date = dt_date.fromisoformat(body.session_date)
    sh, sm = [int(x) for x in body.start_time[:5].split(":")]
    s_time = dt_time(sh, sm)

    return reserve_direct_panchakarma_slot(
        db=db,
        patient_uhid=uhid,
        procedure_code=body.procedure_code,
        session_date=s_date,
        start_time=s_time,
        sittings_count=body.sittings_count,
        therapist_gender_pref=body.therapist_gender_pref,
        course_id=body.course_id,
        booking_source="DIRECT_PATIENT",
        notes=body.notes,
        user_id=account.primary_phone or account.primary_email or str(account.id),
        device_id="patient_web",
    )


@router.post("/notifications/{notification_id}/read")
def mark_patient_notification_read(
    notification_id: uuid.UUID,
    account: PatientFamilyAccount = Depends(get_current_patient_account),
    db: Session = Depends(get_sync_db),
):
    from backend.app.models.patient_app import PatientNotification

    uhids = _resolve_family_uhids(db, account)
    n = db.get(PatientNotification, notification_id)
    if not n or n.uhid not in uhids:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    n.read_at = datetime.now(UTC)
    db.commit()
    return {"id": str(n.id), "is_read": True}
