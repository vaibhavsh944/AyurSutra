"""Create authentication, user, role, device tables, and extend login_session.

Revision ID: 0005_auth
Revises: 0004_event_log
Create Date: 2026-11-22

PRD Section 6.3 (P0-AUTH-1 to P0-AUTH-9):
- Accounts created by ADMIN (app_user).
- Argon2id PIN/password, 5 failed attempts lock for 10 minutes (P0-AUTH-2).
- Account end date enforcement (P0-AUTH-8).
- Devices registered before use with token hash and status (P0-AUTH-4, P0-AUTH-7).
- Sessions with HttpOnly cookie tokens bound to device token (P0-AUTH-9).
- Idle timeout settings (P0-AUTH-5).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_auth"
down_revision: str | None = "0004_event_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create role table
    op.execute("""
    CREATE TABLE role (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        role_id VARCHAR(32) UNIQUE NOT NULL,
        name VARCHAR(64) NOT NULL,
        description TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64)
    );
    """)

    # Seed foundational roles
    op.execute("""
    INSERT INTO role (role_id, name, description) VALUES
        ('ADMIN', 'Administrator', 'Full system access, user and device management'),
        ('DOCTOR', 'Ayurvedic Doctor', 'Consultations, examinations, prakriti, therapy prescriptions'),
        ('SUPERVISOR', 'Unit Supervisor', 'Queue overrides, daily rosters, therapist assignments'),
        ('THERAPIST', 'Panchakarma Therapist', 'Panchakarma treatment delivery and status updates'),
        ('RECEPTION', 'Receptionist', 'Patient registration, check-in, token generation, appointments'),
        ('ACCOUNTANT', 'Accountant', 'Billing, invoices, and payments');
    """)

    # 2. Create app_user table
    op.execute("""
    CREATE TABLE app_user (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id VARCHAR(64) UNIQUE NOT NULL,
        name VARCHAR(128) NOT NULL,
        role_id VARCHAR(32) NOT NULL REFERENCES role(role_id),
        language VARCHAR(8) NOT NULL DEFAULT 'en',
        active BOOLEAN NOT NULL DEFAULT TRUE,
        end_date DATE,
        doctor_attributes JSONB,
        pin_hash VARCHAR(255) NOT NULL,
        failed_count INTEGER NOT NULL DEFAULT 0,
        locked_until TIMESTAMPTZ,
        must_change_pin BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64)
    );
    """)

    op.execute("CREATE INDEX idx_app_user_user_id ON app_user(user_id);")
    op.execute("CREATE INDEX idx_app_user_role ON app_user(role_id);")
    op.execute("CREATE INDEX idx_app_user_active ON app_user(active);")
    op.execute("CREATE INDEX idx_app_user_end_date ON app_user(end_date);")

    # Seed initial ADMIN account (PIN: Admin@123)
    op.execute("""
    INSERT INTO app_user (user_id, name, role_id, language, active, pin_hash, created_by)
    VALUES (
        'admin',
        'System Administrator',
        'ADMIN',
        'en',
        TRUE,
        '$argon2id$v=19$m=65536,t=3,p=4$jdmLflHv/2lyxLNR1CYXOw$/RKLBA91nLAQwXWfhfdMoyKdxOyrSEFRb9u/6+4fZcY',
        'system'
    );
    """)

    # 3. Create device table (P0-AUTH-4)
    op.execute("""
    CREATE TABLE device (
        id VARCHAR(64) PRIMARY KEY,
        name VARCHAR(128) NOT NULL,
        type VARCHAR(32) NOT NULL CHECK (type IN ('desktop', 'tablet', 'wall_screen', 'printer_host')),
        location VARCHAR(128) NOT NULL,
        status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
        token_hash VARCHAR(64) NOT NULL,
        last_seen TIMESTAMPTZ,
        queue_count INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64)
    );
    """)

    op.execute("CREATE INDEX idx_device_status ON device(status);")

    # Seed initial administration device (Secret: dev_admin_secret_token_123)
    op.execute("""
    INSERT INTO device (id, name, type, location, status, token_hash, created_by)
    VALUES (
        'DEV-ADMIN-01',
        'Admin Console Workstation',
        'desktop',
        'Administrative Office',
        'active',
        'fba4e5e61a93a6350b3559921cd07247500a274b64681effdd195b03b40c522d',
        'system'
    );
    """)

    # 4. Alter login_session table to support cookie tokens and idle tracking
    op.execute("""
    ALTER TABLE login_session
        ADD COLUMN session_token_hash VARCHAR(64) UNIQUE,
        ADD COLUMN last_activity TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        ADD COLUMN idle_timeout_seconds INTEGER NOT NULL DEFAULT 600;
    """)

    op.execute("CREATE INDEX idx_login_session_token ON login_session(session_token_hash);")
    op.execute(
        "CREATE INDEX idx_login_session_active ON login_session(user_id, device_id) WHERE ended IS NULL;"
    )

    # 5. Grant permissions to ayursutra_app
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON role TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON app_user TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON device TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON login_session TO ayursutra_app;")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_login_session_active;")
    op.execute("DROP INDEX IF EXISTS idx_login_session_token;")
    op.execute("""
    ALTER TABLE login_session
        DROP COLUMN IF EXISTS idle_timeout_seconds,
        DROP COLUMN IF EXISTS last_activity,
        DROP COLUMN IF EXISTS session_token_hash;
    """)
    op.execute("DROP TABLE IF EXISTS device;")
    op.execute("DROP TABLE IF EXISTS app_user;")
    op.execute("DROP TABLE IF EXISTS role;")
