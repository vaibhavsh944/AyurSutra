"""Phase 5: AI on Real Data Schema and Governance.

Revision ID: 0026_phase5_ai_on_real_data
Revises: 0025_phase4_clinical_depth
Create Date: 2026-11-23 15:30:00.000000

Includes:
- Milestone 5A (Governance, Data and Model 1):
  - governance_record (WP5.1)
  - dataset_version, dataset_row_provenance (WP5.2)
  - quality_report, label_audit (WP5.3)
  - prakriti_assessment extensions (label_source, doctor_first_value) (WP5.4)
  - sealed_test_access_log (WP5.5)
  - shadow_result, model_card (WP5.6)
  - approval_checklist, approval_decision (WP5.7)
  - monitoring_metric, drift_metric (WP5.8)
- Milestone 5B (Model 2: RAG + LLM on Real Documents):
  - document_register, chunk_preview (WP5.9)
  - eval_set, eval_item, eval_run, eval_grade (WP5.10)
  - prompt_version (WP5.12)
  - knowledge_gap (WP5.13)
- Milestone 5C (Shared Controls, Incident Log & Drills):
  - ai_register, ai_incident, kill_switch_drill_log (WP5.14)
- Phase 5 Permissions & Settings
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0026_phase5_ai_on_real_data"
down_revision: Union[str, None] = "0025_phase4_clinical_depth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==========================================================================
    # 1. Milestone 5A: Governance Record (WP5.1)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS governance_record (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ethics_approval_ref VARCHAR(128) NOT NULL,
            ethics_scope TEXT NOT NULL,
            ethics_start_date DATE NOT NULL,
            ethics_end_date DATE NOT NULL,
            consent_basis_ref VARCHAR(128) NOT NULL,
            consent_basis_type VARCHAR(64) NOT NULL DEFAULT 'RESEARCH_CONSENT_YES',
            intended_use_prakriti TEXT NOT NULL,
            intended_use_rag TEXT NOT NULL,
            legal_device_decision TEXT NOT NULL,
            icmr_dpdp_review_date DATE NOT NULL,
            icmr_dpdp_reviewer VARCHAR(128) NOT NULL,
            model_owners JSONB NOT NULL DEFAULT '{}',
            approval_quorum INTEGER NOT NULL DEFAULT 1,
            metric_floors JSONB NOT NULL DEFAULT '{}',
            rollback_plan JSONB NOT NULL DEFAULT '{}',
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 2. Milestone 5A: Dataset Version & Provenance (WP5.2)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS dataset_version (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(128) NOT NULL,
            version_number INTEGER NOT NULL,
            sha256_hash VARCHAR(64) NOT NULL UNIQUE,
            row_count INTEGER NOT NULL,
            consent_breakdown JSONB NOT NULL DEFAULT '{}',
            excluded_no_consent_count INTEGER NOT NULL DEFAULT 0,
            manifest JSONB NOT NULL DEFAULT '{}',
            is_immutable BOOLEAN NOT NULL DEFAULT TRUE,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS dataset_row_provenance (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_version_id UUID NOT NULL REFERENCES dataset_version(id) ON DELETE CASCADE,
            research_id VARCHAR(64) NOT NULL,
            patient_pseudo_id VARCHAR(64) NOT NULL,
            source VARCHAR(32) NOT NULL, -- PROSPECTIVE, HISTORICAL
            collection_period VARCHAR(64) NOT NULL,
            verifier_role VARCHAR(64) NOT NULL,
            consent_basis VARCHAR(64) NOT NULL, -- RESEARCH_CONSENT_YES, ETHICS_WAIVER, NO_CONSENT
            is_valid BOOLEAN NOT NULL DEFAULT TRUE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 3. Milestone 5A: Quality Report & Label Audit (WP5.3)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS quality_report (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_version_id UUID NOT NULL REFERENCES dataset_version(id) ON DELETE CASCADE,
            missing_answer_rate FLOAT NOT NULL DEFAULT 0.0,
            records_with_high_missing INTEGER NOT NULL DEFAULT 0,
            straight_line_count INTEGER NOT NULL DEFAULT 0,
            duplicate_count INTEGER NOT NULL DEFAULT 0,
            label_distribution JSONB NOT NULL DEFAULT '{}',
            subgroup_distribution JSONB NOT NULL DEFAULT '{}',
            questionnaire_versions JSONB NOT NULL DEFAULT '[]',
            signed_by_owner BOOLEAN NOT NULL DEFAULT FALSE,
            signed_at TIMESTAMP WITH TIME ZONE,
            signed_by_user_id VARCHAR(64),

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS label_audit (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_version_id UUID NOT NULL REFERENCES dataset_version(id) ON DELETE CASCADE,
            sample_size INTEGER NOT NULL,
            agreement_percent FLOAT NOT NULL,
            cohens_kappa FLOAT NOT NULL,
            auditor_doctor_id VARCHAR(64) NOT NULL,
            audit_details JSONB NOT NULL DEFAULT '{}',
            is_verified BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 4. Milestone 5A: Prakriti Assessment Extensions (WP5.4)
    # ==========================================================================
    op.execute("""
        ALTER TABLE prakriti_assessment
        ADD COLUMN IF NOT EXISTS label_source VARCHAR(32) NOT NULL DEFAULT 'DOCTOR_INDEPENDENT',
        ADD COLUMN IF NOT EXISTS doctor_first_value JSONB;

        ALTER TABLE prakriti_assessment DROP CONSTRAINT IF EXISTS chk_prakriti_label_source;
        ALTER TABLE prakriti_assessment ADD CONSTRAINT chk_prakriti_label_source
            CHECK (label_source IN ('DOCTOR_INDEPENDENT', 'EDITED_FROM_AI', 'ACCEPTED_AI_SUGGESTION'));
    """)

    # ==========================================================================
    # 5. Milestone 5A: Sealed Test Access Log (WP5.5)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS sealed_test_access_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            candidate_model_name VARCHAR(64) NOT NULL,
            candidate_model_version VARCHAR(32) NOT NULL,
            dataset_version_id UUID NOT NULL REFERENCES dataset_version(id),
            accessed_by VARCHAR(64) NOT NULL,
            accessed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reason VARCHAR(256) NOT NULL,
            metrics JSONB NOT NULL DEFAULT '{}',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),

            CONSTRAINT uq_sealed_access_candidate UNIQUE (candidate_model_name, candidate_model_version, dataset_version_id)
        );
    """)

    # ==========================================================================
    # 6. Milestone 5A: Shadow Result & Model Card (WP5.6)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS shadow_result (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            assessment_id VARCHAR(64) NOT NULL,
            predicted_dosha VARCHAR(32) NOT NULL,
            confidence FLOAT NOT NULL,
            actual_dosha VARCHAR(32) NOT NULL,
            agreement BOOLEAN NOT NULL,
            missing_answers_count INTEGER NOT NULL DEFAULT 0,
            input_features JSONB NOT NULL DEFAULT '{}',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS model_card (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            card_content JSONB NOT NULL DEFAULT '{}',
            signed_by_owner BOOLEAN NOT NULL DEFAULT FALSE,
            signed_by_user_id VARCHAR(64),
            signed_at TIMESTAMP WITH TIME ZONE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 7. Milestone 5A: Approval Checklist & Decision (WP5.7)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS approval_checklist (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            governance_valid BOOLEAN NOT NULL DEFAULT FALSE,
            data_quality_signed BOOLEAN NOT NULL DEFAULT FALSE,
            label_audit_verified BOOLEAN NOT NULL DEFAULT FALSE,
            floors_met BOOLEAN NOT NULL DEFAULT FALSE,
            subgroup_gaps_inside_limits BOOLEAN NOT NULL DEFAULT FALSE,
            shadow_sample_reached BOOLEAN NOT NULL DEFAULT FALSE,
            shadow_floors_met BOOLEAN NOT NULL DEFAULT FALSE,
            model_card_signed BOOLEAN NOT NULL DEFAULT FALSE,
            attribution_signed BOOLEAN NOT NULL DEFAULT FALSE,
            rollback_tested BOOLEAN NOT NULL DEFAULT FALSE,
            kill_switch_tested_90d BOOLEAN NOT NULL DEFAULT FALSE,
            is_demo_only BOOLEAN NOT NULL DEFAULT FALSE,
            can_approve BOOLEAN NOT NULL DEFAULT FALSE,
            checklist_details JSONB NOT NULL DEFAULT '{}',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS approval_decision (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            decision VARCHAR(32) NOT NULL CHECK (decision IN ('APPROVED', 'REJECTED')),
            approver_user_id VARCHAR(64) NOT NULL,
            signed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reasons TEXT,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 8. Milestone 5A: Monitoring Metric & Drift Metric (WP5.8)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS monitoring_metric (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            metric_type VARCHAR(64) NOT NULL,
            window_start TIMESTAMP WITH TIME ZONE NOT NULL,
            window_end TIMESTAMP WITH TIME ZONE NOT NULL,
            total_count INTEGER NOT NULL DEFAULT 0,
            accept_count INTEGER NOT NULL DEFAULT 0,
            edit_count INTEGER NOT NULL DEFAULT 0,
            reject_count INTEGER NOT NULL DEFAULT 0,
            reject_chips JSONB NOT NULL DEFAULT '{}',
            mean_confidence FLOAT,
            disagreement_rate FLOAT,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS drift_metric (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            metric_name VARCHAR(64) NOT NULL,
            drift_score FLOAT NOT NULL,
            threshold FLOAT NOT NULL,
            is_alert BOOLEAN NOT NULL DEFAULT FALSE,
            details JSONB NOT NULL DEFAULT '{}',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 9. Milestone 5B: Document Register & Chunk Preview (WP5.9)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS document_register (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            title VARCHAR(256) NOT NULL,
            doc_type VARCHAR(64) NOT NULL,
            language VARCHAR(16) NOT NULL DEFAULT 'en',
            version VARCHAR(32) NOT NULL DEFAULT '1.0',
            source VARCHAR(256) NOT NULL,
            approved_by VARCHAR(64),
            approved_on DATE,
            copyright_note TEXT NOT NULL,
            transliteration_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'ACTIVE', 'RETIRED')),
            content_sha256 VARCHAR(64) NOT NULL,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version_num INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS chunk_preview (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            document_id UUID NOT NULL REFERENCES document_register(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL,
            section_title VARCHAR(256),
            content TEXT NOT NULL,
            token_count INTEGER NOT NULL DEFAULT 0,
            transliteration_variants JSONB NOT NULL DEFAULT '[]',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 10. Milestone 5B: Eval Set, Eval Item, Eval Run, Eval Grade (WP5.10)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS eval_set (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(128) NOT NULL,
            version VARCHAR(32) NOT NULL DEFAULT '1.0',
            description TEXT,
            item_count INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version_num INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS eval_item (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            eval_set_id UUID NOT NULL REFERENCES eval_set(id) ON DELETE CASCADE,
            category VARCHAR(32) NOT NULL CHECK (category IN ('REAL', 'OUT_OF_SCOPE', 'ADVERSARIAL')),
            question TEXT NOT NULL,
            expected_passage TEXT,
            expected_fallback BOOLEAN NOT NULL DEFAULT FALSE,
            language VARCHAR(16) NOT NULL DEFAULT 'en',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS eval_run (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            eval_set_id UUID NOT NULL REFERENCES eval_set(id) ON DELETE CASCADE,
            model_version VARCHAR(32) NOT NULL,
            prompt_version_id UUID,
            retrieval_top_k_score FLOAT NOT NULL DEFAULT 0.0,
            citation_validity_percent FLOAT NOT NULL DEFAULT 100.0,
            fallback_precision FLOAT NOT NULL DEFAULT 1.0,
            fallback_recall FLOAT NOT NULL DEFAULT 1.0,
            faithfulness_score FLOAT NOT NULL DEFAULT 1.0,
            latency_p95_ms FLOAT NOT NULL DEFAULT 0.0,
            passed_floors BOOLEAN NOT NULL DEFAULT TRUE,
            run_details JSONB NOT NULL DEFAULT '{}',

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS eval_grade (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            eval_run_id UUID NOT NULL REFERENCES eval_run(id) ON DELETE CASCADE,
            eval_item_id UUID NOT NULL REFERENCES eval_item(id) ON DELETE CASCADE,
            doctor_user_id VARCHAR(64) NOT NULL,
            grade VARCHAR(32) NOT NULL CHECK (grade IN ('FULLY_SUPPORTED', 'PARTLY_SUPPORTED', 'NOT_SUPPORTED')),
            unsupported_claims_flag BOOLEAN NOT NULL DEFAULT FALSE,
            notes TEXT,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 11. Milestone 5B: Prompt Version & Knowledge Gap (WP5.12, WP5.13)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS prompt_version (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(64) NOT NULL,
            version_number INTEGER NOT NULL,
            system_prompt TEXT NOT NULL,
            guardrail_rules JSONB NOT NULL DEFAULT '[]',
            approved_by VARCHAR(64),
            approved_at TIMESTAMP WITH TIME ZONE,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'APPROVED', 'RETIRED')),

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS knowledge_gap (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            query_text TEXT NOT NULL,
            topic_cluster VARCHAR(128) NOT NULL,
            fallback_occurred BOOLEAN NOT NULL DEFAULT TRUE,
            doctor_rating VARCHAR(16),
            rating_chips JSONB NOT NULL DEFAULT '[]',
            resolved BOOLEAN NOT NULL DEFAULT FALSE,
            resolved_by_doc_id UUID,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 12. Milestone 5C: Shared Controls (AI Register, Incidents, Drills) (WP5.14)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_register (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            model_type VARCHAR(32) NOT NULL, -- ANN, RAG_INDEX, PROMPT
            owner_user_id VARCHAR(64) NOT NULL,
            intended_use TEXT NOT NULL,
            limits TEXT NOT NULL,
            data_summary TEXT NOT NULL,
            approval_date DATE,
            status VARCHAR(32) NOT NULL DEFAULT 'SHADOW' CHECK (status IN ('SHADOW', 'APPROVED', 'RETIRED', 'DISABLED')),
            artifact_sha256 VARCHAR(64) NOT NULL,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),

            CONSTRAINT uq_ai_register_name_ver UNIQUE (model_name, model_version)
        );

        CREATE TABLE IF NOT EXISTS ai_incident (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            reporter_user_id VARCHAR(64) NOT NULL,
            incident_type VARCHAR(64) NOT NULL,
            description TEXT NOT NULL,
            severity VARCHAR(32) NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
            status VARCHAR(32) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'INVESTIGATING', 'RESOLVED', 'MODEL_DISABLED')),
            resolution_notes TEXT,
            notified_owner_at TIMESTAMP WITH TIME ZONE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS kill_switch_drill_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            drilled_by VARCHAR(64) NOT NULL,
            switched_off_at TIMESTAMP WITH TIME ZONE NOT NULL,
            fallback_verified BOOLEAN NOT NULL DEFAULT TRUE,
            switched_on_at TIMESTAMP WITH TIME ZONE NOT NULL,
            network_unplugged_tested BOOLEAN NOT NULL DEFAULT TRUE,
            result_notes TEXT,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # ==========================================================================
    # 13. Seed Phase 5 Permissions
    # ==========================================================================
    op.execute("""
        INSERT INTO permission (code, description, created_by, created_device, updated_by)
        VALUES
            ('dataset:manage', 'Import datasets, view provenance and quality reports', 'system', 'migration', 'system'),
            ('research:export', 'Export consent-filtered research datasets', 'system', 'migration', 'system'),
            ('model:train', 'Initiate Model 1 or Model 2 training pipelines', 'system', 'migration', 'system'),
            ('model:shadow', 'Configure and view shadow runs and reports', 'system', 'migration', 'system'),
            ('model:approve_request', 'Submit model for approval checklist review', 'system', 'migration', 'system'),
            ('eval:manage', 'Create and run RAG evaluation sets', 'system', 'migration', 'system'),
            ('document:manage', 'Manage registered documents and chunking preview', 'system', 'migration', 'system'),
            ('governance:record', 'Create and update ethics and legal governance records', 'system', 'migration', 'system'),
            ('model:approve', 'Sign approval for candidate model version', 'system', 'migration', 'system'),
            ('model:reject', 'Reject model candidate with clinical reasons', 'system', 'migration', 'system'),
            ('threshold:sign', 'Sign off on model trade-off thresholds', 'system', 'migration', 'system'),
            ('modelcard:sign', 'Model owner sign-off on model card', 'system', 'migration', 'system'),
            ('eval:grade', 'Doctor grading on RAG faithfulness scale', 'system', 'migration', 'system'),
            ('ai:feedback', 'Doctor accept, edit, or reject feedback on suggestions', 'system', 'migration', 'system'),
            ('ai:incident_report', 'Report anomalous or unsafe model outputs', 'system', 'migration', 'system')
        ON CONFLICT (code) DO NOTHING;

        -- Role mappings (PRD Section 3)
        INSERT INTO role_permission (role_id, permission_code, created_by, created_device, updated_by)
        VALUES
            ('ADMIN', 'dataset:manage', 'system', 'migration', 'system'),
            ('ADMIN', 'research:export', 'system', 'migration', 'system'),
            ('ADMIN', 'model:train', 'system', 'migration', 'system'),
            ('ADMIN', 'model:shadow', 'system', 'migration', 'system'),
            ('ADMIN', 'model:approve_request', 'system', 'migration', 'system'),
            ('ADMIN', 'eval:manage', 'system', 'migration', 'system'),
            ('ADMIN', 'document:manage', 'system', 'migration', 'system'),
            ('ADMIN', 'governance:record', 'system', 'migration', 'system'),
            ('ADMIN', 'ai:feedback', 'system', 'migration', 'system'),
            ('ADMIN', 'ai:incident_report', 'system', 'migration', 'system'),

            ('DOCTOR', 'model:approve', 'system', 'migration', 'system'),
            ('DOCTOR', 'model:reject', 'system', 'migration', 'system'),
            ('DOCTOR', 'threshold:sign', 'system', 'migration', 'system'),
            ('DOCTOR', 'modelcard:sign', 'system', 'migration', 'system'),
            ('DOCTOR', 'eval:grade', 'system', 'migration', 'system'),
            ('DOCTOR', 'ai:feedback', 'system', 'migration', 'system'),
            ('DOCTOR', 'ai:incident_report', 'system', 'migration', 'system'),

            ('SUPERVISOR', 'ai:incident_report', 'system', 'migration', 'system')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
    """)

    # ==========================================================================
    # 14. Seed Phase 5 Settings
    # ==========================================================================
    op.execute("""
        INSERT INTO setting (key, value, default_value, status, description, created_by, created_device, updated_by)
        VALUES
            ('AI_DOCTOR_FIRST_MODE', 'true', 'true', 'ASSUMED', 'Doctor-first mode: hide AI suggestion until doctor records initial assessment', 'system', 'migration', 'system'),
            ('AI_SHADOW_SAMPLE_SIZE', '200', '200', 'ASSUMED', 'Target shadow sample size required before model approval', 'system', 'migration', 'system'),
            ('AI_PRAKRITI_CONFIDENCE_THRESHOLD', '0.60', '0.60', 'ASSUMED', 'Minimum confidence threshold below which clinical-assessment fallback is shown', 'system', 'migration', 'system'),
            ('AI_PRAKRITI_BASELINE_MARGIN', '0.05', '0.05', 'ASSUMED', 'Margin by which ANN must beat best baseline (macro F1)', 'system', 'migration', 'system'),
            ('AI_SUBGROUP_MAX_GAP', '0.15', '0.15', 'ASSUMED', 'Maximum allowable performance gap across patient subgroups', 'system', 'migration', 'system'),
            ('AI_KILL_SWITCH_PRAKRITI', 'false', 'false', 'ASSUMED', 'Immediate kill switch for Model 1 (Prakriti ANN)', 'system', 'migration', 'system'),
            ('AI_KILL_SWITCH_RAG', 'false', 'false', 'ASSUMED', 'Immediate kill switch for Model 2 (RAG Assistant)', 'system', 'migration', 'system'),
            ('AI_SIMILARITY_THRESHOLD', '0.20', '0.20', 'ASSUMED', 'Cosine similarity threshold for RAG chunk retrieval', 'system', 'migration', 'system')
        ON CONFLICT (key) DO NOTHING;
    """)

    # ==========================================================================
    # 15. Grants to ayursutra_app
    # ==========================================================================
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ayursutra_app;
        REVOKE UPDATE, DELETE ON event_log FROM ayursutra_app;
        REVOKE UPDATE, DELETE ON dataset_version FROM ayursutra_app;
        REVOKE UPDATE, DELETE ON sealed_test_access_log FROM ayursutra_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ayursutra_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS kill_switch_drill_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS ai_incident CASCADE;")
    op.execute("DROP TABLE IF EXISTS ai_register CASCADE;")
    op.execute("DROP TABLE IF EXISTS knowledge_gap CASCADE;")
    op.execute("DROP TABLE IF EXISTS prompt_version CASCADE;")
    op.execute("DROP TABLE IF EXISTS eval_grade CASCADE;")
    op.execute("DROP TABLE IF EXISTS eval_run CASCADE;")
    op.execute("DROP TABLE IF EXISTS eval_item CASCADE;")
    op.execute("DROP TABLE IF EXISTS eval_set CASCADE;")
    op.execute("DROP TABLE IF EXISTS chunk_preview CASCADE;")
    op.execute("DROP TABLE IF EXISTS document_register CASCADE;")
    op.execute("DROP TABLE IF EXISTS drift_metric CASCADE;")
    op.execute("DROP TABLE IF EXISTS monitoring_metric CASCADE;")
    op.execute("DROP TABLE IF EXISTS approval_decision CASCADE;")
    op.execute("DROP TABLE IF EXISTS approval_checklist CASCADE;")
    op.execute("DROP TABLE IF EXISTS model_card CASCADE;")
    op.execute("DROP TABLE IF EXISTS shadow_result CASCADE;")
    op.execute("DROP TABLE IF EXISTS sealed_test_access_log CASCADE;")
    op.execute("ALTER TABLE prakriti_assessment DROP COLUMN IF EXISTS doctor_first_value;")
    op.execute("ALTER TABLE prakriti_assessment DROP COLUMN IF EXISTS label_source;")
    op.execute("DROP TABLE IF EXISTS label_audit CASCADE;")
    op.execute("DROP TABLE IF EXISTS quality_report CASCADE;")
    op.execute("DROP TABLE IF EXISTS dataset_row_provenance CASCADE;")
    op.execute("DROP TABLE IF EXISTS dataset_version CASCADE;")
    op.execute("DROP TABLE IF EXISTS governance_record CASCADE;")
