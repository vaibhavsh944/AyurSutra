"""AyurSutra Visit Check-In, Token Allocation, and Live Queue Service.

PRD Phase 1 Section 4.4, Section 4.6, Section 4.7, Section 6.1, Section 6.3, Section 8, Section 11 (WP1.6):
- Visit creation: V-YYMMDD-NNNN, unique per arrival.
- Tokens: 1 to 999, restarting daily per counter.
- Deterministic token colour (6 colours) and symbol (8 symbols) mapping.
- VIP designation restricted to SUPERVISOR (permission visit:set_vip).
- Emergency temporary registration.
- Void-with-reason pattern (token never reused, visible to auditors).
- LEFT_WITHOUT_SEEN workflow (does not block future visits).
"""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.models.visit import RegistrationTiming, Visit
from backend.app.services.audit import sync_log_event
from backend.app.services.id_service import generate_token, generate_visit_id
from sqlalchemy import select
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))

TOKEN_COLOURS = ["Red", "Blue", "Green", "Yellow", "Orange", "Purple"]
TOKEN_SYMBOLS = ["Lotus", "Sun", "Tree", "Lamp", "Leaf", "Moon", "Star", "Conch"]


def get_token_colour(token_number: int) -> str:
    """Fixed deterministic mapping: 6 repeating colours."""
    return TOKEN_COLOURS[(token_number - 1) % len(TOKEN_COLOURS)]


def get_token_symbol(token_number: int) -> str:
    """Fixed deterministic mapping: 8 repeating symbols."""
    return TOKEN_SYMBOLS[(token_number - 1) % len(TOKEN_SYMBOLS)]


def find_active_duplicate_visit(
    db: Session,
    patient_uhid: str,
    target_date: date | None = None,
) -> Visit | None:
    """Return an existing unclosed or same-day active OPD visit for this patient (Asia/Kolkata day)."""
    ist_now = datetime.now(IST)
    day = target_date or ist_now.date()
    day_start = datetime.combine(day, datetime.min.time(), tzinfo=IST).astimezone(UTC)
    day_end = datetime.combine(day, datetime.max.time(), tzinfo=IST).astimezone(UTC)

    # Check open/in-progress visits anytime OR any active visit checked in today
    stmt = (
        select(Visit)
        .where(
            Visit.patient_uhid == patient_uhid,
            Visit.voided_at.is_(None),
            Visit.status.notin_(["VOIDED", "LEFT_WITHOUT_SEEN"]),
            (
                Visit.status.in_(["CHECKED_IN", "IN_CONSULTATION", "PENDING_FACULTY_SIGNOFF"])
                | ((Visit.check_in_time >= day_start) & (Visit.check_in_time <= day_end))
            ),
        )
        .order_by(Visit.check_in_time.desc())
    )
    return db.scalars(stmt).first()


class DuplicateActiveVisitError(Exception):
    """Raised when checking in a patient who already has an active/same-day visit."""

    def __init__(self, existing_visit: Visit, doctor_name: str | None = None):
        self.existing_visit = existing_visit
        self.doctor_name = doctor_name
        super().__init__(
            f"Patient already has an active visit today (Token {existing_visit.token_number:02d}, "
            f"Visit {existing_visit.visit_id}, Status: {existing_visit.status})."
        )


