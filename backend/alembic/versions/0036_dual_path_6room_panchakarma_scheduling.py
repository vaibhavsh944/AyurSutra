"""Dual-Path 6-Room High-Capacity Panchakarma Scheduling, Timings, Overrun & Progress Tracking.

Adds:
- procedure: default_bath_minutes, allow_direct_booking; normalizes 30m base duration & cleans TEST_BAD rows
- plan: custom_duration_minutes, preferred_slot_time, preferred_room_id, preferred_therapist_id
- course: booking_source, custom_duration_minutes, custom_bath_minutes, latest_progress_note, next_step_summary
- session: planned_duration_minutes, planned_bath_minutes, planned_cleaning_minutes, actual_bath_minutes,
           bath_extended_minutes, progress_rating, therapist_progress_notes, patient_next_step
- patient_notification: persistent progress, next-step & schedule change notifications
- Canonical 6 Panchakarma rooms (PK-01..PK-06) with 10m fixed cleaning & 6 qualified therapists (10/day cap)
- Configurable hospital open/break/close timings & base 30m/10m cleaning settings

Revision ID: 0036_dual_path_6room_pk
Revises: 0035_google_auth_panchakarma
Create Date: 2026-12-14 00:10:00.000000
"""

from typing import Sequence, Union
from alembic import op

