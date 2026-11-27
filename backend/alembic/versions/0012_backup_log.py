"""Create backup_log table for WP0.12.

Revision ID: 0012_backup_log
Revises: 0011_ai_model_registry
Create Date: 2026-11-22

PRD Section 6.12 (P0-OPS-1 to P0-OPS-6):
- backup_log table: records every backup attempt, restore test, and their outcomes.
- Seed ops permissions for backup status view.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012_backup_log"
down_revision: str | None = "0011_ai_model_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS backup_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            backup_type VARCHAR(32) NOT NULL DEFAULT 'FULL' CHECK (backup_type IN ('FULL', 'WAL', 'RESTORE_TEST')),
            status VARCHAR(32) NOT NULL CHECK (status IN ('SUCCESS', 'FAILED', 'IN_PROGRESS', 'RESTORE_VERIFIED', 'RESTORE_FAILED')),
            started_at TIMESTAMP WITH TIME ZONE NOT NULL,
            finished_at TIMESTAMP WITH TIME ZONE NULL,
            backup_file_path VARCHAR(512) NULL,
            backup_size_bytes BIGINT NULL,
            checksum_sha256 VARCHAR(64) NULL,
            error_message TEXT NULL,
            restore_test_db VARCHAR(128) NULL,
            restore_verified_at TIMESTAMP WITH TIME ZONE NULL,
            chain_verified BOOLEAN NULL,
            notes TEXT NULL,

            -- Standard columns (P0-DB-3)
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL
        );

        CREATE INDEX IF NOT EXISTS idx_backup_log_started ON backup_log(started_at DESC);
        CREATE INDEX IF NOT EXISTS idx_backup_log_status ON backup_log(status);
        CREATE INDEX IF NOT EXISTS idx_backup_log_type ON backup_log(backup_type);

        GRANT SELECT, INSERT, UPDATE ON backup_log TO ayursutra_app;
        """
    )

    op.execute(
        """
        INSERT INTO permission (code, description)
        VALUES
            ('ops:view_backup_status', 'View backup status and restore test log'),
            ('ops:view_health', 'View system health dashboard and clock drift status')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('ADMIN', 'ops:view_backup_status'),
            ('ADMIN', 'ops:view_health'),
            ('SUPERVISOR', 'ops:view_health')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permission WHERE permission_code IN ('ops:view_backup_status', 'ops:view_health');
        DELETE FROM permission WHERE code IN ('ops:view_backup_status', 'ops:view_health');
        DROP TABLE IF EXISTS backup_log CASCADE;
        """
    )
