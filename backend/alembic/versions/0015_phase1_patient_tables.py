"""Phase 1 Patient, Contact, Attendant, Address Tables.

Revision ID: 0015_phase1_patient_tables
Revises: 0014_phase1_reference_data
Create Date: 2026-11-22

PRD Phase 1 Section 4.3, Section 5.7, Section 8, Section 11 (WP1.2), Section 12:
- Tables: patient, patient_alias, patient_contact, attendant, patient_address, admin_village_approval
- Strict database CHECK constraints: phone format (+91[6-9]XXXXXXXXX), age 0-120, name length >= 2
- Prohibited columns: No Aadhaar, caste, or religion columns
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015_phase1_patient_tables"
down_revision: str | None = "0014_phase1_reference_data"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create patient master table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            uhid VARCHAR(32) UNIQUE NOT NULL,
            name_original VARCHAR(256) NOT NULL,
            name_latin VARCHAR(256) NOT NULL,
            name_latin_status VARCHAR(16) NOT NULL DEFAULT 'auto',
            phonetic_key VARCHAR(256) NOT NULL,
            father_husband_name VARCHAR(256) NULL,
            gender VARCHAR(32) NOT NULL,
            dob DATE NULL,
            dob_estimated BOOLEAN NOT NULL DEFAULT FALSE,
            estimated_age_years INTEGER NULL,
            estimated_age_months INTEGER NULL,
            no_phone_reason VARCHAR(64) NULL,
            language VARCHAR(16) NOT NULL DEFAULT 'kn',
            instruction_format VARCHAR(32) NOT NULL DEFAULT 'TEXT',
            referral_source VARCHAR(64) NULL,
            blood_group VARCHAR(16) NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            merged_into_uhid VARCHAR(32) NULL,
            merged_at TIMESTAMP WITH TIME ZONE NULL,
            is_test_placeholder BOOLEAN NOT NULL DEFAULT FALSE,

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

            -- Constraints
            CONSTRAINT chk_patient_name_len CHECK (length(trim(name_original)) >= 2),
            CONSTRAINT chk_patient_gender CHECK (gender IN ('MALE', 'FEMALE', 'OTHER', 'PREFER_NOT_TO_SAY')),
            CONSTRAINT chk_patient_status CHECK (status IN ('ACTIVE', 'TEMPORARY', 'MERGED')),
            CONSTRAINT chk_patient_dob_or_age CHECK (dob IS NOT NULL OR estimated_age_years IS NOT NULL),
            CONSTRAINT chk_patient_age_range CHECK (estimated_age_years IS NULL OR (estimated_age_years >= 0 AND estimated_age_years <= 120)),
            CONSTRAINT chk_patient_name_latin_status CHECK (name_latin_status IN ('auto', 'confirmed'))
        );

        CREATE INDEX IF NOT EXISTS idx_patient_uhid ON patient(uhid);
        CREATE INDEX IF NOT EXISTS idx_patient_phonetic_key ON patient(phonetic_key);
        CREATE INDEX IF NOT EXISTS idx_patient_status ON patient(status);
        CREATE INDEX IF NOT EXISTS idx_patient_name_latin_trgm ON patient USING gin (name_latin gin_trgm_ops);
        """
    )

    # 2. Create patient_alias table (Section 5.5: merged UHIDs point to survivor)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient_alias (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            alias_uhid VARCHAR(32) UNIQUE NOT NULL,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            reason VARCHAR(256) NOT NULL,
            merged_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,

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

        CREATE INDEX IF NOT EXISTS idx_patient_alias_lookup ON patient_alias(alias_uhid);
        """
    )

    # 3. Create patient_contact table (Section 4.3 & 4.8: phone history kept, never overwritten)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient_contact (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            phone VARCHAR(15) NOT NULL,
            whose_phone VARCHAR(32) NOT NULL,
            is_primary BOOLEAN NOT NULL DEFAULT TRUE,
            valid_from TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            valid_to TIMESTAMP WITH TIME ZONE NULL,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_patient_contact_phone CHECK (phone ~ '^\\+91[6-9][0-9]{9}$'),
            CONSTRAINT chk_patient_contact_whose CHECK (whose_phone IN ('SELF', 'SPOUSE', 'CHILD', 'RELATIVE', 'NEIGHBOUR', 'OTHER'))
        );

        CREATE INDEX IF NOT EXISTS idx_patient_contact_phone ON patient_contact(phone);
        CREATE INDEX IF NOT EXISTS idx_patient_contact_patient ON patient_contact(patient_uhid);
        """
    )

    # 4. Create attendant table (Section 4.3: required for under-18, over-65, or unable)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS attendant (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            name VARCHAR(256) NOT NULL,
            relation VARCHAR(64) NOT NULL,
            phone VARCHAR(15) NULL,
            is_legal_representative BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_attendant_phone CHECK (phone IS NULL OR phone ~ '^\\+91[6-9][0-9]{9}$')
        );

        CREATE INDEX IF NOT EXISTS idx_attendant_patient ON attendant(patient_uhid);
        """
    )

    # 5. Create patient_address table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient_address (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            state_id UUID NOT NULL REFERENCES location_state(id),
            district_id UUID NOT NULL REFERENCES location_district(id),
            taluka_id UUID NOT NULL REFERENCES location_taluka(id),
            village_id UUID NULL REFERENCES location_village(id),
            free_text_village VARCHAR(256) NULL,
            pincode VARCHAR(10) NULL,
            address_line VARCHAR(256) NULL,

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

        CREATE INDEX IF NOT EXISTS idx_patient_address_patient ON patient_address(patient_uhid);
        """
    )

    # 6. Create admin_village_approval table (Section 5.7)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS admin_village_approval (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            free_text_village VARCHAR(256) NOT NULL,
            taluka_id UUID NOT NULL REFERENCES location_taluka(id),
            status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
            mapped_village_id UUID NULL REFERENCES location_village(id),

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_village_approval_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'MAPPED'))
        );

        CREATE INDEX IF NOT EXISTS idx_village_approval_status ON admin_village_approval(status);
        """
    )

    # 7. Grant least privilege permissions to ayursutra_app (P0-DB-2)
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON patient, patient_alias, patient_contact, attendant, patient_address, admin_village_approval TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS admin_village_approval CASCADE;
        DROP TABLE IF EXISTS patient_address CASCADE;
        DROP TABLE IF EXISTS attendant CASCADE;
        DROP TABLE IF EXISTS patient_contact CASCADE;
        DROP TABLE IF EXISTS patient_alias CASCADE;
        DROP TABLE IF EXISTS patient CASCADE;
        """
    )