def create_visit(
    db: Session,
    patient_uhid: str,
    service_code: str,
    visit_type: str,
    payment_category_code: str,
    counter_code: str,
    user_id: str,
    device_id: str,
    user_permissions: set[str],
    priority_reason_code: str | None = None,
    who_answered: str = "PATIENT",
    flow_started_at: datetime | None = None,
    check_in_pressed_at: datetime | None = None,
    patient_kind: str = "RETURNING",
    date_val: date | None = None,
    department_code: str | None = None,
    assigned_doctor_id: str | None = None,
    check_duplicate_active: bool = False,
    allow_duplicate_encounter: bool = False,
    duplicate_override_reason: str | None = None,
) -> Visit:
    """Check in patient, issue Visit ID and token, and add to reception live queue.

    PRD Section 4.4 & Section 4.6:
    - Enforces VIP permission rule: SUPERVISOR only (visit:set_vip).
    - Enforces daily counter token sequence (1 to 999).
    - Prevents accidental same-day duplicate check-ins unless authorized with an audit reason.
    """
    # 1. VIP rule check (PRD Section 3 & 4.4: RECEPTION cannot set VIP. SUPERVISOR can.)
    if visit_type == "VIP":
        if "visit:set_vip" not in user_permissions:
            raise PermissionError(
                "VIP visit designation requires SUPERVISOR privilege ('visit:set_vip')."
            )

    # 2. Priority reason validation
    if visit_type == "PRIORITY" and not priority_reason_code:
        raise ValueError("Priority visit requires a valid priority reason from the master list.")
    if visit_type == "EMERGENCY" and priority_reason_code:
        from sqlalchemy import text
        exists = db.execute(
            text("SELECT 1 FROM priority_reason WHERE code = :code LIMIT 1"),
            {"code": priority_reason_code},
        ).first()
        if not exists:
            priority_reason_code = None

    # 3. Verify Patient exists
    patient = db.scalars(select(Patient).where(Patient.uhid == patient_uhid)).first()
    if not patient:
        raise ValueError(f"Patient with UHID '{patient_uhid}' not found.")

    # 4. Duplicate Active Visit Detection (Phase 1 Fix 2.5)
    if check_duplicate_active:
        existing_visit = find_active_duplicate_visit(db, patient_uhid=patient_uhid, target_date=date_val)
        if existing_visit:
            if not allow_duplicate_encounter:
                doc_name = None
                if existing_visit.assigned_doctor_id:
                    doc = db.scalars(select(AppUser).where(AppUser.user_id == existing_visit.assigned_doctor_id)).first()
                    doc_name = doc.name if doc else existing_visit.assigned_doctor_id
                raise DuplicateActiveVisitError(existing_visit, doc_name)
            if "visit:duplicate_override" not in user_permissions and "visit:create" not in user_permissions:
                raise PermissionError("Not authorized to create a second same-day visit.")
            if not duplicate_override_reason or len(duplicate_override_reason.strip()) < 3:
                raise ValueError("A valid clinical/operational reason (min 3 chars) is required for a second same-day encounter.")

    # 5. Validate assigned doctor if specified
    resolved_doc_id = assigned_doctor_id.strip() if assigned_doctor_id else None
    if resolved_doc_id:
        doc_user = db.scalars(
            select(AppUser).where(
                AppUser.user_id == resolved_doc_id,
                AppUser.role_id == "DOCTOR",
                AppUser.active.is_(True),
            )
        ).first()
        if not doc_user:
            raise ValueError(f"Assigned doctor '{resolved_doc_id}' is invalid or inactive.")
        if not department_code and doc_user.department_id:
            department_code = doc_user.department_id

    if not department_code:
        dept_map = {
            "OPD_PANCHAKARMA": "PANCHAKARMA",
            "OPD_SHALYA": "SHALYA_TANTRA",
            "OPD_KAYA_CHIKITSA": "KAYACHIKITSA",
        }
        department_code = dept_map.get(service_code, "PANCHAKARMA")

    # 6. Generate Visit ID (V-YYMMDD-NNNN) and Token
    visit_id = generate_visit_id(db, date_val=date_val)
    token_num = generate_token(db, counter_id=counter_code, date_val=date_val)
    if token_num > 999:
        raise ValueError(f"Daily token limit (999) reached for counter '{counter_code}'.")

    colour = get_token_colour(token_num)
    symbol = get_token_symbol(token_num)

    now = datetime.now(UTC)
    pressed_time = check_in_pressed_at or now
    started_time = flow_started_at or now

    # 7. Create Visit row
    visit = Visit(
        visit_id=visit_id,
        patient_uhid=patient_uhid,
        service_code=service_code,
        department_code=department_code,
        assigned_doctor_id=resolved_doc_id,
        duplicate_override_reason=duplicate_override_reason.strip() if duplicate_override_reason else None,
        visit_type=visit_type,
        priority_reason_code=priority_reason_code,
        payment_category_code=payment_category_code,
        counter_code=counter_code,
        token_number=token_num,
        token_colour=colour,
        token_symbol=symbol,
        status="CHECKED_IN",
        who_answered=who_answered,
        source="LIVE",
        check_in_time=pressed_time,
        flow_started_at=started_time,
        check_in_pressed_at=pressed_time,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(visit)
    db.flush()

    # 8. Record Registration Timing
    duration = Decimal(str(max(0.1, (pressed_time - started_time).total_seconds())))
    timing = RegistrationTiming(
        visit_id=visit_id,
        patient_kind=patient_kind,
        flow_started=started_time,
        check_in_pressed=pressed_time,
        duration_seconds=duration,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(timing)
    db.flush()

    # 9. Audit Log
    sync_log_event(
        session=db,
        entity_type="visit",
        entity_id=visit_id,
        action="visit_duplicate_override" if (allow_duplicate_encounter and duplicate_override_reason) else "visit_check_in",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "visit_id": visit_id,
            "patient_uhid": patient_uhid,
            "token": token_num,
            "counter": counter_code,
            "service": service_code,
            "department_code": department_code,
            "assigned_doctor_id": resolved_doc_id,
            "visit_type": visit_type,
            "duplicate_override_reason": duplicate_override_reason,
            "duration_sec": float(duration),
        },
    )

    # 10. Notify waiting OPD patients if an EMERGENCY / VIP / PRIORITY case jumps ahead
    if visit_type in ("EMERGENCY", "VIP", "PRIORITY"):
        try:
            from zoneinfo import ZoneInfo
            from backend.app.services.scheduler_service import create_patient_notification

            ist = ZoneInfo("Asia/Kolkata")
            today_ist_date = datetime.now(ist).date()
            start_ist = datetime.combine(today_ist_date, datetime.min.time(), tzinfo=ist)
            end_ist = start_ist + timedelta(days=1)

            wait_q = select(Visit).where(
                Visit.voided_at.is_(None),
                Visit.status == "CHECKED_IN",
                Visit.visit_id != visit_id,
                Visit.check_in_time >= start_ist,
                Visit.check_in_time < end_ist,
                Visit.visit_type.in_(["OPD", "IPD"] if visit_type == "PRIORITY" else ["OPD", "IPD", "PRIORITY"]),
            )
            if resolved_doc_id:
                wait_q = wait_q.where(Visit.assigned_doctor_id == resolved_doc_id)

            waiting_visits = db.scalars(
                wait_q.order_by(Visit.token_number.asc(), Visit.check_in_time.asc())
            ).all()

            label = "Emergency" if visit_type == "EMERGENCY" else ("VIP" if visit_type == "VIP" else "High-Priority")
            for idx, wv in enumerate(waiting_visits):
                est_delay_mins = 15
                create_patient_notification(
                    db=db,
                    uhid=wv.patient_uhid,
                    kind="OPD_WAIT_SHIFTED",
                    title=f"Queue Update · {label} Case Ahead",
                    message=(
                        f"A {label.lower()} patient arrived ahead in the OPD queue (your token: T-{str(wv.token_number).zfill(2)}). "
                        f"Your estimated consultation time has shifted forward by approximately {est_delay_mins} minutes. "
                        f"You will be called right after the urgent case is attended to."
                    ),
                    user_id=user_id,
                    device_id=device_id,
                )
        except Exception:
            pass

    return visit


def reassign_visit_doctor(
    db: Session,
    visit_id: str,
    assigned_doctor_id: str | None,
    department_code: str | None,
    reason: str,
    user_id: str,
    device_id: str,
) -> Visit:
    """Reassign an OPD visit's assigned consulting physician with full audit logging."""
    visit = db.scalars(select(Visit).where(Visit.visit_id == visit_id, Visit.voided_at.is_(None))).first()
    if not visit:
        raise ValueError(f"Active visit '{visit_id}' not found.")
    if visit.status == "CONSULT_DONE":
        raise ValueError("Cannot reassign doctor on a completed visit.")

    if assigned_doctor_id:
        doc = db.scalars(
            select(AppUser).where(
                AppUser.user_id == assigned_doctor_id,
                AppUser.role_id == "DOCTOR",
                AppUser.active.is_(True),
            )
        ).first()
        if not doc:
            raise ValueError(f"Doctor '{assigned_doctor_id}' not found or inactive.")

    old_val = {
        "assigned_doctor_id": visit.assigned_doctor_id,
        "department_code": visit.department_code,
    }
    visit.assigned_doctor_id = assigned_doctor_id or None
    if department_code:
        visit.department_code = department_code
    visit.reassignment_reason = reason
    visit.updated_by = user_id
    visit.updated_at = datetime.now(UTC)
    visit.version += 1

    sync_log_event(
        session=db,
        entity_type="visit",
        entity_id=visit_id,
        action="DOCTOR_REASSIGNED",
        user_id=user_id,
        device_id=device_id,
        old_value=old_val,
        new_value={
            "assigned_doctor_id": visit.assigned_doctor_id,
            "department_code": visit.department_code,
            "reason": reason,
        },
        reason_code="DOCTOR_REASSIGN",
    )
    return visit


def void_visit(
    db: Session,
    visit_id: str,
    void_reason_code: str,
    user_id: str,
    device_id: str,
) -> Visit:
    """Void a wrong visit with reason. Token is never reused (PRD Section 4.8)."""
    stmt = select(Visit).where(Visit.visit_id == visit_id, Visit.voided_at.is_(None))
    visit = db.scalars(stmt).first()
    if not visit:
        raise ValueError(f"Active visit with ID '{visit_id}' not found.")

    visit.status = "VOIDED"
    visit.voided_at = datetime.now(UTC)
    visit.voided_by = user_id
    visit.void_reason_code = void_reason_code
    visit.updated_by = user_id
    visit.version += 1

    sync_log_event(
        session=db,
        entity_type="visit",
        entity_id=visit_id,
        action="visit_voided",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "visit_id": visit_id,
            "void_reason_code": void_reason_code,
            "token": visit.token_number,
        },
    )
    return visit


