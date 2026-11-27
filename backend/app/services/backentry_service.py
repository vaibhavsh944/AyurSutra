"""AyurSutra Paper Downtime Back-Entry and Reconciliation Service (WP1.10).

PRD Phase 1:
- Section 7: Downtime and back-entry
    - Pre-numbered paper forms with reserved downtime UHID ranges per counter.
    - Back-entry records kept with source='BACK_ENTERED' and original_paper_time.
    - Reconcile tool: paper forms counted against records created, differences listed.
- Section 3: Permissions:
    - RECEPTION: backentry:create
    - SUPERVISOR / ADMIN: backentry:reconcile
"""

from datetime import UTC, date, datetime
from typing import Any

from backend.app.models.patient import Patient, PatientContact
from backend.app.models.reference import Counter
from backend.app.models.visit import DowntimeReconciliation, Visit
from backend.app.services.audit import sync_log_event
from backend.app.services.id_service import generate_token, generate_visit_id
from backend.app.services.name_service import (
    build_phonetic_key,
    transliterate_indic_to_latin,
)
from backend.app.services.visit_service import (
    get_token_colour,
    get_token_symbol,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def validate_downtime_uhid_range(db: Session, counter_code: str, uhid: str) -> Counter:
    """Ensure downtime UHID is strictly within the counter's configured reserved range (PRD Section 7)."""
    counter = db.scalars(
        select(Counter).where(Counter.code == counter_code, Counter.active.is_(True))
    ).first()
    if not counter:
        raise ValueError(f"Counter '{counter_code}' is invalid or inactive.")

    from_uhid = counter.downtime_uhid_from
    to_uhid = counter.downtime_uhid_to

    # String comparison works for canonical format e.g. AS-D01-0000001-0 <= AS-D01-0000042-0 <= AS-D01-0001000-0
    if not (from_uhid <= uhid <= to_uhid):
        raise ValueError(
            f"UHID '{uhid}' is outside Counter {counter_code}'s reserved downtime range ({from_uhid} to {to_uhid}) (PRD Section 7)."
        )

    return counter


def create_backentry_visit(
    db: Session,
    counter_code: str,
    paper_uhid: str,
    paper_form_number: str,
    original_paper_time: datetime,
    patient_name: str,
    gender: str = "MALE",
    estimated_age_years: int | None = None,
    service_code: str = "OPD_GENERAL",
    visit_type: str = "OPD",
    payment_category_code: str = "SELF_PAY",
    phone: str | None = None,
    village_name: str | None = None,
    user_id: str = "reception",
    device_id: str = "counter",
) -> tuple[Patient, Visit]:
    """Record a paper downtime visit into the digital system (PRD Section 7 & Section 12)."""
    # 1. Validate counter and reserved range
    validate_downtime_uhid_range(db, counter_code, paper_uhid)

    # 2. Check if patient exists or create new
    patient = db.scalars(select(Patient).where(Patient.uhid == paper_uhid)).first()
    if not patient:
        latin_name = transliterate_indic_to_latin(patient_name)
        phonetic_key = build_phonetic_key(patient_name)
        age = estimated_age_years if estimated_age_years is not None else 30

        patient = Patient(
            uhid=paper_uhid,
            name_original=patient_name,
            name_latin=latin_name,
            name_latin_status="auto",
            phonetic_key=phonetic_key,
            gender=gender.upper(),
            estimated_age_years=age,
            dob_estimated=True,
            language="kn",
            status="ACTIVE",
            created_at=original_paper_time,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(patient)
        db.flush()

        if phone:
            contact = PatientContact(
                patient_uhid=paper_uhid,
                phone=phone,
                whose_phone="SELF",
                is_primary=True,
                valid_from=original_paper_time,
                created_at=original_paper_time,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(contact)

    # 3. Generate Visit on that paper date
    paper_date = original_paper_time.date()
    visit_id = generate_visit_id(db, date_val=paper_date)
    token_num = generate_token(db, counter_code, date_val=paper_date)

    visit = Visit(
        visit_id=visit_id,
        patient_uhid=paper_uhid,
        service_code=service_code,
        visit_type=visit_type,
        payment_category_code=payment_category_code,
        counter_code=counter_code,
        token_number=token_num,
        token_series="MAIN",
        token_colour=get_token_colour(token_num),
        token_symbol=get_token_symbol(token_num),
        status="CHECKED_IN",
        source="BACK_ENTERED",
        check_in_time=original_paper_time,
        original_paper_time=original_paper_time,
        paper_form_number=paper_form_number,
        created_at=datetime.now(UTC),
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(visit)
    db.flush()

    # 4. Audit in event log
    sync_log_event(
        session=db,
        entity_type="visit_backentry",
        entity_id=visit_id,
        action="BACKENTRY_VISIT",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "visit_id": visit_id,
            "patient_uhid": paper_uhid,
            "counter_code": counter_code,
            "paper_form_number": paper_form_number,
            "original_paper_time": original_paper_time.isoformat(),
            "source": "BACK_ENTERED",
        },
    )

    return patient, visit


def reconcile_downtime(
    db: Session,
    counter_code: str,
    session_date: date,
    paper_forms_counted: int,
    supervisor_user_id: str,
    device_id: str,
    reason_for_difference: str | None = None,
) -> DowntimeReconciliation:
    """Compare physical paper forms counted against digital back-entered visits (PRD Section 7 & 12)."""
    # Query visits back-entered for this counter on this paper date
    stmt = (
        select(Visit)
        .where(
            Visit.counter_code == counter_code,
            Visit.source == "BACK_ENTERED",
            func.date(Visit.original_paper_time) == session_date,
            Visit.voided_at.is_(None),
        )
        .order_by(Visit.original_paper_time.asc())
    )
    visits = db.scalars(stmt).all()
    digital_count = len(visits)

    difference = digital_count - paper_forms_counted
    status_str = "MATCHED" if difference == 0 else "DISCREPANCY"

    reconciliation = DowntimeReconciliation(
        counter_code=counter_code,
        session_date=session_date,
        paper_forms_counted=paper_forms_counted,
        digital_records_count=digital_count,
        difference=difference,
        status=status_str,
        reason_for_difference=reason_for_difference,
        supervisor_user_id=supervisor_user_id,
        created_by=supervisor_user_id,
        created_device=device_id,
        updated_by=supervisor_user_id,
    )
    db.add(reconciliation)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="downtime_reconciliation",
        entity_id=str(reconciliation.id),
        action="BACKENTRY_RECONCILE",
        user_id=supervisor_user_id,
        device_id=device_id,
        new_value={
            "counter_code": counter_code,
            "session_date": session_date.isoformat(),
            "paper_forms_counted": paper_forms_counted,
            "digital_records_count": digital_count,
            "difference": difference,
            "status": status_str,
        },
        reason_code=reason_for_difference,
    )

    return reconciliation


def list_backentry_visits_for_reconciliation(
    db: Session,
    counter_code: str,
    session_date: date,
) -> list[dict[str, Any]]:
    """List all back-entered visits for a counter on a specific paper session date."""
    stmt = (
        select(Visit)
        .where(
            Visit.counter_code == counter_code,
            Visit.source == "BACK_ENTERED",
            func.date(Visit.original_paper_time) == session_date,
            Visit.voided_at.is_(None),
        )
        .order_by(Visit.original_paper_time.asc())
    )
    visits = db.scalars(stmt).all()
    return [
        {
            "visit_id": v.visit_id,
            "patient_uhid": v.patient_uhid,
            "paper_form_number": v.paper_form_number,
            "token_number": v.token_number,
            "service_code": v.service_code,
            "original_paper_time": v.original_paper_time.isoformat()
            if v.original_paper_time
            else None,
        }
        for v in visits
    ]
