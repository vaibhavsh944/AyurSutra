"""Phase 1 Patient Merge Log Table (WP1.9).

Revision ID: 0019_phase1_merge_log
Revises: 0018_phase1_visit_and_tokens
Create Date: 2026-11-22

PRD Phase 1 Section 5.5:
- In one transaction, visits, contacts, attendants, consents and addresses are re-pointed to survivor.
- patient_merge_log stores moved entity row IDs as JSONB for exact reversible unmerge within 30 days.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019_phase1_merge_log"
down_revision: str | None = "0018_phase1_visit_and_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient_merge_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            survivor_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            retiring_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            reason VARCHAR(256) NOT NULL,
            moved_record_ids JSONB NOT NULL DEFAULT '{}'::jsonb,
            is_undone BOOLEAN NOT NULL DEFAULT FALSE,
            undone_at TIMESTAMP WITH TIME ZONE NULL,
            undone_by VARCHAR(64) NULL,
            undone_reason VARCHAR(256) NULL,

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

        CREATE INDEX IF NOT EXISTS idx_merge_log_survivor ON patient_merge_log(survivor_uhid);
        CREATE INDEX IF NOT EXISTS idx_merge_log_retiring ON patient_merge_log(retiring_uhid);

        GRANT SELECT, INSERT, UPDATE ON patient_merge_log TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS patient_merge_log CASCADE;")
