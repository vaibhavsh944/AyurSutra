"""Create permissions, role_permissions, and break_glass_log tables.

Revision ID: 0006_permissions
Revises: 0005_auth
Create Date: 2026-11-22

PRD Section 5.2 & WP0.5:
- Permissions are codes in the form resource:action (e.g. patient:create).
- Roles are data, not code (role, permission, role_permission tables).
- Deny by default: route without permission declaration fails.
- Break-glass emergency access for DOCTORs with audit logging.
- Grants least privilege to ayursutra_app.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_permissions"
down_revision: str | None = "0005_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create permission table
    op.execute("""
    CREATE TABLE permission (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        code VARCHAR(64) UNIQUE NOT NULL,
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

    op.execute("CREATE INDEX idx_permission_code ON permission(code);")

    # 2. Seed foundational permissions
    op.execute("""
    INSERT INTO permission (code, description) VALUES
        ('auth:session', 'Active authenticated session access'),
        ('admin:manage_users', 'Create, disable, end-date, and reset users'),
        ('admin:manage_devices', 'Register and disable hospital devices'),
        ('admin:manage_settings', 'View and modify hospital settings'),
        ('admin:view_audit_log', 'Inspect tamper-evident event log chain'),
        ('admin:manage_backups', 'Execute and monitor encrypted backups'),
        ('patient:search', 'Search patient records and view basic demographics'),
        ('patient:create', 'Register new patients and issue UHID'),
        ('patient:view_full_phone', 'View unmasked phone numbers'),
        ('clinical:view', 'View patient clinical records and consultations'),
        ('clinical:prescribe', 'Prescribe panchakarma treatments and medicines'),
        ('clinical:emergency_access', 'Emergency access / break-glass for clinical records'),
        ('queue:view', 'View live patient queue and statuses'),
        ('queue:override', 'Override queue order and grant emergency priority'),
        ('roster:manage', 'Manage therapist rosters and treatment room allocations'),
        ('therapy:deliver', 'Record delivery of panchakarma therapies'),
        ('therapy:status_update', 'Update therapy session progress and completion');
    """)

    # 3. Create role_permission junction table
    op.execute("""
    CREATE TABLE role_permission (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        role_id VARCHAR(32) NOT NULL REFERENCES role(role_id) ON DELETE CASCADE,
        permission_code VARCHAR(64) NOT NULL REFERENCES permission(code) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_by VARCHAR(64),
        created_device VARCHAR(64),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_by VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        voided_at TIMESTAMPTZ,
        voided_by VARCHAR(64),
        void_reason_code VARCHAR(64),
        CONSTRAINT uq_role_permission UNIQUE (role_id, permission_code)
    );
    """)

    op.execute("CREATE INDEX idx_role_permission_role ON role_permission(role_id);")
    op.execute("CREATE INDEX idx_role_permission_code ON role_permission(permission_code);")

    # 4. Seed role permissions
    op.execute("""
    -- Standard session permission for all authenticated roles
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('ADMIN', 'auth:session'),
        ('DOCTOR', 'auth:session'),
        ('RECEPTION', 'auth:session'),
        ('SUPERVISOR', 'auth:session'),
        ('THERAPIST', 'auth:session'),
        ('ACCOUNTANT', 'auth:session');

    -- ADMIN (Explicitly NO clinical:view or patient:view_full_phone)
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('ADMIN', 'admin:manage_users'),
        ('ADMIN', 'admin:manage_devices'),
        ('ADMIN', 'admin:manage_settings'),
        ('ADMIN', 'admin:view_audit_log'),
        ('ADMIN', 'admin:manage_backups');

    -- DOCTOR
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('DOCTOR', 'clinical:view'),
        ('DOCTOR', 'clinical:prescribe'),
        ('DOCTOR', 'clinical:emergency_access'),
        ('DOCTOR', 'queue:view'),
        ('DOCTOR', 'patient:search');

    -- RECEPTION
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('RECEPTION', 'patient:search'),
        ('RECEPTION', 'patient:create'),
        ('RECEPTION', 'patient:view_full_phone'),
        ('RECEPTION', 'queue:view');

    -- SUPERVISOR
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('SUPERVISOR', 'queue:view'),
        ('SUPERVISOR', 'queue:override'),
        ('SUPERVISOR', 'roster:manage'),
        ('SUPERVISOR', 'patient:search');

    -- THERAPIST
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('THERAPIST', 'therapy:deliver'),
        ('THERAPIST', 'therapy:status_update'),
        ('THERAPIST', 'queue:view');

    -- ACCOUNTANT
    INSERT INTO role_permission (role_id, permission_code) VALUES
        ('ACCOUNTANT', 'queue:view');
    """)

    # 5. Create break_glass_log table (P0-AUTH-X, Section 5.2)
    op.execute("""
    CREATE TABLE break_glass_log (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        doctor_id VARCHAR(64) NOT NULL REFERENCES app_user(user_id),
        patient_id VARCHAR(64) NOT NULL,
        reason TEXT NOT NULL,
        reason_code VARCHAR(64),
        device_id VARCHAR(64) NOT NULL,
        accessed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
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

    op.execute("CREATE INDEX idx_break_glass_doctor ON break_glass_log(doctor_id);")
    op.execute("CREATE INDEX idx_break_glass_patient ON break_glass_log(patient_id);")

    # 6. Grant permissions to application role
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON permission TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON role_permission TO ayursutra_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON break_glass_log TO ayursutra_app;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS break_glass_log;")
    op.execute("DROP TABLE IF EXISTS role_permission;")
    op.execute("DROP TABLE IF EXISTS permission;")
