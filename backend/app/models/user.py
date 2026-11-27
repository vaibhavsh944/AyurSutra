"""Application User Model.

PRD Section 6.3 (P0-AUTH-1, P0-AUTH-2, P0-AUTH-8) & Section 7:
- Table app_user: user_id, name, role_id, language, active, end_date,
  doctor attributes, pin_hash, failed_count, locked_until, must_change_pin.
"""

from datetime import date, datetime
from typing import Any
import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class AppUser(Base, StandardModelMixin):
    __tablename__ = "app_user"

    user_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique user login identifier",
    )

    name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    role_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("role.role_id"),
        nullable=False,
        index=True,
    )

    language: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="en",
        comment="Screen language: en, kn, hi, mr",
    )

    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        index=True,
        comment="Enforced automatically; account stops working on this date",
    )

    doctor_attributes: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    pin_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Argon2id password/PIN hash",
    )

    failed_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Consecutive wrong tries counter; 5 locks account for 10 min",
    )

    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when lockout expires",
    )

    must_change_pin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if PIN was reset and forces new PIN at next login",
    )

    on_duty: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="PRD Section 5: on_duty flag on DOCTOR accounts decides who receives adverse event alerts",
    )

    must_change_password: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if temporary credential issued and forces private password change on next sign-in",
    )

    job_title: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="Job title displayed on hospital screens and prescription prints",
    )

    cadre: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        comment="Doctor cadre: HOD, FACULTY, MEDICAL_OFFICER, PG_SCHOLAR, INTERN",
    )

    qualifications: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True,
        comment="Academic degrees printed on official prescription sheet (e.g. BAMS, MD (Ayu))",
    )

    council_reg_number: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="State/National Board Ayurvedic Medical Registration Number",
    )

    reg_valid_until: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Medical council registration validity date",
    )

    supervising_faculty_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Supervising faculty staff ID for PG scholars and interns",
    )

    in_approval_group: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Designated senior doctor with authority to co-sign high-risk contraindications",
    )

    department_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Assigned clinical or operational department code",
    )

    consultation_room_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Assigned consultation room resource code",
    )

    therapist_gender: Mapped[str | None] = mapped_column(
        String(16),
        nullable=True,
        comment="Gender of therapist (MALE/FEMALE) for protocol gender-matching",
    )

    max_sessions_per_shift: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=6,
        comment="Maximum therapy sessions allowed per shift",
    )

    attendance_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PRESENT",
        comment="Daily attendance status: PRESENT, ON_LEAVE, ABSENT",
    )

    signature_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        comment="Uploaded digital signature scan for prescription and discharge summary",
    )

    is_bootstrap_default: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if created during system setup; production guard blocks if active in PRODUCTION",
    )

    biometric_emp_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Hospital employee biometric identification code",
    )
