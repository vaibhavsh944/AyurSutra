"""Phase 1 Patient Registration, Consents, Visits, and Live Queue API Endpoints.

PRD Phase 1 Section 4, Section 5, Section 6, Section 9:
- Search: QR, UHID, Phone, Name, Village (no auto-select, logged without raw text)
- Create patient: duplicate check (advisory lock, score >= 80 blocking gate)
- Demographic update: reason code required, optimistic locking, phone history kept
- Consents: 4 types, version check, append-only withdrawal, research opt-out
- Visit Check In: verbal confirmation gate, VIP supervisor rule, daily tokens, 80mm thermal slip
- Live Queue: priority sort, Left Without Seen
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import (
    AdminVillageApproval,
    Attendant,
    Patient,
    PatientAddress,
    PatientContact,
)
from backend.app.models.reference import (
    Service,
)
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.registration import (
    ConsentRecordRequest,
    ConsentWithdrawRequest,
    ContactAddRequest,
    DoctorReassignRequest,
    PatientCreate,
    PatientDemographicUpdate,
    PatientDetailResponse,
    PatientSearchItem,
    QueueItemResponse,
    VisitCreateRequest,
    VisitResponse,
)
from backend.app.services.audit import sync_log_event
from backend.app.services.consent_service import (
    get_active_consent_forms,
    get_patient_consent_summary,
    record_consent,
    withdraw_consent,
)
from backend.app.services.duplicate_service import (
    acquire_phonetic_advisory_lock,
    check_duplicates,
    record_duplicate_decision,
)
from backend.app.services.id_service import generate_uhid
from backend.app.services.name_service import (
    build_phonetic_key,
    search_patients,
    transliterate_indic_to_latin,
)
from backend.app.services.permission import (
    get_permissions_for_role,
    has_permission,
    mask_phone,
)
from backend.app.services.print_service import execute_print
from backend.app.services.visit_service import (
    DuplicateActiveVisitError,
    create_visit,
    get_live_queue,
    mark_left_without_seen,
    reassign_visit_doctor,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(tags=["Patient Registration & Visits"])


def _normalize_gender(g: str) -> str:
    val = g.strip().upper()
    if val in ("M", "MALE"):
        return "MALE"
    if val in ("F", "FEMALE"):
        return "FEMALE"
    if val in ("O", "OTHER"):
        return "OTHER"
    return val


def _normalize_whose_phone(w: str | None) -> str:
    if not w:
        return "SELF"
    val = w.strip().upper()
    if val in ("OTHER_RELATIVE", "RELATIVE"):
        return "RELATIVE"
    if val in ("SELF", "SPOUSE", "CHILD", "NEIGHBOUR", "OTHER"):
        return val
    return "OTHER"


# --- 1. Patient Search (PRD Section 4.1, 5.2, 9) ---


@router.get(
    "/patients/search",
    response_model=list[PatientSearchItem],
    summary="Search patients with phonetic and spelling tolerance",
)
def search_patients_endpoint(
    q: str = Query(
        ..., min_length=2, description="Search term: QR payload, UHID, phone (4+ digits), or name"
    ),
    limit: int = Query(10, ge=1, le=20, description="Max results (default 10)"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:search")),
) -> list[PatientSearchItem]:
    """Search patients. Never auto-selects. Logged without raw search text (PRD Section 5.2)."""
    user, _, device = auth

    results = search_patients(db, query_text=q, limit=limit)

    # Audit search event without raw search text (PRD Section 5.2 & Section 12)
    sync_log_event(
        session=db,
        entity_type="patient_search",
        entity_id=str(uuid.uuid4()),
        action="PATIENT_SEARCH",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"result_count": len(results)},
    )
    db.commit()

    return [PatientSearchItem(**r) for r in results]


# --- 2. Patient Details & Record View (PRD Section 3 & 5.2) ---


@router.get(
    "/patients/{uhid}",
    response_model=PatientDetailResponse,
    summary="Get patient demographic and contact details",
)
def get_patient_by_uhid(
    uhid: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:search")),
) -> PatientDetailResponse:
    """Retrieve patient record. Non-reception roles see phone masked to last 4 digits (PRD Section 3)."""
    user, _, device = auth

    stmt = select(Patient).where(Patient.uhid == uhid, Patient.voided_at.is_(None))
    patient = db.scalars(stmt).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient '{uhid}' not found."
        )

    # Audit record view (PRD Section 5.2)
    sync_log_event(
        session=db,
        entity_type="patient",
        entity_id=patient.uhid,
        action="RECORD_VIEW",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"uhid": patient.uhid},
    )
    db.commit()

    can_view_full_phone = has_permission(db, user.role_id, "patient:view_full_phone")
    primary_phone = None
    whose_phone = None
    contact_history = []
    for c in patient.contacts:
        p_str = c.phone if can_view_full_phone else mask_phone(c.phone)
        contact_history.append(
            {
                "phone": p_str,
                "whose_phone": c.whose_phone,
                "is_primary": c.is_primary,
                "valid_from": c.valid_from.isoformat(),
                "valid_to": c.valid_to.isoformat() if c.valid_to else None,
            }
        )
        if c.is_primary and c.valid_to is None:
            primary_phone = p_str
            whose_phone = c.whose_phone

    village_name = None
    taluka_name = None
    district_name = None
    state_name = None
    if patient.addresses:
        addr = patient.addresses[0]
        village_name = addr.free_text_village or (
            addr.village.name if hasattr(addr, "village") and addr.village else None
        )
        taluka_name = addr.taluka.name if hasattr(addr, "taluka") and addr.taluka else None
        district_name = addr.district.name if hasattr(addr, "district") and addr.district else None
        state_name = addr.state.name if hasattr(addr, "state") and addr.state else None

    return PatientDetailResponse(
        uhid=patient.uhid,
        name_original=patient.name_original,
        name_latin=patient.name_latin,
        name_latin_status=patient.name_latin_status,
        gender=patient.gender,
        dob=patient.dob,
        dob_estimated=patient.dob_estimated,
        estimated_age_years=patient.estimated_age_years,
        language=patient.language,
        instruction_format=patient.instruction_format,
        status=patient.status,
        phone=primary_phone,
        whose_phone=whose_phone,
        village=village_name,
        taluka=taluka_name,
        district=district_name,
        state=state_name,
        contacts_history=contact_history,
    )


# --- 3. New Patient Registration (PRD Section 4.2, 4.3, 5.3, 5.4, 9) ---


@router.post(
    "/patients",
    response_model=PatientDetailResponse,
    summary="Register new patient with duplicate prevention",
)
def create_patient_endpoint(
    body: PatientCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:create")),
) -> PatientDetailResponse:
    """Create new patient. Takes advisory lock on phonetic key. Enforces duplicate check (PRD Section 5.3)."""
    user, _, device = auth

    # 1. Under-18 Attendant Rule (PRD Section 4.3 & Section 12)
    age = body.estimated_age_years
    if body.dob and age is None:
        today = datetime.now(UTC).date()
        age = (
            today.year - body.dob.year - ((today.month, today.day) < (body.dob.month, body.dob.day))
        )

    if age is not None and age < 18:
        if not body.attendant_name or not body.attendant_relation:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Attendant name and relation are mandatory for patients under 18 years (PRD Section 4.3 & 12).",
            )

    # 2. Phonetic Key & Latin Transliteration
    phonetic_key = build_phonetic_key(body.name)
    latin_name = transliterate_indic_to_latin(body.name)

    # 3. Acquire database transaction advisory lock on phonetic key (PRD Section 5.4)
    acquire_phonetic_advisory_lock(db, phonetic_key)

    # 4. Check for duplicates
    normalized_gender = _normalize_gender(body.gender)
    duplicates = check_duplicates(
        db=db,
        name=body.name,
        gender=normalized_gender,
        dob=body.dob,
        age_years=body.estimated_age_years,
        phone=body.phone,
        father_husband_name=body.father_husband_name,
    )

    # If strong match (score >= 80) and no decision provided -> Block saving
    if duplicates and duplicates[0].score >= 80 and not body.duplicate_choice:
        top_match = duplicates[0]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_PATIENT_SUSPECTED",
                "message": "Potential duplicate patient found. Reception decision required before saving.",
                "matched_uhid": top_match.matched_uhid,
                "matched_name": top_match.matched_name,
                "score": top_match.score,
                "signals": top_match.signals,
                "is_blocking": True,
            },
        )

    # 5. Generate UHID
    uhid = generate_uhid(db)

    # 6. Insert Patient
    patient = Patient(
        uhid=uhid,
        name_original=body.name,
        name_latin=latin_name,
        name_latin_status="auto",
        phonetic_key=phonetic_key,
        father_husband_name=body.father_husband_name,
        gender=_normalize_gender(body.gender),
        dob=body.dob,
        dob_estimated=(body.dob is None),
        estimated_age_years=age,
        no_phone_reason=body.no_phone_reason,
        language=body.language,
        instruction_format=body.instruction_format,
        referral_source=body.referral_source,
        blood_group=body.blood_group,
        status="ACTIVE",
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(patient)
    db.flush()

    # 7. Insert Contact (if phone given)
    if body.phone:
        digits = "".join(ch for ch in body.phone if ch.isdigit())
        if len(digits) == 10:
            normalized_phone = f"+91{digits}"
        elif len(digits) == 11 and digits.startswith("0"):
            normalized_phone = f"+91{digits[1:]}"
        elif len(digits) == 12 and digits.startswith("91"):
            normalized_phone = f"+{digits}"
        elif body.phone.strip().startswith("+") and 10 <= len(digits) <= 15:
            normalized_phone = f"+{digits}"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid 10-digit mobile number (e.g. 9876543210 or +919876543210).",
            )
        contact = PatientContact(
            patient_uhid=uhid,
            phone=normalized_phone,
            whose_phone=_normalize_whose_phone(body.whose_phone),
            is_primary=True,
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(contact)

    # 8. Insert Attendant (if minor, elderly, or provided)
    if body.attendant_name and body.attendant_relation:
        attendant = Attendant(
            patient_uhid=uhid,
            name=body.attendant_name,
            relation=body.attendant_relation,
            phone=body.attendant_phone,
            is_legal_representative=(age is not None and age < 18),
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(attendant)

    # 9. Insert Address (if state/district/taluka provided)
    if body.state_id and body.district_id and body.taluka_id:
        address = PatientAddress(
            patient_uhid=uhid,
            state_id=body.state_id,
            district_id=body.district_id,
            taluka_id=body.taluka_id,
            village_id=body.village_id,
            free_text_village=body.free_text_village,
            created_by=user.user_id,
            created_device=device.id,
            updated_by=user.user_id,
        )
        db.add(address)

        # If free_text_village provided, queue for ADMIN approval (PRD Section 5.7)
        if body.free_text_village and not body.village_id:
            approval_item = AdminVillageApproval(
                patient_uhid=uhid,
                free_text_village=body.free_text_village,
                taluka_id=body.taluka_id,
                status="PENDING",
                created_by=user.user_id,
                created_device=device.id,
                updated_by=user.user_id,
            )
            db.add(approval_item)

    # 10. Record duplicate decision if user overrode warning
    if body.duplicate_choice and body.matched_uhid:
        record_duplicate_decision(
            db=db,
            matched_uhid=body.matched_uhid,
            score=duplicates[0].score if duplicates else 80,
            choice=body.duplicate_choice,
            reason=body.duplicate_reason or "DIFFERENT_PERSON",
            user_id=user.user_id,
            device_id=device.id,
            patient_uhid=uhid,
        )

    # 11. Event log
    sync_log_event(
        session=db,
        entity_type="patient",
        entity_id=uhid,
        action="PATIENT_CREATE",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"uhid": uhid, "name_latin": latin_name},
    )
    db.commit()

    return get_patient_by_uhid(uhid=uhid, db=db, auth=auth)


# --- 4. Update Demographics (PRD Section 4.8 & 9) ---


@router.patch(
    "/patients/{uhid}",
    response_model=PatientDetailResponse,
    summary="Update patient demographics with audit trail",
)
def update_demographics_endpoint(
    uhid: str,
    body: PatientDemographicUpdate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("patient:update_demographics")
    ),
) -> PatientDetailResponse:
    """Correct patient demographics. Stores reason code, old and new values (PRD Section 4.8)."""
    user, _, device = auth

    stmt = select(Patient).where(Patient.uhid == uhid, Patient.voided_at.is_(None))
    patient = db.scalars(stmt).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient '{uhid}' not found."
        )

    old_vals = {
        "name": patient.name_original,
        "dob": patient.dob.isoformat() if patient.dob else None,
        "age": patient.estimated_age_years,
        "language": patient.language,
    }

    if body.name is not None:
        patient.name_original = body.name
        patient.name_latin = transliterate_indic_to_latin(body.name)
        patient.phonetic_key = build_phonetic_key(body.name)
        patient.name_latin_status = "confirmed"

    if body.father_husband_name is not None:
        patient.father_husband_name = body.father_husband_name

    if body.gender is not None:
        patient.gender = _normalize_gender(body.gender)

    if body.dob is not None:
        patient.dob = body.dob
        patient.dob_estimated = False

    if body.estimated_age_years is not None:
        patient.estimated_age_years = body.estimated_age_years
        patient.dob_estimated = True

    if body.language is not None:
        patient.language = body.language

    if body.instruction_format is not None:
        patient.instruction_format = body.instruction_format

    patient.updated_by = user.user_id
    patient.version += 1

    new_vals = {
        "name": patient.name_original,
        "dob": patient.dob.isoformat() if patient.dob else None,
        "age": patient.estimated_age_years,
        "language": patient.language,
    }

    sync_log_event(
        session=db,
        entity_type="patient",
        entity_id=patient.uhid,
        action="DEMOGRAPHICS_UPDATE",
        user_id=user.user_id,
        device_id=device.id,
        old_value=old_vals,
        new_value=new_vals,
        reason_code=body.reason_code,
    )
    db.commit()

    return get_patient_by_uhid(uhid=uhid, db=db, auth=auth)


# --- 5. Add / Change Phone Contact (PRD Section 4.1 Step 4 & Section 4.8) ---


@router.post(
    "/patients/{uhid}/contacts",
    summary="Add or update mobile number, preserving phone history",
)
def add_patient_contact_endpoint(
    uhid: str,
    body: ContactAddRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("patient:update_demographics")
    ),
) -> dict[str, Any]:
    """Change phone number. Closes old contact with valid_to; history kept (PRD Section 4.8)."""
    user, _, device = auth

    stmt = select(Patient).where(Patient.uhid == uhid, Patient.voided_at.is_(None))
    patient = db.scalars(stmt).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient '{uhid}' not found."
        )

    now = datetime.now(UTC)

    # Close previous primary contacts
    for c in patient.contacts:
        if c.is_primary and c.valid_to is None:
            c.is_primary = False
            c.valid_to = now
            c.updated_by = user.user_id

    new_contact = PatientContact(
        patient_uhid=uhid,
        phone=body.phone,
        whose_phone=_normalize_whose_phone(body.whose_phone),
        is_primary=True,
        valid_from=now,
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(new_contact)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="patient_contact",
        entity_id=str(new_contact.id),
        action="CONTACT_UPDATED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"phone": body.phone, "whose_phone": body.whose_phone},
    )
    db.commit()

    return {"status": "success", "phone": body.phone, "is_primary": True}


# --- 6. Consents API (PRD Section 4.5 & 9) ---


@router.get("/consents/current", summary="Get current active consent form versions")
def get_current_consents_endpoint(
    language: str = Query("kn", description="Target language (kn, en, hi, mr)"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("consent:record")),
) -> list[dict[str, Any]]:
    """Retrieve active legal consent versions with titles and text."""
    forms = get_active_consent_forms(db, language=language)
    return [
        {
            "id": str(f.id),
            "consent_type": f.consent_type,
            "version_tag": f.version_tag,
            "language": f.language,
            "title": f.title,
            "content_text": f.content_text,
            "has_audio": f.audio_attachment_id is not None,
            "is_test_only": f.is_test_only,
        }
        for f in forms
    ]


@router.get("/patients/{uhid}/consents/summary", summary="Check patient consent compliance")
def get_patient_consent_summary_endpoint(
    uhid: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("consent:record")),
) -> dict[str, Any]:
    """Check if required consents are missing or older than current active version."""
    return get_patient_consent_summary(db, uhid=uhid)


@router.post("/patients/{uhid}/consents", summary="Record patient consent")
def record_patient_consent_endpoint(
    uhid: str,
    body: ConsentRecordRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("consent:record")),
) -> dict[str, Any]:
    """Record patient or attendant consent grant or refusal (PRD Section 4.5)."""
    user, _, device = auth
    patient_row = db.scalars(
        select(Patient).where(Patient.uhid == uhid.strip().upper(), Patient.voided_at.is_(None))
    ).first()
    if not patient_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient '{uhid}' not found. Please verify the UHID or register the patient first.",
        )

    rec = record_consent(
        db=db,
        uhid=patient_row.uhid,
        consent_type=body.consent_type,
        form_version_id=body.form_version_id,
        language=body.language,
        granted=body.granted,
        given_by_name=body.given_by_name,
        relation=body.relation,
        witness_user_id=user.user_id,
        device_id=device.id,
        representative_reason=body.representative_reason,
    )
    db.commit()
    return {
        "status": "success",
        "id": str(rec.id),
        "consent_type": rec.consent_type,
        "granted": rec.granted,
    }


@router.post("/patients/{uhid}/consents/{consent_type}/withdraw", summary="Withdraw consent")
def withdraw_patient_consent_endpoint(
    uhid: str,
    consent_type: str,
    body: ConsentWithdrawRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("consent:withdraw")),
) -> dict[str, Any]:
    """Withdraw a previously granted consent. Adds new row, earlier row kept (PRD Section 4.5)."""
    user, _, device = auth

    try:
        rec = withdraw_consent(
            db=db,
            uhid=uhid,
            consent_type=consent_type,
            reason=body.reason,
            witness_user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()
        return {"status": "withdrawn", "id": str(rec.id), "consent_type": consent_type}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


# --- 7. Visits & Check-In (PRD Section 4.1, 4.4, 4.6, 6.2, 9) ---


@router.post(
    "/visits",
    response_model=VisitResponse,
    summary="Check in patient, issue visit ID and token, render slip",
)
def check_in_visit_endpoint(
    body: VisitCreateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("visit:create", "visit:set_vip")
    ),
) -> VisitResponse:
    """Check in patient. Verbal verification gate must be ticked (PRD Section 4.1 Step 3 & 12)."""
    user, _, device = auth

    # Verbal Identity Confirmation Gate (PRD Section 4.1 Step 3 & Section 12)
    if not body.verbal_identity_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Check In cannot proceed until verbal identity confirmation is verified (PRD Section 4.1 Step 3).",
        )

    # Consent check: ensure required consents exist
    summary = get_patient_consent_summary(db, body.patient_uhid)
    if summary["needs_consent_update"]:
        raise HTTPException(
            status_code=status.HTTP_428_PRECONDITION_REQUIRED,
            detail={
                "code": "CONSENT_REQUIRED",
                "message": "Required patient consents are missing or outdated. Open consent screen first.",
                "missing": summary["missing_required"],
                "older": summary["older_versions"],
            },
        )

    # Extract user permissions for VIP validation
    perms = get_permissions_for_role(db, user.role_id)

    try:
        visit = create_visit(
            db=db,
            patient_uhid=body.patient_uhid,
            service_code=body.service_code,
            visit_type=body.visit_type,
            payment_category_code=body.payment_category_code,
            counter_code=body.counter_code,
            user_id=user.user_id,
            device_id=device.id,
            user_permissions=perms,
            priority_reason_code=body.priority_reason_code,
            who_answered=body.who_answered,
            flow_started_at=body.flow_started_at,
            check_in_pressed_at=body.check_in_pressed_at,
            patient_kind=body.patient_kind,
            department_code=body.department_code,
            assigned_doctor_id=body.assigned_doctor_id,
            check_duplicate_active=True,
            allow_duplicate_encounter=body.allow_duplicate_encounter,
            duplicate_override_reason=body.duplicate_override_reason,
        )
    except DuplicateActiveVisitError as dv:
        ex = dv.existing_visit
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ACTIVE_VISIT_EXISTS",
                "message": str(dv),
                "existing_visit_id": ex.visit_id,
                "existing_token_number": ex.token_number,
                "existing_token_display": f"{ex.token_series if ex.token_series != 'MAIN' else 'T'}-{ex.token_number:02d}",
                "existing_status": ex.status,
                "existing_department": ex.department_code or ex.service_code,
                "existing_doctor_id": ex.assigned_doctor_id,
                "existing_doctor_name": dv.doctor_name or "Pool / Duty Physician",
            },
        ) from dv
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe)) from pe
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve)) from ve

    # Fetch patient & assigned doctor details for slip
    patient = db.scalars(select(Patient).where(Patient.uhid == body.patient_uhid)).first()
    assert patient is not None

    assigned_doc_name = None
    if visit.assigned_doctor_id:
        doc_obj = db.scalars(select(AppUser).where(AppUser.user_id == visit.assigned_doctor_id)).first()
        assigned_doc_name = doc_obj.name if doc_obj else visit.assigned_doctor_id

    service_obj = db.scalars(select(Service).where(Service.code == body.service_code)).first()
    service_name = service_obj.name_en if service_obj else body.service_code
    next_place = assigned_doc_name or (service_obj.next_place_en if service_obj else "Consultation Room")

    # Render Thermal Slip 80mm
    slip_data = {
        "name": patient.name_original,
        "age": patient.estimated_age_years,
        "gender": patient.gender,
        "uhid": patient.uhid,
        "visit_id": visit.visit_id,
        "service_name": service_name,
        "next_place": next_place,
        "token_number": visit.token_number,
        "token_series": visit.token_series,
        "token_colour": visit.token_colour,
        "token_symbol": visit.token_symbol,
    }

    print_res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="patient_visit_slip",
        document_type="thermal_slip_80mm",
        language=patient.language,
        context_reference=f"visit:{visit.visit_id}",
        data=slip_data,
        is_reprint_requested=False,
    )
    db.commit()

    return VisitResponse(
        visit_id=visit.visit_id,
        patient_uhid=visit.patient_uhid,
        token_number=visit.token_number,
        token_series=visit.token_series,
        token_colour=visit.token_colour,
        token_symbol=visit.token_symbol,
        service_code=visit.service_code,
        department_code=visit.department_code,
        assigned_doctor_id=visit.assigned_doctor_id,
        assigned_doctor_name=assigned_doc_name,
        status=visit.status,
        check_in_time=visit.check_in_time.isoformat(),
        slip_pdf_base64=print_res.pdf_base64,
        slip_raw_text=print_res.raw_text,
    )


@router.post("/visits/{visit_id}/reassign-doctor", summary="Reassign doctor/department on active visit with reason")
def reassign_doctor_endpoint(
    visit_id: str,
    body: DoctorReassignRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("visit:reassign_doctor")),
) -> dict[str, Any]:
    user, _, device = auth
    try:
        visit = reassign_visit_doctor(
            db=db,
            visit_id=visit_id,
            assigned_doctor_id=body.assigned_doctor_id,
            department_code=body.department_code,
            reason=body.reason,
            user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()
        doc_name = None
        if visit.assigned_doctor_id:
            doc = db.scalars(select(AppUser).where(AppUser.user_id == visit.assigned_doctor_id)).first()
            doc_name = doc.name if doc else visit.assigned_doctor_id
        return {
            "status": "success",
            "visit_id": visit.visit_id,
            "assigned_doctor_id": visit.assigned_doctor_id,
            "assigned_doctor_name": doc_name or "OPD Duty Physician",
            "department_code": visit.department_code,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


@router.post("/visits/{visit_id}/left", summary="Mark patient left without seen")
def mark_left_endpoint(
    visit_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("visit:mark_left")),
) -> dict[str, Any]:
    """Set LEFT_WITHOUT_SEEN status. Stores time, does not block future visits (PRD Section 6.3)."""
    user, _, device = auth
    try:
        v = mark_left_without_seen(db, visit_id=visit_id, user_id=user.user_id, device_id=device.id)
        db.commit()
        return {
            "status": "LEFT_WITHOUT_SEEN",
            "visit_id": v.visit_id,
            "left_at": v.left_at.isoformat() if v.left_at else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


@router.post("/visits/{visit_id}/reprint", summary="Reprint visit slip")
def reprint_visit_slip_endpoint(
    visit_id: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("visit:reprint_slip")),
) -> dict[str, Any]:
    """Reprint visit slip. Marked as reprint with banner and logged (PRD Section 6.2)."""
    user, _, device = auth

    visit = db.scalars(select(Visit).where(Visit.visit_id == visit_id)).first()
    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit '{visit_id}' not found."
        )

    patient = db.scalars(select(Patient).where(Patient.uhid == visit.patient_uhid)).first()
    assert patient is not None

    service_obj = db.scalars(select(Service).where(Service.code == visit.service_code)).first()
    service_name = service_obj.name_en if service_obj else visit.service_code
    next_place = service_obj.next_place_en if service_obj else "Consultation Room"

    slip_data = {
        "name": patient.name_original,
        "age": patient.estimated_age_years,
        "gender": patient.gender,
        "uhid": patient.uhid,
        "visit_id": visit.visit_id,
        "service_name": service_name,
        "next_place": next_place,
        "token_number": visit.token_number,
        "token_series": visit.token_series,
        "token_colour": visit.token_colour,
        "token_symbol": visit.token_symbol,
    }

    print_res = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="patient_visit_slip",
        document_type="thermal_slip_80mm",
        language=patient.language,
        context_reference=f"visit:{visit.visit_id}",
        data=slip_data,
        is_reprint_requested=True,
    )

    sync_log_event(
        session=db,
        entity_type="visit",
        entity_id=visit.visit_id,
        action="REPRINT_VISIT_SLIP",
        user_id=user.user_id,
        device_id=device.id,
        old_value=None,
        new_value={"reprint_count": print_res.print_log.reprint_count},
        source="live",
    )
    db.commit()

    return {
        "status": "reprinted",
        "visit_id": visit.visit_id,
        "reprint_count": print_res.print_log.reprint_count,
        "slip_pdf_base64": print_res.pdf_base64,
        "slip_raw_text": print_res.raw_text,
    }


# --- 8. Live Queue (PRD Section 6.3 & 9) ---


@router.get(
    "/queue",
    response_model=list[QueueItemResponse],
    summary="Get today's live reception queue",
)
def get_live_queue_endpoint(
    service_code: str | None = Query(None, description="Optional service filter"),
    counter_code: str | None = Query(None, description="Optional counter filter"),
    include_all_today: bool = Query(False, description="Include in-consultation and completed visits"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("queue:view")),
) -> list[QueueItemResponse]:
    """Retrieve today's active visits on live queue sorted by priority then token."""
    queue = get_live_queue(
        db,
        service_code=service_code,
        counter_code=counter_code,
        include_all_today=include_all_today,
    )
    return [QueueItemResponse(**item) for item in queue]
