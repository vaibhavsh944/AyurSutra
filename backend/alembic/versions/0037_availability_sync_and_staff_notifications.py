"""Availability Sync, Strict Patient-Date Enforcement, Supervisor Plan Controls & Floor Notifications.

Adds:
- staff_notification: persistent alerts for Supervisor & Therapists (patient availability updates,
  availability conflicts, therapy time over, 10m cleaning done -> Queue Next Patient Available)
- course: doctor_ordered_sittings, availability_sync_status, availability_synced_at
- session: cleaning_started_at, cleaning_completed_at
- patient_notification.kind widened to VARCHAR(48)

Revision ID: 0037_avail_sync_notifications
Revises: 0036_dual_path_6room_pk
Create Date: 2026-12-14 15:45:00.000000
"""

from typing import Sequence, Union
from alembic import op

revision: str = "0037_avail_sync_notifications"
down_revision: Union[str, None] = "0036_dual_path_6room_pk"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        -- 1. Extend course for Supervisor sitting-count decision & live availability sync status
        ALTER TABLE course
            ADD COLUMN IF NOT EXISTS doctor_ordered_sittings INTEGER,
            ADD COLUMN IF NOT EXISTS availability_sync_status VARCHAR(32) NOT NULL DEFAULT 'SYNCED',
            ADD COLUMN IF NOT EXISTS availability_synced_at TIMESTAMPTZ;

        UPDATE course
        SET doctor_ordered_sittings = total_sittings
        WHERE doctor_ordered_sittings IS NULL
          AND booking_source = 'DOCTOR_ORDER';

        -- 2. Extend session for exact floor cleaning countdown & auto-turnover alerts
        ALTER TABLE session
            ADD COLUMN IF NOT EXISTS cleaning_started_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS cleaning_completed_at TIMESTAMPTZ;

        -- 3. Widen patient_notification.kind for rich availability & room-ready events
        ALTER TABLE patient_notification
            ALTER COLUMN kind TYPE VARCHAR(48);

        -- 4. Persistent Staff Notification table for Panchakarma Supervisor & Floor Team
        CREATE TABLE IF NOT EXISTS staff_notification (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            target_role VARCHAR(32) NOT NULL DEFAULT 'SUPERVISOR',
            target_user_id VARCHAR(64),
            kind VARCHAR(48) NOT NULL,
            priority VARCHAR(16) NOT NULL DEFAULT 'NORMAL',
            title VARCHAR(200) NOT NULL,
            message VARCHAR(1000) NOT NULL,
            patient_uhid VARCHAR(32),
            course_id UUID REFERENCES course(id) ON DELETE SET NULL,
            session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            room_id UUID REFERENCES resource(id) ON DELETE SET NULL,
            next_session_id UUID REFERENCES session(id) ON DELETE SET NULL,
            action_type VARCHAR(48),
            action_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            dedup_key VARCHAR(128),
            is_read BOOLEAN NOT NULL DEFAULT false,
            read_at TIMESTAMPTZ,
            resolved_at TIMESTAMPTZ,
            resolved_by VARCHAR(64),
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

        CREATE INDEX IF NOT EXISTS ix_staff_notification_role_unread
            ON staff_notification(target_role, is_read, resolved_at, created_at DESC);
        CREATE INDEX IF NOT EXISTS ix_staff_notification_patient_uhid
            ON staff_notification(patient_uhid);
        CREATE INDEX IF NOT EXISTS ix_staff_notification_kind
            ON staff_notification(kind);
        CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_notification_dedup
            ON staff_notification(dedup_key)
            WHERE dedup_key IS NOT NULL AND voided_at IS NULL;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ayursutra_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE staff_notification TO ayursutra_app;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE IF EXISTS staff_notification;
        ALTER TABLE session
            DROP COLUMN IF EXISTS cleaning_completed_at,
            DROP COLUMN IF EXISTS cleaning_started_at;
        ALTER TABLE course
            DROP COLUMN IF EXISTS availability_synced_at,
            DROP COLUMN IF EXISTS availability_sync_status,
            DROP COLUMN IF EXISTS doctor_ordered_sittings;
    """)
