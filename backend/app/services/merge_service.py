"""AyurSutra Patient Merge and Unmerge Service (WP1.9).

PRD Phase 1:
- Section 4.7: Emergency registration & temporary records (> 24 hours review)
- Section 5.5: Duplicate Resolution & Patient Merges
    - Survivor UHID kept, retiring UHID stored as alias.
    - All visits, contacts, attendants, consents, addresses re-pointed in one atomic transaction.
    - Moved row IDs recorded for exact reversible unmerge.
    - Mandatory reason required.
    - Unmerge permitted within 30-day window.
- Section 5.6: Shared phones & aliases
- Section 3: ADMIN permissions: patient:merge, patient:unmerge, duplicate:review
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.app.models.consent import ConsentRecord
from backend.app.models.id_counter import UhidAlias
from backend.app.models.patient import (
    Attendant,
    DuplicateDecision,
    Patient,
    PatientAddress,
    PatientAlias,
    PatientContact,
    PatientMergeLog,
)
from backend.app.models.visit import Visit
from backend.app.services.audit import sync_log_event
from backend.app.services.permission import mask_phone
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

DEFAULT_UNMERGE_WINDOW_DAYS = 30


def merge_patients(
    db: Session,
    survivor_uhid: str,
    retiring_uhid: str,
    reason: str,
    user_id: str,
    device_id: str,
) -> PatientMergeLog:
    """Merge duplicate patient records in one atomic transaction (PRD Section 5.5).

    Re-points visits, contacts, attendants, consents, and addresses to survivor_uhid.
    Retiring UHID becomes alias. Reversible within 30 days.
    """
    if survivor_uhid == retiring_uhid:
        raise ValueError("Cannot merge a patient into themselves.")

    if not reason or not reason.strip():
        raise ValueError("Reason for patient merge is mandatory (PRD Section 5.5).")

    # Lock both patient records
    stmt_s = (
        select(Patient)
        .where(Patient.uhid == survivor_uhid, Patient.voided_at.is_(None))
        .with_for_update()
    )
    survivor = db.scalars(stmt_s).first()
    if not survivor:
        raise ValueError(f"Surviving patient '{survivor_uhid}' not found.")

    stmt_r = (
        select(Patient)
        .where(Patient.uhid == retiring_uhid, Patient.voided_at.is_(None))
        .with_for_update()
    )
    retiring = db.scalars(stmt_r).first()
    if not retiring:
        raise ValueError(f"Retiring patient '{retiring_uhid}' not found.")

    if survivor.status == "MERGED":
        raise ValueError(
            f"Patient '{survivor_uhid}' is already merged into '{survivor.merged_into_uhid}'."
        )

    if retiring.status == "MERGED":
        raise ValueError(
            f"Patient '{retiring_uhid}' is already merged into '{retiring.merged_into_uhid}'."
        )

    now = datetime.now(UTC)
    moved_ids: dict[str, list[str]] = {
        "visits": [],
        "contacts": [],
        "attendants": [],
        "consents": [],
        "addresses": [],
    }

    # 1. Re-point Visits
    visits = db.scalars(
        select(Visit).where(Visit.patient_uhid == retiring_uhid)
    ).all()
    for v in visits:
        moved_ids["visits"].append(v.visit_id)
        v.patient_uhid = survivor_uhid
        v.updated_by = user_id

    # 2. Re-point Contacts
    contacts = db.scalars(
        select(PatientContact).where(PatientContact.patient_uhid == retiring_uhid)
    ).all()
    for c in contacts:
        moved_ids["contacts"].append(str(c.id))
        c.patient_uhid = survivor_uhid
        c.updated_by = user_id

    # 3. Re-point Attendants
    attendants = db.scalars(
        select(Attendant).where(Attendant.patient_uhid == retiring_uhid)
    ).all()
    for a in attendants:
        moved_ids["attendants"].append(str(a.id))
        a.patient_uhid = survivor_uhid
        a.updated_by = user_id

    # 4. Re-point Consents
    consents = db.scalars(
        select(ConsentRecord).where(ConsentRecord.patient_uhid == retiring_uhid)
    ).all()
    for cr in consents:
        moved_ids["consents"].append(str(cr.id))
        cr.patient_uhid = survivor_uhid

    # 5. Re-point Addresses
    addresses = db.scalars(
        select(PatientAddress).where(PatientAddress.patient_uhid == retiring_uhid)
    ).all()
    for addr in addresses:
        moved_ids["addresses"].append(str(addr.id))
        addr.patient_uhid = survivor_uhid
        addr.updated_by = user_id

    # 6. Mark retiring patient status as MERGED
    retiring.status = "MERGED"
    retiring.merged_into_uhid = survivor_uhid
    retiring.merged_at = now
    retiring.updated_by = user_id
    retiring.version += 1

    # 7. Create PatientAlias (PRD Section 5.5)
    alias = PatientAlias(
        alias_uhid=retiring_uhid,
        patient_uhid=survivor_uhid,
        reason=reason,
        merged_at=now,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(alias)

    # 8. Create UhidAlias for Phase 0 compatibility
    uhid_alias = UhidAlias(
        alias_uhid=retiring_uhid,
        primary_uhid=survivor_uhid,
        reason=reason,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(uhid_alias)

    # 9. Create PatientMergeLog
    merge_log = PatientMergeLog(
        survivor_uhid=survivor_uhid,
        retiring_uhid=retiring_uhid,
        reason=reason,
        moved_record_ids=moved_ids,
        is_undone=False,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(merge_log)
    db.flush()

    # 10. Audit event log
    sync_log_event(
        session=db,
        entity_type="patient_merge",
        entity_id=str(merge_log.id),
        action="PATIENT_MERGE",
        user_id=user_id,
        device_id=device_id,
        old_value={
            "retiring_uhid": retiring_uhid,
            "status": "ACTIVE",
        },
        new_value={
            "survivor_uhid": survivor_uhid,
            "retiring_uhid": retiring_uhid,
            "moved_counts": {k: len(v) for k, v in moved_ids.items()},
        },
        reason_code=reason,
    )

    return merge_log


def unmerge_patients(
    db: Session,
    merge_id: uuid.UUID,
    reason: str,
    user_id: str,
    device_id: str,
    window_days: int = DEFAULT_UNMERGE_WINDOW_DAYS,
) -> PatientMergeLog:
    """Reverse a previous patient merge exactly (PRD Section 5.5 & Section 12).

    Permitted within 30-day unmerge window. Restores all moved child records to retiring_uhid.
    """
    if not reason or not reason.strip():
        raise ValueError("Reason for unmerge is mandatory (PRD Section 5.5).")

    merge_log = db.scalars(
        select(PatientMergeLog)
        .where(PatientMergeLog.id == merge_id)
        .with_for_update()
    ).first()
    if not merge_log:
        raise ValueError(f"Merge record '{merge_id}' not found.")

    if merge_log.is_undone:
        raise ValueError(
            f"Merge '{merge_id}' has already been undone on {merge_log.undone_at}."
        )

    # Check 30-day window
    now = datetime.now(UTC)
    expiry = merge_log.created_at + timedelta(days=window_days)
    if now > expiry:
        raise ValueError(
            f"Unmerge window of {window_days} days has expired for merge '{merge_id}'."
        )

    survivor_uhid = merge_log.survivor_uhid
    retiring_uhid = merge_log.retiring_uhid

    survivor = db.scalars(
        select(Patient)
        .where(Patient.uhid == survivor_uhid)
        .with_for_update()
    ).first()
    retiring = db.scalars(
        select(Patient)
        .where(Patient.uhid == retiring_uhid)
        .with_for_update()
    ).first()

    if not survivor or not retiring:
        raise ValueError("Patients referenced in merge record no longer exist.")

    moved_ids = merge_log.moved_record_ids or {}

    # 1. Reverse Visits
    visit_ids = moved_ids.get("visits", [])
    if visit_ids:
        visits = db.scalars(
            select(Visit).where(Visit.visit_id.in_(visit_ids))
        ).all()
        for v in visits:
            v.patient_uhid = retiring_uhid
            v.updated_by = user_id

    # 2. Reverse Contacts
    contact_ids = [uuid.UUID(i) for i in moved_ids.get("contacts", [])]
    if contact_ids:
        contacts = db.scalars(
            select(PatientContact).where(PatientContact.id.in_(contact_ids))
        ).all()
        for c in contacts:
            c.patient_uhid = retiring_uhid
            c.updated_by = user_id

    # 3. Reverse Attendants
    attendant_ids = [uuid.UUID(i) for i in moved_ids.get("attendants", [])]
    if attendant_ids:
        attendants = db.scalars(
            select(Attendant).where(Attendant.id.in_(attendant_ids))
        ).all()
        for a in attendants:
            a.patient_uhid = retiring_uhid
            a.updated_by = user_id

    # 4. Reverse Consents
    consent_ids = [uuid.UUID(i) for i in moved_ids.get("consents", [])]
    if consent_ids:
        consents = db.scalars(
            select(ConsentRecord).where(ConsentRecord.id.in_(consent_ids))
        ).all()
        for cr in consents:
            cr.patient_uhid = retiring_uhid

    # 5. Reverse Addresses
    address_ids = [uuid.UUID(i) for i in moved_ids.get("addresses", [])]
    if address_ids:
        addresses = db.scalars(
            select(PatientAddress).where(PatientAddress.id.in_(address_ids))
        ).all()
        for addr in addresses:
            addr.patient_uhid = retiring_uhid
            addr.updated_by = user_id

    # 6. Restore retiring patient
    retiring.status = "ACTIVE"
    retiring.merged_into_uhid = None
    retiring.merged_at = None
    retiring.updated_by = user_id
    retiring.version += 1

    # 7. Remove/Void Aliases
    p_alias = db.scalars(
        select(PatientAlias).where(
            PatientAlias.alias_uhid == retiring_uhid,
            PatientAlias.patient_uhid == survivor_uhid,
        )
    ).first()
    if p_alias:
        db.delete(p_alias)

    u_alias = db.scalars(
        select(UhidAlias).where(
            UhidAlias.alias_uhid == retiring_uhid,
            UhidAlias.primary_uhid == survivor_uhid,
        )
    ).first()
    if u_alias:
        db.delete(u_alias)

    # 8. Mark merge log as undone
    merge_log.is_undone = True
    merge_log.undone_at = now
    merge_log.undone_by = user_id
    merge_log.undone_reason = reason
    merge_log.updated_by = user_id
    merge_log.version += 1

    # 9. Audit event log
    sync_log_event(
        session=db,
        entity_type="patient_merge",
        entity_id=str(merge_log.id),
        action="PATIENT_UNMERGE",
        user_id=user_id,
        device_id=device_id,
        old_value={"is_undone": False},
        new_value={
            "is_undone": True,
            "restored_retiring_uhid": retiring_uhid,
            "survivor_uhid": survivor_uhid,
        },
        reason_code=reason,
    )

    return merge_log


def get_temporary_patients_older_than_24h(
    db: Session,
    cutoff_hours: int = 24,
) -> list[dict[str, Any]]:
    """Retrieve temporary emergency patient records older than 24 hours (PRD Section 4.7).

    Admin merge screen shows name, age, village, UHID, last visit date with phone masked to last 4 digits.
    """
    cutoff = datetime.now(UTC) - timedelta(hours=cutoff_hours)
    stmt = (
        select(Patient)
        .where(
            Patient.status == "TEMPORARY",
            Patient.created_at <= cutoff,
            Patient.voided_at.is_(None),
        )
        .order_by(Patient.created_at.asc())
    )
    patients = db.scalars(stmt).all()

    items: list[dict[str, Any]] = []
    for p in patients:
        primary_phone = None
        for c in p.contacts:
            if c.is_primary and c.valid_to is None:
                primary_phone = mask_phone(c.phone)
                break

        village_name = None
        if p.addresses:
            addr = p.addresses[0]
            village_name = addr.free_text_village or (
                addr.village.name if hasattr(addr, "village") and addr.village else None
            )

        items.append(
            {
                "uhid": p.uhid,
                "name": p.name_original,
                "name_latin": p.name_latin,
                "gender": p.gender,
                "estimated_age_years": p.estimated_age_years,
                "village": village_name,
                "masked_phone": primary_phone,
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
        )
    return items


def list_duplicate_decisions(db: Session, limit: int = 50) -> list[dict[str, Any]]:
    """Retrieve logged duplicate decisions for ADMIN review (PRD Section 5.3 & Section 3)."""
    stmt = (
        select(DuplicateDecision)
        .order_by(desc(DuplicateDecision.created_at))
        .limit(limit)
    )
    decisions = db.scalars(stmt).all()

    res = []
    for d in decisions:
        res.append(
            {
                "id": str(d.id),
                "patient_uhid": d.patient_uhid,
                "matched_uhid": d.matched_uhid,
                "score": d.score,
                "choice": d.choice,
                "reason": d.reason,
                "user_id": d.user_id,
                "created_at": d.created_at.isoformat(),
            }
        )
    return res
