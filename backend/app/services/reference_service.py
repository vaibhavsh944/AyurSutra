"""AyurSutra Reference Data and Location Service.

PRD Section 4.4, Section 5.7, Section 6.1, Section 8, Section 11 (WP1.1):
- Services
- Counters
- Status definitions
- Priority reasons
- Payment categories
- Location hierarchy: State -> District -> Taluka -> Village
- Fast location search
- Location import tool (from official JSON/LGD dataset)
"""

import uuid
from typing import Any

from backend.app.models.reference import (
    Counter,
    LocationDistrict,
    LocationState,
    LocationTaluka,
    LocationVillage,
    PaymentCategory,
    PriorityReason,
    Service,
    StatusDefinition,
)
from backend.app.schemas.reference import (
    CounterCreate,
    LocationImportItem,
    LocationSearchResult,
    PaymentCategoryCreate,
    PriorityReasonCreate,
    ServiceCreate,
)
from backend.app.services.audit import sync_log_event
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

# --- Services ---


def list_services(db: Session, active_only: bool = True) -> list[Service]:
    stmt = select(Service)
    if active_only:
        stmt = stmt.where(Service.active.is_(True), Service.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(Service.code)).all())


def get_service_by_code(db: Session, code: str) -> Service | None:
    stmt = select(Service).where(Service.code == code, Service.voided_at.is_(None))
    return db.scalars(stmt).first()


def upsert_service(
    db: Session,
    service_in: ServiceCreate,
    user_id: str,
    device_id: str,
) -> Service:
    existing = get_service_by_code(db, service_in.code)
    if existing:
        existing.name_en = service_in.name_en
        existing.name_kn = service_in.name_kn
        existing.name_hi = service_in.name_hi
        existing.name_mr = service_in.name_mr
        existing.next_place_en = service_in.next_place_en
        existing.next_place_kn = service_in.next_place_kn
        existing.next_place_hi = service_in.next_place_hi
        existing.next_place_mr = service_in.next_place_mr
        existing.active = service_in.active
        existing.is_test_placeholder = service_in.is_test_placeholder
        existing.updated_by = user_id
        existing.version += 1
        service_obj = existing
        action = "service_updated"
    else:
        service_obj = Service(
            code=service_in.code,
            name_en=service_in.name_en,
            name_kn=service_in.name_kn,
            name_hi=service_in.name_hi,
            name_mr=service_in.name_mr,
            next_place_en=service_in.next_place_en,
            next_place_kn=service_in.next_place_kn,
            next_place_hi=service_in.next_place_hi,
            next_place_mr=service_in.next_place_mr,
            active=service_in.active,
            is_test_placeholder=service_in.is_test_placeholder,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(service_obj)
        action = "service_created"

    db.flush()
    sync_log_event(
        session=db,
        entity_type="service",
        entity_id=str(service_obj.id),
        action=action,
        user_id=user_id,
        device_id=device_id,
        new_value={"code": service_obj.code, "name_en": service_obj.name_en},
    )
    db.commit()
    db.refresh(service_obj)
    return service_obj


# --- Counters ---


def list_counters(db: Session, active_only: bool = True) -> list[Counter]:
    stmt = select(Counter)
    if active_only:
        stmt = stmt.where(Counter.active.is_(True), Counter.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(Counter.code)).all())


def get_counter_by_code(db: Session, code: str) -> Counter | None:
    stmt = select(Counter).where(Counter.code == code, Counter.voided_at.is_(None))
    return db.scalars(stmt).first()


