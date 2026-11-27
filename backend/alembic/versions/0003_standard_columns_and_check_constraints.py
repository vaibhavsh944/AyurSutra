"""Create foundational tables with standard columns, void pattern, and CHECK rules.

Revision ID: 0003_constraints
Revises: 0002_roles
Create Date: 2026-11-22

PRD Section 6.2:
- P0-DB-3: Standard columns on every business table:
  id, created_at, created_by, created_device, updated_at, updated_by, version (integer).
- P0-DB-4: Void-with-reason pattern: voided_at, voided_by, void_reason_code.
- P0-DB-5: Database CHECK constraints:
  1. Phone matches ^\\+91[6-9][0-9]{9}$
  2. Age between 0 and 120
  3. End time not before start time (end_time >= start_time)
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "0003_constraints"
down_revision: str | None = "0002_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. reason_code table
    op.create_table(
        "reason_code",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("created_by", sa.String(64), nullable=True, index=True),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(64), nullable=True),
        sa.Column("list", sa.String(64), nullable=False, index=True),
        sa.Column("code", sa.String(64), nullable=False, index=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("translations", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=True),
        sa.UniqueConstraint("list", "code", name="uq_reason_code_list_code"),
    )

    # 2. setting table
    op.create_table(
        "setting",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("created_by", sa.String(64), nullable=True, index=True),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(64), nullable=True),
        sa.Column("key", sa.String(128), unique=True, nullable=False, index=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("default_value", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), server_default="assumed", nullable=False),
        sa.Column("confirmed_by", sa.String(64), nullable=True),
        sa.Column("confirmed_on", sa.DateTime(timezone=True), nullable=True),
    )

    # 3. login_session table
    op.create_table(
        "login_session",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("created_by", sa.String(64), nullable=True, index=True),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(64), nullable=True),
        sa.Column("user_id", sa.String(64), nullable=False, index=True),
        sa.Column("device_id", sa.String(64), nullable=False, index=True),
        sa.Column(
            "started",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("ended", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(64), nullable=True),
        sa.CheckConstraint("ended IS NULL OR ended >= started", name="check_session_time_order"),
    )

    # 4. business_record table (demonstrating all P0-DB-3, P0-DB-4, P0-DB-5 rules)
    op.create_table(
        "business_record",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("created_by", sa.String(64), nullable=True, index=True),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(64), nullable=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("phone", sa.String(15), nullable=False, index=True),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.String(256), nullable=True),
        sa.CheckConstraint("phone ~ '^\\+91[6-9][0-9]{9}$'", name="check_business_record_phone"),
        sa.CheckConstraint("age >= 0 AND age <= 120", name="check_business_record_age"),
        sa.CheckConstraint("end_time >= start_time", name="check_business_record_time_range"),
    )

    # Explicitly grant DML permissions to ayursutra_app
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ayursutra_app;"
    )


def downgrade() -> None:
    op.drop_table("business_record")
    op.drop_table("login_session")
    op.drop_table("setting")
    op.drop_table("reason_code")
