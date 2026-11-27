"""Phase 2 Clinical Core Schema (Milestone 2A).

Revision ID: 0021_phase2_clinical_core
Revises: 0020_phase1_downtime_backentry
Create Date: 2026-11-22

PRD Phase 2 Section 5, 6, 7, 12:
- Added permissions and role assignments (DOCTOR, SUPERVISOR, THERAPIST, RECEPTION, ADMIN)
- on_duty flag on app_user
- New visit statuses in status_definition (IN_CONSULTATION, CONSULT_DONE, PENDING_FACULTY_SIGNOFF)
- Visit columns: consultation_started_at, consultation_ended_at, assigned_doctor_id, consulting_doctor_id
- Clinical tables: vitals (with strict check constraints), patient_allergy_status, allergy_entry, pregnancy_status
- Procedure & Safety: procedure (Procedure Master), fitness_checklist_item, checklist_response, override_record
- Diagnosis & Formulary: diagnosis, medicine
- Consultation & Treatment Plan: consultation, complaint_entry, diagnosis_entry, prescription_line, plan, consultation_addendum
- is_demo flag on all tables for demo mode & production guard
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021_phase2_clinical_core"
down_revision: str | None = "0020_phase1_downtime_backentry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Update app_user: add on_duty flag
    op.execute(
        """
        ALTER TABLE app_user ADD COLUMN IF NOT EXISTS on_duty BOOLEAN NOT NULL DEFAULT FALSE;
        """
    )

    # 2. Insert new visit statuses into status_definition
    op.execute(
        """
        INSERT INTO status_definition (code, label_en, label_kn, label_hi, label_mr, phase_added, is_terminal, active, created_by, created_device, updated_by)
        VALUES
            ('IN_CONSULTATION', 'In Consultation', 'ಸಮಾಲೋಚನೆಯಲ್ಲಿದ್ದಾರೆ', 'परामर्श में', 'सल्लामसलत सुरू', 2, FALSE, TRUE, 'system', 'migration', 'system'),
            ('CONSULT_DONE', 'Consultation Complete', 'ಸಮಾಲೋಚನೆ ಪೂರ್ಣಗೊಂಡಿದೆ', 'परामर्श पूर्ण', 'सल्लामसलत पूर्ण', 2, FALSE, TRUE, 'system', 'migration', 'system'),
            ('PENDING_FACULTY_SIGNOFF', 'Pending Faculty Sign-Off', 'ಅಧ್ಯಾಪಕರ ಸಹಿಗಾಗಿ ಬಾಕಿ ಇದೆ', 'संकाय हस्ताक्षर लंबित', 'प्राध्यापक स्वाक्षरी प्रलंबित', 2, FALSE, TRUE, 'system', 'migration', 'system')
        ON CONFLICT (code) DO UPDATE SET
            label_en = EXCLUDED.label_en,
            label_kn = EXCLUDED.label_kn,
            label_hi = EXCLUDED.label_hi,
            label_mr = EXCLUDED.label_mr;
        """
    )

    # 3. Add doctor consultation columns to visit
    op.execute(
        """
        ALTER TABLE visit ADD COLUMN IF NOT EXISTS consultation_started_at TIMESTAMP WITH TIME ZONE NULL;
        ALTER TABLE visit ADD COLUMN IF NOT EXISTS consultation_ended_at TIMESTAMP WITH TIME ZONE NULL;
        ALTER TABLE visit ADD COLUMN IF NOT EXISTS assigned_doctor_id VARCHAR(64) NULL REFERENCES app_user(user_id);
        ALTER TABLE visit ADD COLUMN IF NOT EXISTS consulting_doctor_id VARCHAR(64) NULL REFERENCES app_user(user_id);
        CREATE INDEX IF NOT EXISTS idx_visit_assigned_doc ON visit(assigned_doctor_id);
        CREATE INDEX IF NOT EXISTS idx_visit_consulting_doc ON visit(consulting_doctor_id);
        """
    )

    # 4. Insert new Phase 2 permissions
    op.execute(
        """
        INSERT INTO permission (code, description, created_by, created_device, updated_by)
        VALUES
            ('visit:call', 'Call next patient or start consultation', 'system', 'migration', 'system'),
            ('vitals:record', 'Record patient vital signs', 'system', 'migration', 'system'),
            ('allergy:record', 'Record allergy and allergen status', 'system', 'migration', 'system'),
            ('consult:edit', 'Create or edit consultation notes', 'system', 'migration', 'system'),
            ('consult:sign', 'Sign completed consultation note', 'system', 'migration', 'system'),
            ('rx:create', 'Create prescription lines', 'system', 'migration', 'system'),
            ('plan:create', 'Create procedure treatment plans', 'system', 'migration', 'system'),
            ('plan:override', 'Override clinical safety warning with reason chip', 'system', 'migration', 'system'),
            ('faculty:cosign', 'Cosign pending PG/intern consultation notes', 'system', 'migration', 'system'),
            ('ai:prakriti', 'Access Prakriti assessment tool', 'system', 'migration', 'system'),
            ('ai:assistant', 'Access RAG clinical assistant panel', 'system', 'migration', 'system'),
            ('adverse:review', 'Review and acknowledge adverse events', 'system', 'migration', 'system'),
            ('record:break_glass', 'Break glass emergency clinical record access', 'system', 'migration', 'system'),
            ('schedule:view', 'View procedure schedule and appointments', 'system', 'migration', 'system'),
            ('schedule:edit', 'Edit proposed procedure schedule slots', 'system', 'migration', 'system'),
            ('schedule:accept', 'Accept and lock scheduled procedure course', 'system', 'migration', 'system'),
            ('session:set_state', 'Update floor therapy session operational states', 'system', 'migration', 'system'),
            ('precheck:record', 'Record pre-procedure fitness and meal check', 'system', 'migration', 'system'),
            ('consent:record_procedure', 'Record procedure-specific informed consent', 'system', 'migration', 'system'),
            ('hold:set', 'Place therapy session on clinical or operational hold', 'system', 'migration', 'system'),
            ('cleaning:set', 'Mark room cleaning in progress or complete', 'system', 'migration', 'system'),
            ('resource:set_status', 'Update therapy room or equipment status', 'system', 'migration', 'system'),
            ('adverse:view', 'View adverse events and safety alerts', 'system', 'migration', 'system'),
            ('board:view', 'Access live floor status board', 'system', 'migration', 'system'),
            ('register:print', 'Print daily procedure register PDF', 'system', 'migration', 'system'),
            ('closeout:run', 'Execute day closeout check and report', 'system', 'migration', 'system'),
            ('clinical:view_limited', 'View limited clinical details needed for session delivery', 'system', 'migration', 'system'),
            ('session:tap', 'Therapist session actions: Start, End, Need Help, Adverse Event', 'system', 'migration', 'system'),
            ('doc:reprint', 'Reprint prescription and advice sheet', 'system', 'migration', 'system'),
            ('model:switch', 'Admin switch active AI model in registry', 'system', 'migration', 'system'),
            ('model:train', 'Admin trigger model training run', 'system', 'migration', 'system'),
            ('rule:view', 'View clinical safety rule sets and versions', 'system', 'migration', 'system')
        ON CONFLICT (code) DO NOTHING;

        -- Assign permissions to DOCTOR
        INSERT INTO role_permission (role_id, permission_code)
        SELECT 'DOCTOR', code FROM permission WHERE code IN (
            'visit:call', 'vitals:record', 'allergy:record', 'consult:edit', 'consult:sign',
            'rx:create', 'plan:create', 'plan:override', 'faculty:cosign', 'ai:prakriti',
            'ai:assistant', 'adverse:review', 'record:break_glass'
        )
        ON CONFLICT DO NOTHING;

        -- Assign permissions to SUPERVISOR
        INSERT INTO role_permission (role_id, permission_code)
        SELECT 'SUPERVISOR', code FROM permission WHERE code IN (
            'schedule:view', 'schedule:edit', 'schedule:accept', 'session:set_state',
            'precheck:record', 'consent:record_procedure', 'hold:set', 'cleaning:set',
            'resource:set_status', 'adverse:view', 'board:view', 'register:print',
            'closeout:run', 'clinical:view_limited'
        )
        ON CONFLICT DO NOTHING;

        -- Assign permissions to THERAPIST
        INSERT INTO role_permission (role_id, permission_code)
        SELECT 'THERAPIST', code FROM permission WHERE code IN (
            'session:tap'
        )
        ON CONFLICT DO NOTHING;

        -- Assign permissions to RECEPTION
        INSERT INTO role_permission (role_id, permission_code)
        SELECT 'RECEPTION', code FROM permission WHERE code IN (
            'doc:reprint'
        )
        ON CONFLICT DO NOTHING;

        -- Assign permissions to ADMIN
        INSERT INTO role_permission (role_id, permission_code)
        SELECT 'ADMIN', code FROM permission WHERE code IN (
            'model:switch', 'model:train', 'rule:view'
        )
        ON CONFLICT DO NOTHING;
        """
    )

    # 5. Table: vitals (with PRD Section 6.2 strict check constraints)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS vitals (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            visit_id VARCHAR(32) NOT NULL REFERENCES visit(visit_id) ON DELETE RESTRICT,
            recorded_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            
            weight_kg NUMERIC(5, 2) NOT NULL,
            height_cm NUMERIC(5, 2) NOT NULL,
            bmi NUMERIC(5, 2) NULL,
            systolic_bp INTEGER NOT NULL,
            diastolic_bp INTEGER NOT NULL,
            pulse_bpm INTEGER NOT NULL,
            temperature_c NUMERIC(4, 2) NOT NULL,
            spo2_percent INTEGER NOT NULL,
            random_blood_sugar_mg_dl INTEGER NULL,
            
            alert_flags JSONB NOT NULL DEFAULT '{}'::jsonb,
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

            CONSTRAINT chk_vitals_weight CHECK (weight_kg >= 1 AND weight_kg <= 250),
            CONSTRAINT chk_vitals_height CHECK (height_cm >= 30 AND height_cm <= 220),
            CONSTRAINT chk_vitals_systolic CHECK (systolic_bp >= 50 AND systolic_bp <= 300),
            CONSTRAINT chk_vitals_diastolic CHECK (diastolic_bp >= 30 AND diastolic_bp <= 200 AND systolic_bp > diastolic_bp),
            CONSTRAINT chk_vitals_pulse CHECK (pulse_bpm >= 20 AND pulse_bpm <= 250),
            CONSTRAINT chk_vitals_temp CHECK (temperature_c >= 30.0 AND temperature_c <= 45.0),
            CONSTRAINT chk_vitals_spo2 CHECK (spo2_percent >= 50 AND spo2_percent <= 100),
            CONSTRAINT chk_vitals_sugar CHECK (random_blood_sugar_mg_dl IS NULL OR (random_blood_sugar_mg_dl >= 10 AND random_blood_sugar_mg_dl <= 1000))
        );
        CREATE INDEX IF NOT EXISTS idx_vitals_uhid ON vitals(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_vitals_visit ON vitals(visit_id);
        """
    )

    # 6. Table: patient_allergy_status
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS patient_allergy_status (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) UNIQUE NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            status VARCHAR(32) NOT NULL,
            recorded_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            recorded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

            CONSTRAINT chk_allergy_status_val CHECK (status IN ('NO_KNOWN', 'UNKNOWN', 'ALLERGIC'))
        );
        """
    )

    # 7. Table: allergy_entry
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS allergy_entry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            allergen_type VARCHAR(32) NOT NULL,
            allergen_code VARCHAR(64) NOT NULL,
            allergen_name VARCHAR(128) NOT NULL,
            severity VARCHAR(32) NOT NULL DEFAULT 'MODERATE',
            reaction_notes TEXT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_allergy_uhid ON allergy_entry(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_allergy_code ON allergy_entry(allergen_code);
        """
    )

    # 8. Table: pregnancy_status
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS pregnancy_status (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            visit_id VARCHAR(32) NULL REFERENCES visit(visit_id) ON DELETE SET NULL,
            status VARCHAR(32) NOT NULL,
            recorded_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            recorded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            notes TEXT NULL,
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

            CONSTRAINT chk_pregnancy_status_val CHECK (status IN ('NOT_PREGNANT', 'PREGNANT', 'UNKNOWN', 'NOT_APPLICABLE'))
        );
        CREATE INDEX IF NOT EXISTS idx_pregnancy_uhid ON pregnancy_status(patient_uhid);
        """
    )

    # 9. Table: diagnosis (Diagnosis Master)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS diagnosis (
            code VARCHAR(64) PRIMARY KEY,
            name_en VARCHAR(256) NOT NULL,
            name_kn VARCHAR(256) NULL,
            name_hi VARCHAR(256) NULL,
            name_mr VARCHAR(256) NULL,
            icd11_code VARCHAR(32) NULL,
            namaste_code VARCHAR(32) NULL,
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
        """
    )

    # 10. Table: medicine (Formulary Master)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS medicine (
            code VARCHAR(64) PRIMARY KEY,
            name VARCHAR(256) NOT NULL,
            dosage_form VARCHAR(64) NOT NULL,
            allergen_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
            standard_dose VARCHAR(128) NULL,
            default_timing VARCHAR(64) NULL,
            default_anupana VARCHAR(128) NULL,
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
        """
    )

    # 11. Table: procedure (Procedure Master)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS procedure (
            code VARCHAR(64) PRIMARY KEY,
            name_en VARCHAR(256) NOT NULL,
            name_kn VARCHAR(256) NULL,
            name_hi VARCHAR(256) NULL,
            name_mr VARCHAR(256) NULL,
            room_type_needed VARCHAR(64) NULL,
            allowed_time_window_start TIME NULL,
            allowed_time_window_end TIME NULL,
            standard_duration_minutes INTEGER NULL,
            rest_days_between INTEGER NOT NULL DEFAULT 0,
            qualified_therapist_group VARCHAR(64) NOT NULL DEFAULT 'ANY',
            equipment_needed VARCHAR(128) NULL,
            is_fitness_checked BOOLEAN NOT NULL DEFAULT FALSE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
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
        """
    )

    # 12. Table: fitness_checklist_item
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fitness_checklist_item (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            item_code VARCHAR(64) NOT NULL,
            question_text_en TEXT NOT NULL,
            question_text_kn TEXT NULL,
            question_text_hi TEXT NULL,
            question_text_mr TEXT NULL,
            is_absolute_contraindication BOOLEAN NOT NULL DEFAULT FALSE,
            display_order INTEGER NOT NULL DEFAULT 1,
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
        CREATE INDEX IF NOT EXISTS idx_checklist_procedure ON fitness_checklist_item(procedure_code);
        """
    )

    # 13. Table: consultation
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS consultation (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id VARCHAR(32) UNIQUE NOT NULL,
            visit_id VARCHAR(32) NOT NULL REFERENCES visit(visit_id) ON DELETE RESTRICT,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
            examination_notes TEXT NULL,
            advice_notes TEXT NULL,
            follow_up_date DATE NULL,
            signed_at TIMESTAMP WITH TIME ZONE NULL,
            signed_by VARCHAR(64) NULL REFERENCES app_user(user_id),
            is_pg_or_intern BOOLEAN NOT NULL DEFAULT FALSE,
            faculty_cosigned_at TIMESTAMP WITH TIME ZONE NULL,
            faculty_cosigned_by VARCHAR(64) NULL REFERENCES app_user(user_id),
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

            CONSTRAINT chk_consult_status CHECK (status IN ('DRAFT', 'PENDING_FACULTY_SIGNOFF', 'SIGNED'))
        );
        CREATE INDEX IF NOT EXISTS idx_consultation_visit ON consultation(visit_id);
        CREATE INDEX IF NOT EXISTS idx_consultation_uhid ON consultation(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_consultation_doc ON consultation(doctor_id);
        """
    )

    # 14. Table: complaint_entry
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS complaint_entry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            complaint_text VARCHAR(256) NOT NULL,
            duration_value INTEGER NULL,
            duration_unit VARCHAR(16) NULL,
            mapped_code VARCHAR(64) NULL,
            confirmed_by_doctor BOOLEAN NOT NULL DEFAULT TRUE,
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
        CREATE INDEX IF NOT EXISTS idx_complaint_consult ON complaint_entry(consultation_id);
        """
    )

    # 15. Table: diagnosis_entry
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS diagnosis_entry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            diagnosis_code VARCHAR(64) NOT NULL REFERENCES diagnosis(code) ON DELETE RESTRICT,
            is_primary BOOLEAN NOT NULL DEFAULT FALSE,
            diagnosis_type VARCHAR(32) NOT NULL DEFAULT 'PROVISIONAL',
            modern_code VARCHAR(64) NULL,
            notes TEXT NULL,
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

            CONSTRAINT chk_diag_type CHECK (diagnosis_type IN ('PROVISIONAL', 'CONFIRMED'))
        );
        CREATE INDEX IF NOT EXISTS idx_diag_consult ON diagnosis_entry(consultation_id);
        """
    )

    # 16. Table: prescription_line
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS prescription_line (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            medicine_code VARCHAR(64) NOT NULL REFERENCES medicine(code) ON DELETE RESTRICT,
            dose VARCHAR(128) NOT NULL,
            timing VARCHAR(64) NOT NULL,
            anupana VARCHAR(128) NOT NULL,
            duration_days INTEGER NOT NULL,
            special_instructions TEXT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_rx_consult ON prescription_line(consultation_id);
        """
    )

    # 17. Table: plan (Treatment Plan)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS plan (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            number_of_sittings INTEGER NOT NULL DEFAULT 1,
            preferred_start_window VARCHAR(32) NULL,
            medicine_or_oil_text TEXT NULL,
            special_instructions TEXT NULL,
            needs_ground_floor BOOLEAN NOT NULL DEFAULT FALSE,
            time_window_override BOOLEAN NOT NULL DEFAULT FALSE,
            time_window_override_reason VARCHAR(256) NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'PLANNED',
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
        CREATE INDEX IF NOT EXISTS idx_plan_consult ON plan(consultation_id);
        """
    )

    # 18. Table: checklist_response
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS checklist_response (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            plan_id UUID NOT NULL REFERENCES plan(id) ON DELETE CASCADE,
            checklist_item_id UUID NOT NULL REFERENCES fitness_checklist_item(id) ON DELETE RESTRICT,
            response_value BOOLEAN NOT NULL,
            notes TEXT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_checklist_plan ON checklist_response(plan_id);
        """
    )

    # 19. Table: override_record
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS override_record (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            override_type VARCHAR(32) NOT NULL,
            entity_type VARCHAR(32) NOT NULL,
            entity_id VARCHAR(64) NOT NULL,
            reason_chip VARCHAR(128) NOT NULL,
            justification TEXT NULL,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            second_approver_id VARCHAR(64) NULL REFERENCES app_user(user_id),
            rule_version VARCHAR(32) NOT NULL DEFAULT '1.0',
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
        CREATE INDEX IF NOT EXISTS idx_override_entity ON override_record(entity_type, entity_id);
        """
    )

    # 20. Table: consultation_addendum
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS consultation_addendum (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            content TEXT NOT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_addendum_consult ON consultation_addendum(consultation_id);
        """
    )

    # 21. Grant permissions to application role
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON
            vitals,
            patient_allergy_status,
            allergy_entry,
            pregnancy_status,
            diagnosis,
            medicine,
            procedure,
            fitness_checklist_item,
            consultation,
            complaint_entry,
            diagnosis_entry,
            prescription_line,
            plan,
            checklist_response,
            override_record,
            consultation_addendum
        TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS consultation_addendum CASCADE;")
    op.execute("DROP TABLE IF EXISTS override_record CASCADE;")
    op.execute("DROP TABLE IF EXISTS checklist_response CASCADE;")
    op.execute("DROP TABLE IF EXISTS plan CASCADE;")
    op.execute("DROP TABLE IF EXISTS prescription_line CASCADE;")
    op.execute("DROP TABLE IF EXISTS diagnosis_entry CASCADE;")
    op.execute("DROP TABLE IF EXISTS complaint_entry CASCADE;")
    op.execute("DROP TABLE IF EXISTS consultation CASCADE;")
    op.execute("DROP TABLE IF EXISTS fitness_checklist_item CASCADE;")
    op.execute("DROP TABLE IF EXISTS procedure CASCADE;")
    op.execute("DROP TABLE IF EXISTS medicine CASCADE;")
    op.execute("DROP TABLE IF EXISTS diagnosis CASCADE;")
    op.execute("DROP TABLE IF EXISTS pregnancy_status CASCADE;")
    op.execute("DROP TABLE IF EXISTS allergy_entry CASCADE;")
    op.execute("DROP TABLE IF EXISTS patient_allergy_status CASCADE;")
    op.execute("DROP TABLE IF EXISTS vitals CASCADE;")
    op.execute("ALTER TABLE app_user DROP COLUMN IF EXISTS doctor_attributes;")
    op.execute("ALTER TABLE app_user DROP COLUMN IF EXISTS on_duty;")
    op.execute("ALTER TABLE patient DROP COLUMN IF EXISTS primary_language;")
