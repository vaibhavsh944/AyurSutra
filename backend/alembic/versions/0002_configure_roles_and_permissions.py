"""Configure database roles, ownership, and least-privilege permissions.

Revision ID: 0002_roles
Revises: 0001_extensions
Create Date: 2026-11-22

PRD Section 6.2 (P0-DB-2):
- Two database roles: an owner role (ayursutra_owner) that runs migrations,
  and an application role (ayursutra_app) with no right to alter tables.
- Default privileges configured so newly created tables grant DML to ayursutra_app.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_roles"
down_revision: str | None = "0001_extensions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Ensure roles exist (idempotent PL/pgSQL block)
    op.execute("""
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ayursutra_owner') THEN
            CREATE ROLE ayursutra_owner WITH LOGIN PASSWORD 'ayursutra_owner_pass';
        END IF;

        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ayursutra_app') THEN
            CREATE ROLE ayursutra_app WITH LOGIN PASSWORD 'ayursutra_app_pass';
        END IF;
    END $$;
    """)

    # Grant database connection rights
    op.execute("GRANT CONNECT ON DATABASE ayursutra TO ayursutra_owner;")
    op.execute("GRANT CONNECT ON DATABASE ayursutra TO ayursutra_app;")

    # Assign schema ownership to owner role
    op.execute("ALTER SCHEMA public OWNER TO ayursutra_owner;")
    op.execute("GRANT USAGE, CREATE ON SCHEMA public TO ayursutra_owner;")

    # Application role: USAGE only on schema, CANNOT create tables
    op.execute("GRANT USAGE ON SCHEMA public TO ayursutra_app;")
    op.execute("REVOKE CREATE ON SCHEMA public FROM ayursutra_app;")
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC;")

    # Set default privileges for tables created by owner
    op.execute("""
    ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
        GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ayursutra_app;
    """)
    op.execute("""
    ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
        GRANT USAGE, SELECT ON SEQUENCES TO ayursutra_app;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
        REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM ayursutra_app;
    """)
    op.execute("""
    ALTER DEFAULT PRIVILEGES FOR ROLE ayursutra_owner IN SCHEMA public
        REVOKE USAGE, SELECT ON SEQUENCES FROM ayursutra_app;
    """)
    op.execute("REVOKE USAGE ON SCHEMA public FROM ayursutra_app;")