def upsert_counter(
    db: Session,
    counter_in: CounterCreate,
    user_id: str,
    device_id: str,
) -> Counter:
    existing = get_counter_by_code(db, counter_in.code)
    if existing:
        existing.name = counter_in.name
        existing.device_id = counter_in.device_id
        existing.token_series = counter_in.token_series
        existing.downtime_uhid_from = counter_in.downtime_uhid_from
        existing.downtime_uhid_to = counter_in.downtime_uhid_to
        existing.active = counter_in.active
        existing.is_test_placeholder = counter_in.is_test_placeholder
        existing.updated_by = user_id
        existing.version += 1
        counter_obj = existing
        action = "counter_updated"
    else:
        counter_obj = Counter(
            code=counter_in.code,
            name=counter_in.name,
            device_id=counter_in.device_id,
            token_series=counter_in.token_series,
            downtime_uhid_from=counter_in.downtime_uhid_from,
            downtime_uhid_to=counter_in.downtime_uhid_to,
            active=counter_in.active,
            is_test_placeholder=counter_in.is_test_placeholder,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(counter_obj)
        action = "counter_created"

    db.flush()
    sync_log_event(
        session=db,
        entity_type="counter",
        entity_id=str(counter_obj.id),
        action=action,
        user_id=user_id,
        device_id=device_id,
        new_value={"code": counter_obj.code, "name": counter_obj.name},
    )
    db.commit()
    db.refresh(counter_obj)
    return counter_obj


# --- Status Definitions ---


def list_statuses(db: Session, active_only: bool = True) -> list[StatusDefinition]:
    stmt = select(StatusDefinition)
    if active_only:
        stmt = stmt.where(StatusDefinition.active.is_(True), StatusDefinition.voided_at.is_(None))
    return list(
        db.scalars(stmt.order_by(StatusDefinition.phase_added, StatusDefinition.code)).all()
    )


# --- Priority Reasons ---


def list_priority_reasons(db: Session, active_only: bool = True) -> list[PriorityReason]:
    stmt = select(PriorityReason)
    if active_only:
        stmt = stmt.where(PriorityReason.active.is_(True), PriorityReason.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(PriorityReason.code)).all())


def upsert_priority_reason(
    db: Session,
    priority_in: PriorityReasonCreate,
    user_id: str,
    device_id: str,
) -> PriorityReason:
    stmt = select(PriorityReason).where(
        PriorityReason.code == priority_in.code, PriorityReason.voided_at.is_(None)
    )
    existing = db.scalars(stmt).first()
    if existing:
        existing.label_en = priority_in.label_en
        existing.label_kn = priority_in.label_kn
        existing.label_hi = priority_in.label_hi
        existing.label_mr = priority_in.label_mr
        existing.requires_supervisor = priority_in.requires_supervisor
        existing.active = priority_in.active
        existing.is_test_placeholder = priority_in.is_test_placeholder
        existing.updated_by = user_id
        existing.version += 1
        obj = existing
        action = "priority_reason_updated"
    else:
        obj = PriorityReason(
            code=priority_in.code,
            label_en=priority_in.label_en,
            label_kn=priority_in.label_kn,
            label_hi=priority_in.label_hi,
            label_mr=priority_in.label_mr,
            requires_supervisor=priority_in.requires_supervisor,
            active=priority_in.active,
            is_test_placeholder=priority_in.is_test_placeholder,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(obj)
        action = "priority_reason_created"

    db.flush()
    sync_log_event(
        session=db,
        entity_type="priority_reason",
        entity_id=str(obj.id),
        action=action,
        user_id=user_id,
        device_id=device_id,
        new_value={"code": obj.code, "label_en": obj.label_en},
    )
    db.commit()
    db.refresh(obj)
    return obj


# --- Payment Categories ---


def list_payment_categories(db: Session, active_only: bool = True) -> list[PaymentCategory]:
    stmt = select(PaymentCategory)
    if active_only:
        stmt = stmt.where(PaymentCategory.active.is_(True), PaymentCategory.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(PaymentCategory.code)).all())


