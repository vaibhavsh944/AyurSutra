"""AyurSutra Reception Online Arrivals, Duplicate Screening, Atomic Check-in & Waiting-Room TV API.

PRD V2 Section 8.3 & Section 9:
- Reception Online Arrivals Queue:
    - Real-time updates (<2s LAN, <5s relay)
    - Unread count badge and soft 2-second highlight indicator
    - Filterable by department, status, and search query
- Duplicate Screening:
    - Runs Phase 1 duplicate scorer (phonetic key, trigram, edit distance)
    - Score >= 80: Blocking window (must link to existing UHID or record reason)
    - Score 60-79: Yellow advice warning bar
- Verbal Confirmation Tick:
    - Receptionist must read name and village or age aloud and tick 'Identity confirmed verbally'
    - 'Approve and check in' is strictly blocked until ticked (HTTP 422)
- Atomic Check-in (Single DB Transaction):
    - Mints Verhoeff UHID (or links existing)
    - Writes patient demographics, contact history, consent records
    - Calls Phase 1 create_visit to issue Visit ID and token
    - Sets preregistration status = VERIFIED_CHECKED_IN
    - Writes event log and broadcasts to live channel
- Waiting-Room TV Display (/display/opd-queue):
    - Read-only endpoint for wall screens
    - Zero-PII public display: Token, Colour, Symbol, Room, Doctor Name only
    - Next 5 tokens with wait timers (amber at 10m, red at 20m)
    - 4-language speech announcement texts
"""

from datetime import UTC, date, datetime, time, timezone
import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.services.permission import get_permissions_for_role
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.models.consent import ConsentFormVersion, ConsentRecord
from backend.app.models.event_log import EventLog
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.patient_app import (
    PatientFamilyAccount,
    PatientFamilyMember,
    PatientPreregistration,
)
from backend.app.models.visit import Visit
from backend.app.services.audit import sync_log_event
from backend.app.services.duplicate_service import compute_duplicate_score
from backend.app.services.id_service import generate_uhid
from backend.app.services.live_channel import live_manager
from backend.app.services.name_service import build_phonetic_key, transliterate_indic_to_latin
from backend.app.services.visit_service import (
    DuplicateActiveVisitError,
    create_visit,
    get_token_colour,
    get_token_symbol,
)

logger = logging.getLogger("ayursutra.reception")

router = APIRouter(prefix="/reception", tags=["reception"])
display_router = APIRouter(prefix="/display", tags=["display"])


# --- Schemas ---

class OnlineArrivalItem(BaseModel):
    prereg_id: str
    booking_ref: str
    patient_name: str
    gender: str
    age: int | None
    phone_masked: str
    patient_email: str | None = None
    source_channel: str
    department_code: str
    department_name: str
    requested_date: str | None
    preferred_date: str | None
    preferred_window: str | None = None
    symptom_category: str
    status: str
    created_at: str
    is_new: bool  # Arrived within last 10 minutes


class OnlineArrivalsResponse(BaseModel):
    items: list[OnlineArrivalItem]
    unread_count: int
    total_count: int


class DuplicateScreenRequest(BaseModel):
    prereg_id: str | None = None
    name: str = Field(..., min_length=1)
    gender: str
    age_years: int | None = None
    phone: str | None = None
    village_name: str | None = None
    father_husband_name: str | None = None


class DuplicateMatchItem(BaseModel):
    matched_uhid: str
    matched_name: str
    matched_gender: str
    matched_age: int | None
    matched_village: str | None
    score: int
    signals: dict[str, int]
    is_blocking: bool


class DuplicateScreenResponse(BaseModel):
    highest_score: int
    is_blocking: bool  # Score >= 80
    has_warning: bool  # Score 60-79
    matches: list[DuplicateMatchItem]


class AtomicCheckInRequest(BaseModel):
    prereg_id: str = Field(..., description="Staging pre-registration ID")
    identity_confirmed_verbally: bool = Field(
        ...,
        description="Receptionist confirmation that patient identity was verified aloud. Mandatory.",
    )
    link_existing_uhid: str | None = Field(
        None, description="Existing UHID if patient is returning or linked from duplicate match"
    )
    duplicate_override_reason: str | None = Field(
        None, description="Mandatory reason if duplicate score was >= 80 or same-day encounter override"
    )
    allow_duplicate_encounter: bool = Field(
        False, description="Allow creating a second same-day OPD visit with audit reason"
    )
    service_code: str = Field("OPD_PANCHAKARMA", description="Service requested")
    department_code: str = Field("PANCHAKARMA", description="OPD Department")
    doctor_id: str | None = Field(None, description="Specific doctor user_id or None for pool")
    assigned_doctor_id: str | None = Field(None, description="Specific doctor user_id or None for pool")
    payment_category_code: str = Field("SELF_PAY", description="Payment category code (e.g., SELF_PAY)")
    counter_code: str = Field("C1", description="Reception counter code (e.g., C1)")


