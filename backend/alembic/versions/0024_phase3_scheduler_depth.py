"""Phase 3: Scheduler Depth and Daily Operations Schema.

Revision ID: 0024_phase3_scheduler_depth
Revises: 0023_phase2_ai_models
Create Date: 2026-11-22 23:35:00.000000

Includes:
- Resource availability calendars & BLOCK reservations (WP3.1)
- Washroom resource types (attached/shared) & session segments (WP3.2)
- Schedule change sets & change set items with revert support (WP3.3)
- Procedure dependencies, gap rules, and doctor course-order alerts (WP3.4)
- Patients to inform tasks (WP3.11)
- Next-day roster publishing & snapshot storage (WP3.10)
- Nightly integrity check logs (WP3.12)
- Permissions for supervisor, doctor, reception, therapist, and admin (Section 3)
- Default Phase 3 hospital settings (Section 4, 5, 7, 8)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0024_phase3_scheduler_depth"
down_revision: Union[str, None] = "0023_phase2_ai_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==========================================================================
    # 1. Update Existing Tables
    # ==========================================================================

    # 1.1 Extend resource table: washroom configuration
    op.execute("""
        ALTER TABLE resource 
        ADD COLUMN IF NOT EXISTS washroom_type VARCHAR(32) NOT NULL DEFAULT 'NONE',
        ADD COLUMN IF NOT EXISTS parent_room_id UUID REFERENCES resource(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS shared_washroom_id UUID REFERENCES resource(id) ON DELETE SET NULL;
    """)

    # 1.2 Update reservation: allow nullable session_id for BLOCK reservations and expand reservation types
    op.execute("""
        ALTER TABLE reservation ALTER COLUMN session_id DROP NOT NULL;
        ALTER TABLE reservation DROP CONSTRAINT IF EXISTS chk_res_type;
        ALTER TABLE reservation ADD CONSTRAINT chk_res_type 
            CHECK (reservation_type IN ('ROOM', 'THERAPIST', 'EQUIPMENT', 'PATIENT', 'BLOCK', 'WASHROOM'));
    """)

    # 1.3 Extend session table: tracking change state, missed reason, and overrun delays
    op.execute("""
        ALTER TABLE session
        ADD COLUMN IF NOT EXISTS is_changed BOOLEAN NOT NULL DEFAULT FALSE,
        ADD COLUMN IF NOT EXISTS missed_reason VARCHAR(255),
        ADD COLUMN IF NOT EXISTS delay_minutes INTEGER NOT NULL DEFAULT 0,
        ADD COLUMN IF NOT EXISTS actual_delay_proposed BOOLEAN NOT NULL DEFAULT FALSE;
    """)

    # ==========================================================================
    # 2. Resource Availability Calendars (WP3.1)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS resource_availability (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            resource_id UUID NOT NULL REFERENCES resource(id) ON DELETE CASCADE,
            day_of_week INTEGER, -- 0=Mon, 6=Sun (NULL for one-off)
            start_time TIME,
            end_time TIME,
            start_datetime TIMESTAMP WITH TIME ZONE,
            end_datetime TIMESTAMP WITH TIME ZONE,
            recurrence_type VARCHAR(32) NOT NULL DEFAULT 'WEEKLY', -- WEEKLY, ONE_OFF, LEAVE, MAINTENANCE, BREAK
            is_available BOOLEAN NOT NULL DEFAULT TRUE, -- FALSE represents an unavailable period/leave/maintenance
            reason VARCHAR(255),
            reservation_id UUID REFERENCES reservation(id) ON DELETE SET NULL,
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

        CREATE INDEX IF NOT EXISTS idx_res_avail_resource ON resource_availability(resource_id);
        CREATE INDEX IF NOT EXISTS idx_res_avail_dates ON resource_availability(start_datetime, end_datetime);
    """)

    # ==========================================================================
    # 3. Session Segments & Washroom Resources (WP3.2)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS session_segment (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            segment_type VARCHAR(32) NOT NULL, -- THERAPY, WASHROOM, CLEANING, BUFFER
            resource_id UUID NOT NULL REFERENCES resource(id) ON DELETE RESTRICT,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            reservation_id UUID REFERENCES reservation(id) ON DELETE SET NULL,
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

            CONSTRAINT chk_segment_type CHECK (segment_type IN ('THERAPY', 'WASHROOM', 'CLEANING', 'BUFFER'))
        );

        CREATE INDEX IF NOT EXISTS idx_segment_session ON session_segment(session_id);
        CREATE INDEX IF NOT EXISTS idx_segment_resource ON session_segment(resource_id);
    """)

    # ==========================================================================
    # 4. Schedule Change Sets & Change Set Items (WP3.3)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS schedule_change_set (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            change_set_id VARCHAR(64) UNIQUE NOT NULL,
            change_type VARCHAR(64) NOT NULL, -- ABSENCE, BREAKDOWN, VIP_INSERT, LATE_OVERRUN, PLAN_CHANGE, MOVE, SWAP, REVERT
            status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', -- PROPOSED, APPLIED, REVERTED
            explanation TEXT NOT NULL,
            can_revert BOOLEAN NOT NULL DEFAULT TRUE,
            reverted_at TIMESTAMP WITH TIME ZONE,
            reverted_by VARCHAR(64),
            revert_reason VARCHAR(255),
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

        CREATE INDEX IF NOT EXISTS idx_change_set_id ON schedule_change_set(change_set_id);

        CREATE TABLE IF NOT EXISTS schedule_change_set_item (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            change_set_id UUID NOT NULL REFERENCES schedule_change_set(id) ON DELETE CASCADE,
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            old_date DATE NOT NULL,
            old_start_time TIME NOT NULL,
            old_end_time TIME NOT NULL,
            old_room_id UUID REFERENCES resource(id),
            old_therapist_id UUID REFERENCES resource(id),
            new_date DATE NOT NULL,
            new_start_time TIME NOT NULL,
            new_end_time TIME NOT NULL,
            new_room_id UUID REFERENCES resource(id),
            new_therapist_id UUID REFERENCES resource(id),
            explanation TEXT,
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

        CREATE INDEX IF NOT EXISTS idx_cs_item_change_set ON schedule_change_set_item(change_set_id);
        CREATE INDEX IF NOT EXISTS idx_cs_item_session ON schedule_change_set_item(session_id);
    """)

    # ==========================================================================
    # 5. Procedure Dependencies and Gap Rules (WP3.4 & WP3.6)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS procedure_dependency (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            predecessor_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            min_gap_days INTEGER NOT NULL DEFAULT 0,
            max_gap_days INTEGER,
            is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
            notes VARCHAR(255),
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

            CONSTRAINT uq_procedure_dependency UNIQUE (procedure_code, predecessor_code)
        );

        CREATE INDEX IF NOT EXISTS idx_proc_dep_code ON procedure_dependency(procedure_code);
    """)

    # ==========================================================================
    # 6. Doctor Alerts for Course Orders & Max Gaps (WP3.4)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS doctor_alert (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            course_id UUID REFERENCES course(id) ON DELETE CASCADE,
            session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            alert_type VARCHAR(64) NOT NULL, -- COURSE_ORDER_AFFECTED, MAX_GAP_EXCEEDED, ATTENTION_NEEDED
            message TEXT NOT NULL,
            details JSONB,
            status VARCHAR(32) NOT NULL DEFAULT 'OPEN', -- OPEN, ACKNOWLEDGED, RESOLVED
            acknowledged_at TIMESTAMP WITH TIME ZONE,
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

        CREATE INDEX IF NOT EXISTS idx_doc_alert_doctor ON doctor_alert(doctor_id, status);
        CREATE INDEX IF NOT EXISTS idx_doc_alert_patient ON doctor_alert(patient_uhid);
    """)

    # ==========================================================================
    # 7. Patients to Inform List (WP3.11)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS patient_inform_task (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            change_set_id UUID REFERENCES schedule_change_set(id) ON DELETE SET NULL,
            reason_type VARCHAR(64) NOT NULL, -- SCHEDULE_CHANGE, MISSED_SESSION, DELAY_OVERRUN, CLINIC_CLOSED, ROSTER_CHANGE
            old_time_desc VARCHAR(128) NOT NULL,
            new_time_desc VARCHAR(128) NOT NULL,
            explanation TEXT NOT NULL,
            phone_number VARCHAR(32) NOT NULL,
            patient_name VARCHAR(128) NOT NULL,
            primary_language VARCHAR(16) NOT NULL DEFAULT 'en',
            status VARCHAR(32) NOT NULL DEFAULT 'TO_CALL', -- TO_CALL, CALLED, NOT_REACHABLE, INFORMED, VISIT_PLANNED
            due_by TIMESTAMP WITH TIME ZONE NOT NULL,
            called_at TIMESTAMP WITH TIME ZONE,
            caller_user_id VARCHAR(64) REFERENCES app_user(user_id),
            outcome_notes TEXT,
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

        CREATE INDEX IF NOT EXISTS idx_inform_task_status ON patient_inform_task(status, due_by);
        CREATE INDEX IF NOT EXISTS idx_inform_task_patient ON patient_inform_task(patient_uhid);
    """)

    # ==========================================================================
    # 8. Next-Day Roster Publishing (WP3.10)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS roster_publish (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            roster_date DATE UNIQUE NOT NULL,
            published_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            published_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            snapshot_data JSONB NOT NULL,
            is_locked BOOLEAN NOT NULL DEFAULT TRUE,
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

        CREATE INDEX IF NOT EXISTS idx_roster_pub_date ON roster_publish(roster_date);
    """)

    # ==========================================================================
    # 9. Integrity Check Log (WP3.12)
    # ==========================================================================
    op.execute("""
        CREATE TABLE IF NOT EXISTS integrity_check_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            checked_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            checked_by VARCHAR(64) NOT NULL,
            issues_found_count INTEGER NOT NULL DEFAULT 0,
            issues JSONB NOT NULL DEFAULT '[]'::jsonb,
            status VARCHAR(32) NOT NULL DEFAULT 'CLEAN', -- CLEAN, ISSUES_FOUND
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

        CREATE INDEX IF NOT EXISTS idx_integrity_check_at ON integrity_check_log(checked_at);
    """)

    # ==========================================================================
    # 10. Seed Phase 3 Permissions (Section 3)
    # ==========================================================================
    op.execute("""
        INSERT INTO permission (code, description, created_by, created_device, updated_by)
        VALUES
            ('planner:use', 'Access timeline and day planner console', 'system', 'migration', 'system'),
            ('schedule:move', 'Move individual sessions across rooms and times', 'system', 'migration', 'system'),
            ('schedule:cascade', 'Insert emergencies and cascade downstream sessions', 'system', 'migration', 'system'),
            ('schedule:revert', 'Revert an unstarted change set', 'system', 'migration', 'system'),
            ('resource:manage_availability', 'Set shifts, breaks, absences, and maintenance', 'system', 'migration', 'system'),
            ('roster:publish', 'Publish and lock the next-day operational roster', 'system', 'migration', 'system'),
            ('roster:print', 'Print next-day rosters for rooms and therapists', 'system', 'migration', 'system'),
            ('session:mark_missed', 'Mark patient no-show or missed session with reason', 'system', 'migration', 'system'),
            ('report:utilisation', 'View room, therapist, and duration reports', 'system', 'migration', 'system'),
            ('plan:change', 'Doctor edit of treatment plan with impact preview', 'system', 'migration', 'system'),
            ('plan:set_gap_override', 'Override default procedure minimum/maximum gaps', 'system', 'migration', 'system'),
            ('alert:course_order', 'Doctor view of course order discrepancy alerts', 'system', 'migration', 'system'),
            ('inform:view', 'View patients to inform list with full phone numbers', 'system', 'migration', 'system'),
            ('inform:record', 'Record phone call outcome on patients to inform task', 'system', 'migration', 'system'),
            ('roster:view_own', 'Therapist read-only view of own next-day assignments', 'system', 'migration', 'system'),
            ('resource:edit_master', 'Modify resource qualifications and capabilities', 'system', 'migration', 'system'),
            ('integrity:run', 'Trigger schedule integrity and constraint violation scans', 'system', 'migration', 'system'),
            ('setting:edit', 'Edit system and hospital settings', 'system', 'migration', 'system')
        ON CONFLICT (code) DO NOTHING;

        -- Role-Permission mappings
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('SUPERVISOR', 'planner:use'),
            ('SUPERVISOR', 'schedule:move'),
            ('SUPERVISOR', 'schedule:cascade'),
            ('SUPERVISOR', 'schedule:revert'),
            ('SUPERVISOR', 'resource:manage_availability'),
            ('SUPERVISOR', 'roster:publish'),
            ('SUPERVISOR', 'roster:print'),
            ('SUPERVISOR', 'session:mark_missed'),
            ('SUPERVISOR', 'report:utilisation'),

            ('DOCTOR', 'plan:change'),
            ('DOCTOR', 'plan:set_gap_override'),
            ('DOCTOR', 'alert:course_order'),

            ('RECEPTION', 'inform:view'),
            ('RECEPTION', 'inform:record'),

            ('THERAPIST', 'roster:view_own'),

            ('ADMIN', 'resource:edit_master'),
            ('ADMIN', 'integrity:run'),
            ('ADMIN', 'report:utilisation'),
            ('ADMIN', 'setting:edit')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
    """)

    # ==========================================================================
    # 11. Seed Phase 3 Settings (Sections 4, 5, 7, 8)
    # ==========================================================================
    op.execute("""
        INSERT INTO setting (key, value, default_value, status, description, created_by, created_device, updated_by)
        VALUES
            ('therapist_max_sessions_per_shift', '6', '6', 'DEFAULT', 'Soft warning threshold for therapist sessions per shift', 'system', 'migration', 'system'),
            ('freeze_window_minutes', '60', '60', 'DEFAULT', 'Sessions starting within this window are frozen from automatic proposals', 'system', 'migration', 'system'),
            ('patient_late_grace_minutes', '15', '15', 'DEFAULT', 'Grace period before patient is marked amber late on timeline', 'system', 'migration', 'system'),
            ('cascade_max_shift_minutes', '120', '120', 'DEFAULT', 'Maximum delay in minutes allowed for a cascaded session', 'system', 'migration', 'system'),
            ('prefer_same_therapist', 'true', 'true', 'DEFAULT', 'Planner preference to retain same therapist across sittings', 'system', 'migration', 'system'),
            ('overrun_grace_minutes', '15', '15', 'DEFAULT', 'Therapy overrun minutes before amber board tile and delay proposal', 'system', 'migration', 'system'),
            ('informing_delay_threshold_minutes', '30', '30', 'DEFAULT', 'Delay minutes that trigger a patient inform task', 'system', 'migration', 'system'),
            ('roster_publish_time', '17:00', '17:00', 'DEFAULT', 'Time of day when tomorrow roster is published', 'system', 'migration', 'system'),
            ('roster_autopublish', 'false', 'false', 'DEFAULT', 'Whether next-day roster publishes automatically at publish time', 'system', 'migration', 'system'),
            ('patient_inform_red_threshold_minutes', '60', '60', 'DEFAULT', 'Minutes uncalled before an inform task turns red on supervisor screen', 'system', 'migration', 'system'),
            ('cascade_weight_patients', '100', '100', 'DEFAULT', 'Cost penalty per affected patient during emergency insertion', 'system', 'migration', 'system'),
            ('cascade_weight_delay_mins', '1', '1', 'DEFAULT', 'Cost penalty per minute of patient delay during insertion', 'system', 'migration', 'system'),
            ('cascade_weight_days_moved', '500', '500', 'DEFAULT', 'Cost penalty per day shift during emergency insertion', 'system', 'migration', 'system'),
            ('washroom_duration_minutes', '15', '15', 'DEFAULT', 'Standard minutes reserved for post-procedure washroom use', 'system', 'migration', 'system'),
            ('cleaning_duration_minutes', '10', '10', 'DEFAULT', 'Standard minutes reserved for room sanitization and linen change', 'system', 'migration', 'system'),
            ('transfer_buffer_minutes', '5', '5', 'DEFAULT', 'Minutes for patient transfer to shared washroom pool', 'system', 'migration', 'system')
        ON CONFLICT (key) DO NOTHING;
    """)

    # ==========================================================================
    # 12. Permissions Grant to ayursutra_app
    # ==========================================================================
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ayursutra_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ayursutra_app;
    """)


def downgrade() -> None:
    # Drop in strict reverse dependency order
    op.execute("DROP TABLE IF EXISTS integrity_check_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS roster_publish CASCADE;")
    op.execute("DROP TABLE IF EXISTS patient_inform_task CASCADE;")
    op.execute("DROP TABLE IF EXISTS doctor_alert CASCADE;")
    op.execute("DROP TABLE IF EXISTS procedure_dependency CASCADE;")
    op.execute("DROP TABLE IF EXISTS schedule_change_set_item CASCADE;")
    op.execute("DROP TABLE IF EXISTS schedule_change_set CASCADE;")
    op.execute("DROP TABLE IF EXISTS session_segment CASCADE;")
    op.execute("DROP TABLE IF EXISTS resource_availability CASCADE;")

    op.execute("""
        ALTER TABLE session
        DROP COLUMN IF EXISTS is_changed,
        DROP COLUMN IF EXISTS missed_reason,
        DROP COLUMN IF EXISTS delay_minutes,
        DROP COLUMN IF EXISTS actual_delay_proposed;
    """)

    op.execute("""
        DELETE FROM reservation WHERE session_id IS NULL;
        ALTER TABLE reservation ALTER COLUMN session_id SET NOT NULL;
        ALTER TABLE reservation DROP CONSTRAINT IF EXISTS chk_res_type;
        ALTER TABLE reservation ADD CONSTRAINT chk_res_type 
            CHECK (reservation_type IN ('ROOM', 'THERAPIST', 'EQUIPMENT', 'PATIENT'));
    """)

    op.execute("""
        ALTER TABLE resource
        DROP COLUMN IF EXISTS washroom_type,
        DROP COLUMN IF EXISTS parent_room_id,
        DROP COLUMN IF EXISTS shared_washroom_id;
    """)
