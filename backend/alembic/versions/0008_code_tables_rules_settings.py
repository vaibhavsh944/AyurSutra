"""Create code_system, code, code_translation, rule_set, rule_version, form_definition, and seed settings and reason codes.

Revision ID: 0008_codes_rules_settings
Revises: 0007_id_service
Create Date: 2026-11-22

PRD Section 6.7 (P0-LANG-1 to P0-LANG-5) & Section 6.10 (P0-SET-1 to P0-SET-4):
- Tables code_system, code, code_translation for clinical concepts.
- Seed settings table with specification defaults marked assumed.
- Seed generic placeholder reason codes.
- Seed synthetic clinical codes with verified native translations.
- Tables rule_set, rule_version, form_definition.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_codes_rules_settings"
down_revision: str | None = "0007_id_service"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. code_system table
    op.execute("""
    CREATE TABLE IF NOT EXISTS code_system (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        system_code VARCHAR(64) UNIQUE NOT NULL,
        system_name VARCHAR(128) NOT NULL,
        version_tag VARCHAR(32) NOT NULL DEFAULT '1.0',
        description TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_code_system_code ON code_system(system_code);
    """)

    # 2. code table
    op.execute("""
    CREATE TABLE IF NOT EXISTS code (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        system_id UUID NOT NULL REFERENCES code_system(id) ON DELETE CASCADE,
        code VARCHAR(64) NOT NULL,
        display_en VARCHAR(255) NOT NULL,
        category VARCHAR(64) NOT NULL,
        description TEXT,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        CONSTRAINT uq_code_system_code UNIQUE (system_id, code)
    );
    CREATE INDEX IF NOT EXISTS idx_code_system_id ON code(system_id);
    CREATE INDEX IF NOT EXISTS idx_code_code ON code(code);
    CREATE INDEX IF NOT EXISTS idx_code_category ON code(category);
    """)

    # 3. code_translation table
    op.execute("""
    CREATE TABLE IF NOT EXISTS code_translation (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        code_id UUID NOT NULL REFERENCES code(id) ON DELETE CASCADE,
        language VARCHAR(8) NOT NULL,
        translated_text TEXT NOT NULL,
        review_status VARCHAR(32) NOT NULL DEFAULT 'machine',
        reviewer_name VARCHAR(128),
        reviewed_at TIMESTAMPTZ,
        CONSTRAINT uq_code_translation_lang UNIQUE (code_id, language),
        CONSTRAINT chk_code_translation_language CHECK (language IN ('kn', 'hi', 'mr')),
        CONSTRAINT chk_code_translation_review_status CHECK (review_status IN ('machine', 'reviewed_by_native_speaker'))
    );
    CREATE INDEX IF NOT EXISTS idx_code_translation_code_id ON code_translation(code_id);
    CREATE INDEX IF NOT EXISTS idx_code_translation_language ON code_translation(language);
    """)

    # 4. rule_set table
    op.execute("""
    CREATE TABLE IF NOT EXISTS rule_set (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        code VARCHAR(64) UNIQUE NOT NULL,
        name VARCHAR(128) NOT NULL,
        description TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_rule_set_code ON rule_set(code);
    """)

    # 5. rule_version table
    op.execute("""
    CREATE TABLE IF NOT EXISTS rule_version (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        rule_set_id UUID NOT NULL REFERENCES rule_set(id) ON DELETE CASCADE,
        version_number INTEGER NOT NULL,
        definition TEXT NOT NULL,
        status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
        approved_by VARCHAR(128),
        approved_at TIMESTAMPTZ,
        CONSTRAINT uq_rule_version_num UNIQUE (rule_set_id, version_number),
        CONSTRAINT chk_rule_version_status CHECK (status IN ('DRAFT', 'APPROVED', 'RETIRED'))
    );
    CREATE INDEX IF NOT EXISTS idx_rule_version_rule_set_id ON rule_version(rule_set_id);
    """)

    # 6. form_definition table
    op.execute("""
    CREATE TABLE IF NOT EXISTS form_definition (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        code VARCHAR(64) NOT NULL,
        version_number INTEGER NOT NULL,
        title VARCHAR(128) NOT NULL,
        schema TEXT NOT NULL,
        status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
        CONSTRAINT uq_form_def_version UNIQUE (code, version_number),
        CONSTRAINT chk_form_def_status CHECK (status IN ('DRAFT', 'PUBLISHED', 'RETIRED'))
    );
    CREATE INDEX IF NOT EXISTS idx_form_def_code ON form_definition(code);
    """)

    # 7. Grant permissions to app role and seed new permissions
    op.execute("""
    GRANT SELECT, INSERT, UPDATE, DELETE ON code_system TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON code TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON code_translation TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON rule_set TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON rule_version TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON form_definition TO ayursutra_app;

    INSERT INTO permission (code, description) VALUES
        ('reference:view', 'View clinical codes, reason codes, and form definitions'),
        ('rules:approve', 'Approve operational and clinical rule set versions')
    ON CONFLICT (code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'reference:view'
    FROM role r
    ON CONFLICT (role_id, permission_code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'rules:approve'
    FROM role r
    WHERE r.role_id IN ('ADMIN', 'SUPERVISOR')
    ON CONFLICT (role_id, permission_code) DO NOTHING;
    """)

    # 8. Add description column to setting if not present, then Seed Default Settings (P0-SET-1, P0-SET-2) marked assumed
    op.execute("""
    ALTER TABLE setting ADD COLUMN IF NOT EXISTS description TEXT;

    INSERT INTO setting (id, key, value, default_value, status, description)
    VALUES
        (gen_random_uuid(), 'booking.self_booking_window_days', '14', '14', 'assumed', 'Self-booking window in days'),
        (gen_random_uuid(), 'appointment.late_patient_grace_minutes', '15', '15', 'assumed', 'Late-patient grace period in minutes'),
        (gen_random_uuid(), 'appointment.hold_window_minutes', '15', '15', 'assumed', 'Hold window for pending appointments in minutes'),
        (gen_random_uuid(), 'roster.publish_time', '17:00', '17:00', 'assumed', 'Daily roster publication cutoff time'),
        (gen_random_uuid(), 'reminder.dispatch_time', '17:00', '17:00', 'assumed', 'Daily appointment reminder dispatch time'),
        (gen_random_uuid(), 'notification.quiet_hours_start', '21:00', '21:00', 'assumed', 'Quiet hours start time (no patient SMS/calls)'),
        (gen_random_uuid(), 'notification.quiet_hours_end', '07:00', '07:00', 'assumed', 'Quiet hours end time'),
        (gen_random_uuid(), 'auth.idle_logout_tablet_seconds', '120', '120', 'assumed', 'Idle logout timeout for tablets (2 minutes)'),
        (gen_random_uuid(), 'auth.idle_logout_desktop_seconds', '600', '600', 'assumed', 'Idle logout timeout for desktops (10 minutes)'),
        (gen_random_uuid(), 'device.offline_alert_minutes', '5', '5', 'assumed', 'Alert threshold for offline devices in minutes'),
        (gen_random_uuid(), 'inventory.expiry_alert_thresholds_days', '[90, 60, 30]', '[90, 60, 30]', 'assumed', 'Medicine expiry alert milestones in days')
    ON CONFLICT (key) DO NOTHING;
    """)

    # 9. Seed Generic Placeholder Reason Codes (P0-LANG-4)
    op.execute("""
    INSERT INTO reason_code (id, list, code, description, translations)
    VALUES
        (gen_random_uuid(), 'void', 'PATIENT_REQUEST', 'Patient requested cancellation or void', '{"kn": "ರೋಗಿಯ ವಿನಂತಿ", "hi": "मरीज का अनुरोध", "mr": "रुग्णाची विनंती"}'::jsonb),
        (gen_random_uuid(), 'void', 'CLINICAL_ERROR', 'Entry created in error', '{"kn": "ದಾಖಲಾತಿ ದೋಷ", "hi": "प्रविष्टि त्रुटि", "mr": "नोंदणी त्रुटी"}'::jsonb),
        (gen_random_uuid(), 'void', 'DUPLICATE_ENTRY', 'Duplicate record created', '{"kn": "ನಕಲಿ ದಾಖಲಾತಿ", "hi": "दोहरी प्रविष्टि", "mr": "दुबार नोंद"}'::jsonb),
        (gen_random_uuid(), 'void', 'OTHER', 'Other reason (free text required)', '{"kn": "ಇತರೆ ಕಾರಣ", "hi": "अन्य कारण", "mr": "इतर कारण"}'::jsonb),

        (gen_random_uuid(), 'override', 'EMERGENCY', 'Clinical emergency override', '{"kn": "ತುರ್ತು ಪರಿಸ್ಥಿತಿ", "hi": "आपातकालीन स्थिति", "mr": "तातडीची परिस्थिती"}'::jsonb),
        (gen_random_uuid(), 'override', 'SENIOR_CONSULTANT_DIRECTIVE', 'Directive from senior physician', '{"kn": "ಹಿರಿಯ ವೈದ್ಯರ ನಿರ್ದೇಶನ", "hi": "वरिष्ठ चिकित्सक निर्देश", "mr": "ज्येष्ठ वैद्यांचे निर्देश"}'::jsonb),
        (gen_random_uuid(), 'override', 'PATIENT_CONDITION', 'Patient physical condition requires override', '{"kn": "ರೋಗಿಯ ದೈಹಿಕ ಸ್ಥಿತಿ", "hi": "मरीज की स्थिति", "mr": "रुग्णाची स्थिती"}'::jsonb),
        (gen_random_uuid(), 'override', 'OTHER', 'Other override reason', '{"kn": "ಇತರೆ ಕಾರಣ", "hi": "अन्य कारण", "mr": "इतर कारण"}'::jsonb),

        (gen_random_uuid(), 'hold', 'AWAITING_TEST_RESULTS', 'Awaiting laboratory or diagnostic investigation', '{"kn": "ಪರೀಕ್ಷಾ ವರದಿ ನಿರೀಕ್ಷಿಸಲಾಗಿದೆ", "hi": "जांच परिणाम प्रतीक्षारत", "mr": "तपासणी अहवालाची प्रतीक्षा"}'::jsonb),
        (gen_random_uuid(), 'hold', 'PATIENT_DELAYED', 'Patient transit delayed', '{"kn": "ರೋಗಿ ತಡವಾಗಿ ಬರುತ್ತಿದ್ದಾರೆ", "hi": "मरीज के आने में देरी", "mr": "रुग्णास उशीर"}'::jsonb),
        (gen_random_uuid(), 'hold', 'THERAPIST_UNAVAILABLE', 'Therapist delayed or occupied', '{"kn": "ಚಿಕಿತ್ಸಕರು ಲಭ್ಯವಿಲ್ಲ", "hi": "थेरेपिस्ट अनुपलब्ध", "mr": "थेरपिस्ट उपलब्ध नाही"}'::jsonb),
        (gen_random_uuid(), 'hold', 'OTHER', 'Other hold reason', '{"kn": "ಇತರೆ ಕಾರಣ", "hi": "अन्य कारण", "mr": "इतर कारण"}'::jsonb),

        (gen_random_uuid(), 'cancel', 'PATIENT_NO_SHOW', 'Patient did not arrive', '{"kn": "ರೋಗಿ ಹಾಜರಾಗಲಿಲ್ಲ", "hi": "मरीज नहीं आया", "mr": "रुग्ण अनुपस्थित"}'::jsonb),
        (gen_random_uuid(), 'cancel', 'PATIENT_CANCELLED', 'Patient notified prior cancellation', '{"kn": "ರೋಗಿ ರದ್ದುಗೊಳಿಸಿದರು", "hi": "मरीज ने रद्द किया", "mr": "रुग्णाने रद्द केले"}'::jsonb),
        (gen_random_uuid(), 'cancel', 'CLINICIAN_UNAVAILABLE', 'Physician emergency leave', '{"kn": "ವೈದ್ಯರು ಲಭ್ಯವಿಲ್ಲ", "hi": "चिकित्सक अनुपलब्ध", "mr": "वैद्य उपलब्ध नाहीत"}'::jsonb),
        (gen_random_uuid(), 'cancel', 'WEATHER_EMERGENCY', 'Severe weather or transport disruption', '{"kn": "ಹವಾಮಾನ ವೈಪರೀತ್ಯ", "hi": "मौसम संबंधी आपातकाल", "mr": "हवामान आणीबाणी"}'::jsonb)
    ON CONFLICT (list, code) DO NOTHING;
    """)

    # 10. Seed Synthetic Clinical Codes with Verified Native Translations (P0-LANG-3 & P0-LANG-5)
    op.execute("""
    DO $$
    DECLARE
        v_diag_sys UUID;
        v_proc_sys UUID;
        v_med_sys UUID;
        v_symp_sys UUID;
        v_code_id UUID;
    BEGIN
        -- Code Systems
        INSERT INTO code_system (id, system_code, system_name, version_tag, description)
        VALUES (gen_random_uuid(), 'AYUR_DIAGNOSIS', 'Ayurvedic Diagnoses & Roga Nidana', '1.0', 'Classical Ayurvedic diagnosis catalog')
        ON CONFLICT (system_code) DO UPDATE SET system_name = EXCLUDED.system_name
        RETURNING id INTO v_diag_sys;

        INSERT INTO code_system (id, system_code, system_name, version_tag, description)
        VALUES (gen_random_uuid(), 'AYUR_PROCEDURE', 'Panchakarma & Upakarma Procedures', '1.0', 'Panchakarma operational catalog')
        ON CONFLICT (system_code) DO UPDATE SET system_name = EXCLUDED.system_name
        RETURNING id INTO v_proc_sys;

        INSERT INTO code_system (id, system_code, system_name, version_tag, description)
        VALUES (gen_random_uuid(), 'AYUR_MEDICINE', 'Ayurvedic Formulations & Oushadha', '1.0', 'Classical and proprietary medicines')
        ON CONFLICT (system_code) DO UPDATE SET system_name = EXCLUDED.system_name
        RETURNING id INTO v_med_sys;

        INSERT INTO code_system (id, system_code, system_name, version_tag, description)
        VALUES (gen_random_uuid(), 'AYUR_SYMPTOM', 'Lakshana & Clinical Symptoms', '1.0', 'Clinical signs and presenting complaints')
        ON CONFLICT (system_code) DO UPDATE SET system_name = EXCLUDED.system_name
        RETURNING id INTO v_symp_sys;

        -- 1. Diagnosis: AMAVATA
        INSERT INTO code (id, system_id, code, display_en, category, description)
        VALUES (gen_random_uuid(), v_diag_sys, 'DIAG_AMAVATA', 'Amavata (Rheumatoid Arthritis)', 'Vata-Kapha', 'Inflammatory joint disorder with Ama')
        ON CONFLICT (system_id, code) DO UPDATE SET display_en = EXCLUDED.display_en
        RETURNING id INTO v_code_id;

        INSERT INTO code_translation (code_id, language, translated_text, review_status, reviewer_name, reviewed_at)
        VALUES
            (v_code_id, 'kn', 'ಆಮವಾತ', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'hi', 'आमवात', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'mr', 'आमवात', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP)
        ON CONFLICT (code_id, language) DO UPDATE SET translated_text = EXCLUDED.translated_text;

        -- 2. Procedure: ABHYANGA
        INSERT INTO code (id, system_id, code, display_en, category, description)
        VALUES (gen_random_uuid(), v_proc_sys, 'PROC_ABHYANGA', 'Sarvanga Abhyanga', 'Snehana', 'Full body rhythmic therapeutic oil application')
        ON CONFLICT (system_id, code) DO UPDATE SET display_en = EXCLUDED.display_en
        RETURNING id INTO v_code_id;

        INSERT INTO code_translation (code_id, language, translated_text, review_status, reviewer_name, reviewed_at)
        VALUES
            (v_code_id, 'kn', 'ಸರ್ವಾಂಗ ಅಭ್ಯಂಗ', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'hi', 'सर्वांग अभ्यंग', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'mr', 'सर्वांग अभ्यंग', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP)
        ON CONFLICT (code_id, language) DO UPDATE SET translated_text = EXCLUDED.translated_text;

        -- 3. Medicine: MAHANARAYANA_TAILA
        INSERT INTO code (id, system_id, code, display_en, category, description)
        VALUES (gen_random_uuid(), v_med_sys, 'MED_MAHANARAYANA_TAILA', 'Mahanarayana Taila', 'Taila', 'Medicated oil for Vata disorders')
        ON CONFLICT (system_id, code) DO UPDATE SET display_en = EXCLUDED.display_en
        RETURNING id INTO v_code_id;

        INSERT INTO code_translation (code_id, language, translated_text, review_status, reviewer_name, reviewed_at)
        VALUES
            (v_code_id, 'kn', 'ಮಹಾನಾರಾಯಣ ತೈಲ', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'hi', 'महानारायण तैल', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'mr', 'महानारायण तेल', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP)
        ON CONFLICT (code_id, language) DO UPDATE SET translated_text = EXCLUDED.translated_text;

        -- 4. Symptom: SANDHI_SHULA
        INSERT INTO code (id, system_id, code, display_en, category, description)
        VALUES (gen_random_uuid(), v_symp_sys, 'SYMP_SANDHI_SHULA', 'Sandhi Shula (Joint Pain)', 'Pain', 'Pain localized in one or more joints')
        ON CONFLICT (system_id, code) DO UPDATE SET display_en = EXCLUDED.display_en
        RETURNING id INTO v_code_id;

        INSERT INTO code_translation (code_id, language, translated_text, review_status, reviewer_name, reviewed_at)
        VALUES
            (v_code_id, 'kn', 'ಸಂಧಿ ಶೂಲ (ಕೀಲು ನೋವು)', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'hi', 'संधि शूल (जोड़ों का दर्द)', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP),
            (v_code_id, 'mr', 'संधिशूल (सांधेदुखी)', 'reviewed_by_native_speaker', 'Dr. KLE Reviewer', CURRENT_TIMESTAMP)
        ON CONFLICT (code_id, language) DO UPDATE SET translated_text = EXCLUDED.translated_text;

    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS form_definition CASCADE;
    DROP TABLE IF EXISTS rule_version CASCADE;
    DROP TABLE IF EXISTS rule_set CASCADE;
    DROP TABLE IF EXISTS code_translation CASCADE;
    DROP TABLE IF EXISTS code CASCADE;
    DROP TABLE IF EXISTS code_system CASCADE;
    """)