class AtomicCheckInResponse(BaseModel):
    success: bool
    uhid: str
    visit_id: str
    token_number: int
    token_display: str
    token_colour: str
    token_symbol: str
    department_code: str
    department_name: str
    doctor_name: str
    room_number: str
    checked_in_at: str
    print_slip_payload: dict[str, Any]


class TvTokenItem(BaseModel):
    token_number: int
    token_display: str
    token_colour: str
    token_symbol: str
    room_number: str
    doctor_name: str
    wait_minutes: int
    timer_status: str  # NORMAL (<10m), AMBER (10-20m), RED (>20m)


class OpdQueueTvResponse(BaseModel):
    department_code: str
    department_name: str
    now_serving: TvTokenItem | None
    next_tokens: list[TvTokenItem]
    voice_prompts: dict[str, str]  # 4-language offline speech prompts
    last_updated: str


# Department display dictionary
DEPARTMENT_NAMES = {
    "KAYACHIKITSA": "Kayachikitsa (General Medicine)",
    "PANCHAKARMA": "Panchakarma (Detox & Rejuvenation)",
    "SHALYA_TANTRA": "Shalya Tantra (Ayurvedic Surgery & Kshar)",
    "SHALAKYA_TANTRA": "Shalakya Tantra (ENT & Eye)",
    "PRASUTI_STRI": "Prasuti & Stri Roga (Gynecology & Obstetrics)",
    "KAUMARABHRITYA": "Kaumarabhritya (Pediatrics)",
    "SWASTHAVRITTA": "Swasthavritta (Preventive & Yoga)",
}

ROOM_ASSIGNMENTS = {
    "KAYACHIKITSA": "Room 101",
    "PANCHAKARMA": "Room 102",
    "SHALYA_TANTRA": "Room 103",
    "SHALAKYA_TANTRA": "Room 104",
    "PRASUTI_STRI": "Room 105",
    "KAUMARABHRITYA": "Room 106",
    "SWASTHAVRITTA": "Room 107",
}


def mask_phone(phone: str | None) -> str:
    if not phone or len(phone) < 10:
        return "XXXXXX0000"
    return phone[:2] + "XXXXXX" + phone[-2:]


# --- Endpoints ---

@router.get("/online-arrivals", response_model=OnlineArrivalsResponse)
def get_online_arrivals(
    department_code: str | None = None,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("prereg:view", "queue:view", "patient:search")
    ),
):
    """List pending pre-registrations arriving from Patient App / Kiosk (PRD Section 8.3)."""
    query = select(PatientPreregistration).where(
        PatientPreregistration.status.in_(["SUBMITTED", "ARRIVED_LOBBY"])
    )
    if department_code:
        query = query.where(PatientPreregistration.department_code == department_code)

    query = query.order_by(PatientPreregistration.created_at.desc())
    records = db.execute(query).scalars().all()

    now = datetime.now(timezone.utc)
    items: list[OnlineArrivalItem] = []
    unread_count = 0

    for r in records:
        # Resolve member name & details
        patient_name = "Walk-in Patient"
        gender = "Unknown"
        age = None
        phone = r.mobile_phone

        if r.family_member_id:
            member = db.execute(
                select(PatientFamilyMember).where(PatientFamilyMember.id == r.family_member_id)
            ).scalar_one_or_none()
            if member:
                patient_name = member.full_name
                gender = member.gender or "Unknown"
                age = member.age_years
        elif r.payload_jsonb:
            patient_name = r.payload_jsonb.get("full_name") or r.payload_jsonb.get("name") or "Patient"
            gender = r.payload_jsonb.get("gender") or "Unknown"
            age = r.payload_jsonb.get("age_years") or r.payload_jsonb.get("age")

        created_dt = r.created_at
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)

        diff_minutes = (now - created_dt).total_seconds() / 60.0
        is_new = diff_minutes <= 10.0
        if is_new:
            unread_count += 1

        dept_code = r.payload_jsonb.get("department_code", "PANCHAKARMA") if r.payload_jsonb else "PANCHAKARMA"
        dept_name = DEPARTMENT_NAMES.get(dept_code, dept_code)
        symp = r.payload_jsonb.get("symptom_category", "GENERAL") if r.payload_jsonb else "GENERAL"
        pref_win = r.payload_jsonb.get("preferred_window") if r.payload_jsonb else None
        fam_email = None
        if r.family_group_id:
            acc_row = db.execute(
                select(PatientFamilyAccount.primary_email).where(PatientFamilyAccount.id == r.family_group_id)
            ).scalar_one_or_none()
            fam_email = acc_row

        items.append(
            OnlineArrivalItem(
                prereg_id=str(r.id),
                booking_ref=r.booking_ref,
                patient_name=patient_name,
                gender=gender,
                age=age,
                phone_masked=mask_phone(phone),
                patient_email=fam_email,
                source_channel=r.source_channel or "LAN_KIOSK",
                department_code=dept_code,
                department_name=dept_name,
                requested_date=r.requested_date.isoformat() if r.requested_date else None,
                preferred_date=r.requested_date.isoformat() if r.requested_date else None,
                preferred_window=pref_win,
                symptom_category=symp,
                status=r.status,
                created_at=created_dt.isoformat(),
                is_new=is_new,
            )
        )

    return OnlineArrivalsResponse(
        items=items,
        unread_count=unread_count,
        total_count=len(items),
    )


