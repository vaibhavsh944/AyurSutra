"""Automated Test Suite for Phase 1 WP1.6: Visit Creation, VIP Rules, Tokens & Queue.

PRD Section 4.4, Section 4.6, Section 4.7, Section 6.1, Section 6.3, Section 11 (WP1.6), Section 12:
- RECEPTION cannot set VIP. SUPERVISOR can.
- Tokens restart each day per counter and never repeat within a day.
- Visit IDs restart daily and never repeat.
- A voided visit stays visible to auditors and its token is not reused.
- Marking LEFT_WITHOUT_SEEN stores the time and does not block a new visit.
- Live queue sorting: Emergency -> VIP -> Priority -> OPD, then token.
"""

import uuid
from collections.abc import Generator
from datetime import date

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.patient import Patient
from backend.app.models.visit import Visit
from backend.app.services.name_service import build_phonetic_key
from backend.app.services.visit_service import (
    create_visit,
    get_live_queue,
    get_token_colour,
    get_token_symbol,
    mark_left_without_seen,
    void_visit,
)
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _create_test_patient(db: Session, name: str) -> Patient:
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-261122-{suffix}-1"
    p = Patient(
        uhid=uhid,
        name_original=name,
        name_latin=name,
        phonetic_key=build_phonetic_key(name),
        gender="MALE",
        dob=date(1985, 4, 12),
        estimated_age_years=41,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()
    return p


def test_vip_permission_enforcement(db: Session) -> None:
    """RECEPTION cannot set VIP. SUPERVISOR can.

    PRD Section 3 & Section 12:
    'RECEPTION cannot set VIP. SUPERVISOR can.'
    """
    p = _create_test_patient(db, "VIP Patient Test")

    reception_perms = {"visit:create", "patient:search"}
    supervisor_perms = {"visit:create", "visit:set_vip", "patient:search"}

    # 1. RECEPTION attempting VIP should fail
    with pytest.raises(PermissionError) as exc_info:
        create_visit(
            db=db,
            patient_uhid=p.uhid,
            service_code="OPD_PANCHAKARMA",
            visit_type="VIP",
            payment_category_code="SELF_PAY",
            counter_code="C1",
            user_id="reception_user",
            device_id="DEV-C1",
            user_permissions=reception_perms,
        )
    assert "SUPERVISOR" in str(exc_info.value)
    assert "visit:set_vip" in str(exc_info.value)

    # 2. SUPERVISOR attempting VIP should succeed
    visit = create_visit(
        db=db,
        patient_uhid=p.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="VIP",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="supervisor_user",
        device_id="DEV-C1",
        user_permissions=supervisor_perms,
    )
    db.flush()
    assert visit.visit_type == "VIP"
    assert visit.status == "CHECKED_IN"


def test_daily_token_restart_and_colour_symbol_mapping(db: Session) -> None:
    """Tokens restart each day per counter, 1-999, and follow deterministic colour/symbol rules.

    PRD Section 6.1 & Section 12:
    'Tokens restart each day per counter and never repeat within a day.'
    """
    p1 = _create_test_patient(db, "Patient One")
    p2 = _create_test_patient(db, "Patient Two")
    p3 = _create_test_patient(db, "Patient Three")

    day1 = date(2026, 10, 15)
    day2 = date(2026, 10, 16)

    perms = {"visit:create"}

    # Day 1: Token 1 and 2 on Counter C1
    v1 = create_visit(
        db=db,
        patient_uhid=p1.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=perms,
        date_val=day1,
    )
    db.flush()
    assert v1.token_number == 1
    assert v1.token_colour == get_token_colour(1)  # Red
    assert v1.token_symbol == get_token_symbol(1)  # Lotus

    v2 = create_visit(
        db=db,
        patient_uhid=p2.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=perms,
        date_val=day1,
    )
    db.flush()
    assert v2.token_number == 2
    assert v2.token_colour == get_token_colour(2)  # Blue
    assert v2.token_symbol == get_token_symbol(2)  # Sun

    # Day 2: Tokens must RESTART from 1 on the next day
    v3 = create_visit(
        db=db,
        patient_uhid=p3.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=perms,
        date_val=day2,
    )
    db.flush()
    assert v3.token_number == 1, "Token did not restart from 1 on the new day"
    assert v3.visit_id.startswith(f"V-{day2.strftime('%y%m%d')}-0001")


def test_void_visit_keeps_record_and_does_not_reuse_token(db: Session) -> None:
    """A voided visit stays visible to auditors and its token is not reused.

    PRD Section 4.8 & Section 12:
    'A voided visit stays visible to auditors and its token is not reused.'
    """
    p1 = _create_test_patient(db, "Wrong Patient")
    p2 = _create_test_patient(db, "Next Patient")

    day = date(2026, 12, 1)
    perms = {"visit:create"}

    v1 = create_visit(
        db=db,
        patient_uhid=p1.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C2",
        user_id="staff_1",
        device_id="DEV-C2",
        user_permissions=perms,
        date_val=day,
    )
    db.flush()
    token1 = v1.token_number
    visit1_id = v1.visit_id

    # Void v1
    void_visit(
        db=db,
        visit_id=visit1_id,
        void_reason_code="WRONG_PATIENT_SELECTED",
        user_id="supervisor_1",
        device_id="DEV-C2",
    )
    db.flush()

    # Verify v1 is marked VOIDED and still present in DB
    db.expire_all()
    voided = db.scalars(select(Visit).where(Visit.visit_id == visit1_id)).first()
    assert voided is not None
    assert voided.status == "VOIDED"
    assert voided.void_reason_code == "WRONG_PATIENT_SELECTED"
    assert voided.voided_at is not None

    # Next check in on counter C2 must NOT reuse token 1
    v2 = create_visit(
        db=db,
        patient_uhid=p2.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C2",
        user_id="staff_1",
        device_id="DEV-C2",
        user_permissions=perms,
        date_val=day,
    )
    db.flush()
    assert v2.token_number == token1 + 1, (
        f"Token was reused! Got {v2.token_number}, expected {token1 + 1}"
    )


def test_mark_left_without_seen_does_not_block_new_visit(db: Session) -> None:
    """Marking LEFT_WITHOUT_SEEN stores the time and does not block a new visit.

    PRD Section 6.3 & Section 12:
    'Marking LEFT_WITHOUT_SEEN stores the time and does not block a new visit.'
    """
    p = _create_test_patient(db, "Impatient Patient")
    perms = {"visit:create"}

    v1 = create_visit(
        db=db,
        patient_uhid=p.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=perms,
    )
    db.flush()

    # Mark left without seen
    mark_left_without_seen(
        db=db,
        visit_id=v1.visit_id,
        user_id="staff_1",
        device_id="DEV-C1",
    )
    db.flush()

    db.expire_all()
    v1_reloaded = db.scalars(select(Visit).where(Visit.visit_id == v1.visit_id)).first()
    assert v1_reloaded is not None
    assert v1_reloaded.status == "LEFT_WITHOUT_SEEN"
    assert v1_reloaded.left_at is not None

    # Patient returns later and checks in again -> must succeed
    v2 = create_visit(
        db=db,
        patient_uhid=p.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=perms,
    )
    db.flush()
    assert v2.status == "CHECKED_IN"
    assert v2.visit_id != v1.visit_id


def test_live_queue_sorting_by_priority_then_token(db: Session) -> None:
    """Live queue sorts by visit type priority (EMERGENCY -> VIP -> PRIORITY -> OPD), then token.

    PRD Section 6.3:
    'It sorts by visit type priority, then token.'
    """
    p_opd = _create_test_patient(db, "Regular OPD Patient")
    p_vip = _create_test_patient(db, "VIP Dignitary")
    p_emer = _create_test_patient(db, "Emergency Trauma Patient")
    p_prior = _create_test_patient(db, "Senior Citizen Priority")

    sup_perms = {"visit:create", "visit:set_vip"}

    # 1. Create OPD visit first (Token 10)
    v_opd = create_visit(
        db=db,
        patient_uhid=p_opd.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=sup_perms,
    )
    # 2. Create Priority visit second (Token 11)
    v_prior = create_visit(
        db=db,
        patient_uhid=p_prior.uhid,
        service_code="OPD_GENERAL",
        visit_type="PRIORITY",
        priority_reason_code="SENIOR_CITIZEN",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=sup_perms,
    )
    # 3. Create VIP visit third (Token 12)
    v_vip = create_visit(
        db=db,
        patient_uhid=p_vip.uhid,
        service_code="OPD_GENERAL",
        visit_type="VIP",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="sup_1",
        device_id="DEV-C1",
        user_permissions=sup_perms,
    )
    # 4. Create Emergency visit fourth (Token 13)
    v_emer = create_visit(
        db=db,
        patient_uhid=p_emer.uhid,
        service_code="OPD_GENERAL",
        visit_type="EMERGENCY",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        user_id="staff_1",
        device_id="DEV-C1",
        user_permissions=sup_perms,
    )
    db.flush()

    queue = get_live_queue(db, service_code="OPD_GENERAL")
    assert len(queue) >= 4

    # Extract positions of our 4 test visits
    pos = {item["visit_id"]: idx for idx, item in enumerate(queue)}

    # Emergency must be ahead of VIP, VIP ahead of Priority, Priority ahead of OPD
    assert pos[v_emer.visit_id] < pos[v_vip.visit_id], "Emergency was not sorted before VIP"
    assert pos[v_vip.visit_id] < pos[v_prior.visit_id], "VIP was not sorted before Priority"
    assert pos[v_prior.visit_id] < pos[v_opd.visit_id], "Priority was not sorted before regular OPD"
