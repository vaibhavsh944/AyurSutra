"""Phase 1 Visit, Token, and Registration Timing Tables.

Revision ID: 0018_phase1_visit_and_tokens
Revises: 0017_phase1_consent
Create Date: 2026-11-22

PRD Phase 1 Section 4.4, Section 4.6, Section 4.7, Section 6.1, Section 6.3, Section 8, Section 11 (WP1.6):
- visit table (visit_id format V-YYMMDD-NNNN)
- token restarting daily per counter (1-999)
- registration_timing table for flow measurement
- Constraints: visit_type in ('OPD', 'PRIORITY', 'VIP', 'EMERGENCY', 'IPD')
- Grants to ayursutra_app
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018_phase1_visit_and_tokens"
down_revision: str | None = "0017_phase1_consent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Visit master table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS visit (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            visit_id VARCHAR(32) UNIQUE NOT NULL,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            appointment_id UUID NULL,
            service_code VARCHAR(64) NOT NULL REFERENCES service(code),
            visit_type VARCHAR(32) NOT NULL,
            priority_reason_code VARCHAR(64) NULL REFERENCES priority_reason(code),
            payment_category_code VARCHAR(64) NOT NULL REFERENCES payment_category(code),
            counter_code VARCHAR(32) NOT NULL REFERENCES counter(code),
            token_number INTEGER NOT NULL,
            token_series VARCHAR(16) NOT NULL DEFAULT 'MAIN',
            token_colour VARCHAR(32) NOT NULL,
            token_symbol VARCHAR(32) NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'CHECKED_IN' REFERENCES status_definition(code),
            who_answered VARCHAR(32) NOT NULL DEFAULT 'PATIENT',
            source VARCHAR(32) NOT NULL DEFAULT 'LIVE',
            check_in_time TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            left_at TIMESTAMP WITH TIME ZONE NULL,
            original_paper_time TIMESTAMP WITH TIME ZONE NULL,
            flow_started_at TIMESTAMP WITH TIME ZONE NULL,
            check_in_pressed_at TIMESTAMP WITH TIME ZONE NULL,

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

            CONSTRAINT chk_visit_type CHECK (visit_type IN ('OPD', 'PRIORITY', 'VIP', 'EMERGENCY', 'IPD')),
            CONSTRAINT chk_token_number CHECK (token_number >= 1 AND token_number <= 999),
            CONSTRAINT chk_who_answered CHECK (who_answered IN ('PATIENT', 'ATTENDANT')),
            CONSTRAINT chk_visit_source CHECK (source IN ('LIVE', 'BACK_ENTERED'))
        );

        CREATE INDEX IF NOT EXISTS idx_visit_patient ON visit(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_visit_status ON visit(status);
        CREATE INDEX IF NOT EXISTS idx_visit_date ON visit(check_in_time);
        CREATE INDEX IF NOT EXISTS idx_visit_counter_token ON visit(counter_code, token_number, check_in_time);
        """
    )

    # 2. Registration timing table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS registration_timing (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            visit_id VARCHAR(32) NOT NULL REFERENCES visit(visit_id) ON DELETE CASCADE,
            patient_kind VARCHAR(32) NOT NULL,
            flow_started TIMESTAMP WITH TIME ZONE NOT NULL,
            check_in_pressed TIMESTAMP WITH TIME ZONE NOT NULL,
            duration_seconds NUMERIC(10, 3) NOT NULL,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_patient_kind CHECK (patient_kind IN ('NEW', 'RETURNING', 'EMERGENCY'))
        );

        CREATE INDEX IF NOT EXISTS idx_reg_timing_visit ON registration_timing(visit_id);
        """
    )

    # 3. Grants
    op.execute("GRANT SELECT, INSERT, UPDATE ON visit, registration_timing TO ayursutra_app;")


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS registration_timing CASCADE;
        DROP TABLE IF EXISTS visit CASCADE;
        """
    )