def upsert_payment_category(
    db: Session,
    payment_in: PaymentCategoryCreate,
    user_id: str,
    device_id: str,
) -> PaymentCategory:
    stmt = select(PaymentCategory).where(
        PaymentCategory.code == payment_in.code, PaymentCategory.voided_at.is_(None)
    )
    existing = db.scalars(stmt).first()
    if existing:
        existing.label_en = payment_in.label_en
        existing.label_kn = payment_in.label_kn
        existing.label_hi = payment_in.label_hi
        existing.label_mr = payment_in.label_mr
        existing.active = payment_in.active
        existing.is_test_placeholder = payment_in.is_test_placeholder
        existing.updated_by = user_id
        existing.version += 1
        obj = existing
        action = "payment_category_updated"
    else:
        obj = PaymentCategory(
            code=payment_in.code,
            label_en=payment_in.label_en,
            label_kn=payment_in.label_kn,
            label_hi=payment_in.label_hi,
            label_mr=payment_in.label_mr,
            active=payment_in.active,
            is_test_placeholder=payment_in.is_test_placeholder,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(obj)
        action = "payment_category_created"

    db.flush()
    sync_log_event(
        session=db,
        entity_type="payment_category",
        entity_id=str(obj.id),
        action=action,
        user_id=user_id,
        device_id=device_id,
        new_value={"code": obj.code, "label_en": obj.label_en},
    )
    db.commit()
    db.refresh(obj)
    return obj


# --- Locations ---


def list_states(db: Session, active_only: bool = True) -> list[LocationState]:
    stmt = select(LocationState)
    if active_only:
        stmt = stmt.where(LocationState.active.is_(True), LocationState.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(LocationState.name)).all())


def list_districts(
    db: Session, state_id: uuid.UUID | None = None, active_only: bool = True
) -> list[LocationDistrict]:
    stmt = select(LocationDistrict)
    if state_id:
        stmt = stmt.where(LocationDistrict.state_id == state_id)
    if active_only:
        stmt = stmt.where(LocationDistrict.active.is_(True), LocationDistrict.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(LocationDistrict.name)).all())


def list_talukas(
    db: Session, district_id: uuid.UUID | None = None, active_only: bool = True
) -> list[LocationTaluka]:
    stmt = select(LocationTaluka)
    if district_id:
        stmt = stmt.where(LocationTaluka.district_id == district_id)
    if active_only:
        stmt = stmt.where(LocationTaluka.active.is_(True), LocationTaluka.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(LocationTaluka.name)).all())


def list_villages(
    db: Session, taluka_id: uuid.UUID | None = None, active_only: bool = True
) -> list[LocationVillage]:
    stmt = select(LocationVillage)
    if taluka_id:
        stmt = stmt.where(LocationVillage.taluka_id == taluka_id)
    if active_only:
        stmt = stmt.where(LocationVillage.active.is_(True), LocationVillage.voided_at.is_(None))
    return list(db.scalars(stmt.order_by(LocationVillage.name)).all())


def search_locations(db: Session, query_text: str, limit: int = 20) -> list[LocationSearchResult]:
    """Search locations by village or taluka name with hierarchical resolution."""
    pattern = f"%{query_text.strip()}%"
    stmt = (
        select(
            LocationVillage.id.label("village_id"),
            LocationVillage.name.label("village_name"),
            LocationVillage.pincode.label("pincode"),
            LocationVillage.translations.label("translations"),
            LocationTaluka.id.label("taluka_id"),
            LocationTaluka.name.label("taluka_name"),
            LocationDistrict.id.label("district_id"),
            LocationDistrict.name.label("district_name"),
            LocationState.id.label("state_id"),
            LocationState.name.label("state_name"),
        )
        .join(LocationTaluka, LocationVillage.taluka_id == LocationTaluka.id)
        .join(LocationDistrict, LocationTaluka.district_id == LocationDistrict.id)
        .join(LocationState, LocationDistrict.state_id == LocationState.id)
        .where(
            LocationVillage.active.is_(True),
            LocationVillage.voided_at.is_(None),
            or_(
                LocationVillage.name.ilike(pattern),
                LocationTaluka.name.ilike(pattern),
                LocationVillage.pincode.ilike(pattern),
            ),
        )
        .order_by(LocationVillage.name)
        .limit(limit)
    )

    results = db.execute(stmt).all()
    return [
        LocationSearchResult(
            village_id=row.village_id,
            village_name=row.village_name,
            taluka_id=row.taluka_id,
            taluka_name=row.taluka_name,
            district_id=row.district_id,
            district_name=row.district_name,
            state_id=row.state_id,
            state_name=row.state_name,
            pincode=row.pincode,
            translations=row.translations or {},
        )
        for row in results
    ]


