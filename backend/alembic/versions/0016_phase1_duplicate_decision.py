"""Phase 1 Duplicate Decision Table.

Revision ID: 0016_phase1_duplicate_decision
Revises: 0015_phase1_patient_tables
Create Date: 2026-11-22

PRD Phase 1 Section 5.3, Section 5.4, Section 8, Section 11 (WP1.4):
- Table: duplicate_decision
- Records: score, matched_uhid, choice, reason, user_id, device_id
- Advisory locks on phonetic keys
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_phase1_duplicate_decision"
down_revision: str | None = "0015_phase1_patient_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS duplicate_decision (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NULL,
            matched_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            score INTEGER NOT NULL,
            choice VARCHAR(32) NOT NULL,
            reason VARCHAR(256) NOT NULL,
            user_id VARCHAR(64) NOT NULL,
            device_id VARCHAR(64) NOT NULL,

            -- Standard columns (P0-DB-3)
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_dup_choice CHECK (choice IN ('SAME_PERSON', 'DIFFERENT_PERSON')),
            CONSTRAINT chk_dup_score CHECK (score >= 0 AND score <= 120)
        );

        CREATE INDEX IF NOT EXISTS idx_dup_decision_matched ON duplicate_decision(matched_uhid);
        CREATE INDEX IF NOT EXISTS idx_dup_decision_choice ON duplicate_decision(choice);

        GRANT SELECT, INSERT, UPDATE ON duplicate_decision TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS duplicate_decision CASCADE;")
