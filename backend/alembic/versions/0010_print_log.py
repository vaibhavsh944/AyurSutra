"""Create print_log table and print service permissions.

Revision ID: 0010_print_log
Revises: 0009_sync_offline_conflicts
Create Date: 2026-11-22

PRD Section 6.9 (P0-PRINT-1 to P0-PRINT-3) & Section 7:
- print_log table recording every print event and marking reprints (P0-PRINT-2).
- Thermal-slip (80mm) and A4 PDF rendering in English, Kannada, Hindi, Marathi (P0-PRINT-1).
- Test page with Kannada, Hindi, Marathi, English and Zero-PII QR code (P0-PRINT-3).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_print_log"
down_revision: str | None = "0009_sync_offline_conflicts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create print_log table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS print_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            template_name VARCHAR(64) NOT NULL,
            document_type VARCHAR(32) NOT NULL,
            language VARCHAR(8) NOT NULL DEFAULT 'en',
            is_reprint BOOLEAN NOT NULL DEFAULT FALSE,
            reprint_count INTEGER NOT NULL DEFAULT 0,
            original_print_id UUID REFERENCES print_log(id) ON DELETE SET NULL,
            context_reference VARCHAR(128) NOT NULL,
            content_checksum VARCHAR(64) NOT NULL,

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

        CREATE INDEX IF NOT EXISTS idx_print_log_context ON print_log(context_reference);
        CREATE INDEX IF NOT EXISTS idx_print_log_template ON print_log(template_name);
        CREATE INDEX IF NOT EXISTS idx_print_log_created ON print_log(created_at DESC);
        """
    )

    # 2. Grant least privilege permissions on print_log to ayursutra_app (P0-DB-2)
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON print_log TO ayursutra_app;
        """
    )

    # 3. Seed print permissions and assign to starting roles
    op.execute(
        """
        INSERT INTO permission (code, description)
        VALUES
            ('print:render', 'Render document templates into 80mm thermal slip or A4 PDF'),
            ('print:reprint', 'Reprint an existing document marked with reprint banner'),
            ('print:view_log', 'View print audit log and reprint histories')
        ON CONFLICT (code) DO NOTHING;

        -- Assign permissions
        -- ADMIN gets all
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('ADMIN', 'print:render'),
            ('ADMIN', 'print:reprint'),
            ('ADMIN', 'print:view_log'),
            -- RECEPTION
            ('RECEPTION', 'print:render'),
            ('RECEPTION', 'print:reprint'),
            -- DOCTOR
            ('DOCTOR', 'print:render'),
            ('DOCTOR', 'print:reprint'),
            -- SUPERVISOR
            ('SUPERVISOR', 'print:render'),
            ('SUPERVISOR', 'print:reprint'),
            ('SUPERVISOR', 'print:view_log'),
            -- ACCOUNTANT
            ('ACCOUNTANT', 'print:render'),
            ('ACCOUNTANT', 'print:reprint'),
            -- THERAPIST
            ('THERAPIST', 'print:render')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permission WHERE permission_code IN ('print:render', 'print:reprint', 'print:view_log');
        DELETE FROM permission WHERE code IN ('print:render', 'print:reprint', 'print:view_log');
        DROP TABLE IF EXISTS print_log CASCADE;
        """
    )