def import_location_hierarchy(
    db: Session,
    items: list[LocationImportItem],
    is_test_placeholder: bool,
    user_id: str,
    device_id: str,
) -> dict[str, Any]:
    """Import official location hierarchy batch (states, districts, talukas, villages).

    PRD Section 5.7 & Section 11 (WP1.1):
    Imports run without inventing lists; deduplicates via natural codes.
    """
    states_cache: dict[str, LocationState] = {
        s.code: s for s in db.scalars(select(LocationState)).all()
    }
    districts_cache: dict[str, LocationDistrict] = {
        d.code: d for d in db.scalars(select(LocationDistrict)).all()
    }
    talukas_cache: dict[str, LocationTaluka] = {
        t.code: t for t in db.scalars(select(LocationTaluka)).all()
    }
    villages_cache: dict[str, LocationVillage] = {
        v.code: v for v in db.scalars(select(LocationVillage)).all()
    }

    imported_states = 0
    imported_districts = 0
    imported_talukas = 0
    imported_villages = 0

    for item in items:
        # State
        if item.state_code not in states_cache:
            st = LocationState(
                code=item.state_code,
                name=item.state_name,
                translations=item.translations.get("state", {}),
                is_test_placeholder=is_test_placeholder,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(st)
            db.flush()
            states_cache[item.state_code] = st
            imported_states += 1
        st_obj = states_cache[item.state_code]

        # District
        if item.district_code not in districts_cache:
            dist = LocationDistrict(
                state_id=st_obj.id,
                code=item.district_code,
                name=item.district_name,
                translations=item.translations.get("district", {}),
                is_test_placeholder=is_test_placeholder,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(dist)
            db.flush()
            districts_cache[item.district_code] = dist
            imported_districts += 1
        dist_obj = districts_cache[item.district_code]

        # Taluka
        if item.taluka_code not in talukas_cache:
            tal = LocationTaluka(
                district_id=dist_obj.id,
                code=item.taluka_code,
                name=item.taluka_name,
                translations=item.translations.get("taluka", {}),
                is_test_placeholder=is_test_placeholder,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(tal)
            db.flush()
            talukas_cache[item.taluka_code] = tal
            imported_talukas += 1
        tal_obj = talukas_cache[item.taluka_code]

        # Village
        if item.village_code not in villages_cache:
            vil = LocationVillage(
                taluka_id=tal_obj.id,
                code=item.village_code,
                name=item.village_name,
                translations=item.translations.get("village", {}),
                pincode=item.pincode,
                is_test_placeholder=is_test_placeholder,
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
            db.add(vil)
            db.flush()
            villages_cache[item.village_code] = vil
            imported_villages += 1

    sync_log_event(
        session=db,
        entity_type="location_import",
        entity_id=str(uuid.uuid4()),
        action="locations_imported",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "states": imported_states,
            "districts": imported_districts,
            "talukas": imported_talukas,
            "villages": imported_villages,
            "is_test_placeholder": is_test_placeholder,
        },
    )
    db.commit()

    return {
        "status": "success",
        "imported_states": imported_states,
        "imported_districts": imported_districts,
        "imported_talukas": imported_talukas,
        "imported_villages": imported_villages,
        "total_items_processed": len(items),
    }