revision: str = "0036_dual_path_6room_pk"
down_revision: Union[str, None] = "0035_google_auth_panchakarma"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        -- 1. Procedure extensions & normalization (30m default therapy + direct booking guard)
        ALTER TABLE procedure
            ADD COLUMN IF NOT EXISTS default_bath_minutes INTEGER NOT NULL DEFAULT 10,
            ADD COLUMN IF NOT EXISTS allow_direct_booking BOOLEAN NOT NULL DEFAULT true;

        UPDATE procedure
        SET allow_direct_booking = false
        WHERE code IN ('VAMANA', 'VIRECHANA', 'BASTI', 'RAKTAMOKSHANA');

        UPDATE procedure
        SET allow_direct_booking = true
        WHERE code NOT IN ('VAMANA', 'VIRECHANA', 'BASTI', 'RAKTAMOKSHANA')
          AND code NOT LIKE 'TEST_BAD_%';

        UPDATE procedure
        SET default_bath_minutes = 0
        WHERE code IN ('NASYA', 'NETRA_TARPANA', 'SHIRODHARA');

        UPDATE procedure
        SET standard_duration_minutes = 30
        WHERE code NOT LIKE 'TEST_BAD_%'
          AND voided_at IS NULL;

        UPDATE procedure SET room_type_needed = 'SHIRODHARA' WHERE code = 'NETRA_TARPANA';
        UPDATE procedure SET room_type_needed = 'SHODHANA' WHERE code = 'RAKTAMOKSHANA';
        UPDATE procedure SET room_type_needed = 'GENERAL_THERAPY' WHERE code = 'BASTI';

        UPDATE procedure
        SET is_active = false,
            voided_at = NOW(),
            voided_by = 'migration_0036',
            void_reason_code = 'TEST_CLEANUP'
        WHERE code LIKE 'TEST_BAD_%'
          AND voided_at IS NULL;

        -- 2. Plan extensions (Doctor preferred slot & custom duration)
        ALTER TABLE plan
            ADD COLUMN IF NOT EXISTS custom_duration_minutes INTEGER,
            ADD COLUMN IF NOT EXISTS preferred_slot_time TIME,
            ADD COLUMN IF NOT EXISTS preferred_room_id UUID REFERENCES resource(id) ON DELETE SET NULL,
            ADD COLUMN IF NOT EXISTS preferred_therapist_id UUID REFERENCES resource(id) ON DELETE SET NULL;

        -- 3. Course extensions (Dual booking source, custom duration/bath, progress summary)
        ALTER TABLE course
            ADD COLUMN IF NOT EXISTS booking_source VARCHAR(32) NOT NULL DEFAULT 'DOCTOR_ORDER',
            ADD COLUMN IF NOT EXISTS custom_duration_minutes INTEGER,
            ADD COLUMN IF NOT EXISTS custom_bath_minutes INTEGER,
            ADD COLUMN IF NOT EXISTS latest_progress_note TEXT,
            ADD COLUMN IF NOT EXISTS next_step_summary TEXT;

        -- 4. Session extensions (Planned vs extended bath, 10m cleaning snapshot, progress/next step)
        ALTER TABLE session
            ADD COLUMN IF NOT EXISTS planned_duration_minutes INTEGER NOT NULL DEFAULT 30,
            ADD COLUMN IF NOT EXISTS planned_bath_minutes INTEGER NOT NULL DEFAULT 10,
            ADD COLUMN IF NOT EXISTS planned_cleaning_minutes INTEGER NOT NULL DEFAULT 10,
            ADD COLUMN IF NOT EXISTS actual_bath_minutes INTEGER,
            ADD COLUMN IF NOT EXISTS bath_extended_minutes INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS progress_rating VARCHAR(32),
            ADD COLUMN IF NOT EXISTS therapist_progress_notes TEXT,
            ADD COLUMN IF NOT EXISTS patient_next_step TEXT;

        -- 5. Persistent Patient Notification table
        CREATE TABLE IF NOT EXISTS patient_notification (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            course_id UUID REFERENCES course(id) ON DELETE SET NULL,
            session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            kind VARCHAR(32) NOT NULL DEFAULT 'NEXT_STEP',
            title VARCHAR(180) NOT NULL,
            message VARCHAR(1000) NOT NULL,
            action_target VARCHAR(64),
            is_read BOOLEAN NOT NULL DEFAULT false,
            read_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by VARCHAR(64) NOT NULL DEFAULT 'system',
            created_device VARCHAR(64) NOT NULL DEFAULT 'system',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_by VARCHAR(64) NOT NULL DEFAULT 'system',
            version INTEGER NOT NULL DEFAULT 1,
            voided_at TIMESTAMPTZ,
            voided_by VARCHAR(64),
            void_reason_code VARCHAR(64)
        );
        CREATE INDEX IF NOT EXISTS ix_patient_notification_uhid ON patient_notification(uhid);
        CREATE INDEX IF NOT EXISTS ix_patient_notification_unread ON patient_notification(uhid, is_read);

        -- 6. Standardize 6 Canonical Panchakarma Rooms (10m fixed cleaning) & archive test room
        UPDATE resource
        SET status = 'OUT_OF_SERVICE',
            voided_at = NOW(),
            voided_by = 'migration_0036',
            void_reason_code = 'TEST_CLEANUP'
        WHERE code = 'ROOM-TST-6CC02'
          AND voided_at IS NULL;

        UPDATE resource
        SET name = 'PK-01 · Abhyanga & Basti Suite',
            room_type = 'GENERAL_THERAPY',
            washroom_type = 'ATTACHED',
            cleaning_buffer_minutes = 10,
            open_time = TIME '08:00:00',
            close_time = TIME '18:00:00',
            status = 'AVAILABLE',
            supported_procedures = '["ABHYANGA", "BASTI", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "UDVARTANA", "SHIRODHARA"]'::jsonb,
            updated_at = NOW(),
            updated_by = 'migration_0036'
        WHERE code = 'ROOM-PANCH-01';

        UPDATE resource
        SET name = 'PK-02 · Shirodhara & Nasya Suite',
            room_type = 'SHIRODHARA',
            washroom_type = 'SHARED_POOL',
            cleaning_buffer_minutes = 10,
            open_time = TIME '08:00:00',
            close_time = TIME '18:00:00',
            status = 'AVAILABLE',
            supported_procedures = '["SHIRODHARA", "NETRA_TARPANA", "ABHYANGA", "NASYA", "KATI_BASTI", "GREEVA_BASTI", "JANU_BASTI"]'::jsonb,
            updated_at = NOW(),
            updated_by = 'migration_0036'
        WHERE code = 'ROOM-SHIRO-01';

        UPDATE resource
        SET name = 'PK-03 · Shodhana & Detox Suite',
            room_type = 'SHODHANA',
            washroom_type = 'ATTACHED',
            cleaning_buffer_minutes = 10,
            open_time = TIME '08:00:00',
            close_time = TIME '18:00:00',
            status = 'AVAILABLE',
            supported_procedures = '["VAMANA", "VIRECHANA", "BASTI", "RAKTAMOKSHANA", "ABHYANGA", "PATRA_PINDA_SVEDA", "KATI_BASTI"]'::jsonb,
            updated_at = NOW(),
            updated_by = 'migration_0036'
        WHERE code = 'ROOM-SHODH-01';

        UPDATE resource
        SET name = 'PK-04 · Svedana & Swedana Suite',
            room_type = 'STEAM_ROOM',
            washroom_type = 'SHARED_POOL',
            cleaning_buffer_minutes = 10,
            open_time = TIME '08:00:00',
            close_time = TIME '18:00:00',
            status = 'AVAILABLE',
            supported_procedures = '["SVEDANA", "SARVANGA_ABHYANGA", "PATRA_PINDA_SVEDA", "UDVARTANA", "ABHYANGA", "JANU_BASTI"]'::jsonb,
            updated_at = NOW(),
            updated_by = 'migration_0036'
        WHERE code = 'ROOM-STEAM-01';

        INSERT INTO resource (
            id, code, name, type, room_type, floor, is_attached_to_room, status, is_demo,
            washroom_type, supported_procedures, open_time, close_time, cleaning_buffer_minutes,
            created_at, created_by, created_device, updated_at, updated_by, version
        ) VALUES
        (
            gen_random_uuid(), 'ROOM-PANCH-02', 'PK-05 · Abhyanga & Kati Basti Suite', 'ROOM', 'GENERAL_THERAPY',
            'Ground Floor', false, 'AVAILABLE', false, 'ATTACHED',
            '["ABHYANGA", "BASTI", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "UDVARTANA", "SVEDANA"]'::jsonb,
            TIME '08:00:00', TIME '18:00:00', 10,
            NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1
        ),
        (
            gen_random_uuid(), 'ROOM-PANCH-03', 'PK-06 · Panchakarma Express Suite', 'ROOM', 'GENERAL_THERAPY',
            'Ground Floor', false, 'AVAILABLE', false, 'ATTACHED',
            '["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "UDVARTANA", "SVEDANA", "NETRA_TARPANA"]'::jsonb,
            TIME '08:00:00', TIME '18:00:00', 10,
            NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1
        )
        ON CONFLICT (code) DO UPDATE SET
            name = EXCLUDED.name,
            room_type = EXCLUDED.room_type,
            washroom_type = EXCLUDED.washroom_type,
            supported_procedures = EXCLUDED.supported_procedures,
            open_time = EXCLUDED.open_time,
            close_time = EXCLUDED.close_time,
            cleaning_buffer_minutes = 10,
            status = 'AVAILABLE',
            voided_at = NULL;

        -- 7. Clean up test THER_UNQ_* rows & ensure 6 qualified Therapists (10 sessions/day)
        UPDATE resource
        SET status = 'OUT_OF_SERVICE',
            voided_at = NOW(),
            voided_by = 'migration_0036',
            void_reason_code = 'TEST_CLEANUP'
        WHERE type = 'THERAPIST'
          AND code LIKE 'THER_UNQ_%'
          AND voided_at IS NULL;

        INSERT INTO app_user (
            id, user_id, name, role_id, language, active, pin_hash, failed_count, must_change_pin,
            created_at, created_by, created_device, updated_at, updated_by, version
        )
        SELECT
            gen_random_uuid(), v.uid, v.uname, 'THERAPIST', 'en', true,
            (SELECT pin_hash FROM app_user WHERE user_id = 'therapist_01' LIMIT 1),
            0, false, NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1
        FROM (VALUES
            ('therapist_03', 'Anil Kumar (Therapist)'),
            ('therapist_04', 'Deepa Hegde (Therapist)'),
            ('therapist_05', 'Kavya Deshmukh (Therapist)'),
            ('therapist_06', 'Rajesh Kulkarni (Therapist)')
        ) AS v(uid, uname)
        WHERE EXISTS (SELECT 1 FROM app_user WHERE user_id = 'therapist_01')
        ON CONFLICT (user_id) DO NOTHING;

        INSERT INTO resource (
            id, code, name, type, floor, is_attached_to_room, status, is_demo,
            washroom_type, open_time, close_time, cleaning_buffer_minutes,
            created_at, created_by, created_device, updated_at, updated_by, version
        ) VALUES
        (gen_random_uuid(), 'THER-05', 'Kavya Deshmukh (Therapist)', 'THERAPIST', 'Ground Floor', false, 'AVAILABLE', false, 'NONE', TIME '08:00:00', TIME '18:00:00', 10, NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
        (gen_random_uuid(), 'THER-06', 'Rajesh Kulkarni (Therapist)', 'THERAPIST', 'Ground Floor', false, 'AVAILABLE', false, 'NONE', TIME '08:00:00', TIME '18:00:00', 10, NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1)
        ON CONFLICT (code) DO UPDATE SET
            name = EXCLUDED.name,
            status = 'AVAILABLE',
            voided_at = NULL;

        INSERT INTO therapist_profile (
            id, resource_id, user_id, gender, qualifications, shift_start, shift_end,
            max_sessions_per_day, is_on_leave,
            created_at, created_by, created_device, updated_at, updated_by, version
        )
        SELECT
            gen_random_uuid(), r.id,
            CASE r.code
                WHEN 'THER-05' THEN 'therapist_05'
                WHEN 'THER-06' THEN 'therapist_06'
            END,
            CASE r.code
                WHEN 'THER-05' THEN 'FEMALE'
                WHEN 'THER-06' THEN 'MALE'
            END,
            '["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "NASYA", "PATRA_PINDA_SVEDA", "SARVANGA_ABHYANGA", "SVEDANA", "NETRA_TARPANA", "UDVARTANA", "RAKTAMOKSHANA"]'::jsonb,
            TIME '08:00:00', TIME '18:00:00', 10, false,
            NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1
        FROM resource r
        WHERE r.code IN ('THER-05', 'THER-06')
          AND NOT EXISTS (SELECT 1 FROM therapist_profile tp WHERE tp.resource_id = r.id);

        UPDATE therapist_profile tp
        SET max_sessions_per_day = 10,
            shift_start = TIME '08:00:00',
            shift_end = TIME '18:00:00',
            is_on_leave = false,
            user_id = CASE
                WHEN tp.user_id IS NULL AND r.code = 'THER-03' THEN 'therapist_03'
                WHEN tp.user_id IS NULL AND r.code = 'THER-04' THEN 'therapist_04'
                ELSE tp.user_id
            END,
            updated_at = NOW(),
            updated_by = 'migration_0036'
        FROM resource r
        WHERE tp.resource_id = r.id
          AND r.code IN ('THER-01', 'THER-02', 'THER-03', 'THER-04', 'THER-05', 'THER-06');

        -- 8. Seed Hospital Timing & Base Panchakarma Settings
        INSERT INTO setting (id, key, value, default_value, status, created_at, created_by, created_device, updated_at, updated_by, version)
        VALUES
            (gen_random_uuid(), 'hospital.open_time', '08:00', '08:00', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'hospital.break_start', '13:00', '13:00', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'hospital.break_end', '14:00', '14:00', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'hospital.close_time', '18:00', '18:00', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'panchakarma.default_duration_minutes', '30', '30', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'panchakarma.fixed_cleaning_minutes', '10', '10', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1),
            (gen_random_uuid(), 'panchakarma.default_bath_minutes', '10', '10', 'USER_SET', NOW(), 'migration_0036', 'migration_0036', NOW(), 'migration_0036', 1)
        ON CONFLICT (key) DO UPDATE SET
            value = EXCLUDED.value,
            default_value = EXCLUDED.default_value,
            updated_at = NOW(),
            updated_by = 'migration_0036';

        UPDATE setting
        SET value = '10', updated_at = NOW(), updated_by = 'migration_0036'
        WHERE key IN ('cleaning_duration_minutes', 'washroom_duration_minutes', 'therapist_max_sessions_per_shift');
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM setting WHERE key IN (
            'hospital.open_time', 'hospital.break_start', 'hospital.break_end', 'hospital.close_time',
            'panchakarma.default_duration_minutes', 'panchakarma.fixed_cleaning_minutes', 'panchakarma.default_bath_minutes'
        );
        DROP TABLE IF EXISTS patient_notification;
        ALTER TABLE session
            DROP COLUMN IF EXISTS patient_next_step,
            DROP COLUMN IF EXISTS therapist_progress_notes,
            DROP COLUMN IF EXISTS progress_rating,
            DROP COLUMN IF EXISTS bath_extended_minutes,
            DROP COLUMN IF EXISTS actual_bath_minutes,
            DROP COLUMN IF EXISTS planned_cleaning_minutes,
            DROP COLUMN IF EXISTS planned_bath_minutes,
            DROP COLUMN IF EXISTS planned_duration_minutes;
        ALTER TABLE course
            DROP COLUMN IF EXISTS next_step_summary,
            DROP COLUMN IF EXISTS latest_progress_note,
            DROP COLUMN IF EXISTS custom_bath_minutes,
            DROP COLUMN IF EXISTS custom_duration_minutes,
            DROP COLUMN IF EXISTS booking_source;
        ALTER TABLE plan
            DROP COLUMN IF EXISTS preferred_therapist_id,
            DROP COLUMN IF EXISTS preferred_room_id,
            DROP COLUMN IF EXISTS preferred_slot_time,
            DROP COLUMN IF EXISTS custom_duration_minutes;
        ALTER TABLE procedure
            DROP COLUMN IF EXISTS allow_direct_booking,
            DROP COLUMN IF EXISTS default_bath_minutes;
    """)