@router.post("/screen-duplicate", response_model=DuplicateScreenResponse)
def screen_duplicate_endpoint(
    req: DuplicateScreenRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("prereg:view", "queue:view", "patient:search")
    ),
):
    """Run Phase 1 duplicate scoring engine on intake candidate (PRD Section 8.3 & Section 5.3)."""
    # Fetch candidate patients and primary contacts in 2 bulk queries (avoid N+1 round-trips)
    patients = db.execute(select(Patient).where(Patient.voided_at.is_(None)).limit(500)).scalars().all()
    uhids = [p.uhid for p in patients]
    phone_by_uhid: dict[str, str] = {}
    if uhids:
        contacts = db.execute(
            select(PatientContact.patient_uhid, PatientContact.phone).where(
                PatientContact.patient_uhid.in_(uhids),
                PatientContact.is_primary == True,
            )
        ).all()
        for c_uhid, c_phone in contacts:
            if c_phone and c_uhid not in phone_by_uhid:
                phone_by_uhid[c_uhid] = c_phone

    highest_score = 0
    matches: list[DuplicateMatchItem] = []

    for cand in patients:
        cand_phone = phone_by_uhid.get(cand.uhid)

        score, signals = compute_duplicate_score(
            candidate=cand,
            name=req.name,
            gender=req.gender,
            dob=None,
            age_years=req.age_years,
            phone=req.phone,
            village_name=req.village_name,
            father_husband_name=req.father_husband_name,
        )
        # Boost exact phone match when provided directly from walk-in screen
        if req.phone and cand_phone:
            clean_req = "".join(ch for ch in req.phone if ch.isdigit())[-10:]
            clean_cand = "".join(ch for ch in cand_phone if ch.isdigit())[-10:]
            if clean_req and clean_req == clean_cand:
                signals["phone_exact"] = max(signals.get("phone_exact", 0), 50)
                score = max(score, 85 if score >= 35 else 75)

        if score > highest_score:
            highest_score = score

        if score >= 60:
            matches.append(
                DuplicateMatchItem(
                    matched_uhid=cand.uhid,
                    matched_name=cand.name_original,
                    matched_gender=cand.gender,
                    matched_age=cand.estimated_age_years,
                    matched_village=cand.father_husband_name,  # village or relation
                    score=score,
                    signals=signals,
                    is_blocking=score >= 80,
                )
            )

    matches.sort(key=lambda m: m.score, reverse=True)

    return DuplicateScreenResponse(
        highest_score=highest_score,
        is_blocking=highest_score >= 80,
        has_warning=60 <= highest_score < 80,
        matches=matches[:10],
    )


