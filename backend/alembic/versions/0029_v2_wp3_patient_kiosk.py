"""Alembic Migration: V2-WP3 Patient Application & Kiosk Intake.

PRD Reference: AyurSutra PRD v2, Section 8, Section 12.3 & Section 15 (V2-WP3)
Defects AUD-09 to AUD-12:
- AUD-09: Multi-language kiosk intake and transliteration.
- AUD-10: Patient family accounts, OTP verification, and family member profiles.
- AUD-11: Pre-registration staging with DPDP 4-choice itemised consent and zero banned fields.
- AUD-12: 6-char booking reference, zero-PII QR pass, and DPDP rights/grievance ticketing.

Revision ID: 0029_v2_wp3_patient_kiosk
Revises: 0028_v2_wp2_clinical_safety
Create Date: 2026-11-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0029_v2_wp3_patient_kiosk"
down_revision: Union[str, None] = "0028_v2_wp2_clinical_safety"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create patient_family_account
    op.create_table(
        "patient_family_account",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("primary_phone", sa.String(15), nullable=False, unique=True),
        sa.Column("otp_hash", sa.String(255), nullable=True),
        sa.Column("otp_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("otp_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        # StandardModelMixin columns
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(32), nullable=True),
    )
    op.create_index("ix_patient_family_account_primary_phone", "patient_family_account", ["primary_phone"])

    # 2. Create patient_family_member
    op.create_table(
        "patient_family_member",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "family_group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("patient_family_account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(128), nullable=False),
        sa.Column("transliterated_name", sa.String(128), nullable=True),
        sa.Column("relationship", sa.String(32), nullable=False, server_default="SELF"),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("age_years", sa.Integer(), nullable=True),
        sa.Column("gender", sa.String(16), nullable=False),
        sa.Column(
            "linked_uhid",
            sa.String(16),
            sa.ForeignKey("patient.uhid", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("prereg_id", postgresql.UUID(as_uuid=True), nullable=True),
        # StandardModelMixin columns
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(32), nullable=True),
    )
    op.create_index("ix_patient_family_member_family_group_id", "patient_family_member", ["family_group_id"])
    op.create_index("ix_patient_family_member_linked_uhid", "patient_family_member", ["linked_uhid"])

    # 3. Create patient_preregistration
    op.create_table(
        "patient_preregistration",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("booking_ref", sa.String(6), nullable=False, unique=True),
        sa.Column("source_channel", sa.String(32), nullable=False, server_default="LAN_KIOSK"),
        sa.Column("mobile_phone", sa.String(15), nullable=False),
        sa.Column(
            "family_group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("patient_family_account.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "family_member_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("patient_family_member.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("payload_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("consent_snapshot_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "requested_department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("department.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("requested_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="SUBMITTED"),
        sa.Column(
            "linked_uhid",
            sa.String(16),
            sa.ForeignKey("patient.uhid", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "verified_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        # StandardModelMixin columns
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(32), nullable=True),
        sa.CheckConstraint(
            "booking_ref ~ '^[ACDEFGHJKMNPQRTUVWXY2346789]{6}$'",
            name="chk_prereg_booking_ref_format",
        ),
        sa.CheckConstraint(
            "NOT (payload_jsonb ?| array['aadhaar', 'caste', 'religion', 'uidai', 'Aadhaar', 'Caste', 'Religion'])",
            name="chk_prereg_no_banned_fields",
        ),
    )
    op.create_index("ix_patient_preregistration_booking_ref", "patient_preregistration", ["booking_ref"])
    op.create_index("ix_patient_preregistration_mobile_phone", "patient_preregistration", ["mobile_phone"])
    op.create_index("ix_patient_preregistration_status", "patient_preregistration", ["status"])
    op.create_index("ix_patient_preregistration_linked_uhid", "patient_preregistration", ["linked_uhid"])

    # 4. Create dpdp_rights_request
    op.create_table(
        "dpdp_rights_request",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ticket_no", sa.String(32), nullable=False, unique=True),
        sa.Column(
            "uhid",
            sa.String(16),
            sa.ForeignKey("patient.uhid", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("mobile_phone", sa.String(15), nullable=False),
        sa.Column("request_type", sa.String(32), nullable=False),
        sa.Column("details_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="SUBMITTED"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "resolved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        # StandardModelMixin columns
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("created_device", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_by", sa.String(128), nullable=False, server_default="system"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(64), nullable=True),
        sa.Column("void_reason_code", sa.String(32), nullable=True),
    )
    op.create_index("ix_dpdp_rights_request_ticket_no", "dpdp_rights_request", ["ticket_no"])
    op.create_index("ix_dpdp_rights_request_mobile_phone", "dpdp_rights_request", ["mobile_phone"])
    op.create_index("ix_dpdp_rights_request_uhid", "dpdp_rights_request", ["uhid"])

    # 5. Insert patient_app setting
    op.execute("""
        INSERT INTO setting (id, key, value, default_value, status, created_by, updated_by, version)
        VALUES (
            gen_random_uuid(),
            'patient_app',
            '{"enabled": true}',
            '{"enabled": false}',
            'confirmed',
            'system',
            'system',
            1
        )
        ON CONFLICT (key) DO UPDATE SET
            value = '{"enabled": true}',
            status = 'confirmed';
    """)


def downgrade() -> None:
    # Remove setting
    op.execute("DELETE FROM setting WHERE key = 'patient_app';")

    # Drop tables in reverse order of foreign key dependencies
    op.drop_table("dpdp_rights_request")
    op.drop_table("patient_preregistration")
    op.drop_table("patient_family_member")
    op.drop_table("patient_family_account")