def mark_left_without_seen(
    db: Session,
    visit_id: str,
    user_id: str,
    device_id: str,
) -> Visit:
    """Mark patient left without seen. Stores time, does not block future visits (PRD Section 6.3)."""
    stmt = select(Visit).where(Visit.visit_id == visit_id, Visit.voided_at.is_(None))
    visit = db.scalars(stmt).first()
    if not visit:
        raise ValueError(f"Active visit with ID '{visit_id}' not found.")

    visit.status = "LEFT_WITHOUT_SEEN"
    visit.left_at = datetime.now(UTC)
    visit.updated_by = user_id
    visit.version += 1

    sync_log_event(
        session=db,
        entity_type="visit",
        entity_id=visit_id,
        action="visit_left_without_seen",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "visit_id": visit_id,
            "left_at": visit.left_at.isoformat(),
        },
    )
    return visit


def get_live_queue(
    db: Session,
    service_code: str | None = None,
    counter_code: str | None = None,
    include_all_today: bool = False,
) -> list[dict[str, Any]]:
    """Retrieve today's active visits on live queue sorted by priority then token.

    PRD Section 6.3:
    Token, name, age, gender, visit type, priority flag, service, minutes waiting, status.
    Sorts by visit type priority (EMERGENCY -> VIP -> PRIORITY -> OPD), then token.
    """
    allowed_statuses = (
        ["CHECKED_IN", "IN_CONSULTATION", "PENDING_FACULTY_SIGNOFF", "CONSULT_DONE", "COMPLETED"]
        if include_all_today
        else ["CHECKED_IN"]
    )
    ist_today = datetime.now(IST).date()
    day_start = datetime.combine(ist_today, datetime.min.time(), tzinfo=IST).astimezone(UTC)
    day_end = datetime.combine(ist_today, datetime.max.time(), tzinfo=IST).astimezone(UTC)

    stmt = (
        select(Visit, Patient)
        .join(Patient, Patient.uhid == Visit.patient_uhid)
        .where(
            Visit.status.in_(allowed_statuses),
            Visit.voided_at.is_(None),
            Visit.check_in_time >= day_start,
            Visit.check_in_time <= day_end,
        )
    )
    if service_code:
        stmt = stmt.where(Visit.service_code == service_code)
    if counter_code:
        stmt = stmt.where(Visit.counter_code == counter_code)

    now = datetime.now(UTC)
    rows = db.execute(stmt).all()

    doc_ids = {
        v.assigned_doctor_id for v, _ in rows if v.assigned_doctor_id
    } | {
        v.consulting_doctor_id for v, _ in rows if v.consulting_doctor_id
    }
    doc_names: dict[str, str] = {}
    if doc_ids:
        for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all():
            doc_names[u.user_id] = u.name

    type_order = {"EMERGENCY": 0, "VIP": 1, "PRIORITY": 2, "OPD": 3, "IPD": 4}

    queue_items: list[dict[str, Any]] = []
    for visit, patient in rows:
        waiting_minutes = int((now - visit.check_in_time).total_seconds() / 60)
        queue_items.append(
            {
                "visit_id": visit.visit_id,
                "patient_uhid": visit.patient_uhid,
                "token_number": visit.token_number,
                "token_series": visit.token_series,
                "token_colour": visit.token_colour,
                "token_symbol": visit.token_symbol,
                "name": patient.name_original,
                "age": patient.estimated_age_years,
                "gender": patient.gender,
                "visit_type": visit.visit_type,
                "priority_flag": visit.visit_type in ("PRIORITY", "VIP", "EMERGENCY"),
                "priority_reason": visit.priority_reason_code,
                "service": visit.service_code,
                "department_code": visit.department_code,
                "assigned_doctor_id": visit.assigned_doctor_id,
                "assigned_doctor_name": doc_names.get(visit.assigned_doctor_id) if visit.assigned_doctor_id else None,
                "consulting_doctor_id": visit.consulting_doctor_id,
                "consulting_doctor_name": doc_names.get(visit.consulting_doctor_id) if visit.consulting_doctor_id else None,
                "minutes_waiting": waiting_minutes,
                "status": visit.status,
                "check_in_time": visit.check_in_time.isoformat(),
            }
        )

    # Sort by priority order, then token number ascending (1, 2, 3, ...), then check-in time
    queue_items.sort(
        key=lambda item: (
            type_order.get(item["visit_type"], 99),
            item["token_number"],
            item["check_in_time"],
        )
    )
    return queue_items
