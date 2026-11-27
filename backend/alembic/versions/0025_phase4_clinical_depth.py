"""Phase 4: Clinical Depth Schema and Initial Setup.

Revision ID: 0025_phase4_clinical_depth
Revises: 0024_phase3_scheduler_depth
Create Date: 2026-11-23 13:50:00.000000

Includes:
- Form engine extension, form version status, form answers, and import logs (WP4.1)
- Ayurvedic examination record panel (WP4.2)
- Procedure form bindings, vega entries, and basti entries (WP4.3)
- Post-procedure quick vitals & doctor alert rules (WP4.4)
- Shuddhi assessment & criteria (WP4.5)
- Adverse event review, second faculty review, and clearance hard-stops (WP4.7, WP4.8)
- Outcome scale definition, mappings, and baseline scores (WP4.9)
- Review consultation and complaint changes (WP4.10)
- Rule test cases, test runs, and override logs (WP4.12, WP4.13)
- Phase 4 permissions & settings
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0025_phase4_clinical_depth"
down_revision: Union[str, None] = "0024_phase3_scheduler_depth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==========================================================================
    # 1. Extend Existing form_definition Table (WP4.1)
    # ==========================================================================
    op.execute("""
        ALTER TABLE form_definition DROP CONSTRAINT IF EXISTS chk_form_def_status;
        ALTER TABLE form_definition ADD CONSTRAINT chk_form_def_status 
            CHECK (status IN ('DRAFT', 'APPROVED', 'PUBLISHED', 'RETIRED'));
        
        ALTER TABLE form_definition
        ADD COLUMN IF NOT EXISTS kind VARCHAR(32) NOT NULL DEFAULT 'examination',
        ADD COLUMN IF NOT EXISTS effective_date DATE,
        ADD COLUMN IF NOT EXISTS approved_by VARCHAR(128),
        ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP WITH TIME ZONE;
    """)

    # ==========================================================================
    # 2. Form Engine: Audit Status, Import Logs & Versioned Answers (WP4.1)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS form_version_status (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            form_code VARCHAR(64) NOT NULL,
            version_number INTEGER NOT NULL,
            from_status VARCHAR(32),
            to_status VARCHAR(32) NOT NULL,
            changed_by VARCHAR(64) NOT NULL,
            changed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reason TEXT,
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

        CREATE TABLE IF NOT EXISTS form_import_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            file_name VARCHAR(256) NOT NULL,
            form_code VARCHAR(64) NOT NULL,
            version_number INTEGER NOT NULL,
            validation_errors JSONB,
            status VARCHAR(32) NOT NULL DEFAULT 'SUCCESS', -- SUCCESS, REJECTED
            imported_by VARCHAR(64) NOT NULL,
            imported_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        CREATE TABLE IF NOT EXISTS form_answer (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID REFERENCES consultation(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            form_code VARCHAR(64) NOT NULL,
            form_version INTEGER NOT NULL,
            field_code VARCHAR(64) NOT NULL,
            value_code VARCHAR(64),
            value_text TEXT,
            value_number NUMERIC(10, 2),
            unit VARCHAR(32),
            is_skipped BOOLEAN NOT NULL DEFAULT FALSE,
            skip_reason TEXT,
            answered_by VARCHAR(64) NOT NULL,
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

        CREATE INDEX IF NOT EXISTS idx_form_answer_form ON form_answer(form_code, form_version);
        CREATE INDEX IF NOT EXISTS idx_form_answer_consultation ON form_answer(consultation_id);
        CREATE INDEX IF NOT EXISTS idx_form_answer_patient ON form_answer(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_form_answer_session ON form_answer(session_id);
    """)

    # ==========================================================================
    # 3. Ayurvedic Examination Records (WP4.2)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS exam_record (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            consultation_id UUID NOT NULL REFERENCES consultation(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            form_code VARCHAR(64) NOT NULL,
            form_version INTEGER NOT NULL,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            notes TEXT,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', -- DRAFT, SIGNED
            signed_at TIMESTAMP WITH TIME ZONE,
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

        CREATE INDEX IF NOT EXISTS idx_exam_record_consultation ON exam_record(consultation_id);
        CREATE INDEX IF NOT EXISTS idx_exam_record_patient ON exam_record(patient_uhid);
    """)

    # ==========================================================================
    # 4. Procedure Records: Bindings, Vega, Basti (WP4.3)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS procedure_form_binding (
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE CASCADE,
            form_type VARCHAR(32) NOT NULL, -- VEGA, BASTI, OTHER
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
            void_reason_code VARCHAR(64),
            PRIMARY KEY (procedure_code, form_type)
        );

        CREATE TABLE IF NOT EXISTS vega_entry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            vega_number INTEGER NOT NULL,
            quantity_ml INTEGER NOT NULL,
            content_chips JSONB NOT NULL DEFAULT '[]'::jsonb,
            server_time TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            device_time TIMESTAMP WITH TIME ZONE,
            is_offline BOOLEAN NOT NULL DEFAULT FALSE,
            entered_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            is_voided BOOLEAN NOT NULL DEFAULT FALSE,
            void_reason VARCHAR(256),
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),

            CONSTRAINT chk_vega_qty CHECK (quantity_ml >= 1 AND quantity_ml <= 3000)
        );

        CREATE INDEX IF NOT EXISTS idx_vega_session ON vega_entry(session_id);

        CREATE TABLE IF NOT EXISTS basti_entry (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            basti_type VARCHAR(32) NOT NULL, -- ANUVASANA, NIRUHA
            medicine_name VARCHAR(128) NOT NULL,
            quantity_ml INTEGER NOT NULL,
            given_at TIMESTAMP WITH TIME ZONE NOT NULL,
            evacuation_at TIMESTAMP WITH TIME ZONE,
            retention_minutes INTEGER,
            evacuation_chips JSONB NOT NULL DEFAULT '[]'::jsonb,
            notes TEXT,
            server_time TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            device_time TIMESTAMP WITH TIME ZONE,
            is_offline BOOLEAN NOT NULL DEFAULT FALSE,
            entered_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            is_voided BOOLEAN NOT NULL DEFAULT FALSE,
            void_reason VARCHAR(256),
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),

            CONSTRAINT chk_basti_retention CHECK (retention_minutes IS NULL OR (retention_minutes >= 0 AND retention_minutes <= 1440))
        );

        CREATE INDEX IF NOT EXISTS idx_basti_session ON basti_entry(session_id);
    """)

    # ==========================================================================
    # 5. Post-Procedure Quick Vitals (WP4.4)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS post_procedure_vitals (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            bp_systolic INTEGER,
            bp_diastolic INTEGER,
            pulse INTEGER,
            temp_c NUMERIC(4, 1),
            spo2 INTEGER,
            therapist_notes TEXT,
            post_chips JSONB NOT NULL DEFAULT '[]'::jsonb,
            is_out_of_range BOOLEAN NOT NULL DEFAULT FALSE,
            alert_sent BOOLEAN NOT NULL DEFAULT FALSE,
            entered_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            entered_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        CREATE INDEX IF NOT EXISTS idx_post_vitals_session ON post_procedure_vitals(session_id);
    """)

    # ==========================================================================
    # 6. Shuddhi Assessment & Criteria (WP4.5)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS shuddhi_criteria (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code),
            version_number INTEGER NOT NULL,
            criteria_text JSONB NOT NULL,
            numeric_rules JSONB,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', -- DRAFT, APPROVED, RETIRED
            approved_by VARCHAR(64),
            approved_at TIMESTAMP WITH TIME ZONE,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),
            CONSTRAINT uq_shuddhi_criteria_ver UNIQUE (procedure_code, version_number)
        );

        CREATE TABLE IF NOT EXISTS shuddhi_assessment (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code),
            grade VARCHAR(32) NOT NULL, -- PRAVARA, MADHYAMA, AVARA
            criteria_version INTEGER NOT NULL,
            criteria_id UUID REFERENCES shuddhi_criteria(id) ON DELETE SET NULL,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            assessed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            notes TEXT,
            advisory_result VARCHAR(64), -- MEETS_CRITERIA, DOES_NOT_MEET, NO_CRITERIA
            addendum_notes TEXT,
            addendum_by VARCHAR(64) REFERENCES app_user(user_id),
            addendum_at TIMESTAMP WITH TIME ZONE,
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

        CREATE INDEX IF NOT EXISTS idx_shuddhi_session ON shuddhi_assessment(session_id);
        CREATE INDEX IF NOT EXISTS idx_shuddhi_patient ON shuddhi_assessment(patient_uhid);
    """)

    # ==========================================================================
    # 7. Adverse Event Review, Second Faculty Review & Clearance (WP4.7, WP4.8)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS adverse_review (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            adverse_event_id UUID NOT NULL REFERENCES adverse_event(id) ON DELETE CASCADE,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            reviewed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            actions_taken JSONB NOT NULL DEFAULT '[]'::jsonb,
            outcome VARCHAR(64) NOT NULL, -- RESOLVED_ON_FLOOR, OBSERVATION, EMERGENCY, OTHER
            relation VARCHAR(64) NOT NULL, -- RELATED, POSSIBLY_RELATED, UNRELATED, UNKNOWN
            follow_up_needed BOOLEAN NOT NULL DEFAULT FALSE,
            notes TEXT,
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

        CREATE TABLE IF NOT EXISTS adverse_second_review (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            adverse_event_id UUID NOT NULL REFERENCES adverse_event(id) ON DELETE CASCADE,
            faculty_doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            reviewed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            agreement_status VARCHAR(32) NOT NULL DEFAULT 'CONCUR', -- CONCUR, MODIFY, ESCALATE
            notes TEXT,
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

        CREATE TABLE IF NOT EXISTS adverse_clearance (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            adverse_event_id UUID NOT NULL REFERENCES adverse_event(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            decision VARCHAR(32) NOT NULL, -- CONTINUE, MODIFY_PLAN, STOP_COURSE
            reason TEXT NOT NULL,
            cleared_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        CREATE INDEX IF NOT EXISTS idx_adverse_clearance_patient ON adverse_clearance(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_adverse_clearance_event ON adverse_clearance(adverse_event_id);
    """)

    # ==========================================================================
    # 8. Scale Definition, Mapping, and Baseline Scores (WP4.9)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS scale_definition (
            code VARCHAR(64) NOT NULL,
            version_number INTEGER NOT NULL,
            title VARCHAR(128) NOT NULL,
            description TEXT,
            schema TEXT NOT NULL,
            scoring_rule JSONB NOT NULL,
            example_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', -- DRAFT, APPROVED, RETIRED
            approved_by VARCHAR(64),
            approved_at TIMESTAMP WITH TIME ZONE,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMP WITH TIME ZONE,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64),
            PRIMARY KEY (code, version_number)
        );

        CREATE TABLE IF NOT EXISTS scale_mapping (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            diagnosis_group_code VARCHAR(64) NOT NULL,
            scale_code VARCHAR(64) NOT NULL,
            scale_version INTEGER NOT NULL,
            time_points JSONB NOT NULL DEFAULT '["BASELINE"]'::jsonb,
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

        CREATE TABLE IF NOT EXISTS outcome_score (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            consultation_id UUID REFERENCES consultation(id) ON DELETE SET NULL,
            scale_code VARCHAR(64) NOT NULL,
            scale_version INTEGER NOT NULL,
            time_point VARCHAR(32) NOT NULL DEFAULT 'BASELINE', -- BASELINE, MID, FINAL
            raw_score NUMERIC(10, 2),
            band VARCHAR(64),
            answers JSONB NOT NULL DEFAULT '{}'::jsonb,
            respondent VARCHAR(32) NOT NULL DEFAULT 'PATIENT', -- PATIENT, ATTENDANT
            is_skipped BOOLEAN NOT NULL DEFAULT FALSE,
            skip_reason TEXT,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            recorded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        CREATE INDEX IF NOT EXISTS idx_outcome_score_patient ON outcome_score(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_outcome_score_consultation ON outcome_score(consultation_id);
    """)

    # ==========================================================================
    # 9. Review Consultation & Progress Tracking (WP4.10, WP4.11)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS review_consult (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            visit_id UUID NOT NULL REFERENCES visit(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid),
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            course_id UUID REFERENCES course(id) ON DELETE SET NULL,
            vitals_id UUID REFERENCES vitals(id) ON DELETE SET NULL,
            notes TEXT,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', -- DRAFT, SIGNED
            signed_at TIMESTAMP WITH TIME ZONE,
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

        CREATE TABLE IF NOT EXISTS complaint_change (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            review_consult_id UUID NOT NULL REFERENCES review_consult(id) ON DELETE CASCADE,
            complaint_id UUID,
            complaint_name VARCHAR(128) NOT NULL,
            status_change VARCHAR(32) NOT NULL, -- BETTER, SAME, WORSE
            notes TEXT,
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

        CREATE INDEX IF NOT EXISTS idx_review_consult_patient ON review_consult(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_review_consult_visit ON review_consult(visit_id);
    """)

    # ==========================================================================
    # 10. Rules Engine: Test Cases, Test Runs, Override Logs (WP4.12, WP4.13)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS rule_test_case (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            rule_version_id UUID NOT NULL REFERENCES rule_version(id) ON DELETE CASCADE,
            test_name VARCHAR(128) NOT NULL,
            input_data JSONB NOT NULL,
            expected_outcome VARCHAR(32) NOT NULL, -- PASS, WARN, STOP
            description TEXT,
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

        CREATE TABLE IF NOT EXISTS rule_test_run (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            rule_version_id UUID NOT NULL REFERENCES rule_version(id) ON DELETE CASCADE,
            run_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            passed_count INTEGER NOT NULL DEFAULT 0,
            failed_count INTEGER NOT NULL DEFAULT 0,
            results JSONB NOT NULL DEFAULT '[]'::jsonb,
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

        CREATE TABLE IF NOT EXISTS rule_override_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            rule_code VARCHAR(64) NOT NULL,
            rule_version_id UUID REFERENCES rule_version(id) ON DELETE SET NULL,
            patient_uhid VARCHAR(32) REFERENCES patient(uhid),
            consultation_id UUID REFERENCES consultation(id),
            session_id UUID REFERENCES session(id),
            contraindication_type VARCHAR(32) NOT NULL DEFAULT 'RELATIVE', -- ABSOLUTE, RELATIVE
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            second_approver_id VARCHAR(64) REFERENCES app_user(user_id),
            override_reason TEXT NOT NULL,
            overridden_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

        CREATE OR REPLACE VIEW rule_override_summary AS
        SELECT 
            rule_code,
            date_trunc('month', overridden_at) AS override_month,
            contraindication_type,
            COUNT(*) AS total_overrides,
            COUNT(DISTINCT doctor_id) AS distinct_doctors
        FROM rule_override_log
        WHERE voided_at IS NULL
        GROUP BY rule_code, date_trunc('month', overridden_at), contraindication_type;
    """)

    # ==========================================================================
    # 11. Seed Phase 4 Permissions (Section 3)
    # ==========================================================================
    op.execute("""
        INSERT INTO permission (code, description, created_by, created_device, updated_by)
        VALUES
            ('exam:record', 'Record structured Ayurvedic examination answers', 'system', 'migration', 'system'),
            ('shuddhi:assess', 'Assess and grade Panchakarma shuddhi', 'system', 'migration', 'system'),
            ('adverse:review', 'Review adverse floor events', 'system', 'migration', 'system'),
            ('adverse:close', 'Close reviewed adverse floor events', 'system', 'migration', 'system'),
            ('adverse:clear_continue', 'Clear next sessions after adverse event', 'system', 'migration', 'system'),
            ('score:record', 'Record baseline outcome scores', 'system', 'migration', 'system'),
            ('review:consult', 'Conduct short course review consultation', 'system', 'migration', 'system'),
            ('rule:test', 'Execute clinical rule tests and test bench', 'system', 'migration', 'system'),
            ('rule:approve', 'Approve clinical rule versions', 'system', 'migration', 'system'),
            ('form:approve', 'Approve form definitions and scales', 'system', 'migration', 'system'),
            ('progress:view', 'View comprehensive patient course progress summary', 'system', 'migration', 'system'),
            ('procedure:record_vega', 'Record vega quantities and counts on floor', 'system', 'migration', 'system'),
            ('procedure:record_basti', 'Record basti given and evacuation times', 'system', 'migration', 'system'),
            ('procedure:record_postvitals', 'Record post-procedure vitals and quick notes', 'system', 'migration', 'system'),
            ('adverse:view', 'View adverse events on floor', 'system', 'migration', 'system'),
            ('visit:course_review', 'Check in patient for course review visit', 'system', 'migration', 'system'),
            ('form:import', 'Import versioned form and scale definitions', 'system', 'migration', 'system'),
            ('rule:import', 'Import clinical rule versions with test cases', 'system', 'migration', 'system'),
            ('scale:import', 'Import clinical outcome scale definitions', 'system', 'migration', 'system'),
            ('mapping:manage', 'Manage diagnosis to scale mappings', 'system', 'migration', 'system'),
            ('report:adverse_counts', 'View aggregate adverse event counts without PII', 'system', 'migration', 'system')
        ON CONFLICT (code) DO NOTHING;

        -- Role permissions
        -- DOCTOR
        INSERT INTO role_permission (role_id, permission_code, created_by, created_device, updated_by)
        VALUES
            ('DOCTOR', 'exam:record', 'system', 'migration', 'system'),
            ('DOCTOR', 'shuddhi:assess', 'system', 'migration', 'system'),
            ('DOCTOR', 'adverse:review', 'system', 'migration', 'system'),
            ('DOCTOR', 'adverse:close', 'system', 'migration', 'system'),
            ('DOCTOR', 'adverse:clear_continue', 'system', 'migration', 'system'),
            ('DOCTOR', 'score:record', 'system', 'migration', 'system'),
            ('DOCTOR', 'review:consult', 'system', 'migration', 'system'),
            ('DOCTOR', 'rule:test', 'system', 'migration', 'system'),
            ('DOCTOR', 'rule:approve', 'system', 'migration', 'system'),
            ('DOCTOR', 'form:approve', 'system', 'migration', 'system'),
            ('DOCTOR', 'progress:view', 'system', 'migration', 'system')
        ON CONFLICT (role_id, permission_code) DO NOTHING;

        -- SUPERVISOR
        INSERT INTO role_permission (role_id, permission_code, created_by, created_device, updated_by)
        VALUES
            ('SUPERVISOR', 'procedure:record_vega', 'system', 'migration', 'system'),
            ('SUPERVISOR', 'procedure:record_basti', 'system', 'migration', 'system'),
            ('SUPERVISOR', 'procedure:record_postvitals', 'system', 'migration', 'system'),
            ('SUPERVISOR', 'adverse:view', 'system', 'migration', 'system')
        ON CONFLICT (role_id, permission_code) DO NOTHING;

        -- RECEPTION
        INSERT INTO role_permission (role_id, permission_code, created_by, created_device, updated_by)
        VALUES
            ('RECEPTION', 'visit:course_review', 'system', 'migration', 'system')
        ON CONFLICT (role_id, permission_code) DO NOTHING;

        -- ADMIN
        INSERT INTO role_permission (role_id, permission_code, created_by, created_device, updated_by)
        VALUES
            ('ADMIN', 'form:import', 'system', 'migration', 'system'),
            ('ADMIN', 'rule:import', 'system', 'migration', 'system'),
            ('ADMIN', 'scale:import', 'system', 'migration', 'system'),
            ('ADMIN', 'mapping:manage', 'system', 'migration', 'system'),
            ('ADMIN', 'report:adverse_counts', 'system', 'migration', 'system')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
    """)

    # ==========================================================================
    # 12. Seed Phase 4 Settings
    # ==========================================================================
    op.execute("""
        INSERT INTO setting (key, value, default_value, status, description, created_by, created_device, updated_by)
        VALUES
            ('vega_min_ml', '1', '1', 'ASSUMED', 'Minimum allowable millilitres per vega entry', 'system', 'migration', 'system'),
            ('vega_max_ml', '3000', '3000', 'ASSUMED', 'Maximum allowable millilitres per vega entry', 'system', 'migration', 'system'),
            ('basti_max_retention_minutes', '1440', '1440', 'ASSUMED', 'Maximum allowable basti retention time in minutes (24h)', 'system', 'migration', 'system'),
            ('adverse_clearance_severities', '["MODERATE", "SEVERE"]', '["MODERATE", "SEVERE"]', 'ASSUMED', 'Adverse event severities requiring doctor clearance before subsequent sessions', 'system', 'migration', 'system'),
            ('adverse_unreviewed_hours_threshold', '24', '24', 'ASSUMED', 'Hours after which unreviewed adverse events appear on closeout and doctor dashboard', 'system', 'migration', 'system'),
            ('rule_approval_min_approvers', '1', '1', 'ASSUMED', 'Minimum number of approval group signatures required to approve a rule or form', 'system', 'migration', 'system')
        ON CONFLICT (key) DO NOTHING;
    """)

    # ==========================================================================
    # 13. Grants to ayursutra_app
    # ==========================================================================
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ayursutra_app;
        REVOKE UPDATE, DELETE ON event_log FROM ayursutra_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ayursutra_app;
        GRANT SELECT ON rule_override_summary TO ayursutra_app;
    """)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS rule_override_summary CASCADE;")
    op.execute("DROP TABLE IF EXISTS rule_override_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS rule_test_run CASCADE;")
    op.execute("DROP TABLE IF EXISTS rule_test_case CASCADE;")
    op.execute("DROP TABLE IF EXISTS complaint_change CASCADE;")
    op.execute("DROP TABLE IF EXISTS review_consult CASCADE;")
    op.execute("DROP TABLE IF EXISTS outcome_score CASCADE;")
    op.execute("DROP TABLE IF EXISTS scale_mapping CASCADE;")
    op.execute("DROP TABLE IF EXISTS scale_definition CASCADE;")
    op.execute("DROP TABLE IF EXISTS adverse_clearance CASCADE;")
    op.execute("DROP TABLE IF EXISTS adverse_second_review CASCADE;")
    op.execute("DROP TABLE IF EXISTS adverse_review CASCADE;")
    op.execute("DROP TABLE IF EXISTS shuddhi_assessment CASCADE;")
    op.execute("DROP TABLE IF EXISTS shuddhi_criteria CASCADE;")
    op.execute("DROP TABLE IF EXISTS post_procedure_vitals CASCADE;")
    op.execute("DROP TABLE IF EXISTS basti_entry CASCADE;")
    op.execute("DROP TABLE IF EXISTS vega_entry CASCADE;")
    op.execute("DROP TABLE IF EXISTS procedure_form_binding CASCADE;")
    op.execute("DROP TABLE IF EXISTS exam_record CASCADE;")
    op.execute("DROP TABLE IF EXISTS form_answer CASCADE;")
    op.execute("DROP TABLE IF EXISTS form_import_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS form_version_status CASCADE;")
