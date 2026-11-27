"""Phase 1 Consent Form Version, Attachment, and Consent Record Tables.

Revision ID: 0017_phase1_consent_and_attachments
Revises: 0016_phase1_duplicate_decision
Create Date: 2026-11-22

PRD Phase 1 Section 4.5, Section 8, Section 11 (WP1.5), Section 12:
- attachment: Encrypted disk files for signatures, audio, thumb impressions
- consent_form_version: DRAFT, ACTIVE, RETIRED; legal wording placeholders marked TEST ONLY
- consent_record: Append-only; withdrawal adds a row; research opt-out
- Production guard: Refuse to run in production if any active version is TEST ONLY
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017_phase1_consent"
down_revision: str | None = "0016_phase1_duplicate_decision"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Attachment table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS attachment (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            type VARCHAR(32) NOT NULL,
            file_path VARCHAR(512) NOT NULL,
            mime_type VARCHAR(64) NOT NULL,
            file_size_bytes INTEGER NOT NULL,
            sha256 VARCHAR(64) NOT NULL,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_attachment_type CHECK (type IN ('SIGNATURE', 'THUMB_IMPRESSION', 'AUDIO_CONSENT', 'DOCUMENT'))
        );
        """
    )

    # 2. Consent form version table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS consent_form_version (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consent_type VARCHAR(64) NOT NULL,
            version_tag VARCHAR(32) NOT NULL,
            language VARCHAR(16) NOT NULL,
            title VARCHAR(256) NOT NULL,
            content_text TEXT NOT NULL,
            audio_attachment_id UUID NULL REFERENCES attachment(id),
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            is_test_only BOOLEAN NOT NULL DEFAULT TRUE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_consent_type CHECK (consent_type IN ('GENERAL_TREATMENT', 'DATA_NOTICE', 'COMMUNICATION', 'RESEARCH_AI')),
            CONSTRAINT chk_consent_status CHECK (status IN ('DRAFT', 'ACTIVE', 'RETIRED')),
            CONSTRAINT uq_consent_type_ver_lang UNIQUE (consent_type, version_tag, language)
        );

        CREATE INDEX IF NOT EXISTS idx_consent_ver_lookup ON consent_form_version(consent_type, status, language);
        """
    )

    # 3. Consent record table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS consent_record (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            consent_type VARCHAR(64) NOT NULL,
            form_version_id UUID NOT NULL REFERENCES consent_form_version(id),
            language VARCHAR(16) NOT NULL,
            granted BOOLEAN NOT NULL DEFAULT TRUE,
            given_by_name VARCHAR(256) NOT NULL,
            relation VARCHAR(64) NOT NULL,
            representative_reason VARCHAR(256) NULL,
            witness_user_id VARCHAR(64) NOT NULL,
            signed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            withdrawn_at TIMESTAMP WITH TIME ZONE NULL,
            withdrawn_reason VARCHAR(256) NULL,
            signature_attachment_id UUID NULL REFERENCES attachment(id),

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_rec_consent_type CHECK (consent_type IN ('GENERAL_TREATMENT', 'DATA_NOTICE', 'COMMUNICATION', 'RESEARCH_AI')),
            CONSTRAINT chk_rec_status CHECK (status IN ('ACTIVE', 'WITHDRAWN')),
            CONSTRAINT chk_rec_relation CHECK (relation IN ('SELF', 'GUARDIAN', 'LEGAL_REPRESENTATIVE', 'ATTENDANT'))
        );

        CREATE INDEX IF NOT EXISTS idx_consent_rec_patient ON consent_record(patient_uhid, consent_type);
        """
    )

    # 4. Grants
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON attachment, consent_form_version, consent_record TO ayursutra_app;"
    )

    # 5. Seed TEST ONLY Placeholders for the 4 consent types across 4 languages (PRD Section 4.5 & Section 13)
    op.execute(
        """
        INSERT INTO consent_form_version (consent_type, version_tag, language, title, content_text, status, is_test_only, created_by, created_device, updated_by)
        VALUES
            ('GENERAL_TREATMENT', 'v1.0', 'en', 'General Consent to Treatment (TEST ONLY)', '[TEST ONLY placeholder: Consent for clinical consultation and examination supplied by KLE legal]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('GENERAL_TREATMENT', 'v1.0', 'kn', 'ಸಾಮಾನ್ಯ ಚಿಕಿತ್ಸಾ ಸಮ್ಮತಿ (ಪ್ರಾಯೋಗಿಕ ಮಾತ್ರ)', '[ಪ್ರಾಯೋಗಿಕ ಪಠ್ಯ: ಕೆಎಲ್‌ಇ ಕಾನೂನು ವಿಭಾಗದಿಂದ ಒದಗಿಸಬೇಕಾದ ಸಾಮಾನ್ಯ ಚಿಕಿತ್ಸಾ ಸಮ್ಮತಿ]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('GENERAL_TREATMENT', 'v1.0', 'hi', 'सामान्य उपचार सहमति (केवल परीक्षण हेतु)', '[परीक्षण पाठ: केएलई कानूनी टीम द्वारा प्रदान किया जाने वाला सहमति पाठ]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('GENERAL_TREATMENT', 'v1.0', 'mr', 'सामान्य उपचार संमती (केवळ चाचणीसाठी)', '[चाचणी मजकूर: केएलई कायदेशीर विभागाकडून दिली जाणारी संमती]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),

            ('DATA_NOTICE', 'v1.0', 'en', 'Notice and Permission to Hold Health Data (TEST ONLY)', '[TEST ONLY placeholder: DPDP Act health data notice supplied by KLE legal]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DATA_NOTICE', 'v1.0', 'kn', 'ಆರೋಗ್ಯ ಡೇಟಾ ಬಳಕೆ ಸೂಚನೆ (ಪ್ರಾಯೋಗಿಕ ಮಾತ್ರ)', '[ಪ್ರಾಯೋಗಿಕ ಪಠ್ಯ: ಡಿಪಿಡಿಪಿ ಕಾಯ್ದೆಯನ್ವಯ ಡೇಟಾ ಬಳಕೆ ಸೂಚನೆ]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DATA_NOTICE', 'v1.0', 'hi', 'स्वास्थ्य डेटा उपयोग सूचना (केवल परीक्षण हेतु)', '[परीक्षण पाठ: डेटा गोपनीयता सूचना]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('DATA_NOTICE', 'v1.0', 'mr', 'आरोग्य डेटा सूचना (केवळ चाचणीसाठी)', '[चाचणी मजकूर: डेटा गोपनीयता सूचना]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),

            ('COMMUNICATION', 'v1.0', 'en', 'Permission to Send Messages (TEST ONLY)', '[TEST ONLY placeholder: SMS / message permission]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('COMMUNICATION', 'v1.0', 'kn', 'ಸಂದೇಶ ಕಳುಹಿಸುವ ಅನುಮತಿ (ಪ್ರಾಯೋಗಿಕ ಮಾತ್ರ)', '[ಪ್ರಾಯೋಗಿಕ ಪಠ್ಯ: ಎಸ್‌ಎಂಎಸ್ ಕಳುಹಿಸುವ ಅನುಮತಿ]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('COMMUNICATION', 'v1.0', 'hi', 'संदेश भेजने की अनुमति (केवल परीक्षण हेतु)', '[परीक्षण पाठ: एसएमएस अनुमति]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('COMMUNICATION', 'v1.0', 'mr', 'संदेश पाठवण्याची संमती (केवळ चाचणीसाठी)', '[चाचणी मजकूर: एसएमएस संमती]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),

            ('RESEARCH_AI', 'v1.0', 'en', 'Research and AI Training Use of Anonymised Data (TEST ONLY)', '[TEST ONLY placeholder: Research data permission]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('RESEARCH_AI', 'v1.0', 'kn', 'ಅನಾಮಧೇಯ ಸಂಶೋಧನಾ ಬಳಕೆ (ಪ್ರಾಯೋಗಿಕ ಮಾತ್ರ)', '[ಪ್ರಾಯೋಗಿಕ ಪಠ್ಯ: ಸಂಶೋಧನಾ ಬಳಕೆ ಅನುಮತಿ]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('RESEARCH_AI', 'v1.0', 'hi', 'अनुसंधान हेतु उपयोग (केवल परीक्षण हेतु)', '[परीक्षण पाठ: शोध हेतु उपयोग]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM'),
            ('RESEARCH_AI', 'v1.0', 'mr', 'संशोधन वापर (केवळ चाचणीसाठी)', '[चाचणी मजकूर: संशोधन वापर]', 'ACTIVE', TRUE, 'SYSTEM', 'INIT', 'SYSTEM')
        ON CONFLICT (consent_type, version_tag, language) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS consent_record CASCADE;
        DROP TABLE IF EXISTS consent_form_version CASCADE;
        DROP TABLE IF EXISTS attachment CASCADE;
        """
    )