@router.post("/atomic-check-in", response_model=AtomicCheckInResponse)
def atomic_check_in_endpoint(
    req: AtomicCheckInRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("prereg:verify", "visit:create", "patient:create")
    ),
):
    """Perform atomic patient verification, UHID allocation, token minting, and live broadcast.

    PRD V2 Section 8.3:
    1. Mandatory check: Identity confirmed verbally MUST be True.
    2. Single atomic transaction:
       - Mint Verhoeff UHID or link existing
       - Record contact, consents, visit, token
       - Update preregistration status = VERIFIED_CHECKED_IN
       - Broadcast to reception, TV, and doctor queues
    """
    user, device, session = auth

    # Step 1: Mandatory Verbal Confirmation Tick
    if not req.identity_confirmed_verbally:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Identity confirmed verbally is required to approve and check in.",
        )

    # Step 2: Locate pre-registration
    prereg = db.execute(
        select(PatientPreregistration).where(PatientPreregistration.id == req.prereg_id)
    ).scalar_one_or_none()

    if not prereg:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pre-registration record '{req.prereg_id}' not found.",
        )

    if prereg.status == "VERIFIED_CHECKED_IN":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Pre-registration '{prereg.booking_ref}' is already checked in.",
        )

    # Resolve member/candidate demographic data
    name = "Patient"
    gender = "Other"
    age = 30
    phone = prereg.mobile_phone

    if prereg.family_member_id:
        member = db.execute(
            select(PatientFamilyMember).where(PatientFamilyMember.id == prereg.family_member_id)
        ).scalar_one_or_none()
        if member:
            name = member.full_name
            gender = member.gender or "Other"
            age = member.age_years or 30
    elif prereg.payload_jsonb:
        name = prereg.payload_jsonb.get("full_name") or prereg.payload_jsonb.get("name") or "Patient"
        gender = prereg.payload_jsonb.get("gender") or "Other"
        age = prereg.payload_jsonb.get("age_years") or prereg.payload_jsonb.get("age") or 30

    # Step 3: UHID resolution (Link or Mint)
    if req.link_existing_uhid:
        existing_patient = db.execute(
            select(Patient).where(Patient.uhid == req.link_existing_uhid)
        ).scalar_one_or_none()
        if not existing_patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Existing patient with UHID '{req.link_existing_uhid}' not found.",
            )
        patient_uhid = existing_patient.uhid
    else:
        # Validate DB chk_patient_name_len (>= 2 characters) before inserting
        clean_name = (name or "").strip()
        if len(clean_name) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Patient name '{clean_name}' is too short. Please enter a full name (at least 2 characters) before checking in.",
            )
        name = clean_name

        # Mint new valid Verhoeff UHID
        patient_uhid = generate_uhid(db)

        # Transliterate and build phonetic search keys
        name_latin = transliterate_indic_to_latin(name)
        phonetic_key = build_phonetic_key(name)

        # Ensure gender conforms to chk_patient_gender constraint (MALE, FEMALE, OTHER, PREFER_NOT_TO_SAY)
        clean_gender = (gender or "OTHER").upper()
        if clean_gender not in ["MALE", "FEMALE", "OTHER", "PREFER_NOT_TO_SAY"]:
            clean_gender = "OTHER"

        new_patient = Patient(
            uhid=patient_uhid,
            name_original=name,
            name_latin=name_latin,
            name_latin_status="auto",
            phonetic_key=phonetic_key,
            gender=clean_gender,
            dob_estimated=True,
            estimated_age_years=age,
            language="en",
            instruction_format="TEXT",
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
            version=1,
        )
        db.add(new_patient)
        db.flush()  # Persist patient so child foreign keys to patient.uhid succeed

        # Contact record (phone formatted to +91XXXXXXXXXX)
        contact_phone = phone
        if contact_phone and not contact_phone.startswith("+91"):
            digits = "".join(filter(str.isdigit, contact_phone))[-10:]
            contact_phone = f"+91{digits}"
        elif not contact_phone:
            contact_phone = "+919999999999"

        new_contact = PatientContact(
            patient_uhid=patient_uhid,
            phone=contact_phone,
            whose_phone="SELF",
            is_primary=True,
            valid_from=datetime.now(timezone.utc),
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
            version=1,
        )
        db.add(new_contact)

        # DPDP Consent record
        active_form = db.execute(
            select(ConsentFormVersion).where(ConsentFormVersion.status == "ACTIVE").limit(1)
        ).scalar_one_or_none()

        if active_form:
            consent_rec = ConsentRecord(
                patient_uhid=patient_uhid,
                consent_type="GENERAL_TREATMENT",
                form_version_id=active_form.id,
                language="en",
                granted=True,
                given_by_name=name,
                relation="SELF",
                witness_user_id=user.user_id,
                created_by=user.user_id,
                created_device=device.id,
                updated_by=user.user_id,
                version=1,
            )
            db.add(consent_rec)

        db.flush()

    # Step 4: Call Phase 1 create_visit for atomic Visit ID and daily counter token
    user_perms = get_permissions_for_role(db, user.role_id)
    selected_doc_id = req.assigned_doctor_id or req.doctor_id
    dept_service_map = {
        "PANCHAKARMA": "OPD_PANCHAKARMA",
        "SHALYA_TANTRA": "OPD_SHALYA",
        "KAYACHIKITSA": "OPD_KAYA_CHIKITSA",
    }
    effective_service = (
        dept_service_map.get(req.department_code, req.service_code)
        if req.service_code == "OPD_GENERAL" and req.department_code in dept_service_map
        else req.service_code
    )
    try:
        visit = create_visit(
            db=db,
            patient_uhid=patient_uhid,
            service_code=effective_service,
            visit_type="OPD",
            payment_category_code=req.payment_category_code,
            counter_code=req.counter_code,
            user_id=user.user_id,
            device_id=device.id,
            user_permissions=user_perms,
            who_answered="PATIENT",
            patient_kind="NEW" if not req.link_existing_uhid else "RETURNING",
            department_code=req.department_code,
            assigned_doctor_id=selected_doc_id,
            check_duplicate_active=True,
            allow_duplicate_encounter=req.allow_duplicate_encounter,
            duplicate_override_reason=req.duplicate_override_reason,
        )
    except DuplicateActiveVisitError as dv:
        ex = dv.existing_visit
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ACTIVE_VISIT_EXISTS",
                "message": str(dv),
                "existing_visit_id": ex.visit_id,
                "existing_token_display": f"{ex.token_series if ex.token_series != 'MAIN' else 'T'}-{ex.token_number:02d}",
                "existing_status": ex.status,
                "existing_department": ex.department_code or ex.service_code,
                "existing_doctor_name": dv.doctor_name or "Pool / Duty Physician",
            },
        ) from dv
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # Step 5: Mark pre-registration as checked in and link minted/existing UHID back to patient app
    prereg.status = "VERIFIED_CHECKED_IN"
    prereg.linked_uhid = patient_uhid
    prereg.verified_by = user.id
    prereg.verified_at = datetime.now(UTC)

    if prereg.family_member_id:
        member_row = db.execute(
            select(PatientFamilyMember).where(PatientFamilyMember.id == prereg.family_member_id)
        ).scalar_one_or_none()
        if member_row:
            member_row.linked_uhid = patient_uhid
            member_row.prereg_id = prereg.id
    elif prereg.family_group_id:
        family_members = db.execute(
            select(PatientFamilyMember).where(
                PatientFamilyMember.family_group_id == prereg.family_group_id,
                PatientFamilyMember.voided_at.is_(None),
            )
        ).scalars().all()
        for fm in family_members:
            if fm.full_name.strip().lower() == name.strip().lower():
                fm.linked_uhid = patient_uhid
                fm.prereg_id = prereg.id
                prereg.family_member_id = fm.id
                break

    # Forward patient's pre-booking preferred time window to PatientAvailability for Panchakarma Supervisor
    pref_win = (prereg.payload_jsonb or {}).get("preferred_window")
    if pref_win and str(pref_win).upper() in ("MORNING", "AFTERNOON", "FLEXIBLE"):
        from backend.app.models.scheduling import PatientAvailability
        pw = str(pref_win).upper()
        p_start = time(8, 0) if pw in ("MORNING", "FLEXIBLE") else time(12, 0)
        p_end = time(12, 0) if pw == "MORNING" else time(16, 30)
        existing_av = db.execute(
            select(PatientAvailability).where(
                PatientAvailability.patient_uhid == patient_uhid,
                PatientAvailability.voided_at.is_(None),
            )
        ).scalar_one_or_none()
        if not existing_av:
            db.add(PatientAvailability(
                patient_uhid=patient_uhid,
                available_days=["MON", "TUE", "WED", "THU", "FRI", "SAT"],
                preferred_start_time=p_start,
                preferred_end_time=p_end,
                blocked_dates=[],
                notes=f"Pre-booking window: {pw}",
                submitted_via="RECEPTION_CHECKIN",
                created_by=user.user_id,
                created_device=device.id,
                updated_by=user.user_id,
            ))

    # Step 6: Audit log event
    sync_log_event(
        session=db,
        entity_type="VISIT",
        entity_id=visit.visit_id,
        action="PATIENT_CHECKED_IN",
        user_id=user.user_id,
        device_id=device.id,
        new_value={
            "uhid": patient_uhid,
            "visit_id": visit.visit_id,
            "token_number": visit.token_number,
            "prereg_id": str(prereg.id),
            "booking_ref": prereg.booking_ref,
            "department_code": req.department_code,
            "verbal_confirmed": True,
        },
    )

    db.commit()

    # Step 7: Resolve token colour, symbol, doctor, room
    token_colour = get_token_colour(visit.token_number)
    token_symbol = get_token_symbol(visit.token_number)
    dept_name = DEPARTMENT_NAMES.get(req.department_code, req.department_code)
    room_number = ROOM_ASSIGNMENTS.get(req.department_code, "OPD Room 101")
    doctor_name = "OPD Duty Physician"
    if visit.assigned_doctor_id:
        assigned_doc = db.execute(select(AppUser).where(AppUser.user_id == visit.assigned_doctor_id)).scalar_one_or_none()
        doctor_name = assigned_doc.name if assigned_doc else visit.assigned_doctor_id

    token_display = f"T-{visit.token_number:03d}"
    checked_in_at = datetime.now(timezone.utc).isoformat()

    slip_payload = {
        "hospital_name": "AyurSutra Ayurvedic Hospital",
        "uhid": patient_uhid,
        "patient_name": name,
        "age_gender": f"{age}y / {gender}",
        "visit_id": visit.visit_id,
        "token_display": token_display,
        "token_colour": token_colour,
        "token_symbol": token_symbol,
        "department": dept_name,
        "room": room_number,
        "doctor": doctor_name,
        "payment_category": req.payment_category_code,
        "checked_in_at": checked_in_at,
    }

    return AtomicCheckInResponse(
        success=True,
        uhid=patient_uhid,
        visit_id=visit.visit_id,
        token_number=visit.token_number,
        token_display=token_display,
        token_colour=token_colour,
        token_symbol=token_symbol,
        department_code=req.department_code,
        department_name=dept_name,
        doctor_name=doctor_name,
        room_number=room_number,
        checked_in_at=checked_in_at,
        print_slip_payload=slip_payload,
    )


