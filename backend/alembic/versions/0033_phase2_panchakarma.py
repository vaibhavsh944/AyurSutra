"""Phase 2 Complete Panchakarma Workflow Schema, Procedures, Rooms, Availability & Reschedule.

Adds / fixes:
- Procedure master expansion (KATI_BASTI, JANU_BASTI, NASYA, PATRA_PINDA_SVEDA, SARVANGA_ABHYANGA, SVEDANA) + time windows
- resource columns for room capabilities, operating hours, cleaning buffer, equipment_tags + ROOM-STEAM-01
- room_maintenance table (maintenance window blocking)
- therapist_profile columns (max_sessions_per_day, is_on_leave, leave_until) + fix therapist_01 link
- plan columns (frequency, start_date, end_date, contraindications_notes)
- course columns (doctor_id, department_code, priority, frequency, preferred_start_date, preferred_window, supervisor_notes, clarification_notes, approved_by, approved_at, patient_acknowledged, acknowledged_at)
- session columns (patient_acknowledged, acknowledged_at)
- patient_availability table
- reschedule_request table
- Complete THERAPIST & SUPERVISOR & DOCTOR Panchakarma permissions

Revision ID: 0033_phase2_panchakarma
Revises: 0032_phase1_opd_stabilization
Create Date: 2026-12-02 22:22:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0033_phase2_panchakarma"
down_revision: Union[str, None] = "0032_phase1_opd_stabilization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Ensure all existing + new procedures have valid room_type, time windows, durations
    op.execute("""
        UPDATE procedure
        SET allowed_time_window_start = COALESCE(allowed_time_window_start, TIME '08:00:00'),
            allowed_time_window_end = COALESCE(allowed_time_window_end, TIME '16:30:00'),
            standard_duration_minutes = COALESCE(standard_duration_minutes, 45)
        WHERE allowed_time_window_start IS NULL
           OR allowed_time_window_end IS NULL
           OR standard_duration_minutes IS NULL;

        INSERT INTO procedure (
            code, name_en, name_kn, name_hi, name_mr,
            room_type_needed, allowed_time_window_start, allowed_time_window_end,
            standard_duration_minutes, rest_days_between, qualified_therapist_group,
            equipment_needed, is_fitness_checked, is_active, is_demo,
            created_at, created_by, created_device, updated_at, updated_by, version
        ) VALUES
        (
            'KATI_BASTI', 'Kati Basti (Lumbar Oil Pooling)', 'ಕಟಿ ಬಸ್ತಿ', 'कटि बस्ति', 'कटि बस्ती',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            NULL, false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ),
        (
            'JANU_BASTI', 'Janu Basti (Knee Oil Pooling)', 'ಜಾನು ಬಸ್ತಿ', 'जानु बस्ति', 'जानु बस्ती',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            NULL, false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ),
        (
            'NASYA', 'Nasya Karma (Nasal Instillation)', 'ನಸ್ಯ ಕರ್ಮ', 'नस्य कर्म', 'नस्य कर्म',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '13:00:00', 30, 0, 'ANY',
            NULL, false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ),
        (
            'PATRA_PINDA_SVEDA', 'Patra Pinda Sveda (Herbal Bolus Fomentation)', 'ಪತ್ರ ಪಿಂಡ ಸ್ವೇದ', 'पत्र पिंड स्वेद', 'पत्र पिंड स्वेद',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            NULL, false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ),
        (
            'SARVANGA_ABHYANGA', 'Sarvanga Abhyanga & Nadi Sveda', 'ಸರ್ವಾಂಗ ಅಭ್ಯಂಗ', 'सर्वांग अभ्यंग', 'सर्वांग अभ्यंग',
            'GENERAL_THERAPY', TIME '08:00:00', TIME '16:30:00', 45, 0, 'ANY',
            'EQ-SWED-01', false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ),
        (
            'SVEDANA', 'Bashpa / Nadi Svedana (Herbal Steam)', 'ಸ್ವೇದನ', 'स्वेदन', 'स्वेदन',
            'STEAM_ROOM', TIME '08:00:00', TIME '16:30:00', 30, 0, 'ANY',
            'EQ-SWED-01', false, true, false,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        )
        ON CONFLICT (code) DO UPDATE SET
            is_active = true,
            allowed_time_window_start = COALESCE(procedure.allowed_time_window_start, EXCLUDED.allowed_time_window_start),
            allowed_time_window_end = COALESCE(procedure.allowed_time_window_end, EXCLUDED.allowed_time_window_end),
            standard_duration_minutes = COALESCE(procedure.standard_duration_minutes, EXCLUDED.standard_duration_minutes);
    """)

    # 2. Resource room config columns + STEAM_ROOM resource + room_maintenance table
    op.execute("""
        ALTER TABLE resource
            ADD COLUMN IF NOT EXISTS supported_procedures JSONB NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN IF NOT EXISTS open_time TIME NOT NULL DEFAULT TIME '08:00:00',
            ADD COLUMN IF NOT EXISTS close_time TIME NOT NULL DEFAULT TIME '17:00:00',
            ADD COLUMN IF NOT EXISTS cleaning_buffer_minutes INTEGER NOT NULL DEFAULT 15,
            ADD COLUMN IF NOT EXISTS equipment_tags JSONB NOT NULL DEFAULT '[]'::jsonb;

        INSERT INTO resource (
            id, code, name, type, room_type, floor, is_attached_to_room,
            status, washroom_type, is_demo, supported_procedures, open_time, close_time,
            cleaning_buffer_minutes, equipment_tags,
            created_at, created_by, created_device, updated_at, updated_by, version
        ) VALUES (
            gen_random_uuid(), 'ROOM-STEAM-01', 'Svedana Steam Chamber 1', 'ROOM', 'STEAM_ROOM', 'GROUND', false,
            'AVAILABLE', 'SHARED_POOL', false, '["SVEDANA", "SARVANGA_ABHYANGA", "PATRA_PINDA_SVEDA"]'::jsonb,
            TIME '08:00:00', TIME '17:00:00', 15, '["EQ-SWED-01"]'::jsonb,
            NOW(), 'system', 'migration_0033', NOW(), 'system', 1
        ) ON CONFLICT (code) DO NOTHING;

        UPDATE resource SET
            supported_procedures = '["ABHYANGA", "BASTI", "KATI_BASTI", "JANU_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA"]'::jsonb,
            equipment_tags = '["EQ-SWED-01"]'::jsonb
        WHERE code = 'ROOM-PANCH-01' AND (supported_procedures IS NULL OR supported_procedures = '[]'::jsonb);

        UPDATE resource SET
            supported_procedures = '["SHIRODHARA", "ABHYANGA", "NASYA"]'::jsonb,
            equipment_tags = '["EQ-SHIRO-01"]'::jsonb
        WHERE code = 'ROOM-SHIRO-01' AND (supported_procedures IS NULL OR supported_procedures = '[]'::jsonb);

        UPDATE resource SET
            supported_procedures = '["VAMANA", "VIRECHANA", "BASTI"]'::jsonb
        WHERE code = 'ROOM-SHODH-01' AND (supported_procedures IS NULL OR supported_procedures = '[]'::jsonb);

        CREATE TABLE IF NOT EXISTS room_maintenance (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            room_id UUID NOT NULL REFERENCES resource(id) ON DELETE CASCADE,
            start_at TIMESTAMPTZ NOT NULL,
            end_at TIMESTAMPTZ NOT NULL,
            reason TEXT NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'SCHEDULED',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0033',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_room_maintenance_room ON room_maintenance(room_id, start_at, end_at);
    """)

    # 3. Therapist profile enhancements + fix therapist_01 link
    op.execute("""
        ALTER TABLE therapist_profile
            ADD COLUMN IF NOT EXISTS max_sessions_per_day INTEGER NOT NULL DEFAULT 4,
            ADD COLUMN IF NOT EXISTS is_on_leave BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS leave_until DATE;

        UPDATE therapist_profile tp
        SET user_id = 'therapist_01',
            qualifications = '["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "SVEDANA"]'::jsonb
        FROM resource r
        WHERE tp.resource_id = r.id
          AND r.code = 'THER-01'
          AND tp.user_id IS NULL;

        UPDATE therapist_profile
        SET qualifications = '["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "SVEDANA"]'::jsonb
        WHERE user_id IN ('therapist_01', 'therapist_1') OR qualifications IS NULL;
    """)

    # 4. Plan, Course, and Session workflow metadata
    op.execute("""
        ALTER TABLE plan
            ADD COLUMN IF NOT EXISTS frequency VARCHAR(32) NOT NULL DEFAULT 'DAILY',
            ADD COLUMN IF NOT EXISTS start_date DATE,
            ADD COLUMN IF NOT EXISTS end_date DATE,
            ADD COLUMN IF NOT EXISTS contraindications_notes TEXT;

        ALTER TABLE course
            ADD COLUMN IF NOT EXISTS doctor_id VARCHAR(64),
            ADD COLUMN IF NOT EXISTS department_code VARCHAR(64),
            ADD COLUMN IF NOT EXISTS priority VARCHAR(32) NOT NULL DEFAULT 'ROUTINE',
            ADD COLUMN IF NOT EXISTS frequency VARCHAR(32) NOT NULL DEFAULT 'DAILY',
            ADD COLUMN IF NOT EXISTS preferred_start_date DATE,
            ADD COLUMN IF NOT EXISTS preferred_window VARCHAR(32) NOT NULL DEFAULT 'MORNING',
            ADD COLUMN IF NOT EXISTS supervisor_notes TEXT,
            ADD COLUMN IF NOT EXISTS clarification_notes TEXT,
            ADD COLUMN IF NOT EXISTS approved_by VARCHAR(64),
            ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS patient_acknowledged BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS acknowledged_at TIMESTAMPTZ;

        ALTER TABLE course DROP CONSTRAINT IF EXISTS chk_course_status;
        ALTER TABLE course ADD CONSTRAINT chk_course_status CHECK (
            status IN ('PROPOSED', 'PARTIAL', 'CLARIFICATION_REQUESTED', 'SCHEDULED', 'IN_PROGRESS', 'HOLD', 'COMPLETED', 'CANCELLED')
        );

        ALTER TABLE session
            ADD COLUMN IF NOT EXISTS patient_acknowledged BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS acknowledged_at TIMESTAMPTZ;
    """)

    # 5. Patient Availability & Reschedule Requests
    op.execute("""
        CREATE TABLE IF NOT EXISTS patient_availability (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            course_id UUID REFERENCES course(id) ON DELETE CASCADE,
            available_days JSONB NOT NULL DEFAULT '["MON","TUE","WED","THU","FRI","SAT"]'::jsonb,
            preferred_start_time TIME NOT NULL DEFAULT TIME '08:00:00',
            preferred_end_time TIME NOT NULL DEFAULT TIME '16:30:00',
            blocked_dates JSONB NOT NULL DEFAULT '[]'::jsonb,
            notes TEXT,
            submitted_via VARCHAR(32) NOT NULL DEFAULT 'STAFF',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0033',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_patient_availability_uhid ON patient_availability(patient_uhid);

        CREATE TABLE IF NOT EXISTS reschedule_request (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            request_id VARCHAR(64) UNIQUE NOT NULL,
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            course_id UUID NOT NULL REFERENCES course(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(64) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            requested_by VARCHAR(64) NOT NULL,
            requested_via VARCHAR(32) NOT NULL DEFAULT 'PATIENT_PORTAL',
            preferred_date DATE,
            preferred_window VARCHAR(64),
            reason TEXT NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
            reviewed_by VARCHAR(64),
            reviewed_at TIMESTAMPTZ,
            review_notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'migration_0033',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_reschedule_request_status ON reschedule_request(status, patient_uhid);
    """)

    # 6. Missing permissions & grants
    op.execute("""
        INSERT INTO permission (code, description) VALUES
            ('reschedule:review', 'Approve or reject Panchakarma session reschedule requests'),
            ('room:manage', 'Configure Panchakarma therapy rooms and maintenance windows'),
            ('availability:manage', 'Record or update patient Panchakarma availability constraints'),
            ('course:approve', 'Approve, clarify, cancel, or schedule Panchakarma courses'),
            ('course:view', 'View Panchakarma course progress and sitting status'),
            ('adverse:record', 'Report Ayush Suraksha adverse events')
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO role_permission (role_id, permission_code) VALUES
            ('THERAPIST', 'schedule:view'),
            ('THERAPIST', 'session:set_state'),
            ('THERAPIST', 'precheck:record'),
            ('THERAPIST', 'procedure:record_vega'),
            ('THERAPIST', 'procedure:record_basti'),
            ('THERAPIST', 'procedure:record_postvitals'),
            ('THERAPIST', 'adverse:view'),
            ('THERAPIST', 'adverse:record'),
            ('THERAPIST', 'vitals:record'),
            ('THERAPIST', 'patient:search'),
            ('THERAPIST', 'cleaning:set'),
            ('SUPERVISOR', 'inform:view'),
            ('SUPERVISOR', 'inform:record'),
            ('SUPERVISOR', 'reschedule:review'),
            ('SUPERVISOR', 'room:manage'),
            ('SUPERVISOR', 'availability:manage'),
            ('SUPERVISOR', 'course:approve'),
            ('SUPERVISOR', 'course:view'),
            ('DOCTOR', 'schedule:view'),
            ('DOCTOR', 'course:view'),
            ('DOCTOR', 'availability:manage')
        ON CONFLICT DO NOTHING;

        GRANT SELECT, INSERT, UPDATE, DELETE ON room_maintenance, patient_availability, reschedule_request TO ayursutra_app;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE IF EXISTS reschedule_request;
        DROP TABLE IF EXISTS patient_availability;
        DROP TABLE IF EXISTS room_maintenance;
    """)
