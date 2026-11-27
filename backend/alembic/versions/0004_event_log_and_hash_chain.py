"""Create event_log table with tamper-evident cryptographic hash chain, chain head, and event_anchor.

Revision ID: 0004_event_log
Revises: 0003_constraints
Create Date: 2026-11-22

PRD Section 6.4 (P0-LOG-1 to P0-LOG-7):
- Append-only event_log table recording every create, change, void, login, logout, etc.
- Tamper-evident hash chain: each row stores hash of previous row.
- Advisory lock serialization and FOR UPDATE chain head in trigger ensures strictly ordered chain.
- Sequence number assigned under advisory lock guarantees sequence_num and hash chain order match 1:1.
- Daily anchor table for nightly checkpoints.
- Least privilege: ayursutra_app has INSERT and SELECT only on event_log (no UPDATE/DELETE).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_event_log"
down_revision: str | None = "0003_constraints"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create event_chain_head table to maintain the head hash with FOR UPDATE row locking
    op.execute("""
    CREATE TABLE event_chain_head (
        id INT PRIMARY KEY,
        last_sequence_num BIGINT NOT NULL DEFAULT 0,
        last_hash VARCHAR(64) NOT NULL,
        last_server_time TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)
    op.execute("""
    INSERT INTO event_chain_head (id, last_sequence_num, last_hash)
    VALUES (1, 0, '0000000000000000000000000000000000000000000000000000000000000000');
    """)

    # 2. Create standalone sequence for strictly ordered sequence numbers
    op.execute("CREATE SEQUENCE event_log_sequence_num_seq START WITH 1 INCREMENT BY 1;")

    # 3. Create event_log table
    op.execute("""
    CREATE TABLE event_log (
        sequence_num BIGINT PRIMARY KEY,
        event_id UUID NOT NULL DEFAULT gen_random_uuid() UNIQUE,
        server_time TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        user_id VARCHAR(64),
        device_id VARCHAR(64),
        entity_type VARCHAR(64) NOT NULL,
        entity_id VARCHAR(128) NOT NULL,
        action VARCHAR(64) NOT NULL,
        old_value JSONB,
        new_value JSONB,
        reason_code VARCHAR(64),
        source VARCHAR(32) NOT NULL DEFAULT 'live' CHECK (source IN ('live', 'back-entered', 'offline-synced')),
        request_id VARCHAR(64),
        prev_hash VARCHAR(64) NOT NULL,
        row_hash VARCHAR(64) NOT NULL
    );
    """)

    # Indices for audit querying performance
    op.execute("CREATE INDEX idx_event_log_server_time ON event_log (server_time);")
    op.execute("CREATE INDEX idx_event_log_entity ON event_log (entity_type, entity_id);")
    op.execute("CREATE INDEX idx_event_log_user_id ON event_log (user_id);")
    op.execute("CREATE INDEX idx_event_log_request_id ON event_log (request_id);")

    # 4. Create event_anchor table for daily checkpoints (P0-LOG-5)
    op.execute("""
    CREATE TABLE event_anchor (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        day DATE NOT NULL UNIQUE,
        anchor_time TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        first_sequence_num BIGINT NOT NULL,
        last_sequence_num BIGINT NOT NULL,
        first_event_id UUID NOT NULL,
        last_event_id UUID NOT NULL,
        last_hash VARCHAR(64) NOT NULL,
        total_events INTEGER NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 5. Create hash chain trigger function with advisory lock (P0-LOG-4)
    op.execute("""
    CREATE OR REPLACE FUNCTION trg_event_log_hash_chain()
    RETURNS TRIGGER AS $$
    DECLARE
        v_prev_hash VARCHAR(64);
        v_canonical_data TEXT;
        v_genesis_hash CONSTANT VARCHAR(64) := '0000000000000000000000000000000000000000000000000000000000000000';
    BEGIN
        -- Take transaction-scoped advisory lock per PRD Section 6.4 (P0-LOG-4)
        PERFORM pg_advisory_xact_lock(987654321);

        -- Lock chain head row FOR UPDATE so concurrent transactions strictly see committed predecessor
        SELECT last_hash INTO v_prev_hash
        FROM event_chain_head
        WHERE id = 1
        FOR UPDATE;

        IF v_prev_hash IS NULL THEN
            v_prev_hash := v_genesis_hash;
        END IF;

        -- Assign sequence_num under the lock so sequence order and chain order are 100% synchronized
        IF NEW.sequence_num IS NULL THEN
            NEW.sequence_num := nextval('event_log_sequence_num_seq');
        END IF;

        NEW.prev_hash := v_prev_hash;

        IF NEW.server_time IS NULL THEN
            NEW.server_time := CURRENT_TIMESTAMP;
        END IF;

        -- Deterministic canonical string
        v_canonical_data := NEW.prev_hash || '|' ||
            to_char(NEW.server_time AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') || '|' ||
            COALESCE(NEW.user_id, '') || '|' ||
            COALESCE(NEW.device_id, '') || '|' ||
            NEW.entity_type || '|' ||
            NEW.entity_id || '|' ||
            NEW.action || '|' ||
            COALESCE(NEW.old_value::text, '') || '|' ||
            COALESCE(NEW.new_value::text, '') || '|' ||
            COALESCE(NEW.reason_code, '') || '|' ||
            NEW.source || '|' ||
            COALESCE(NEW.request_id, '');

        NEW.row_hash := encode(digest(v_canonical_data, 'sha256'), 'hex');

        -- Advance the chain head
        UPDATE event_chain_head
        SET last_sequence_num = NEW.sequence_num,
            last_hash = NEW.row_hash,
            last_server_time = NEW.server_time
        WHERE id = 1;

        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """)

    # 6. Attach BEFORE INSERT trigger to event_log
    op.execute("""
    CREATE TRIGGER trg_event_log_before_insert
    BEFORE INSERT ON event_log
    FOR EACH ROW
    EXECUTE FUNCTION trg_event_log_hash_chain();
    """)

    # 7. Configure permissions for application role (P0-LOG-6)
    op.execute("GRANT SELECT, INSERT ON event_log TO ayursutra_app;")
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON event_log FROM ayursutra_app;")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE event_log_sequence_num_seq TO ayursutra_app;")

    # Chain head permissions
    op.execute("GRANT SELECT, UPDATE ON event_chain_head TO ayursutra_app;")

    # Daily anchor permissions
    op.execute("GRANT SELECT, INSERT, UPDATE ON event_anchor TO ayursutra_app;")
    op.execute("REVOKE DELETE, TRUNCATE ON event_anchor FROM ayursutra_app;")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_event_log_before_insert ON event_log;")
    op.execute("DROP FUNCTION IF EXISTS trg_event_log_hash_chain();")
    op.execute("DROP TABLE IF EXISTS event_anchor;")
    op.execute("DROP TABLE IF EXISTS event_log;")
    op.execute("DROP SEQUENCE IF EXISTS event_log_sequence_num_seq;")
    op.execute("DROP TABLE IF EXISTS event_chain_head;")
