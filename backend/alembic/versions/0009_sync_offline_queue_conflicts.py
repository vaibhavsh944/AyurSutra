"""Create offline_sync_log and sync_conflict tables, and live event trigger.

Revision ID: 0009_sync_offline_conflicts
Revises: 0008_codes_rules_settings
Create Date: 2026-11-22

PRD Section 6.7a (P0-LIVE-1 to P0-LIVE-5):
- WebSocket push channel with PostgreSQL LISTEN/NOTIFY.
- Offline queue framework with idempotency keys, device time vs server time.
- Conflict list for version mismatches.
- Device queue tracking and offline alerts (>5 minutes).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_sync_offline_conflicts"
down_revision: str | None = "0008_codes_rules_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. offline_sync_log table
    op.execute("""
    CREATE TABLE IF NOT EXISTS offline_sync_log (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        idempotency_key VARCHAR(64) UNIQUE NOT NULL,
        device_id VARCHAR(64) NOT NULL,
        user_id VARCHAR(64) NOT NULL,
        device_time TIMESTAMPTZ NOT NULL,
        server_time TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        action_type VARCHAR(64) NOT NULL,
        entity_type VARCHAR(64) NOT NULL,
        entity_id VARCHAR(64) NOT NULL,
        payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        status VARCHAR(32) NOT NULL CHECK (status IN ('APPLIED', 'DUPLICATE_IGNORED', 'CONFLICT_RECORDED'))
    );
    CREATE INDEX IF NOT EXISTS idx_offline_sync_device ON offline_sync_log(device_id);
    CREATE INDEX IF NOT EXISTS idx_offline_sync_user ON offline_sync_log(user_id);
    CREATE INDEX IF NOT EXISTS idx_offline_sync_key ON offline_sync_log(idempotency_key);
    """)

    # 2. sync_conflict table
    op.execute("""
    CREATE TABLE IF NOT EXISTS sync_conflict (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        idempotency_key VARCHAR(64) NOT NULL,
        device_id VARCHAR(64) NOT NULL,
        user_id VARCHAR(64) NOT NULL,
        entity_type VARCHAR(64) NOT NULL,
        entity_id VARCHAR(64) NOT NULL,
        expected_version INTEGER NOT NULL,
        server_version INTEGER NOT NULL,
        device_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        server_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        status VARCHAR(32) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RESOLVED', 'DISCARDED')),
        resolved_by VARCHAR(64),
        resolved_at TIMESTAMPTZ,
        resolution_notes TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_sync_conflict_status ON sync_conflict(status);
    CREATE INDEX IF NOT EXISTS idx_sync_conflict_entity ON sync_conflict(entity_type, entity_id);
    """)

    # 3. Ensure device table has queue_count and last_seen columns
    op.execute("""
    ALTER TABLE device
        ADD COLUMN IF NOT EXISTS queue_count INTEGER NOT NULL DEFAULT 0,
        ADD COLUMN IF NOT EXISTS last_seen TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP;
    """)

    # 4. Grants to app role
    op.execute("""
    GRANT SELECT, INSERT, UPDATE, DELETE ON offline_sync_log TO ayursutra_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON sync_conflict TO ayursutra_app;
    """)

    # 5. Seed permissions for sync and conflicts
    op.execute("""
    INSERT INTO permission (code, description) VALUES
        ('sync:queue', 'Submit offline queued actions from tablets'),
        ('sync:view_conflicts', 'View offline queue conflict list'),
        ('sync:resolve_conflict', 'Resolve conflicting offline synchronization items'),
        ('live:subscribe', 'Subscribe to live WebSocket event updates')
    ON CONFLICT (code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'sync:queue'
    FROM role r
    ON CONFLICT (role_id, permission_code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'live:subscribe'
    FROM role r
    ON CONFLICT (role_id, permission_code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'sync:view_conflicts'
    FROM role r
    WHERE r.role_id IN ('ADMIN', 'SUPERVISOR')
    ON CONFLICT (role_id, permission_code) DO NOTHING;

    INSERT INTO role_permission (role_id, permission_code)
    SELECT r.role_id, 'sync:resolve_conflict'
    FROM role r
    WHERE r.role_id IN ('ADMIN', 'SUPERVISOR')
    ON CONFLICT (role_id, permission_code) DO NOTHING;
    """)

    # 6. Database trigger on event_log to execute pg_notify for live broadcast
    op.execute("""
    CREATE OR REPLACE FUNCTION notify_event_log_insert()
    RETURNS TRIGGER AS $$
    DECLARE
        v_payload TEXT;
    BEGIN
        v_payload := json_build_object(
            'sequence_num', NEW.sequence_num,
            'event_id', NEW.event_id,
            'action', NEW.action,
            'entity_type', NEW.entity_type,
            'entity_id', NEW.entity_id,
            'source', NEW.source,
            'server_time', NEW.server_time
        )::text;
        PERFORM pg_notify('ayursutra_live_events', v_payload);
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;

    DROP TRIGGER IF EXISTS trg_notify_event_log ON event_log;
    CREATE TRIGGER trg_notify_event_log
    AFTER INSERT ON event_log
    FOR EACH ROW
    EXECUTE FUNCTION notify_event_log_insert();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TRIGGER IF EXISTS trg_notify_event_log ON event_log;
    DROP FUNCTION IF EXISTS notify_event_log_insert();
    DROP TABLE IF EXISTS sync_conflict CASCADE;
    DROP TABLE IF EXISTS offline_sync_log CASCADE;
    """)