# --- Booking Reference Lookup Endpoint ---

class BookingLookupResponse(BaseModel):
    found: bool
    prereg_id: str | None = None
    booking_ref: str | None = None
    patient_name: str | None = None
    gender: str | None = None
    age: int | None = None
    phone_masked: str | None = None
    source_channel: str | None = None
    department_code: str | None = None
    department_name: str | None = None
    preferred_date: str | None = None
    status: str | None = None
    is_checked_in: bool = False


@router.get("/lookup-booking/{booking_ref}", response_model=BookingLookupResponse)
def lookup_booking_by_ref(
    booking_ref: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("prereg:view", "queue:view", "patient:search")
    ),
):
    """Look up any preregistration by booking reference — used by QR scanner at reception.

    Returns patient details regardless of status (SUBMITTED, ARRIVED_LOBBY, VERIFIED_CHECKED_IN, etc.)
    so the receptionist can see who is presenting even if they already checked in.
    """
    ref = booking_ref.strip().upper()
    record = db.execute(
        select(PatientPreregistration).where(PatientPreregistration.booking_ref == ref)
    ).scalar_one_or_none()

    if not record:
        return BookingLookupResponse(found=False)

    patient_name = "Walk-in Patient"
    gender = "Unknown"
    age = None
    phone = record.mobile_phone

    if record.family_member_id:
        member = db.execute(
            select(PatientFamilyMember).where(PatientFamilyMember.id == record.family_member_id)
        ).scalar_one_or_none()
        if member:
            patient_name = member.full_name
            gender = member.gender or "Unknown"
            age = member.age_years
    elif record.payload_jsonb:
        patient_name = (
            record.payload_jsonb.get("full_name")
            or record.payload_jsonb.get("name")
            or "Patient"
        )
        gender = record.payload_jsonb.get("gender") or "Unknown"
        age = record.payload_jsonb.get("age_years") or record.payload_jsonb.get("age")

    dept_code = record.payload_jsonb.get("department_code", "PANCHAKARMA") if record.payload_jsonb else "PANCHAKARMA"
    dept_name = DEPARTMENT_NAMES.get(dept_code, dept_code)

    is_checked_in = record.status in ("VERIFIED_CHECKED_IN", "CHECKED_IN", "IN_CONSULTATION", "COMPLETED")

    return BookingLookupResponse(
        found=True,
        prereg_id=str(record.id),
        booking_ref=record.booking_ref,
        patient_name=patient_name,
        gender=gender,
        age=age,
        phone_masked=mask_phone(phone) if phone else "***",
        source_channel=record.source_channel or "LAN_KIOSK",
        department_code=dept_code,
        department_name=dept_name,
        preferred_date=record.requested_date.isoformat() if record.requested_date else None,
        status=record.status,
        is_checked_in=is_checked_in,
    )


