"""WP-AI-INT-1: AI Portal Integration Schema, Corpus Segregation & Patient Prakriti Intake.

PRD Reference: ayursutra_prd_ai_integration_for_staff_and_patient_portals.md (Section 3.1 & Section 8)

Includes:
- Enum `ai_corpus_type` ('CLINICAL', 'PATIENT_FAQ')
- `ai_document.corpus_type` column (default 'CLINICAL') + partial index `ix_ai_document_corpus`
- `patient_prakriti_intake` table with StandardModelMixin audit/void columns & FK to `patient_preregistration(id)`
- Permissions `ai:patient_faq`, `prakriti:patient_submit` and RECEPTION assignment

Revision ID: 0031_ai_portal_integration
Revises: 0030_ai_chunk_1024_integrity
Create Date: 2026-11-30 15:38:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0031_ai_portal_integration"
down_revision: Union[str, None] = "0030_ai_chunk_1024_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend ai_document to support corpus segregation
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'ai_corpus_type') THEN
                CREATE TYPE ai_corpus_type AS ENUM ('CLINICAL', 'PATIENT_FAQ');
            END IF;
        END
        $$;

        ALTER TABLE ai_document
            ADD COLUMN IF NOT EXISTS corpus_type ai_corpus_type NOT NULL DEFAULT 'CLINICAL';

        CREATE INDEX IF NOT EXISTS ix_ai_document_corpus
            ON ai_document(corpus_type)
            WHERE voided_at IS NULL;
    """)

    # 2. Create Patient Pre-Consultation Prakriti Intake table
    op.execute("""
        CREATE TABLE IF NOT EXISTS patient_prakriti_intake (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),

            prereg_id UUID REFERENCES patient_preregistration(id) ON DELETE SET NULL,
            visit_id VARCHAR(32),
            uhid VARCHAR(32),
            form_version VARCHAR(32) NOT NULL DEFAULT 'NIMHANS_BPI_V1',
            answers JSONB NOT NULL,
            who_answered VARCHAR(16) NOT NULL,
            CONSTRAINT chk_prakriti_intake_who_answered CHECK (who_answered IN ('PATIENT', 'ATTENDANT')),
            acute_illness BOOLEAN NOT NULL DEFAULT FALSE,
            language VARCHAR(8) NOT NULL DEFAULT 'en',
            is_consumed BOOLEAN NOT NULL DEFAULT FALSE,
            consumed_at TIMESTAMPTZ,
            consumed_by VARCHAR(64)
        );

        CREATE INDEX IF NOT EXISTS ix_prakriti_intake_lookup
            ON patient_prakriti_intake(uhid, visit_id)
            WHERE voided_at IS NULL;

        CREATE INDEX IF NOT EXISTS ix_prakriti_intake_prereg
            ON patient_prakriti_intake(prereg_id)
            WHERE voided_at IS NULL;
    """)

    # Grant table privileges to application DB role when present
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ayursutra_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON patient_prakriti_intake TO ayursutra_app;
            END IF;
        END
        $$;
    """)

    # 3. Seed permissions for patient AI operations
    op.execute("""
        INSERT INTO permission (code, description) VALUES
            ('ai:patient_faq', 'Query the patient-facing hospital FAQ assistant'),
            ('prakriti:patient_submit', 'Submit pre-consultation Prakriti questionnaire')
        ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description;

        INSERT INTO role_permission (role_id, permission_code)
        SELECT r.role_id, p.code
        FROM role r, permission p
        WHERE r.role_id = 'RECEPTION' AND p.code = 'prakriti:patient_submit'
        ON CONFLICT DO NOTHING;
    """)


def downgrade() -> None:
    # Remove seeded role_permission and permission entries
    op.execute("""
        DELETE FROM role_permission
        WHERE permission_code IN ('ai:patient_faq', 'prakriti:patient_submit');

        DELETE FROM permission
        WHERE code IN ('ai:patient_faq', 'prakriti:patient_submit');
    """)

    # Drop Patient Pre-Consultation Prakriti Intake table and indexes
    op.execute("""
        DROP INDEX IF EXISTS ix_prakriti_intake_prereg;
        DROP INDEX IF EXISTS ix_prakriti_intake_lookup;
        DROP TABLE IF EXISTS patient_prakriti_intake;
    """)

    # Remove corpus segregation column, index, and enum type
    op.execute("""
        DROP INDEX IF EXISTS ix_ai_document_corpus;
        ALTER TABLE ai_document DROP COLUMN IF EXISTS corpus_type;
        DROP TYPE IF EXISTS ai_corpus_type;
    """)
