"""Create AI model registry, predictions, and approval tables.

Revision ID: 0011_ai_model_registry
Revises: 0010_print_log
Create Date: 2026-11-22

PRD Section 6.11 (P0-AI-1 to P0-AI-7) & Section 7:
- model_registry table: model name, version, status (SHADOW, APPROVED, DISABLED), allow_list, approver (P0-AI-2, P0-AI-3).
- model_prediction table: model, version, input_reference, output, confidence, shown_to_user_id, action_taken, advisory_flag (P0-AI-4, P0-AI-7).
- Zero-identifier allow-list enforcement (P0-AI-5).
- approval_group and approval_member tables for rule and model approvals (Section 7).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011_ai_model_registry"
down_revision: str | None = "0010_print_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create approval_group and approval_member tables
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS approval_group (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(64) UNIQUE NOT NULL,
            description TEXT NULL,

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

        CREATE TABLE IF NOT EXISTS approval_member (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            group_id UUID NOT NULL REFERENCES approval_group(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,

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

            CONSTRAINT uq_approval_member UNIQUE (group_id, user_id)
        );
        """
    )

    # 2. Create model_registry table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS model_registry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(64) NOT NULL,
            version VARCHAR(32) NOT NULL,
            description TEXT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'SHADOW' CHECK (status IN ('SHADOW', 'APPROVED', 'DISABLED')),
            allow_list JSONB NOT NULL DEFAULT '[]'::jsonb,
            approved_by UUID REFERENCES app_user(id) NULL,
            approved_on TIMESTAMP WITH TIME ZONE NULL,

            -- Standard columns (P0-DB-3)
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version_num INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT uq_model_name_version UNIQUE (name, version)
        );

        CREATE INDEX IF NOT EXISTS idx_model_registry_status ON model_registry(status);
        """
    )

    # 3. Create model_prediction table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS model_prediction (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            model_name VARCHAR(64) NOT NULL,
            model_version VARCHAR(32) NOT NULL,
            input_reference VARCHAR(128) NOT NULL,
            input_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            output_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            confidence DOUBLE PRECISION NULL,
            shown_to_user_id UUID REFERENCES app_user(id) NULL,
            action_taken VARCHAR(32) NULL CHECK (action_taken IN ('ACCEPT', 'EDIT', 'REJECT', 'DISMISS') OR action_taken IS NULL),
            action_reason TEXT NULL,
            advisory_flag BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE INDEX IF NOT EXISTS idx_model_pred_model ON model_prediction(model_name, model_version);
        CREATE INDEX IF NOT EXISTS idx_model_pred_created ON model_prediction(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_model_pred_user ON model_prediction(shown_to_user_id);
        """
    )

    # 4. Grant permissions to ayursutra_app (P0-DB-2)
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON approval_group, approval_member, model_registry, model_prediction TO ayursutra_app;
        """
    )

    # 5. Seed approval groups, models, and AI permissions
    op.execute(
        """
        -- Seed approval groups
        INSERT INTO approval_group (id, name, description, created_by, created_device, updated_by)
        VALUES
            ('11111111-1111-1111-1111-111111111101', 'CLINICAL_BOARD', 'Senior Ayurvedic Physicians board for clinical rules and AI models', 'SYSTEM', 'INIT', 'SYSTEM'),
            ('11111111-1111-1111-1111-111111111102', 'ADMIN_BOARD', 'Hospital Governance board for operational policies', 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (name) DO NOTHING;

        -- Seed starter models
        INSERT INTO model_registry (name, version, description, status, allow_list, created_by, created_device, updated_by)
        VALUES
            ('dosha_recommender', '0.1.0-alpha', 'Ayurvedic Prakriti/Vikriti assessment advisory model', 'SHADOW', '["prakriti", "vikriti", "age_group", "season", "symptom_tags"]'::jsonb, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('panchakarma_scheduler_ai', '0.1.0-alpha', 'Panchakarma resource and room scheduling advisory model', 'DISABLED', '["therapy_code", "duration_days", "preferred_slot", "contraindications"]'::jsonb, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (name, version) DO NOTHING;

        -- Seed AI permissions
        INSERT INTO permission (code, description)
        VALUES
            ('ai:view_models', 'View AI models and prediction registry'),
            ('ai:kill_switch', 'One-click kill switch to immediately disable an AI model'),
            ('ai:approve_model', 'Approve an AI model from SHADOW to APPROVED for clinical advisory display'),
            ('ai:predict', 'Execute AI inference advisory request through backend')
        ON CONFLICT (code) DO NOTHING;

        -- Role permissions
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('ADMIN', 'ai:view_models'),
            ('ADMIN', 'ai:kill_switch'),
            ('ADMIN', 'ai:approve_model'),
            ('DOCTOR', 'ai:view_models'),
            ('DOCTOR', 'ai:predict')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permission WHERE permission_code IN ('ai:view_models', 'ai:kill_switch', 'ai:approve_model', 'ai:predict');
        DELETE FROM permission WHERE code IN ('ai:view_models', 'ai:kill_switch', 'ai:approve_model', 'ai:predict');
        DROP TABLE IF EXISTS model_prediction CASCADE;
        DROP TABLE IF EXISTS model_registry CASCADE;
        DROP TABLE IF EXISTS approval_member CASCADE;
        DROP TABLE IF EXISTS approval_group CASCADE;
        """
    )
