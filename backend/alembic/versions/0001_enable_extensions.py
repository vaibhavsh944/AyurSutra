"""Enable core PostgreSQL extensions.

Revision ID: 0001_extensions
Revises: None
Create Date: 2026-11-22

PRD Section 4 & Section 6.2 (P0-DB-8):
Extensions are enabled in the first migration so Phases 1, 3 and 5 need no schema surgery.
- uuid-ossp (UUID generation)
- pgcrypto (Cryptographic functions & Argon2/hashing)
- btree_gist (Multi-column exclusion constraints for Phase 3 rooms & washrooms)
- pg_trgm (Trigram matching for patient search)
- unaccent (Accent-insensitive text search)
- fuzzystrmatch (Phonetic matching for Kannada/Hindi names)
- vector (pgvector for Phase 5 AI embeddings)
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_extensions"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTENSIONS = [
    "uuid-ossp",
    "pgcrypto",
    "btree_gist",
    "pg_trgm",
    "unaccent",
    "fuzzystrmatch",
    "vector",
]


def upgrade() -> None:
    for ext in EXTENSIONS:
        op.execute(f'CREATE EXTENSION IF NOT EXISTS "{ext}";')


def downgrade() -> None:
    # In PostgreSQL, dropping extensions requires superuser privileges.
    # Check if current user is superuser before attempting DROP to prevent InsufficientPrivilege.
    for ext in reversed(EXTENSIONS):
        op.execute(f"""
        DO $$
        BEGIN
            IF (SELECT rolsuper FROM pg_roles WHERE rolname = CURRENT_USER) THEN
                EXECUTE 'DROP EXTENSION IF EXISTS "{ext}"';
            END IF;
        END $$;
        """)
