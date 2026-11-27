"""AyurSutra Database Package."""

from backend.app.db.base import Base, StandardColumnsMixin, StandardModelMixin
from backend.app.db.constraints import (
    age_check_constraint,
    is_valid_age,
    is_valid_phone,
    phone_check_constraint,
    time_range_check_constraint,
)
from backend.app.db.crud import (
    OptimisticLockError,
    RecordNotFoundError,
    async_get_record,
    async_optimistic_update,
    async_void_record,
    sync_get_record,
    sync_optimistic_update,
    sync_void_record,
)
from backend.app.db.session import (
    AsyncSessionLocal,
    MigrationSessionLocal,
    SyncSessionLocal,
    async_engine,
    get_db,
    migration_engine,
    sync_engine,
)

__all__ = [
    "Base",
    "StandardColumnsMixin",
    "StandardModelMixin",
    "phone_check_constraint",
    "age_check_constraint",
    "time_range_check_constraint",
    "is_valid_phone",
    "is_valid_age",
    "OptimisticLockError",
    "RecordNotFoundError",
    "sync_get_record",
    "sync_optimistic_update",
    "sync_void_record",
    "async_get_record",
    "async_optimistic_update",
    "async_void_record",
    "async_engine",
    "sync_engine",
    "migration_engine",
    "AsyncSessionLocal",
    "SyncSessionLocal",
    "MigrationSessionLocal",
    "get_db",
]
