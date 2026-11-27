"""Create job table and admin console permissions.

Revision ID: 0013_admin_console
Revises: 0012_backup_log
Create Date: 2026-11-22

PRD Section 6.13 (Admin Console) & Section 7:
- job table: type, payload, status (PENDING, RUNNING, COMPLETED, FAILED), attempts (Worker queue).
- admin:manage_roles permission for viewing and modifying roles and permissions.
- admin:manage_jobs permission for managing background jobs.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013_admin_console"
down_revision: str | None = "0012_backup_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create job table (PRD Section 7)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS job (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            type VARCHAR(64) NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            status VARCHAR(32) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            started_at TIMESTAMP WITH TIME ZONE NULL,
            finished_at TIMESTAMP WITH TIME ZONE NULL,
            error_message TEXT NULL,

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

        CREATE INDEX IF NOT EXISTS idx_job_status ON job(status);
        CREATE INDEX IF NOT EXISTS idx_job_type ON job(type);
        CREATE INDEX IF NOT EXISTS idx_job_scheduled ON job(scheduled_at);

        GRANT SELECT, INSERT, UPDATE ON job TO ayursutra_app;
        """
    )

    # 2. Seed admin permissions
    op.execute(
        """
        INSERT INTO permission (code, description)
        VALUES
            ('admin:manage_roles', 'View and manage system roles and role-permission assignments'),
            ('admin:manage_jobs', 'View and control background asynchronous worker jobs')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('ADMIN', 'admin:manage_roles'),
            ('ADMIN', 'admin:manage_jobs')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permission WHERE permission_code IN ('admin:manage_roles', 'admin:manage_jobs');
        DELETE FROM permission WHERE code IN ('admin:manage_roles', 'admin:manage_jobs');
        DROP TABLE IF EXISTS job CASCADE;
        """
    )
