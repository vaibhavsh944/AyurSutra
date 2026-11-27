"""Tests for AyurSutra Phase 0 WP0.2 Database Architecture.

Verifies:
- PRD Section 6.2 & Section 10 (WP0.2):
  1. Role permissions: ayursutra_app cannot ALTER, DROP, or CREATE tables.
  2. Database CHECK constraints:
     - Phone regex: ^\\+91[6-9][0-9]{9}$
     - Age range: 0 <= age <= 120
     - Time sequence: end_time >= start_time
  3. Standard columns & optimistic locking (409 on version mismatch).
  4. Void-with-reason pattern: original record remains visible to auditors.
"""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import psycopg2
import pytest
from backend.app.core.config import get_settings
from backend.app.db.crud import (
    OptimisticLockError,
    sync_get_record,
    sync_optimistic_update,
    sync_void_record,
)
from backend.app.db.session import SyncSessionLocal
from backend.app.models.business_record import BusinessRecord
from backend.app.models.login_session import LoginSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

settings = get_settings()
IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provides a synchronous database session connected as ayursutra_app."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# --- 1. Role Privilege Tests (P0-DB-2) ---


def test_app_role_cannot_alter_table() -> None:
    """Verify application role has NO permission to ALTER tables."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("ALTER TABLE business_record ADD COLUMN illegal_col text;")
    assert "must be owner of table" in str(exc_info.value).lower()
    conn.close()


def test_app_role_cannot_drop_table() -> None:
    """Verify application role has NO permission to DROP tables."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("DROP TABLE business_record;")
    assert "must be owner of table" in str(exc_info.value).lower()
    conn.close()


def test_app_role_cannot_create_table() -> None:
    """Verify application role has NO permission to CREATE tables in public schema."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("CREATE TABLE unauthorized_tbl (id serial primary key);")
    assert "permission denied for schema public" in str(exc_info.value).lower()
    conn.close()


def test_owner_role_can_manage_schema() -> None:
    """Verify migration owner role can create, alter, and drop tables."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("CREATE TABLE owner_temp_tbl (id serial primary key, val text);")
    cur.execute("ALTER TABLE owner_temp_tbl ADD COLUMN extra text;")
    cur.execute("DROP TABLE owner_temp_tbl;")
    conn.close()


# --- 2. Database CHECK Constraint Tests (P0-DB-5) ---


@pytest.mark.parametrize(
    "valid_phone",
    [
        "+919876543210",
        "+916123456789",
        "+917000000000",
        "+918888888888",
        "+919012345678",
    ],
)
def test_phone_check_constraint_valid(db_session: Session, valid_phone: str) -> None:
    """Verify valid Indian mobile numbers are accepted by PostgreSQL."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Valid Phone Patient",
        phone=valid_phone,
        age=30,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    db_session.commit()
    assert record.id is not None
    # Cleanup
    db_session.delete(record)
    db_session.commit()


@pytest.mark.parametrize(
    "invalid_phone",
    [
        "9876543210",  # Missing +91
        "+915123456789",  # Starts with 5 (must be 6-9)
        "+914123456789",  # Starts with 4
        "+9198765",  # Too short
        "+9198765432100",  # Too long (11 digits)
        "+91987654321a",  # Non-numeric character
        "+19876543210",  # Country code is not +91
        "",  # Empty string
    ],
)
def test_phone_check_constraint_invalid(db_session: Session, invalid_phone: str) -> None:
    """Verify invalid phone numbers are rejected by PostgreSQL CHECK constraint."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Invalid Phone Patient",
        phone=invalid_phone,
        age=25,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()
    assert "check_business_record_phone" in str(exc_info.value).lower()


@pytest.mark.parametrize("valid_age", [0, 1, 18, 45, 99, 120])
def test_age_check_constraint_valid(db_session: Session, valid_age: int) -> None:
    """Verify age between 0 and 120 is accepted by PostgreSQL."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Valid Age Patient",
        phone="+919876543210",
        age=valid_age,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    db_session.commit()
    assert record.age == valid_age
    # Cleanup
    db_session.delete(record)
    db_session.commit()


@pytest.mark.parametrize("invalid_age", [-1, -50, 121, 150, 999])
def test_age_check_constraint_invalid(db_session: Session, invalid_age: int) -> None:
    """Verify age outside [0, 120] is rejected by PostgreSQL CHECK constraint."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Invalid Age Patient",
        phone="+919876543210",
        age=invalid_age,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()
    assert "check_business_record_age" in str(exc_info.value).lower()