# --- Waiting Room TV Display Endpoint ---

@display_router.get("/opd-queue/{department_code}", response_model=OpdQueueTvResponse)
def get_opd_queue_tv_display(
    department_code: str,
    db: Session = Depends(get_sync_db),
):
    """Read-only waiting-room TV display for wall-mounted screens (PRD Section 9).

    Gate G6 Privacy Certification:
    Shows Token, Colour, Symbol, Room, Doctor name, and Next 5 tokens only.
    Strictly NO patient names, phone numbers, or clinical data!
    """
    dept_code = department_code.upper()
    dept_name = DEPARTMENT_NAMES.get(dept_code, f"Department of {dept_code.title()}")
    room_number = ROOM_ASSIGNMENTS.get(dept_code, "OPD Room 101")
    doctor_name = "OPD Duty Physician"

    # Query active visits for today
    today = date.today()
    start_of_today = datetime.combine(today, time.min, tzinfo=timezone.utc)
    end_of_today = datetime.combine(today, time.max, tzinfo=timezone.utc)
    visits = (
        db.execute(
            select(Visit)
            .where(
                Visit.check_in_time >= start_of_today,
                Visit.check_in_time <= end_of_today,
                Visit.voided_at.is_(None),
                Visit.status.in_(["CHECKED_IN", "WAITING", "IN_CONSULTATION", "CALLED"]),
            )
            .order_by(Visit.token_number.asc())
            .limit(10)
        )
        .scalars()
        .all()
    )

    doc_ids = {v.consulting_doctor_id or v.assigned_doctor_id for v in visits if (v.consulting_doctor_id or v.assigned_doctor_id)}
    doc_names: dict[str, str] = {}
    if doc_ids:
        for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all():
            doc_names[u.user_id] = u.name

    now = datetime.now(timezone.utc)
    now_serving: TvTokenItem | None = None
    next_tokens: list[TvTokenItem] = []

    for idx, v in enumerate(visits):
        token_col = get_token_colour(v.token_number)
        token_sym = get_token_symbol(v.token_number)
        t_disp = f"T-{v.token_number:03d}"

        # Wait timer calculation
        created_dt = v.created_at
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)
        wait_mins = max(0, int((now - created_dt).total_seconds() / 60.0))

        # Amber at 10m, red at 20m (PRD Section 9)
        if wait_mins >= 20:
            timer_status = "RED"
        elif wait_mins >= 10:
            timer_status = "AMBER"
        else:
            timer_status = "NORMAL"

        v_doc_id = v.consulting_doctor_id or v.assigned_doctor_id
        v_doc_name = doc_names.get(v_doc_id, doctor_name) if v_doc_id else doctor_name

        item = TvTokenItem(
            token_number=v.token_number,
            token_display=t_disp,
            token_colour=token_col,
            token_symbol=token_sym,
            room_number=room_number,
            doctor_name=v_doc_name,
            wait_minutes=wait_mins,
            timer_status=timer_status,
        )

        if idx == 0 and v.status in ("IN_CONSULTATION", "CALLED", "WAITING"):
            now_serving = item
        else:
            if len(next_tokens) < 5:
                next_tokens.append(item)

    # 4-language offline voice prompts for Call Next (Section 9 & 12.1)
    current_token_str = now_serving.token_display if now_serving else "Next"
    voice_prompts = {
        "en": f"Token number {current_token_str}, please proceed to {room_number}",
        "kn": f"ಟೋಕನ್ ಸಂಖ್ಯೆ {current_token_str}, ದಯವಿಟ್ಟು {room_number} ಗೆ ತೆರಳಿ",
        "hi": f"टोकन संख्या {current_token_str}, कृपया {room_number} में पधारें",
        "mr": f"टोकन क्रमांक {current_token_str}, कृपया {room_number} मध्ये जावे",
    }

    return OpdQueueTvResponse(
        department_code=dept_code,
        department_name=dept_name,
        now_serving=now_serving,
        next_tokens=next_tokens,
        voice_prompts=voice_prompts,
        last_updated=now.isoformat(),
    )


