"""AyurSutra Database CRUD Helpers: Optimistic Locking and Void-with-Reason.

PRD Section 6.2:
- P0-DB-3: Updates must send the version they read; a mismatch returns HTTP 409.
- P0-DB-4: Nothing is deleted. Business tables carry voided_at, voided_by and
  void_reason_code. A void leaves the original visible to auditors.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.db.base import Base
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))


class OptimisticLockError(HTTPException):
    """Raised when an update is attempted with a stale version number (HTTP 409)."""

    def __init__(
        self,
        entity_id: uuid.UUID | str,
        expected_version: int,
        current_version: int | None = None,
        detail: str | None = None,
    ) -> None:
        message = (
            detail
            or f"Version conflict on record {entity_id}: expected version {expected_version}, but current version is {current_version}"
        )
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "entity_id": str(entity_id),
                "expected_version": expected_version,
                "current_version": current_version,
                "message": message,
            },
        )


class RecordNotFoundError(HTTPException):
    """Raised when the target record does not exist."""

    def __init__(self, entity_id: uuid.UUID | str) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RECORD_NOT_FOUND",
                "entity_id": str(entity_id),
                "message": f"Record with ID {entity_id} not found",
            },
        )


# --- Synchronous CRUD Helpers ---


def sync_get_record[T: Base](
    session: Session, model: type[T], record_id: uuid.UUID | str
) -> T | None:
    """Fetch a single record by ID."""
    stmt = select(model).where(model.id == record_id)  # type: ignore[attr-defined]
    return session.scalars(stmt).first()


def sync_optimistic_update[T: Base](
    session: Session,
    model: type[T],
    record_id: uuid.UUID | str,
    expected_version: int,
    values: dict[str, Any],
    updated_by: str | None = None,
) -> T:
    """Update a record verifying expected_version. Raises HTTP 409 if version mismatched."""
    now = datetime.now(IST)
    update_data = {
        **values,
        "version": expected_version + 1,
        "updated_at": now,
    }
    if updated_by is not None:
        update_data["updated_by"] = updated_by

    stmt = (
        update(model)
        .where(
            model.id == record_id,  # type: ignore[attr-defined]
            model.version == expected_version,  # type: ignore[attr-defined]
        )
        .values(**update_data)
        .returning(model)
    )

    result = session.execute(stmt)
    updated_obj = result.scalar_one_or_none()

    if updated_obj is None:
        # Check whether record exists or version mismatched
        current = sync_get_record(session, model, record_id)
        if current is None:
            raise RecordNotFoundError(record_id)
        current_version = getattr(current, "version", None)
        raise OptimisticLockError(
            entity_id=record_id,
            expected_version=expected_version,
            current_version=current_version,
        )

    session.flush()
    return updated_obj


def sync_void_record[T: Base](
    session: Session,
    model: type[T],
    record_id: uuid.UUID | str,
    expected_version: int,
    voided_by: str,
    void_reason_code: str,
) -> T:
    """Void a record with reason (P0-DB-4). Original record remains in DB and visible."""
    now = datetime.now(IST)
    return sync_optimistic_update(
        session=session,
        model=model,
        record_id=record_id,
        expected_version=expected_version,
        values={
            "voided_at": now,
            "voided_by": voided_by,
            "void_reason_code": void_reason_code,
        },
        updated_by=voided_by,
    )


# --- Asynchronous CRUD Helpers (for FastAPI async routes) ---


async def async_get_record[T: Base](
    session: AsyncSession, model: type[T], record_id: uuid.UUID | str
) -> T | None:
    """Fetch a single record by ID asynchronously."""
    stmt = select(model).where(model.id == record_id)  # type: ignore[attr-defined]
    result = await session.execute(stmt)
    return result.scalars().first()


async def async_optimistic_update[T: Base](
    session: AsyncSession,
    model: type[T],
    record_id: uuid.UUID | str,
    expected_version: int,
    values: dict[str, Any],
    updated_by: str | None = None,
) -> T:
    """Update a record verifying expected_version asynchronously."""
    now = datetime.now(IST)
    update_data = {
        **values,
        "version": expected_version + 1,
        "updated_at": now,
    }
    if updated_by is not None:
        update_data["updated_by"] = updated_by

    stmt = (
        update(model)
        .where(
            model.id == record_id,  # type: ignore[attr-defined]
            model.version == expected_version,  # type: ignore[attr-defined]
        )
        .values(**update_data)
        .returning(model)
    )

    result = await session.execute(stmt)
    updated_obj = result.scalar_one_or_none()

    if updated_obj is None:
        current = await async_get_record(session, model, record_id)
        if current is None:
            raise RecordNotFoundError(record_id)
        current_version = getattr(current, "version", None)
        raise OptimisticLockError(
            entity_id=record_id,
            expected_version=expected_version,
            current_version=current_version,
        )

    await session.flush()
    return updated_obj


async def async_void_record[T: Base](
    session: AsyncSession,
    model: type[T],
    record_id: uuid.UUID | str,
    expected_version: int,
    voided_by: str,
    void_reason_code: str,
) -> T:
    """Void a record with reason asynchronously (P0-DB-4)."""
    now = datetime.now(IST)
    return await async_optimistic_update(
        session=session,
        model=model,
        record_id=record_id,
        expected_version=expected_version,
        values={
            "voided_at": now,
            "voided_by": voided_by,
            "void_reason_code": void_reason_code,
        },
        updated_by=voided_by,
    )
