"""Phase 2 Scheduling and Floor Schema (Milestone 2B).

Revision ID: 0022_phase2_scheduling_floor
Revises: 0021_phase2_clinical_core
Create Date: 2026-11-22

PRD Phase 2 Section 8, 9, 12, 13:
- Resources (rooms, therapists, equipment, washrooms)
- Therapist profiles (gender, qualifications, shift)
- Courses and Sessions
- Reservations with PostgreSQL btree_gist exclusion constraints (zero overlaps)
- Schedule agreements
- Floor operations: session events (append-only), precheck, procedure consent, hold, adverse event
- Daily register log and day closeout
- Role permission mappings for SUPERVISOR, THERAPIST, DOCTOR, ADMIN
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_phase2_scheduling_floor"
down_revision: str | None = "0021_phase2_clinical_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Ensure btree_gist extension is active
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")

    # 2. Table: resource
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS resource (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) UNIQUE NOT NULL,
            name VARCHAR(128) NOT NULL,
            type VARCHAR(32) NOT NULL, -- ROOM, THERAPIST, EQUIPMENT, WASHROOM
            room_type VARCHAR(64) NULL, -- PANCHAKARMA_GENERAL, SHIRODHARA_ROOM, STEAM_ROOM
            floor VARCHAR(32) NULL, -- GROUND, FIRST
            is_attached_to_room BOOLEAN NOT NULL DEFAULT FALSE,
            status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE', -- AVAILABLE, OCCUPIED, CLEANING, MAINTENANCE, UNAVAILABLE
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

            CONSTRAINT chk_resource_type CHECK (type IN ('ROOM', 'THERAPIST', 'EQUIPMENT', 'WASHROOM'))
        );
        CREATE INDEX IF NOT EXISTS idx_resource_type ON resource(type);
        CREATE INDEX IF NOT EXISTS idx_resource_status ON resource(status);
        """
    )

    # 3. Table: therapist_profile
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS therapist_profile (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            resource_id UUID NOT NULL REFERENCES resource(id) ON DELETE CASCADE,
            user_id VARCHAR(64) NULL REFERENCES app_user(user_id),
            gender VARCHAR(16) NOT NULL, -- MALE, FEMALE, OTHER
            qualifications JSONB NOT NULL DEFAULT '[]'::jsonb,
            shift_start TIME NOT NULL DEFAULT '08:00:00',
            shift_end TIME NOT NULL DEFAULT '17:00:00',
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

            CONSTRAINT chk_therapist_gender CHECK (gender IN ('MALE', 'FEMALE', 'OTHER'))
        );
        CREATE INDEX IF NOT EXISTS idx_therapist_resource ON therapist_profile(resource_id);
        CREATE INDEX IF NOT EXISTS idx_therapist_user ON therapist_profile(user_id);
        """
    )

    # 4. Table: course
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS course (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            course_id VARCHAR(64) UNIQUE NOT NULL, -- CRS-YYMMDD-NNNN
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            consultation_id UUID NULL REFERENCES consultation(id) ON DELETE RESTRICT,
            plan_id UUID NULL REFERENCES plan(id) ON DELETE RESTRICT,
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            total_sittings INTEGER NOT NULL,
            completed_sittings INTEGER NOT NULL DEFAULT 0,
            status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', -- PROPOSED, SCHEDULED, IN_PROGRESS, COMPLETED, CANCELLED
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

            CONSTRAINT chk_course_status CHECK (status IN ('PROPOSED', 'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'))
        );
        CREATE INDEX IF NOT EXISTS idx_course_patient ON course(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_course_consultation ON course(consultation_id);
        CREATE INDEX IF NOT EXISTS idx_course_status ON course(status);
        """
    )

    # 5. Table: session
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS session (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id VARCHAR(64) UNIQUE NOT NULL, -- SES-YYMMDD-NNNN
            course_id UUID NOT NULL REFERENCES course(id) ON DELETE CASCADE,
            sitting_number INTEGER NOT NULL,
            session_date DATE NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            room_id UUID NOT NULL REFERENCES resource(id) ON DELETE RESTRICT,
            therapist_id UUID NOT NULL REFERENCES resource(id) ON DELETE RESTRICT,
            equipment_id UUID NULL REFERENCES resource(id) ON DELETE RESTRICT,
            status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED',
            -- PROPOSED, SCHEDULED, ARRIVED, HOLD, IN_PROCEDURE, WASHROOM, CLEANING, ROOM_READY, COMPLETED, MISSED, CANCELLED
            hold_reason VARCHAR(128) NULL,
            actual_start_time TIMESTAMP WITH TIME ZONE NULL,
            actual_end_time TIMESTAMP WITH TIME ZONE NULL,
            version INTEGER NOT NULL DEFAULT 1,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,

            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_by VARCHAR(64) NOT NULL,
            created_device VARCHAR(64) NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_by VARCHAR(64) NOT NULL,
            voided_at TIMESTAMP WITH TIME ZONE NULL,
            voided_by VARCHAR(64) NULL,
            void_reason_code VARCHAR(64) NULL,

            CONSTRAINT chk_session_status CHECK (status IN (
                'PROPOSED', 'SCHEDULED', 'ARRIVED', 'HOLD', 'IN_PROCEDURE',
                'WASHROOM', 'CLEANING', 'ROOM_READY', 'COMPLETED', 'MISSED', 'CANCELLED'
            ))
        );
        CREATE INDEX IF NOT EXISTS idx_session_course ON session(course_id);
        CREATE INDEX IF NOT EXISTS idx_session_date ON session(session_date);
        CREATE INDEX IF NOT EXISTS idx_session_room ON session(room_id);
        CREATE INDEX IF NOT EXISTS idx_session_therapist ON session(therapist_id);
        CREATE INDEX IF NOT EXISTS idx_session_status ON session(status);
        """
    )

    # 6. Table: reservation (with PostgreSQL exclusion constraints)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS reservation (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            resource_id UUID NULL REFERENCES resource(id) ON DELETE CASCADE,
            patient_uhid VARCHAR(32) NULL REFERENCES patient(uhid) ON DELETE CASCADE,
            time_range TSTZRANGE NOT NULL,
            reservation_type VARCHAR(32) NOT NULL, -- ROOM, THERAPIST, EQUIPMENT, PATIENT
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

            CONSTRAINT chk_res_type CHECK (reservation_type IN ('ROOM', 'THERAPIST', 'EQUIPMENT', 'PATIENT')),
            CONSTRAINT ex_reservation_resource EXCLUDE USING gist (
                resource_id WITH =,
                time_range WITH &&
            ) WHERE (resource_id IS NOT NULL AND voided_at IS NULL),
            CONSTRAINT ex_reservation_patient EXCLUDE USING gist (
                patient_uhid WITH =,
                time_range WITH &&
            ) WHERE (patient_uhid IS NOT NULL AND voided_at IS NULL)
        );
        CREATE INDEX IF NOT EXISTS idx_reservation_session ON reservation(session_id);
        CREATE INDEX IF NOT EXISTS idx_reservation_resource ON reservation(resource_id);
        CREATE INDEX IF NOT EXISTS idx_reservation_patient ON reservation(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_reservation_timerange ON reservation USING gist(time_range);
        """
    )

    # 7. Table: schedule_agreement
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS schedule_agreement (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            course_id UUID NOT NULL REFERENCES course(id) ON DELETE CASCADE,
            patient_agreed BOOLEAN NOT NULL DEFAULT FALSE,
            agreed_by_name VARCHAR(128) NOT NULL,
            agreed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            chaperone_name VARCHAR(128) NULL,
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
        CREATE INDEX IF NOT EXISTS idx_agreement_course ON schedule_agreement(course_id);
        """
    )

    # 8. Table: procedure_consent
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS procedure_consent (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            patient_uhid VARCHAR(32) NOT NULL REFERENCES patient(uhid) ON DELETE RESTRICT,
            procedure_code VARCHAR(64) NOT NULL REFERENCES procedure(code) ON DELETE RESTRICT,
            course_id UUID NULL REFERENCES course(id) ON DELETE SET NULL,
            session_id UUID NULL REFERENCES session(id) ON DELETE SET NULL,
            consent_text TEXT NOT NULL,
            signer_name VARCHAR(128) NOT NULL,
            signer_relation VARCHAR(64) NOT NULL DEFAULT 'SELF',
            witness_name VARCHAR(128) NOT NULL,
            signed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
        CREATE INDEX IF NOT EXISTS idx_proc_consent_patient ON procedure_consent(patient_uhid);
        CREATE INDEX IF NOT EXISTS idx_proc_consent_course ON procedure_consent(course_id);
        """
    )

    # 9. Table: session_event (append-only log)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS session_event (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            from_status VARCHAR(32) NOT NULL,
            to_status VARCHAR(32) NOT NULL,
            event_type VARCHAR(64) NOT NULL,
            notes TEXT NULL,
            user_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            device_id VARCHAR(64) NOT NULL,
            server_time TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            device_time TIMESTAMP WITH TIME ZONE NULL,
            is_offline_sync BOOLEAN NOT NULL DEFAULT FALSE,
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
        CREATE INDEX IF NOT EXISTS idx_session_event_session ON session_event(session_id);
        CREATE INDEX IF NOT EXISTS idx_session_event_user ON session_event(user_id);
        CREATE INDEX IF NOT EXISTS idx_session_event_server_time ON session_event(server_time);
        """
    )

    # 10. Table: precheck
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS precheck (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            identity_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
            last_meal_time TIMESTAMP WITH TIME ZONE NOT NULL,
            last_meal_type VARCHAR(64) NOT NULL, -- HEAVY, LIGHT, FASTING
            consent_id UUID NULL REFERENCES procedure_consent(id) ON DELETE SET NULL,
            vitals_id UUID NULL REFERENCES vitals(id) ON DELETE SET NULL,
            passed BOOLEAN NOT NULL DEFAULT FALSE,
            failure_reasons JSONB NULL,
            performed_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            performed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
        CREATE INDEX IF NOT EXISTS idx_precheck_session ON precheck(session_id);
        """
    )

    # 11. Table: hold
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS hold (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            reason VARCHAR(128) NOT NULL,
            hold_started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            hold_expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            resolved_at TIMESTAMP WITH TIME ZONE NULL,
            resolved_by VARCHAR(64) NULL REFERENCES app_user(user_id),
            resolution_notes TEXT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_hold_session ON hold(session_id);
        """
    )

    # 12. Table: adverse_event
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS adverse_event (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES session(id) ON DELETE CASCADE,
            symptoms JSONB NOT NULL DEFAULT '[]'::jsonb,
            severity VARCHAR(16) NOT NULL, -- MILD, MODERATE, SEVERE
            notes TEXT NULL,
            reported_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            reported_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            acknowledged_by JSONB NOT NULL DEFAULT '[]'::jsonb,
            is_closed BOOLEAN NOT NULL DEFAULT FALSE,
            reviewed_by_doctor_id VARCHAR(64) NULL REFERENCES app_user(user_id),
            reviewed_at TIMESTAMP WITH TIME ZONE NULL,
            review_notes TEXT NULL,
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

            CONSTRAINT chk_adverse_severity CHECK (severity IN ('MILD', 'MODERATE', 'SEVERE'))
        );
        CREATE INDEX IF NOT EXISTS idx_adverse_session ON adverse_event(session_id);
        CREATE INDEX IF NOT EXISTS idx_adverse_reported_at ON adverse_event(reported_at);
        CREATE INDEX IF NOT EXISTS idx_adverse_closed ON adverse_event(is_closed);
        """
    )

    # 13. Table: daily_register_log
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_register_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            register_date DATE NOT NULL UNIQUE,
            generated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            generated_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            session_count INTEGER NOT NULL DEFAULT 0,
            adverse_event_count INTEGER NOT NULL DEFAULT 0,
            pdf_path VARCHAR(256) NULL,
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
        CREATE INDEX IF NOT EXISTS idx_register_log_date ON daily_register_log(register_date);
        """
    )

    # 14. Table: closeout
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS closeout (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            closeout_date DATE NOT NULL UNIQUE,
            closed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            closed_by VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
            unfinished_sessions_count INTEGER NOT NULL DEFAULT 0,
            unreviewed_adverse_events_count INTEGER NOT NULL DEFAULT 0,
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
        CREATE INDEX IF NOT EXISTS idx_closeout_date ON closeout(closeout_date);
        """
    )

    # 15. Role permission mappings for Schedule and Floor
    op.execute(
        """
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
            ('SUPERVISOR', 'precheck:record'),
            ('SUPERVISOR', 'consent:record_procedure'),
            ('SUPERVISOR', 'hold:set'),
            ('SUPERVISOR', 'cleaning:set'),
            ('SUPERVISOR', 'resource:set_status'),
            ('SUPERVISOR', 'board:view'),
            ('SUPERVISOR', 'register:print'),
            ('SUPERVISOR', 'closeout:run'),
            ('THERAPIST', 'session:tap'),
            ('THERAPIST', 'therapy:deliver'),
            ('THERAPIST', 'therapy:status_update'),
            ('DOCTOR', 'board:view'),
            ('DOCTOR', 'adverse:view'),
            ('DOCTOR', 'adverse:review'),
            ('ADMIN', 'schedule:view'),
            ('ADMIN', 'schedule:edit'),
            ('ADMIN', 'schedule:accept'),
            ('ADMIN', 'session:set_state'),
            ('ADMIN', 'board:view'),
            ('ADMIN', 'register:print'),
            ('ADMIN', 'closeout:run')
        ON CONFLICT (role_id, permission_code) DO NOTHING;
        """
    )

    # 16. Grant permissions to application role
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            resource,
            therapist_profile,
            course,
            session,
            reservation,
            schedule_agreement,
            procedure_consent,
            session_event,
            precheck,
            hold,
            adverse_event,
            daily_register_log,
            closeout
        TO ayursutra_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS closeout CASCADE;")
    op.execute("DROP TABLE IF EXISTS daily_register_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS adverse_event CASCADE;")
    op.execute("DROP TABLE IF EXISTS hold CASCADE;")
    op.execute("DROP TABLE IF EXISTS precheck CASCADE;")
    op.execute("DROP TABLE IF EXISTS procedure_consent CASCADE;")
    op.execute("DROP TABLE IF EXISTS session_event CASCADE;")
    op.execute("DROP TABLE IF EXISTS schedule_agreement CASCADE;")
    op.execute("DROP TABLE IF EXISTS reservation CASCADE;")
    op.execute("DROP TABLE IF EXISTS session CASCADE;")
    op.execute("DROP TABLE IF EXISTS course CASCADE;")
    op.execute("DROP TABLE IF EXISTS therapist_profile CASCADE;")
    op.execute("DROP TABLE IF EXISTS resource CASCADE;")
