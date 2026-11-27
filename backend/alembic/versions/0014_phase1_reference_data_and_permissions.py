"""Phase 1 Reference Data Tables and Permissions.

Revision ID: 0014_phase1_reference_data
Revises: 0013_admin_console
Create Date: 2026-11-22

PRD Phase 1 Section 3, Section 4.4, Section 6.1, Section 8:
- Tables: service, counter, status_definition, priority_reason, payment_category
- Location hierarchy tables: location_state, location_district, location_taluka, location_village
- Seed TEST ONLY placeholders (PRD Section 13: do not invent production data)
- Seed Phase 1 permissions and role assignments (PRD Section 3)
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_phase1_reference_data"
down_revision: str | None = "0013_admin_console"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create service master table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS service (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) UNIQUE NOT NULL,
            name_en VARCHAR(128) NOT NULL,
            name_kn VARCHAR(128) NULL,
            name_hi VARCHAR(128) NULL,
            name_mr VARCHAR(128) NULL,
            next_place_en VARCHAR(256) NOT NULL,
            next_place_kn VARCHAR(256) NULL,
            next_place_hi VARCHAR(256) NULL,
            next_place_mr VARCHAR(256) NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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
        CREATE INDEX IF NOT EXISTS idx_service_code ON service(code);
        """
    )

    # 2. Create counter master table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS counter (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            device_id VARCHAR(64) REFERENCES device(id) NULL,
            token_series VARCHAR(16) NOT NULL DEFAULT 'MAIN',
            downtime_uhid_from VARCHAR(32) NOT NULL,
            downtime_uhid_to VARCHAR(32) NOT NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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
        CREATE INDEX IF NOT EXISTS idx_counter_code ON counter(code);
        """
    )

    # 3. Create status_definition master table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS status_definition (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) UNIQUE NOT NULL,
            label_en VARCHAR(128) NOT NULL,
            label_kn VARCHAR(128) NULL,
            label_hi VARCHAR(128) NULL,
            label_mr VARCHAR(128) NULL,
            phase_added INTEGER NOT NULL DEFAULT 1,
            is_terminal BOOLEAN NOT NULL DEFAULT FALSE,
            active BOOLEAN NOT NULL DEFAULT TRUE,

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
        CREATE INDEX IF NOT EXISTS idx_status_def_code ON status_definition(code);
        """
    )

    # 4. Create priority_reason and payment_category master tables
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS priority_reason (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) UNIQUE NOT NULL,
            label_en VARCHAR(128) NOT NULL,
            label_kn VARCHAR(128) NULL,
            label_hi VARCHAR(128) NULL,
            label_mr VARCHAR(128) NULL,
            requires_supervisor BOOLEAN NOT NULL DEFAULT FALSE,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE TABLE IF NOT EXISTS payment_category (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) UNIQUE NOT NULL,
            label_en VARCHAR(128) NOT NULL,
            label_kn VARCHAR(128) NULL,
            label_hi VARCHAR(128) NULL,
            label_mr VARCHAR(128) NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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
        """
    )

    # 5. Create Location Hierarchy Tables (PRD Section 5.7 & Section 8)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS location_state (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            translations JSONB NOT NULL DEFAULT '{}'::jsonb,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE TABLE IF NOT EXISTS location_district (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            state_id UUID NOT NULL REFERENCES location_state(id) ON DELETE CASCADE,
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            translations JSONB NOT NULL DEFAULT '{}'::jsonb,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE TABLE IF NOT EXISTS location_taluka (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            district_id UUID NOT NULL REFERENCES location_district(id) ON DELETE CASCADE,
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            translations JSONB NOT NULL DEFAULT '{}'::jsonb,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE TABLE IF NOT EXISTS location_village (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            taluka_id UUID NOT NULL REFERENCES location_taluka(id) ON DELETE CASCADE,
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            translations JSONB NOT NULL DEFAULT '{}'::jsonb,
            pincode VARCHAR(10) NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT TRUE,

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

        CREATE INDEX IF NOT EXISTS idx_village_name ON location_village(name);
        CREATE INDEX IF NOT EXISTS idx_village_taluka ON location_village(taluka_id);
        """
    )

    # 6. Grant least privilege permissions to ayursutra_app (P0-DB-2)
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON service, counter, status_definition, priority_reason, payment_category, location_state, location_district, location_taluka, location_village TO ayursutra_app;
        """
    )

    # 7. Seed Phase 1 permissions and initial role mappings (PRD Section 3)
    op.execute(
        """
        INSERT INTO permission (code, description)
        VALUES
            ('patient:update_demographics', 'Update patient demographic information and contact history'),
            ('consent:record', 'Record signed/witnessed patient consent'),
            ('consent:withdraw', 'Withdraw previously recorded patient consent'),
            ('visit:create', 'Create patient visit check-in and issue token slip'),
            ('visit:update', 'Update visit details'),
            ('visit:mark_left', 'Mark patient left without seen'),
            ('visit:reprint_slip', 'Reprint visit token thermal slip'),
            ('visit:set_vip', 'Designate visit as VIP status (SUPERVISOR only)'),
            ('backentry:create', 'Back-enter paper downtime registrations and visits'),
            ('backentry:reconcile', 'Reconcile paper downtime forms against digital records'),
            ('report:reception_daily', 'View reception daily counter activity report'),
            ('report:registration_audit', 'View registration audit report'),
            ('patient:merge', 'Merge duplicate patient records into surviving UHID'),
            ('patient:unmerge', 'Reverse a previous patient merge within unmerge window'),
            ('duplicate:review', 'Review suspected duplicate patient registration pairs'),
            ('reference:manage', 'Manage reference data including services, counters, locations, priorities')
        ON CONFLICT (code) DO NOTHING;

        -- Assign to RECEPTION
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('RECEPTION', 'patient:update_demographics'),
            ('RECEPTION', 'consent:record'),
            ('RECEPTION', 'consent:withdraw'),
            ('RECEPTION', 'visit:create'),
            ('RECEPTION', 'visit:update'),
            ('RECEPTION', 'visit:mark_left'),
            ('RECEPTION', 'visit:reprint_slip'),
            ('RECEPTION', 'backentry:create'),
            ('RECEPTION', 'report:reception_daily')
        ON CONFLICT (role_id, permission_code) DO NOTHING;

        -- Assign to SUPERVISOR
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('SUPERVISOR', 'visit:set_vip'),
            ('SUPERVISOR', 'backentry:reconcile')
        ON CONFLICT (role_id, permission_code) DO NOTHING;

        -- Assign to ADMIN
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('ADMIN', 'patient:merge'),
            ('ADMIN', 'patient:unmerge'),
            ('ADMIN', 'duplicate:review'),
            ('ADMIN', 'reference:manage'),
            ('ADMIN', 'report:registration_audit'),
            ('ADMIN', 'backentry:reconcile')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )

    # 8. Seed TEST ONLY Placeholders for Phase 1 Reference Data
    op.execute(
        """
        -- Status Definitions (PRD Section 6.3)
        INSERT INTO status_definition (code, label_en, label_kn, label_hi, label_mr, phase_added, is_terminal, created_by, created_device, updated_by)
        VALUES
            ('CHECKED_IN', 'Checked In (Waiting)', 'ದಾಖಲಾಗಿದ್ದಾರೆ (ಕಾಯುತ್ತಿದ್ದಾರೆ)', 'चेक इन (प्रतीक्षारत)', 'दाखल (प्रतीक्षेत)', 1, FALSE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('LEFT_WITHOUT_SEEN', 'Left Without Seen', 'ವೈದ್ಯರನ್ನು ಕಾಣದೆ ತೆರಳಿದ್ದಾರೆ', 'देखे बिना चले गए', 'न पाहता निघून गेले', 1, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('VOIDED', 'Voided Visit', 'ರದ್ದುಪಡಿಸಿದ ಭೇಟಿ', 'रद्द किया गया दौरा', 'रद्द केलेली भेट', 1, TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        -- Services [TEST ONLY placeholders] (PRD Section 4.4 & Section 13)
        INSERT INTO service (code, name_en, name_kn, name_hi, name_mr, next_place_en, next_place_kn, next_place_hi, next_place_mr, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('OPD_PANCHAKARMA', 'OPD Panchakarma', 'ಓಪಿಡಿ ಪಂಚಕರ್ಮ', 'ओपीडी पंचकर्म', 'ओपीडी पंचकर्म', 'Panchakarma Block A, Room 101', 'ಪಂಚಕರ್ಮ ಬ್ಲಾಕ್ ಎ, ಕೊಠಡಿ ೧೦೧', 'पंचकर्म ब्लॉक ए, कमरा १०१', 'पंचकर्म ब्लॉक ए, खोली १०१', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('OPD_GENERAL', 'OPD General Ayurvedic Consultation', 'ಸಾಮಾನ್ಯ ಆಯುರ್ವೇದ ಸಮಾಲೋಚನೆ', 'सामान्य आयुर्वेदिक परामर्श', 'सामान्य आयुर्वेदिक सल्ला', 'Main OPD Block, Room 204', 'ಮುಖ್ಯ ಓಪಿಡಿ ಬ್ಲಾಕ್, ಕೊಠಡಿ ೨೦೪', 'मुख्य ओपीडी ब्लॉक, कमरा २०४', 'मुख्य ओपीडी ब्लॉक, खोली २०४', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('OPD_KAYA_CHIKITSA', 'OPD Kaya Chikitsa (Internal Medicine)', 'ಕಾಯ ಚಿಕಿತ್ಸಾ ವಿಭಾಗ', 'काया चिकित्सा विभाग', 'काया चिकित्सा विभाग', 'Clinical Block B, Room 108', 'ಕ್ಲಿನಿಕಲ್ ಬ್ಲಾಕ್ ಬಿ, ಕೊಠಡಿ ೧೦೮', 'क्लिनिकल ब्लॉक बी, कमरा १०८', 'क्लिनिकल ब्लॉक बी, खोली १०८', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('OPD_SHALYA', 'OPD Shalya Tantra (Surgery & Ksharasutra)', 'ಶಲ್ಯ ತಂತ್ರ ವಿಭಾಗ', 'शल्य तंत्र विभाग', 'शल्य तंत्र विभाग', 'Surgical Block, Room 301', 'ಸರ್ಜಿಕಲ್ ಬ್ಲಾಕ್, ಕೊಠಡಿ ೩೦೧', 'सर्जिकल ब्लॉक, कमरा ३०१', 'सर्जिकल ब्लॉक, खोली ३०१', TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        -- Counters (At least 2 counters, PRD Section 6.1)
        INSERT INTO counter (code, name, device_id, token_series, downtime_uhid_from, downtime_uhid_to, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('C1', 'Reception Counter 1', NULL, 'MAIN', 'AS-D01-0000001-0', 'AS-D01-0001000-0', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('C2', 'Reception Counter 2', NULL, 'MAIN', 'AS-D02-0000001-0', 'AS-D02-0001000-0', TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        -- Priority Reasons [TEST ONLY placeholders] (PRD Section 4.4)
        INSERT INTO priority_reason (code, label_en, label_kn, label_hi, label_mr, requires_supervisor, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('SENIOR_CITIZEN', 'Senior Citizen (65+ years)', 'ಹಿರಿಯ ನಾಗರಿಕರು (೬೫+ ವರ್ಷ)', 'वरिष्ठ नागरिक (६५+ वर्ष)', 'ज्येष्ठ नागरिक (६५+ वर्षे)', FALSE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DISABLED', 'Person with Disability', 'ದಿವ್ಯಾಂಗರು', 'दिव्यांग व्यक्ति', 'दिव्यांग व्यक्ती', FALSE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('PREGNANT', 'Pregnant Mother', 'ಗರ್ಭಿಣಿ ಮಹಿಳೆ', 'गर्भवती महिला', 'गरोदर महिला', FALSE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DISTANCE_TRAVEL', 'Travelled > 100 km', '೧೦೦ ಕಿ.ಮೀ.ಗಿಂತ ಹೆಚ್ಚು ಪ್ರಯಾಣಿಸಿದವರು', '१०० किमी से अधिक यात्रा की', '१०० किमी पेक्षा जास्त प्रवास केला', FALSE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DOCTOR_REQUEST', 'Doctor Request / Clinical Priority', 'ವೈದ್ಯರ ತುರ್ತು ಕೋರಿಕೆ', 'डॉक्टर का अनुरोध / क्लिनिकल प्राथमिकता', 'डॉक्टरांची विनंती', FALSE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('VIP', 'Hospital VIP Guest (Supervisor Approval Required)', 'ಗಣ್ಯ ವ್ಯಕ್ತಿ (ಮೇಲ್ವಿಚಾರಕರ ಅನುಮೋದನೆ ಅಗತ್ಯವಿದೆ)', 'वीआईपी (पर्यवेक्षक अनुमोदन आवश्यक)', 'व्हीआयपी (पर्यवेक्षक मंजुरी आवश्यक)', TRUE, TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        -- Payment Categories [TEST ONLY placeholders] (PRD Section 4.4)
        INSERT INTO payment_category (code, label_en, label_kn, label_hi, label_mr, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('SELF_PAY', 'Self Pay / Cash', 'ಸ್ವಯಂ ಪಾವತಿ', 'स्व-भुगतान / नकद', 'स्वतः देयक / रोख', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('HOSPITAL_SCHEME', 'KLE Hospital Trust Scheme', 'ಕೆಎಲ್‌ಇ ಆಸ್ಪತ್ರೆ ಟ್ರಸ್ಟ್ ಯೋಜನೆ', 'केएलई अस्पताल ट्रस्ट योजना', 'केएलई रुग्णालय ट्रस्ट योजना', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('GOVT_SCHEME', 'Ayushman Bharat / State Scheme', 'ಆಯುಷ್ಮಾನ್ ಭಾರತ್ / ರಾಜ್ಯ ಯೋಜನೆ', 'आयुष्मान भारत / राज्य योजना', 'आयुष्मान भारत / राज्य योजना', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('STAFF', 'Staff / Dependent Concession', 'ಸಿಬ್ಬಂದಿ / ಅವಲಂಬಿತರ ರಿಯಾಯಿತಿ', 'कर्मचारी / आश्रित रियायत', 'कर्मचारी सवलत', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('CHARITY', 'Hospital Charity / Full Waiver', 'ಉಚಿತ ಧರ್ಮಾರ್ಥ ಚಿಕಿತ್ಸೆ', 'धर्मार्थ / पूर्ण छूट', 'धर्मादाय / पूर्ण सवलत', TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        -- Location Hierarchy: Karnataka -> Belagavi -> Belagavi Taluka -> Sample Villages [TEST ONLY placeholders]
        INSERT INTO location_state (id, code, name, translations, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('22222222-2222-2222-2222-222222222201', 'KA', 'Karnataka', '{"kn": "ಕರ್ನಾಟಕ", "hi": "कर्नाटक", "mr": "कर्नाटक"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('22222222-2222-2222-2222-222222222202', 'MH', 'Maharashtra', '{"kn": "ಮಹಾರಾಷ್ಟ್ರ", "hi": "महाराष्ट्र", "mr": "महाराष्ट्र"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO location_district (id, state_id, code, name, translations, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('22222222-2222-2222-2222-222222222211', '22222222-2222-2222-2222-222222222201', 'KA_BEL', 'Belagavi', '{"kn": "ಬೆಳಗಾವಿ", "hi": "बेलगावी", "mr": "बेळगाव"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('22222222-2222-2222-2222-222222222212', '22222222-2222-2222-2222-222222222201', 'KA_DHA', 'Dharwad', '{"kn": "ಧಾರವಾಡ", "hi": "धारवाड़", "mr": "धारवाड"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO location_taluka (id, district_id, code, name, translations, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('22222222-2222-2222-2222-222222222221', '22222222-2222-2222-2222-222222222211', 'KA_BEL_BEL', 'Belagavi', '{"kn": "ಬೆಳಗಾವಿ", "hi": "बेलगावी", "mr": "बेळगाव"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('22222222-2222-2222-2222-222222222222', '22222222-2222-2222-2222-222222222211', 'KA_BEL_BAI', 'Bailhongal', '{"kn": "ಬೈಲಹೊಂಗಲ", "hi": "बैलहोंगल", "mr": "बैलहोंगल"}'::jsonb, TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO location_village (id, taluka_id, code, name, translations, pincode, is_test_placeholder, created_by, created_device, updated_by)
        VALUES
            ('22222222-2222-2222-2222-222222222231', '22222222-2222-2222-2222-222222222221', 'KA_BEL_BEL_V01', 'Shahapur', '{"kn": "ಶಹಾಪುರ", "hi": "शहापुर", "mr": "शहापूर"}'::jsonb, '590003', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('22222222-2222-2222-2222-222222222232', '22222222-2222-2222-2222-222222222221', 'KA_BEL_BEL_V02', 'Vadgaon', '{"kn": "ವಡಗಾಂವ್", "hi": "वडगांव", "mr": "वडगाव"}'::jsonb, '590005', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('22222222-2222-2222-2222-222222222233', '22222222-2222-2222-2222-222222222221', 'KA_BEL_BEL_V03', 'Angol', '{"kn": "ಅನಗೋಳ", "hi": "अंगोल", "mr": "अनगोळ"}'::jsonb, '590006', TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (code) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS location_village CASCADE;
        DROP TABLE IF EXISTS location_taluka CASCADE;
        DROP TABLE IF EXISTS location_district CASCADE;
        DROP TABLE IF EXISTS location_state CASCADE;
        DROP TABLE IF EXISTS payment_category CASCADE;
        DROP TABLE IF EXISTS priority_reason CASCADE;
        DROP TABLE IF EXISTS status_definition CASCADE;
        DROP TABLE IF EXISTS counter CASCADE;
        DROP TABLE IF EXISTS service CASCADE;
        """
    )
