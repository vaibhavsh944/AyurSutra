"""Google / Gmail Patient Sign-In, Email History, Panchakarma-Only Focus & High-Level Scheduling.

Adds:
- patient_family_account: nullable primary_phone (for pre-phone Google onboarding), primary_email, google_uid, display_name, last_login_provider, last_login_at
- patient_email_history: immutable history of verified Gmail/email accounts & logins
- procedure: prep_buffer_minutes, depends_on_procedure_code, requires_attached_washroom + expanded Panchakarma procedures
- course: depends_on_course_id, preferred_therapist_id, scheduling_mode
- department: Panchakarma-only active focus

Revision ID: 0035_google_auth_and_panchakarma_focus
Revises: 0034_phase5_hospital_ops
Create Date: 2026-12-13 22:45:00.000000
"""

from typing import Sequence, Union
from alembic import op

revision: str = "0035_google_auth_panchakarma"
down_revision: Union[str, None] = "0034_phase5_hospital_ops"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Patient Family Account Google / Gmail & Login History support
    op.execute("""
        ALTER TABLE patient_family_account
            ALTER COLUMN primary_phone DROP NOT NULL;

        ALTER TABLE patient_family_account
            ADD COLUMN IF NOT EXISTS primary_email VARCHAR(255),
            ADD COLUMN IF NOT EXISTS google_uid VARCHAR(128),
            ADD COLUMN IF NOT EXISTS display_name VARCHAR(128),
            ADD COLUMN IF NOT EXISTS last_login_provider VARCHAR(32) NOT NULL DEFAULT 'PHONE_OTP',
            ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ;

        CREATE UNIQUE INDEX IF NOT EXISTS uq_patient_family_account_email
            ON patient_family_account(lower(primary_email))
            WHERE primary_email IS NOT NULL AND voided_at IS NULL;

        CREATE UNIQUE INDEX IF NOT EXISTS uq_patient_family_account_google_uid
            ON patient_family_account(google_uid)
            WHERE google_uid IS NOT NULL AND voided_at IS NULL;

        CREATE TABLE IF NOT EXISTS patient_email_history (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            family_group_id UUID NOT NULL REFERENCES patient_family_account(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) REFERENCES patient(uhid) ON DELETE SET NULL,
            email VARCHAR(255) NOT NULL,
            google_uid VARCHAR(128),
            provider VARCHAR(32) NOT NULL DEFAULT 'GOOGLE_OAUTH',
            display_name VARCHAR(128),
            is_primary BOOLEAN NOT NULL DEFAULT true,
            verified_at TIMESTAMPTZ,
            logged_in_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            valid_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            valid_to TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'patient_app',
            created_device VARCHAR(64) NOT NULL DEFAULT 'patient_web',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'patient_app',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_patient_email_history_family ON patient_email_history(family_group_id);
        CREATE INDEX IF NOT EXISTS ix_patient_email_history_email ON patient_email_history(lower(email));
    """)

    # 2. Focus clinical departments strictly on Panchakarma (preserve historical FKs safely)
    op.execute("""
        INSERT INTO department (id, code, names_i18n, opd_room_prefix, has_ipd_ward, active, created_at, created_by, created_device, updated_at, updated_by, version)
        VALUES (
            gen_random_uuid(),
            'PANCHAKARMA',
            '{"en": "Panchakarma Department", "kn": "ಪಂಚಕರ್ಮ ವಿಭಾಗ", "hi": "पंचकर्म विभाग", "mr": "पंचकर्म विभाग"}'::jsonb,
            'PK-',
            true,
            true,
            NOW(), 'system', 'migration_0035', NOW(), 'system', 1
        )
        ON CONFLICT (code) DO UPDATE SET
            active = true,
            has_ipd_ward = true,
            names_i18n = EXCLUDED.names_i18n;

        UPDATE department
        SET active = false,
            updated_at = NOW(),
            updated_by = 'migration_0035'
        WHERE code <> 'PANCHAKARMA';
    """)

    # 3. Expand Panchakarma Procedures & High-Level Scheduling columns
    op.execute("""
        ALTER TABLE procedure
            ADD COLUMN IF NOT EXISTS prep_buffer_minutes INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS depends_on_procedure_code VARCHAR(64),
            ADD COLUMN IF NOT EXISTS requires_attached_washroom BOOLEAN NOT NULL DEFAULT false;

        UPDATE procedure
        SET requires_attached_washroom = true
        WHERE code IN ('VAMANA', 'VIRECHANA', 'BASTI');

        INSERT INTO procedure (
            code, name_en, name_kn, name_hi, name_mr,
            room_type_needed, allowed_time_window_start, allowed_time_window_end,
            standard_duration_minutes, rest_days_between, qualified_therapist_group,
            equipment_needed, is_fitness_checked, is_active, is_demo,
            prep_buffer_minutes, depends_on_procedure_code, requires_attached_washroom,
            created_at, created_by, created_device, updated_at, updated_by, version
        ) VALUES
        (
            'GREEVA_BASTI', 'Greeva Basti (Cervical Oil Pooling)', 'ಗ್ರೀವ ಬಸ್ತಿ', 'ग्रीवा बस्ति', 'ग्रीवा बस्ती',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            NULL, false, true, false, 0, NULL, false,
            NOW(), 'system', 'migration_0035', NOW(), 'system', 1
        ),
        (
            'NETRA_TARPANA', 'Netra Tarpana (Therapeutic Eye Bath)', 'ನೇತ್ರ ತರ್ಪಣ', 'नेत्र तर्पण', 'नेत्र तर्पण',
            'SHIRODHARA_ROOM', TIME '08:00:00', TIME '16:30:00', 30, 0, 'ANY',
            NULL, false, true, false, 0, NULL, false,
            NOW(), 'system', 'migration_0035', NOW(), 'system', 1
        ),
        (
            'UDVARTANA', 'Udvartana (Herbal Powder Massage)', 'ಉದ್ವರ್ತನ', 'उद्वर्तन', 'उद्वर्तन',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            NULL, false, true, false, 0, NULL, false,
            NOW(), 'system', 'migration_0035', NOW(), 'system', 1
        ),
        (
            'RAKTAMOKSHANA', 'Raktamokshana / Jalauka (Supervised)', 'ರಕ್ತಮೋಕ್ಷಣ', 'रक्तमोक्षण', 'रक्तमोक्षण',
            'SHODHANA_SUITE', TIME '08:00:00', TIME '14:00:00', 45, 1, 'ANY',
            NULL, true, true, false, 15, NULL, true,
            NOW(), 'system', 'migration_0035', NOW(), 'system', 1
        )
        ON CONFLICT (code) DO UPDATE SET
            is_active = true;

        -- Update rooms with full supported procedures and realistic per-room cleaning buffers
        UPDATE resource
        SET cleaning_buffer_minutes = 25,
            washroom_type = 'ATTACHED',
            supported_procedures = '["VAMANA", "VIRECHANA", "BASTI", "RAKTAMOKSHANA"]'::jsonb
        WHERE code = 'ROOM-SHODH-01';

        UPDATE resource
        SET supported_procedures = '["ABHYANGA", "BASTI", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "UDVARTANA"]'::jsonb
        WHERE code = 'ROOM-PANCH-01';

        UPDATE resource
        SET supported_procedures = '["SHIRODHARA", "NETRA_TARPANA", "ABHYANGA", "NASYA"]'::jsonb
        WHERE code = 'ROOM-SHIRO-01';

        UPDATE resource
        SET supported_procedures = '["SVEDANA", "SARVANGA_ABHYANGA", "PATRA_PINDA_SVEDA", "UDVARTANA"]'::jsonb
        WHERE code = 'ROOM-STEAM-01';

        UPDATE therapist_profile
        SET qualifications = '["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "SVEDANA", "NETRA_TARPANA", "UDVARTANA", "RAKTAMOKSHANA"]'::jsonb
        WHERE qualifications IS NOT NULL;

        ALTER TABLE course
            ADD COLUMN IF NOT EXISTS depends_on_course_id UUID REFERENCES course(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS preferred_therapist_id UUID REFERENCES resource(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS scheduling_mode VARCHAR(32) NOT NULL DEFAULT 'AUTO_EARLIEST';
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE course
            DROP COLUMN IF EXISTS scheduling_mode,
            DROP COLUMN IF EXISTS preferred_therapist_id,
            DROP COLUMN IF EXISTS depends_on_course_id;
        ALTER TABLE procedure
            DROP COLUMN IF EXISTS requires_attached_washroom,
            DROP COLUMN IF EXISTS depends_on_procedure_code,
            DROP COLUMN IF EXISTS prep_buffer_minutes;
        DROP TABLE IF EXISTS patient_email_history;
        ALTER TABLE patient_family_account
            DROP COLUMN IF EXISTS last_login_at,
            DROP COLUMN IF EXISTS last_login_provider,
            DROP COLUMN IF EXISTS display_name,
            DROP COLUMN IF EXISTS google_uid,
            DROP COLUMN IF EXISTS primary_email;
    """)