@router.get("/panchakarma-arrivals")
def list_panchakarma_arrivals(
    target_date: date | None = Query(None),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:create")),
) -> list[dict[str, Any]]:
    """List scheduled Panchakarma therapy sittings for reception arrival check-in."""
    from backend.app.models.procedure import Procedure
    from backend.app.models.scheduling import Course, Resource, Session as SchedSession

    day = target_date or datetime.now().astimezone().date()
    sessions = db.scalars(
        select(SchedSession)
        .where(
            SchedSession.session_date == day,
            SchedSession.status != "CANCELLED",
            SchedSession.voided_at.is_(None),
        )
        .order_by(SchedSession.start_time.asc())
    ).all()
    if not sessions:
        return []

    cids = list({s.course_id for s in sessions})
    courses = {c.id: c for c in db.scalars(select(Course).where(Course.id.in_(cids))).all()}
    uhids = list({c.patient_uhid for c in courses.values()})
    pats = {p.uhid: p for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()} if uhids else {}
    procs = {pr.code: pr.name_en for pr in db.scalars(select(Procedure)).all()}
    res_map = {r.id: r.name for r in db.scalars(select(Resource)).all()}

    items: list[dict[str, Any]] = []
    for s in sessions:
        c = courses.get(s.course_id)
        if not c:
            continue
        pat = pats.get(c.patient_uhid)
        items.append({
            "session_id": str(s.id),
            "session_code": s.session_id,
            "course_id": c.course_id,
            "patient_uhid": c.patient_uhid,
            "patient_name": pat.name_original if pat else c.patient_uhid,
            "procedure_code": c.procedure_code,
            "procedure_name": procs.get(c.procedure_code, c.procedure_code),
            "sitting_number": s.sitting_number,
            "total_sittings": c.total_sittings,
            "session_date": s.session_date.isoformat(),
            "start_time": s.start_time.strftime("%H:%M"),
            "end_time": s.end_time.strftime("%H:%M"),
            "room_name": res_map.get(s.room_id, "Therapy Room"),
            "therapist_name": res_map.get(s.therapist_id, "Therapist"),
            "status": s.status,
            "patient_acknowledged": bool(getattr(s, "patient_acknowledged", False)),
        })
    return items


