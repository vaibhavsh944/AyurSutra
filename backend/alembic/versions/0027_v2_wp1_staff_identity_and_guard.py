"""V2-WP1: Staff Identity, Credential Profile Fields, Department Table, and Production Guard.

Revision ID: 0027_v2_wp1_staff_identity
Revises: 0026_phase5_ai_on_real_data
Create Date: 2026-11-23 23:00:00.000000

Includes:
- app_user extensions:
  - must_change_password, job_title, cadre, qualifications, council_reg_number,
    reg_valid_until, supervising_faculty_id, in_approval_group, department_id,
    consultation_room_id, therapist_gender, max_sessions_per_shift, attendance_status,
    signature_attachment_id, is_bootstrap_default, biometric_emp_code.
  - Backfills cadre and must_change_password from legacy fields.
- department master table:
  - code, names_i18n, opd_room_prefix, has_ipd_ward, active, standard columns.
- V2 permissions:
  - user:manage, pharmacy:dispense, oil:manage, ipd:admit, ipd:round,
    lab:order, lab:result, patient_app:self, prereg:view, prereg:verify,
    dpdp:manage, report:quality.
  - Assigns user:manage to ADMIN.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0027_v2_wp1_staff_identity"
down_revision: Union[str, None] = "0026_phase5_ai_on_real_data"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add new columns to app_user (Additive migrations only)
    op.add_column("app_user", sa.Column("must_change_password", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("app_user", sa.Column("job_title", sa.String(length=128), nullable=True))
    op.add_column("app_user", sa.Column("cadre", sa.String(length=32), nullable=True))
    op.add_column("app_user", sa.Column("qualifications", sa.String(length=256), nullable=True))
    op.add_column("app_user", sa.Column("council_reg_number", sa.String(length=64), nullable=True))
    op.add_column("app_user", sa.Column("reg_valid_until", sa.Date(), nullable=True))
    op.add_column("app_user", sa.Column("supervising_faculty_id", sa.String(length=64), nullable=True))
    op.add_column("app_user", sa.Column("in_approval_group", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("app_user", sa.Column("department_id", sa.String(length=64), nullable=True))
    op.add_column("app_user", sa.Column("consultation_room_id", sa.String(length=64), nullable=True))
    op.add_column("app_user", sa.Column("therapist_gender", sa.String(length=16), nullable=True))
    op.add_column("app_user", sa.Column("max_sessions_per_shift", sa.Integer(), server_default="6", nullable=False))
    op.add_column("app_user", sa.Column("attendance_status", sa.String(length=32), server_default="PRESENT", nullable=False))
    op.add_column("app_user", sa.Column("signature_attachment_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("app_user", sa.Column("is_bootstrap_default", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("app_user", sa.Column("biometric_emp_code", sa.String(length=64), nullable=True))

    # Backfill must_change_password from legacy must_change_pin
    op.execute("UPDATE app_user SET must_change_password = must_change_pin WHERE must_change_pin IS NOT NULL;")

    # Backfill cadre from legacy doctor_attributes JSONB
    op.execute("""
        UPDATE app_user
        SET cadre = 'FACULTY'
        WHERE role_id = 'DOCTOR' AND doctor_attributes->>'is_faculty' = 'true';
    """)
    op.execute("""
        UPDATE app_user
        SET cadre = 'PG_SCHOLAR'
        WHERE role_id = 'DOCTOR' AND doctor_attributes->>'is_pg_or_intern' = 'true';
    """)
    op.execute("""
        UPDATE app_user
        SET cadre = 'MEDICAL_OFFICER'
        WHERE role_id = 'DOCTOR' AND cadre IS NULL;
    """)

    # Backfill in_approval_group from doctor_attributes
    op.execute("""
        UPDATE app_user
        SET in_approval_group = true
        WHERE role_id = 'DOCTOR' AND doctor_attributes->>'in_approval_group' = 'true';
    """)

    # Add CHECK constraint: PG and Intern must have supervising faculty and end_date if active
    op.execute("""
        ALTER TABLE app_user
        ADD CONSTRAINT chk_pg_intern_supervision
        CHECK (
            cadre NOT IN ('PG_SCHOLAR', 'INTERN')
            OR (supervising_faculty_id IS NOT NULL AND end_date IS NOT NULL)
            OR active = false
        );
    """)

    # 2. Create department table
    op.create_table(
        "department",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(length=64), unique=True, nullable=False, index=True),
        sa.Column("names_i18n", postgresql.JSONB(), nullable=False),
        sa.Column("opd_room_prefix", sa.String(length=32), nullable=True),
        sa.Column("has_ipd_ward", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        # Standard tracking columns
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_device", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(length=64), nullable=True),
        sa.Column("void_reason_code", sa.String(length=64), nullable=True),
    )

    # Seed core department rows
    op.execute("""
        INSERT INTO department (code, names_i18n, opd_room_prefix, has_ipd_ward, active, created_by, created_device)
        VALUES
        ('KAYACHIKITSA', '{"en": "Kayachikitsa (General Medicine)", "kn": "ಕಾಯಚಿಿಕಿತ್ಸಾ", "hi": "कायचिकित्सा", "mr": "कायचिकित्सा"}'::jsonb, 'KC-', true, true, 'system', 'system'),
        ('PANCHAKARMA', '{"en": "Panchakarma Department", "kn": "ಪಂಚಕರ್ಮ ವಿಭಾಗ", "hi": "पंचकर्म विभाग", "mr": "पंचकर्म विभाग"}'::jsonb, 'PK-', true, true, 'system', 'system'),
        ('SHALYA_TANTRA', '{"en": "Shalya Tantra (Surgery)", "kn": "ಶಲ್ಯ ತಂತ್ರ", "hi": "शल्य तंत्र", "mr": "शल्य तंत्र"}'::jsonb, 'ST-', true, true, 'system', 'system'),
        ('SHALAKYA_TANTRA', '{"en": "Shalakya Tantra (ENT & Eye)", "kn": "ಶಾಲಾಕ್ಯ ತಂತ್ರ", "hi": "शालाक्य तंत्र", "mr": "शालाक्य तंत्र"}'::jsonb, 'SK-', false, true, 'system', 'system'),
        ('PRASUTI_STRI', '{"en": "Prasuti & Stri Roga (Obstetrics & Gynaecology)", "kn": "ಪ್ರಸೂತಿ ಮತ್ತು ಸ್ತ್ರೀರೋಗ", "hi": "प्रसूति एवं स्त्री रोग", "mr": "प्रसूती आणि स्त्रीरोग"}'::jsonb, 'PS-', true, true, 'system', 'system'),
        ('KAUMARABHRITYA', '{"en": "Kaumarabhritya (Paediatrics)", "kn": "ಕೌಮಾರಭೃತ್ಯ", "hi": "कौमारभृत्य", "mr": "कौमारभृत्य"}'::jsonb, 'KB-', false, true, 'system', 'system')
        ON CONFLICT (code) DO NOTHING;
    """)

    # 3. Add V2 permissions
    v2_permissions = [
        ("user:manage", "Create, edit, reset, and disable named hospital staff"),
        ("pharmacy:dispense", "Dispense prescribed medications with FEFO and Schedule E1 caution"),
        ("oil:manage", "Manage hospital oil store and patient-brought oil custody"),
        ("ipd:admit", "Admit patient, allocate bed, and manage inpatient stay"),
        ("ipd:round", "Record inpatient doctor rounds and nursing charts"),
        ("lab:order", "Order laboratory tests from master catalogue"),
        ("lab:result", "Log specimen receipt and enter laboratory test results"),
        ("patient_app:self", "Patient self-registration, booking pass, and dashboard access"),
        ("prereg:view", "View online arrivals queue and pre-registration details"),
        ("prereg:verify", "Verify patient identity and approve check-in"),
        ("dpdp:manage", "Manage DPDP patient rights requests and privacy notices"),
        ("report:quality", "Access quality indicators and statutory compliance registers"),
    ]

    for code, desc in v2_permissions:
        op.execute(f"""
            INSERT INTO permission (code, description)
            VALUES ('{code}', '{desc}')
            ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description;
        """)

    # Assign user:manage to ADMIN role
    op.execute("""
        INSERT INTO role_permission (role_id, permission_code)
        VALUES ('ADMIN', 'user:manage')
        ON CONFLICT DO NOTHING;
    """)

    # Assign prereg permissions to RECEPTION role
    op.execute("""
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
        ('RECEPTION', 'prereg:view'),
        ('RECEPTION', 'prereg:verify')
        ON CONFLICT DO NOTHING;
    """)

    # Assign quality report to ADMIN and SUPERVISOR
    op.execute("""
        INSERT INTO role_permission (role_id, permission_code)
        VALUES
        ('ADMIN', 'report:quality'),
        ('SUPERVISOR', 'report:quality')
        ON CONFLICT DO NOTHING;
    """)


def downgrade() -> None:
    # Remove permissions
    op.execute("""
        DELETE FROM role_permission WHERE permission_code IN (
            'user:manage', 'pharmacy:dispense', 'oil:manage', 'ipd:admit', 'ipd:round',
            'lab:order', 'lab:result', 'patient_app:self', 'prereg:view', 'prereg:verify',
            'dpdp:manage', 'report:quality'
        );
        DELETE FROM permission WHERE code IN (
            'user:manage', 'pharmacy:dispense', 'oil:manage', 'ipd:admit', 'ipd:round',
            'lab:order', 'lab:result', 'patient_app:self', 'prereg:view', 'prereg:verify',
            'dpdp:manage', 'report:quality'
        );
    """)

    # Drop department table
    op.drop_table("department")

    # Drop constraint and columns on app_user
    op.execute("ALTER TABLE app_user DROP CONSTRAINT IF EXISTS chk_pg_intern_supervision;")
    for col in [
        "biometric_emp_code",
        "is_bootstrap_default",
        "signature_attachment_id",
        "attendance_status",
        "max_sessions_per_shift",
        "therapist_gender",
        "consultation_room_id",
        "department_id",
        "in_approval_group",
        "supervising_faculty_id",
        "reg_valid_until",
        "council_reg_number",
        "qualifications",
        "cadre",
        "job_title",
        "must_change_password",
    ]:
        op.drop_column("app_user", col)
