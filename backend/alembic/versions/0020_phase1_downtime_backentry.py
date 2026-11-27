"""Phase 1 Downtime Back-Entry and Reconciliation Tables (WP1.10).

Revision ID: 0020_phase1_downtime_backentry
Revises: 0019_phase1_merge_log
Create Date: 2026-11-22

PRD Phase 1 Section 7:
- Paper downtime back-entry with reserved UHID range per counter.
- Reconcile tool: paper forms counted against records created, differences listed.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020_phase1_downtime_backentry"
down_revision: str | None = "0019_phase1_merge_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add paper_form_number to visit table
    op.execute(
        """
        ALTER TABLE visit ADD COLUMN IF NOT EXISTS paper_form_number VARCHAR(64) NULL;
        CREATE INDEX IF NOT EXISTS idx_visit_paper_form_num ON visit(paper_form_number);
        """
    )

    # 2. Create downtime_reconciliation table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS downtime_reconciliation (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            counter_code VARCHAR(32) NOT NULL REFERENCES counter(code),
            session_date DATE NOT NULL,
            paper_forms_counted INTEGER NOT NULL,
            digital_records_count INTEGER NOT NULL,
            difference INTEGER NOT NULL,
            status VARCHAR(32) NOT NULL,
            reason_for_difference VARCHAR(256) NULL,
            supervisor_user_id VARCHAR(64) NOT NULL,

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

        CREATE INDEX IF NOT EXISTS idx_reconciliation_counter ON downtime_reconciliation(counter_code, session_date);

        GRANT SELECT, INSERT, UPDATE ON downtime_reconciliation TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS downtime_reconciliation CASCADE;")
    op.execute("ALTER TABLE visit DROP COLUMN IF EXISTS paper_form_number;")
