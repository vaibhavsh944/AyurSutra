"""Phase 5 Hospital Operations Schema, Roles (DIETICIAN, NURSE), IPD Wards/Beds, Diet & Samsarjana, Discharge & Follow-Up.

Revision ID: 0034_phase5_hospital_ops
Revises: 0033_phase2_panchakarma
Create Date: 2026-12-03 12:30:00.000000
"""

from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op
from backend.app.core.security import hash_pin

revision: str = "0034_phase5_hospital_ops"
down_revision: Union[str, None] = "0033_phase2_panchakarma"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Roles & Permissions + Staff Users (DIETICIAN, NURSE)
    op.execute("""
        INSERT INTO role (role_id, name, description, created_by, created_device, updated_by) VALUES
            ('DIETICIAN', 'Ayurvedic Dietician', 'Ayurvedic Dietician managing Pathya diet and Samsarjana Krama schedules', 'system', 'migration_0034', 'system'),
            ('NURSE', 'Ward Nurse', 'Inpatient Ward Nurse managing vitals, MAR, and ward care tasks', 'system', 'migration_0034', 'system')
        ON CONFLICT (role_id) DO NOTHING;

        INSERT INTO permission (code, description) VALUES
            ('diet:view', 'View therapeutic diet plans and Samsarjana Krama schedules'),
            ('diet:manage', 'Create and modify Pathya diet plans and Samsarjana Krama'),
            ('shuddhi:view', 'View Shuddhi assessments and grades'),
            ('nurse:view', 'Access Nursing workstation and ward tasks'),
            ('nurse:mar', 'Record Medication Administration Record (MAR) entries'),
            ('nurse:tasks', 'Create and complete inpatient nursing tasks'),
            ('ipd:view', 'View wards, beds, and IPD admissions'),
            ('ipd:admit', 'Admit patients to IPD beds'),
            ('ipd:manage', 'Manage bed transitions and inpatient records'),
            ('ipd:discharge', 'Create and finalize IPD discharge summaries'),
            ('followup:view', 'View patient follow-up recommendations'),
            ('followup:manage', 'Manage and book patient follow-up appointments')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO role_permission (role_id, permission_code) VALUES
            ('ADMIN', 'adverse:view'),
            ('ADMIN', 'ipd:view'),
            ('ADMIN', 'ipd:manage'),
            ('ADMIN', 'diet:view'),
            ('ADMIN', 'followup:view'),
            ('ADMIN', 'nurse:view'),
            ('DOCTOR', 'diet:view'),
            ('DOCTOR', 'diet:manage'),
            ('DOCTOR', 'shuddhi:view'),
            ('DOCTOR', 'shuddhi:assess'),
            ('DOCTOR', 'ipd:view'),
            ('DOCTOR', 'ipd:admit'),
            ('DOCTOR', 'ipd:manage'),
            ('DOCTOR', 'ipd:discharge'),
            ('DOCTOR', 'followup:view'),
            ('DOCTOR', 'followup:manage'),
            ('DOCTOR', 'adverse:view'),
            ('DOCTOR', 'adverse:review'),
            ('DOCTOR', 'adverse:clear_continue'),
            ('DOCTOR', 'nurse:view'),
            ('DIETICIAN', 'auth:session'),
            ('DIETICIAN', 'reference:view'),
            ('DIETICIAN', 'live:subscribe'),
            ('DIETICIAN', 'diet:view'),
            ('DIETICIAN', 'diet:manage'),
            ('DIETICIAN', 'shuddhi:view'),
            ('DIETICIAN', 'patient:search'),
            ('DIETICIAN', 'clinical:view'),
            ('DIETICIAN', 'ipd:view'),
            ('DIETICIAN', 'followup:view'),
            ('NURSE', 'auth:session'),
            ('NURSE', 'reference:view'),
            ('NURSE', 'live:subscribe'),
            ('NURSE', 'nurse:view'),
            ('NURSE', 'nurse:mar'),
            ('NURSE', 'nurse:tasks'),
            ('NURSE', 'ipd:view'),
            ('NURSE', 'ipd:manage'),
            ('NURSE', 'vitals:record'),
            ('NURSE', 'patient:search'),
            ('NURSE', 'clinical:view'),
            ('NURSE', 'diet:view'),
            ('RECEPTION', 'followup:view'),
            ('RECEPTION', 'followup:manage'),
            ('RECEPTION', 'ipd:view')
        ON CONFLICT DO NOTHING;

        -- Default configurable setting for IPD discharge billing clearance
        INSERT INTO setting (key, value, default_value, created_by, created_device, updated_by)
        VALUES ('ipd.require_billing_clearance', '{"enabled": false}', '{"enabled": false}', 'system', 'migration_0034', 'system')
        ON CONFLICT (key) DO NOTHING;
    """)

    op.execute(
        sa.text("""
            INSERT INTO app_user (
                id, user_id, name, role_id, language, active, pin_hash,
                failed_count, must_change_pin, created_by, created_device, updated_by
            )
            VALUES
                (gen_random_uuid(), 'dietician_01', 'Dr. Kavita Rao (Dietician)', 'DIETICIAN', 'en', true,
                 :default_pin_hash, 0, false, 'system', 'migration_0034', 'system'),
                (gen_random_uuid(), 'nurse_01', 'Sister Meenakshi (Ward Nurse)', 'NURSE', 'en', true,
                 :default_pin_hash, 0, false, 'system', 'migration_0034', 'system')
            ON CONFLICT (user_id) DO NOTHING;
        """).bindparams(default_pin_hash=hash_pin("Test@123"))
    )

    # 2. Wards & Beds + IPD Admissions (with DB double-occupancy exclusion indexes)
    op.execute("""
        CREATE TABLE IF NOT EXISTS ward (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(32) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            gender_restriction VARCHAR(16) NOT NULL DEFAULT 'ANY',
            floor VARCHAR(32),
            status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS bed (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            bed_code VARCHAR(32) UNIQUE NOT NULL,
            ward_id UUID NOT NULL REFERENCES ward(id) ON DELETE CASCADE,
            bed_number VARCHAR(32) NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS ipd_admission (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            admission_id VARCHAR(32) UNIQUE NOT NULL,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            bed_id UUID NOT NULL REFERENCES bed(id) ON DELETE RESTRICT,
            attending_doctor_id VARCHAR(64) REFERENCES app_user(user_id),
            department_code VARCHAR(32) NOT NULL DEFAULT 'PANCHAKARMA',
            admission_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            reason TEXT NOT NULL,
            clinical_notes TEXT,
            status VARCHAR(32) NOT NULL DEFAULT 'ADMITTED',
            discharged_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        -- Prevent double occupancy of any bed and duplicate active admission for a patient at DB level
        CREATE UNIQUE INDEX IF NOT EXISTS uq_ipd_active_bed
            ON ipd_admission(bed_id)
            WHERE status IN ('ADMITTED', 'DISCHARGE_PENDING') AND voided_at IS NULL;

        CREATE UNIQUE INDEX IF NOT EXISTS uq_ipd_active_patient
            ON ipd_admission(patient_uhid)
            WHERE status IN ('ADMITTED', 'DISCHARGE_PENDING') AND voided_at IS NULL;
    """)

    # 3. Nursing Observations, Medication Administration Log (MAR), Nursing Tasks
    op.execute("""
        CREATE TABLE IF NOT EXISTS nurse_observation (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            admission_id UUID NOT NULL REFERENCES ipd_admission(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            nurse_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            systolic_bp INTEGER,
            diastolic_bp INTEGER,
            pulse_bpm INTEGER,
            temperature_c NUMERIC(5,2),
            spo2_percent INTEGER,
            respiratory_rate INTEGER,
            intake_ml INTEGER,
            output_ml INTEGER,
            shift_notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS medication_admin_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            admission_id UUID NOT NULL REFERENCES ipd_admission(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            medicine_name VARCHAR(160) NOT NULL,
            dose VARCHAR(64) NOT NULL,
            route VARCHAR(32) NOT NULL DEFAULT 'ORAL',
            scheduled_time VARCHAR(64),
            administered_at TIMESTAMPTZ,
            administered_by VARCHAR(64) REFERENCES app_user(user_id),
            status VARCHAR(32) NOT NULL DEFAULT 'SCHEDULED',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS nursing_task (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            admission_id UUID NOT NULL REFERENCES ipd_admission(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            task_title VARCHAR(160) NOT NULL,
            task_type VARCHAR(64) NOT NULL DEFAULT 'GENERAL_CARE',
            due_at TIMESTAMPTZ,
            status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
            completed_at TIMESTAMPTZ,
            completed_by VARCHAR(64),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
    """)

    # 4. Diet Plans & Samsarjana Krama + Discharge Summary + Follow-Up Tracker
    op.execute("""
        CREATE TABLE IF NOT EXISTS diet_plan (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            plan_id VARCHAR(32) UNIQUE NOT NULL,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            admission_id UUID REFERENCES ipd_admission(id) ON DELETE SET NULL,
            shuddhi_assessment_id UUID REFERENCES shuddhi_assessment(id) ON DELETE SET NULL,
            plan_type VARCHAR(32) NOT NULL DEFAULT 'SAMSARJANA_KRAMA',
            shuddhi_grade VARCHAR(32),
            duration_days INTEGER NOT NULL DEFAULT 5,
            annakala_count INTEGER NOT NULL DEFAULT 2,
            start_date DATE NOT NULL DEFAULT CURRENT_DATE,
            meals_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            restrictions TEXT,
            notes TEXT,
            prescribed_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_diet_plan_uhid ON diet_plan(patient_uhid);

        CREATE TABLE IF NOT EXISTS discharge_summary (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            discharge_id VARCHAR(32) UNIQUE NOT NULL,
            admission_id UUID UNIQUE NOT NULL REFERENCES ipd_admission(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            finalized_at TIMESTAMPTZ,
            diagnosis_summary TEXT NOT NULL,
            treatment_given TEXT NOT NULL,
            panchakarma_summary TEXT,
            discharge_medications JSONB NOT NULL DEFAULT '[]'::jsonb,
            diet_advice TEXT,
            followup_date DATE,
            followup_instructions TEXT,
            billing_clearance_status VARCHAR(32) NOT NULL DEFAULT 'CLEARED',
            billing_cleared_by VARCHAR(64),
            nursing_clearance BOOLEAN NOT NULL DEFAULT true,
            status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );

        CREATE TABLE IF NOT EXISTS followup_plan (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            followup_id VARCHAR(32) UNIQUE NOT NULL,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            consultation_id UUID REFERENCES consultation(id) ON DELETE SET NULL,
            admission_id UUID REFERENCES ipd_admission(id) ON DELETE SET NULL,
            recommended_date DATE NOT NULL,
            department_code VARCHAR(32) NOT NULL DEFAULT 'KAYACHIKITSA',
            doctor_id VARCHAR(64) REFERENCES app_user(user_id),
            notes TEXT,
            status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
            linked_visit_id VARCHAR(32),
            reminder_sent_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0034',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_followup_plan_date ON followup_plan(recommended_date, status);
    """)

    # 5. Seed Hospital Wards & Beds
    op.execute("""
        INSERT INTO ward (code, name, gender_restriction, floor, status) VALUES
            ('WARD-PK-M', 'Panchakarma Male Ward', 'MALE', '1st Floor', 'ACTIVE'),
            ('WARD-PK-F', 'Panchakarma Female Ward', 'FEMALE', '1st Floor', 'ACTIVE'),
            ('WARD-VIP', 'Special Panchakarma Suites', 'ANY', '2nd Floor', 'ACTIVE')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-M101', id, 'M-101', 'AVAILABLE' FROM ward WHERE code = 'WARD-PK-M'
        ON CONFLICT (bed_code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-M102', id, 'M-102', 'AVAILABLE' FROM ward WHERE code = 'WARD-PK-M'
        ON CONFLICT (bed_code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-F201', id, 'F-201', 'AVAILABLE' FROM ward WHERE code = 'WARD-PK-F'
        ON CONFLICT (bed_code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-F202', id, 'F-202', 'AVAILABLE' FROM ward WHERE code = 'WARD-PK-F'
        ON CONFLICT (bed_code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-S301', id, 'S-301', 'AVAILABLE' FROM ward WHERE code = 'WARD-VIP'
        ON CONFLICT (bed_code) DO NOTHING;

        INSERT INTO bed (bed_code, ward_id, bed_number, status)
        SELECT 'BED-S302', id, 'S-302', 'AVAILABLE' FROM ward WHERE code = 'WARD-VIP'
        ON CONFLICT (bed_code) DO NOTHING;

        GRANT SELECT, INSERT, UPDATE, DELETE ON
            ward, bed, ipd_admission, nurse_observation, medication_admin_log,
            nursing_task, diet_plan, discharge_summary, followup_plan
        TO ayursutra_app;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE IF EXISTS followup_plan CASCADE;
        DROP TABLE IF EXISTS discharge_summary CASCADE;
        DROP TABLE IF EXISTS diet_plan CASCADE;
        DROP TABLE IF EXISTS nursing_task CASCADE;
        DROP TABLE IF EXISTS medication_admin_log CASCADE;
        DROP TABLE IF EXISTS nurse_observation CASCADE;
        DROP TABLE IF EXISTS ipd_admission CASCADE;
        DROP TABLE IF EXISTS bed CASCADE;
        DROP TABLE IF EXISTS ward CASCADE;
    """)