@router.post("/panchakarma-arrivals/{session_id}/arrive")
def mark_panchakarma_arrived_by_reception(
    session_id: UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("visit:create")),
) -> dict[str, Any]:
    """Reception marks a scheduled Panchakarma sitting as ARRIVED and directs patient to their therapy room."""
    from backend.app.services.floor_service import record_session_tap

    user, device, _ = auth
    ses = record_session_tap(
        db=db,
        session_id=session_id,
        event_type="ARRIVED",
        user_id=user.user_id,
        device_id=device.id,
        notes="Checked in at Reception Desk for Panchakarma sitting",
    )
    return {"session_id": str(ses.id), "status": ses.status}


@router.get("/previous-patients")
def get_previous_patients(
    q: str = Query("", max_length=80),
    limit: int = Query(100, ge=1, le=300),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("patient:search")),
) -> dict[str, Any]:
    """Return all registered patients with visit history & Panchakarma course summary (bulk queries)."""
    from backend.app.models.patient import PatientContact
    from backend.app.models.scheduling import Course
    from backend.app.models.visit import Visit
    from sqlalchemy import desc, func

    pat_q = select(Patient).where(Patient.voided_at.is_(None))
    if q.strip():
        like_term = f"%{q.strip()}%"
        pat_q = pat_q.where(
            (Patient.name_original.ilike(like_term))
            | (Patient.name_latin.ilike(like_term))
            | (Patient.uhid.ilike(like_term))
        )
    patients = db.scalars(pat_q.order_by(desc(Patient.created_at)).limit(limit)).all()
    if not patients:
        return {"items": [], "total_count": 0}

    uhids = [p.uhid for p in patients]

    # Bulk phone lookup
    contacts = db.scalars(
        select(PatientContact).where(
            PatientContact.patient_uhid.in_(uhids),
            PatientContact.voided_at.is_(None),
        )
    ).all()
    phone_map: dict[str, str] = {}
    for c in contacts:
        if c.patient_uhid not in phone_map or c.is_primary:
            phone_map[c.patient_uhid] = mask_phone(c.phone)

    # Bulk visit stats
    visit_rows = db.execute(
        select(
            Visit.patient_uhid,
            func.count(Visit.id).label("total_visits"),
            func.max(Visit.check_in_time).label("last_visit_at"),
        )
        .where(Visit.patient_uhid.in_(uhids), Visit.voided_at.is_(None))
        .group_by(Visit.patient_uhid)
    ).all()
    visit_map = {r.patient_uhid: (int(r.total_visits or 0), r.last_visit_at) for r in visit_rows}

    # Bulk latest visit type
    last_visit_type_map: dict[str, str] = {}
    recent_visits = db.scalars(
        select(Visit)
        .where(Visit.patient_uhid.in_(uhids), Visit.voided_at.is_(None))
        .order_by(desc(Visit.check_in_time))
    ).all()
    for v in recent_visits:
        if v.patient_uhid not in last_visit_type_map:
            last_visit_type_map[v.patient_uhid] = v.visit_type or "OPD"

    # Bulk Panchakarma course stats
    courses = db.scalars(
        select(Course).where(Course.patient_uhid.in_(uhids), Course.voided_at.is_(None))
    ).all()
    course_map: dict[str, list[int]] = {}
    for c in courses:
        arr = course_map.setdefault(c.patient_uhid, [0, 0, 0])
        arr[0] += 1
        arr[1] += int(c.completed_sittings or 0)
        arr[2] += int(c.total_sittings or 0)

    items: list[dict[str, Any]] = []
    for p in patients:
        tv, last_at = visit_map.get(p.uhid, (0, None))
        c_count, c_done, c_total = course_map.get(p.uhid, [0, 0, 0])
        items.append({
            "uhid": p.uhid,
            "name": p.name_original or p.name_latin or p.uhid,
            "age": p.estimated_age_years,
            "gender": p.gender or "UNKNOWN",
            "phone_masked": phone_map.get(p.uhid, "—"),
            "registered_at": p.created_at.strftime("%Y-%m-%d") if p.created_at else None,
            "total_visits": tv,
            "last_visit_date": last_at.strftime("%Y-%m-%d") if last_at else None,
            "last_visit_type": last_visit_type_map.get(p.uhid),
            "total_courses": c_count,
            "completed_sittings": c_done,
            "total_sittings": c_total,
            "status": p.status or "ACTIVE",
        })

    return {"items": items, "total_count": len(items)}
