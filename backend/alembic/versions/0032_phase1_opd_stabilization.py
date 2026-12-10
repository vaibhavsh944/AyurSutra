"""Phase 1 OPD Stabilization Schema & Permission Extensions.

Adds:
- vitals.respiratory_rate, temperature_unit_entered, recorded_at, supersedes_vitals_id, correction_reason
- patient_allergy_status expanded status constraint (NOT_ASSESSED, UNABLE_TO_CONFIRM, NO_KNOWN, UNKNOWN, ALLERGIC, NO_KNOWN_ALLERGIES, RECORDED_LIST) + notes
- allergy_entry.reaction, recorded_by, recorded_at
- visit.department_code, duplicate_override_reason, reassignment_reason
- doctor_01 cadre & PG supervision consistency + visit:reassign_doctor permission

Revision ID: 0032_phase1_opd_stabilization
Revises: 0031_ai_portal_integration
Create Date: 2026-12-02 15:40:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0032_phase1_opd_stabilization"
down_revision: Union[str, None] = "0031_ai_portal_integration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Expand vitals with respiratory_rate, unit tracking, and correction history
    op.execute("""
        ALTER TABLE vitals
            ADD COLUMN IF NOT EXISTS respiratory_rate INTEGER,
            ADD COLUMN IF NOT EXISTS temperature_unit_entered VARCHAR(4) NOT NULL DEFAULT 'C',
            ADD COLUMN IF NOT EXISTS recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            ADD COLUMN IF NOT EXISTS supersedes_vitals_id UUID REFERENCES vitals(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS correction_reason VARCHAR(256);

        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_vitals_resp_rate') THEN
                ALTER TABLE vitals
                    ADD CONSTRAINT chk_vitals_resp_rate
                    CHECK (respiratory_rate IS NULL OR (respiratory_rate >= 6 AND respiratory_rate <= 60));
            END IF;
        END
        $$;
    """)

    # 2. Expand allergy assessment statuses and structured reaction/audit fields
    op.execute("""
        ALTER TABLE patient_allergy_status
            ADD COLUMN IF NOT EXISTS notes TEXT;

        ALTER TABLE patient_allergy_status
            DROP CONSTRAINT IF EXISTS chk_allergy_status_val;

        ALTER TABLE patient_allergy_status
            ADD CONSTRAINT chk_allergy_status_val
            CHECK (status IN (
                'NOT_ASSESSED',
                'NO_KNOWN',
                'UNKNOWN',
                'ALLERGIC',
                'NO_KNOWN_ALLERGIES',
                'RECORDED_LIST',
                'UNABLE_TO_CONFIRM'
            ));

        ALTER TABLE allergy_entry
            ADD COLUMN IF NOT EXISTS reaction VARCHAR(256),
            ADD COLUMN IF NOT EXISTS recorded_by VARCHAR(64),
            ADD COLUMN IF NOT EXISTS recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP;

        UPDATE allergy_entry
        SET recorded_by = created_by, recorded_at = created_at
        WHERE recorded_by IS NULL;
    """)

    # 3. Visit department & audit reason columns
    op.execute("""
        ALTER TABLE visit
            ADD COLUMN IF NOT EXISTS department_code VARCHAR(64),
            ADD COLUMN IF NOT EXISTS duplicate_override_reason VARCHAR(256),
            ADD COLUMN IF NOT EXISTS reassignment_reason VARCHAR(256);

        UPDATE visit
        SET department_code = CASE service_code
            WHEN 'OPD_PANCHAKARMA' THEN 'PANCHAKARMA'
            WHEN 'OPD_SHALYA' THEN 'SHALYA_TANTRA'
            ELSE 'KAYACHIKITSA'
        END
        WHERE department_code IS NULL;
    """)

    # 4. Seed permissions & ensure faculty/therapist profile alignment
    op.execute("""
        INSERT INTO permission (code, description) VALUES
            ('visit:reassign_doctor', 'Reassign assigned doctor on an active OPD visit with audit reason'),
            ('visit:duplicate_override', 'Authorize creating a separate same-day OPD encounter with reason')
        ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description;

        INSERT INTO role_permission (role_id, permission_code) VALUES
            ('RECEPTION', 'visit:reassign_doctor'),
            ('RECEPTION', 'visit:duplicate_override'),
            ('SUPERVISOR', 'visit:reassign_doctor'),
            ('SUPERVISOR', 'visit:duplicate_override'),
            ('DOCTOR', 'visit:reassign_doctor'),
            ('ADMIN', 'visit:reassign_doctor'),
            ('ADMIN', 'visit:duplicate_override')
        ON CONFLICT DO NOTHING;

        UPDATE app_user
        SET cadre = 'Faculty',
            in_approval_group = TRUE,
            department_id = COALESCE(department_id, 'KAYACHIKITSA')
        WHERE user_id = 'doctor_01' AND (cadre IS NULL OR cadre = '');

        UPDATE app_user
        SET department_id = COALESCE(department_id, 'KAYACHIKITSA')
        WHERE role_id = 'DOCTOR' AND department_id IS NULL;
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM role_permission WHERE permission_code IN ('visit:reassign_doctor', 'visit:duplicate_override');
        DELETE FROM permission WHERE code IN ('visit:reassign_doctor', 'visit:duplicate_override');

        ALTER TABLE visit
            DROP COLUMN IF EXISTS reassignment_reason,
            DROP COLUMN IF EXISTS duplicate_override_reason,
            DROP COLUMN IF EXISTS department_code;

        ALTER TABLE allergy_entry
            DROP COLUMN IF EXISTS recorded_at,
            DROP COLUMN IF EXISTS recorded_by,
            DROP COLUMN IF EXISTS reaction;

        ALTER TABLE patient_allergy_status
            DROP CONSTRAINT IF EXISTS chk_allergy_status_val;

        ALTER TABLE patient_allergy_status
            ADD CONSTRAINT chk_allergy_status_val
            CHECK (status IN ('NO_KNOWN', 'UNKNOWN', 'ALLERGIC', 'NO_KNOWN_ALLERGIES', 'RECORDED_LIST'));

        ALTER TABLE patient_allergy_status
            DROP COLUMN IF EXISTS notes;

        ALTER TABLE vitals
            DROP CONSTRAINT IF EXISTS chk_vitals_resp_rate;

        ALTER TABLE vitals
            DROP COLUMN IF EXISTS correction_reason,
            DROP COLUMN IF EXISTS supersedes_vitals_id,
            DROP COLUMN IF EXISTS recorded_at,
            DROP COLUMN IF EXISTS temperature_unit_entered,
            DROP COLUMN IF EXISTS respiratory_rate;
    """)