def test_time_range_check_constraint_valid(db_session: Session) -> None:
    """Verify end_time >= start_time is accepted by PostgreSQL."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Valid Time Patient",
        phone="+919876543210",
        age=35,
        start_time=now,
        end_time=now + timedelta(minutes=45),
    )
    db_session.add(record)
    db_session.commit()
    assert record.id is not None
    # Cleanup
    db_session.delete(record)
    db_session.commit()


def test_time_range_check_constraint_invalid(db_session: Session) -> None:
    """Verify end_time < start_time is rejected by PostgreSQL CHECK constraint."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Invalid Time Patient",
        phone="+919876543210",
        age=35,
        start_time=now,
        end_time=now - timedelta(seconds=1),  # Earlier than start_time
    )
    db_session.add(record)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()
    assert "check_business_record_time_range" in str(exc_info.value).lower()


def test_login_session_time_order_constraint(db_session: Session) -> None:
    """Verify login_session rejects ended < started."""
    now = datetime.now(IST)
    session = LoginSession(
        user_id="USR-001",
        device_id="DEV-001",
        started=now,
        ended=now - timedelta(minutes=10),
        reason="invalid_logout",
    )
    db_session.add(session)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()
    assert "check_session_time_order" in str(exc_info.value).lower()


# --- 3. Optimistic Locking Tests (P0-DB-3) ---


def test_optimistic_locking_success(db_session: Session) -> None:
    """Verify update with matching version increments version to 2."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Initial Patient",
        phone="+919876543210",
        age=40,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    db_session.commit()
    assert record.version == 1

    # Update with version=1
    updated = sync_optimistic_update(
        session=db_session,
        model=BusinessRecord,
        record_id=record.id,
        expected_version=1,
        values={"name": "Updated Patient"},
        updated_by="DR-001",
    )
    db_session.commit()

    assert updated.version == 2
    assert updated.name == "Updated Patient"
    assert updated.updated_by == "DR-001"

    # Cleanup
    db_session.delete(updated)
    db_session.commit()


def test_optimistic_locking_conflict_409(db_session: Session) -> None:
    """Verify update with stale version returns HTTP 409 conflict."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Concurrent Patient",
        phone="+919876543210",
        age=40,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    db_session.commit()

    # First update moves version from 1 -> 2
    sync_optimistic_update(
        session=db_session,
        model=BusinessRecord,
        record_id=record.id,
        expected_version=1,
        values={"notes": "First update notes"},
    )
    db_session.commit()

    # Second concurrent update still attempts with stale expected_version=1
    with pytest.raises(OptimisticLockError) as exc_info:
        sync_optimistic_update(
            session=db_session,
            model=BusinessRecord,
            record_id=record.id,
            expected_version=1,  # Stale version!
            values={"notes": "Conflicting update notes"},
        )

    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail["code"] == "VERSION_CONFLICT"
    assert detail["expected_version"] == 1
    assert detail["current_version"] == 2

    # Cleanup
    current = sync_get_record(db_session, BusinessRecord, record.id)
    if current:
        db_session.delete(current)
        db_session.commit()


# --- 4. Void-with-Reason Pattern Tests (P0-DB-4) ---


def test_void_with_reason_retains_row(db_session: Session) -> None:
    """Verify voiding sets void columns and retains the original row for auditors."""
    now = datetime.now(IST)
    record = BusinessRecord(
        name="Audited Patient",
        phone="+919876543210",
        age=50,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(record)
    db_session.commit()

    record_id = record.id
    assert record.is_voided is False
    assert record.voided_at is None

    # Void the record
    voided = sync_void_record(
        session=db_session,
        model=BusinessRecord,
        record_id=record_id,
        expected_version=1,
        voided_by="SUPERVISOR-01",
        void_reason_code="VOID_ENTRY_ERROR",
    )
    db_session.commit()

    # Verify fields on returned instance
    assert voided.version == 2
    assert voided.is_voided is True
    assert voided.voided_at is not None
    assert voided.voided_by == "SUPERVISOR-01"
    assert voided.void_reason_code == "VOID_ENTRY_ERROR"

    # CRITICAL AUDIT CHECK: Query the row directly from the database
    # It MUST still exist and remain completely visible
    re_queried = sync_get_record(db_session, BusinessRecord, record_id)
    assert re_queried is not None
    assert re_queried.id == record_id
    assert re_queried.name == "Audited Patient"
    assert re_queried.is_voided is True
    assert re_queried.void_reason_code == "VOID_ENTRY_ERROR"

    # Cleanup
    db_session.delete(re_queried)
    db_session.commit()
