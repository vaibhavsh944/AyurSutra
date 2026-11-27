"""Phase 2 AI Models Schema (Milestone 2C).

Revision ID: 0023_phase2_ai_models
Revises: 0022_phase2_scheduling_floor
Create Date: 2026-11-22

PRD Phase 2 Section 10, 11, 12, 13:
- prakriti_assessment: questionnaire answers, AI suggestions, doctor verification
- ai_document: SOPs, contraindications, classical texts (ACTIVE / RETIRED)
- ai_chunk: chunked passages with pgvector embedding and keyword search
- training_run: model training logs, metrics, dataset hashes
- dataset_export_log: research-consented anonymized exports
- Permission mappings and grants
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023_phase2_ai_models"
down_revision: str | None = "0022_phase2_scheduling_floor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Ensure pgvector extension is available
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # 2. Table: prakriti_assessment
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS prakriti_assessment (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            assessment_id VARCHAR(64) UNIQUE NOT NULL, -- PRAK-YYMMDD-NNNN
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            consultation_id UUID NULL REFERENCES consultation(id) ON DELETE SET NULL,
            answers JSONB NOT NULL DEFAULT '{}'::jsonb,
            who_answered VARCHAR(32) NOT NULL DEFAULT 'PATIENT', -- PATIENT, ATTENDANT
            acute_illness BOOLEAN NOT NULL DEFAULT FALSE,
            language VARCHAR(16) NOT NULL DEFAULT 'en',
            ai_suggestion JSONB NULL,
            verified_dosha_primary VARCHAR(32) NULL, -- VATA, PITTA, KAPHA
            verified_dosha_secondary VARCHAR(32) NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'AI_SUGGESTED_UNVERIFIED', -- AI_SUGGESTED_UNVERIFIED, DOCTOR_VERIFIED, DOCTOR_REJECTED
            rejection_reason_chip VARCHAR(128) NULL,
            verified_by_doctor_id VARCHAR(64) NULL REFERENCES app_user(user_id),
            verified_at TIMESTAMP WITH TIME ZONE NULL,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_prak_who CHECK (who_answered IN ('PATIENT', 'ATTENDANT')),
            CONSTRAINT chk_prak_status CHECK (status IN ('AI_SUGGESTED_UNVERIFIED', 'DOCTOR_VERIFIED', 'DOCTOR_REJECTED'))
        );
        CREATE INDEX IF NOT EXISTS idx_prakriti_patient ON prakriti_assessment(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_prakriti_status ON prakriti_assessment(status);
        CREATE INDEX IF NOT EXISTS idx_prakriti_consultation ON prakriti_assessment(consultation_id);
        """
    )

    # 3. Table: ai_document
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_document (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            title VARCHAR(256) NOT NULL,
            doc_type VARCHAR(64) NOT NULL, -- SOP, CONTRAINDICATION_RULES, FITNESS_CRITERIA, PATHYA_HANDOUT, CLASSICAL_TEXT
            language VARCHAR(16) NOT NULL DEFAULT 'en',
            version VARCHAR(32) NOT NULL DEFAULT '1.0',
            approved_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            approved_on DATE NOT NULL DEFAULT CURRENT_DATE,
            status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE', -- ACTIVE, RETIRED
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version_int INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_ai_doc_status CHECK (status IN ('ACTIVE', 'RETIRED'))
        );
        CREATE INDEX IF NOT EXISTS idx_ai_doc_status ON ai_document(status);
        CREATE INDEX IF NOT EXISTS idx_ai_doc_type ON ai_document(doc_type);
        """
    )

    # 4. Table: ai_chunk (with pgvector embedding column)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_chunk (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            document_id UUID NOT NULL REFERENCES ai_document(id) ON DELETE CASCADE,
            section_title VARCHAR(256) NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            token_count INTEGER NOT NULL DEFAULT 0,
            embedding vector(384) NULL, -- standard local sentence-transformers embedding
            keywords_text TEXT NULL,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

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
        CREATE INDEX IF NOT EXISTS idx_ai_chunk_doc ON ai_chunk(document_id);
        CREATE INDEX IF NOT EXISTS idx_ai_chunk_keywords ON ai_chunk USING gin(to_tsvector('english', keywords_text));
        """
    )

    # 5. Table: training_run
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS training_run (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            dataset_hash VARCHAR(64) NOT NULL,
            dataset_record_count INTEGER NOT NULL,
            metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
            status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED', -- RUNNING, COMPLETED, FAILED, REFUSED
            refusal_reason TEXT NULL,
            is_demo_only BOOLEAN NOT NULL DEFAULT FALSE,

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
        CREATE INDEX IF NOT EXISTS idx_training_run_model ON training_run(model_name, model_version);
        """
    )

    # 6. Table: dataset_export_log
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS dataset_export_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_type VARCHAR(64) NOT NULL, -- PRAKRITI_DATASET
            record_count INTEGER NOT NULL,
            export_path VARCHAR(256) NULL,
            sha256_checksum VARCHAR(64) NOT NULL,
            exported_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            exported_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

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
        CREATE INDEX IF NOT EXISTS idx_export_log_type ON dataset_export_log(dataset_type);
        """
    )

    # 7. Grant permissions to application role
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            prakriti_assessment,
            ai_document,
            ai_chunk,
            training_run,
            dataset_export_log
        TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dataset_export_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS training_run CASCADE;")
    op.execute("DROP TABLE IF EXISTS ai_chunk CASCADE;")
    op.execute("DROP TABLE IF EXISTS ai_document CASCADE;")
    op.execute("DROP TABLE IF EXISTS prakriti_assessment CASCADE;")
