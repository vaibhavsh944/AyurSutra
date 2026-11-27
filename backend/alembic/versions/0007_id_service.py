"""Create id_counter and uhid_alias tables for ID service.

Revision ID: 0007_id_service
Revises: 0006_permissions
Create Date: 2026-11-22

PRD Section 6.5 & WP0.6:
- Counters live in a table and are taken with row lock (P0-ID-1 to P0-ID-5).
- Gap-free series (bill numbers) never skip on a failed transaction.
- UHID aliases for merged patients (never reuse or edit UHID).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_id_service"
down_revision: str | None = "0006_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create id_counter table
    op.execute("""
    CREATE TABLE id_counter (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        series VARCHAR(32) NOT NULL,
        period_key VARCHAR(32) NOT NULL DEFAULT 'global',
        last_value BIGINT NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        CONSTRAINT uq_id_counter_series_period UNIQUE (series, period_key)
    );
    """)

    op.execute("CREATE INDEX idx_id_counter_series_period ON id_counter(series, period_key);")

    # 2. Create uhid_alias table (P0-ID-2: UHID is never reused/edited; merge keeps old UHID as alias)
    op.execute("""
    CREATE TABLE uhid_alias (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        primary_uhid VARCHAR(32) NOT NULL,
        alias_uhid VARCHAR(32) UNIQUE NOT NULL,
        reason TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64)
    );
    """)

    op.execute("CREATE INDEX idx_uhid_alias_primary ON uhid_alias(primary_uhid);")
    op.execute("CREATE INDEX idx_uhid_alias_lookup ON uhid_alias(alias_uhid);")

    # 3. Grant table permissions to application role
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON id_counter TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON uhid_alias TO ayursutra_app;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS uhid_alias;")
    op.execute("DROP TABLE IF EXISTS id_counter;")
