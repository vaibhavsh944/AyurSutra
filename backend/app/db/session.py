"""Database session and engine management.

Provides:
- Async engine and sessionmaker (for FastAPI app runtime using asyncpg)
- Sync engine and sessionmaker (for migrations and administrative operations using psycopg2)
- FastAPI dependency `get_db`
"""

from collections.abc import AsyncGenerator

from backend.app.core.config import get_settings
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

settings = get_settings()

import os

# PRD Section 9: Sized for 50 simultaneous users on dedicated Docker; tuned for Neon pooled endpoint on Vercel
_IS_VERCEL = bool(os.environ.get("VERCEL"))
POOL_SIZE = 10 if _IS_VERCEL else 50
MAX_OVERFLOW = 15 if _IS_VERCEL else 20
POOL_TIMEOUT = 10 if _IS_VERCEL else 30
POOL_RECYCLE = 300 if _IS_VERCEL else -1

# Async Engine (Runtime application queries via ayursutra_app)
async_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
    pool_size=POOL_SIZE,
    max_overflow=MAX_OVERFLOW,
    pool_timeout=POOL_TIMEOUT,
    pool_recycle=POOL_RECYCLE,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Sync Engine (for scripts, synchronous tasks, or owner migrations)
sync_engine = create_engine(
    settings.sync_database_url,
    echo=False,
    future=True,
    pool_size=POOL_SIZE,
    max_overflow=MAX_OVERFLOW,
    pool_timeout=POOL_TIMEOUT,
    pool_recycle=POOL_RECYCLE,
    pool_pre_ping=True,
)

SyncSessionLocal = sessionmaker(
    bind=sync_engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
)

# Migration Engine (runs as ayursutra_owner)
migration_engine = create_engine(
    settings.migration_sync_url,
    echo=False,
    future=True,
    pool_pre_ping=True,
)

MigrationSessionLocal = sessionmaker(
    bind=migration_engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for obtaining an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
