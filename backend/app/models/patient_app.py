"""Patient App and Kiosk Pre-Registration Models.

PRD Section 8 & Section 12.3 (V2-WP3):
- patient_family_account: Family account bound to mobile phone with OTP verification.
- patient_family_member: Family members managed under a single primary phone.
- patient_preregistration: Pre-registration records staged for Reception verification.
- dpdp_rights_request: DPDP Act 2023 statutory rights, grievance, and consent requests.
"""

from datetime import date, datetime
from typing import Any
import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship as orm_relationship


class PatientFamilyAccount(Base, StandardModelMixin):
    """Family account grouping multiple patient profiles under a primary phone and/or Gmail."""
    __tablename__ = "patient_family_account"

    primary_phone: Mapped[str | None] = mapped_column(
        String(15),
        unique=True,
        nullable=True,
        index=True,
        comment="Primary mobile number ^[6-9][0-9]{9}$",
    )
    primary_email: Mapped[str | None] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        index=True,
        comment="Verified Google/Gmail email address",
    )
    google_uid: Mapped[str | None] = mapped_column(
        String(128),
        unique=True,
        nullable=True,
        index=True,
        comment="Firebase / Google OAuth subject UID",
    )
    display_name: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="Display name from Google profile or user entry",
    )
    last_login_provider: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PHONE_OTP",
        comment="PHONE_OTP, FIREBASE_PHONE, GOOGLE_OAUTH",
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    otp_hash: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Hashed 6-digit OTP",
    )
    otp_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="OTP expiration timestamp",
    )
    otp_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp of successful OTP verification",
    )
    language: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="en",
        comment="Selected language (en, kn, hi, mr)",
    )
    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether family account is active",
    )

    members: Mapped[list["PatientFamilyMember"]] = orm_relationship(
        "PatientFamilyMember",
        back_populates="account",
        cascade="all, delete-orphan",
    )
    email_history: Mapped[list["PatientEmailHistory"]] = orm_relationship(
        "PatientEmailHistory",
        back_populates="account",
        cascade="all, delete-orphan",
    )


class PatientEmailHistory(Base, StandardModelMixin):
    """Immutable history of linked Gmail / email addresses and Google sign-in timestamps."""
    __tablename__ = "patient_email_history"

    family_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_family_account.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_uhid: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey("patient.uhid", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    google_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="GOOGLE_OAUTH")
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    logged_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped["PatientFamilyAccount"] = orm_relationship(
        "PatientFamilyAccount",
        back_populates="email_history",
    )


class PatientFamilyMember(Base, StandardModelMixin):
    """Individual family member profile managed under a family account."""
    __tablename__ = "patient_family_member"

    family_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_family_account.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="Full name in user's preferred script",
    )
    transliterated_name: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="English transliterated name for hospital records",
    )
    relationship: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="SELF",
        comment="Relationship to account holder: SELF, SPOUSE, CHILD, PARENT, OTHER",
    )
    date_of_birth: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )
    age_years: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    gender: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="MALE, FEMALE, OTHER",
    )
    linked_uhid: Mapped[str | None] = mapped_column(
        String(16),
        ForeignKey("patient.uhid", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Linked permanent hospital UHID once verified",
    )
    prereg_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        comment="Most recent pre-registration id",
    )

    account: Mapped["PatientFamilyAccount"] = orm_relationship(
        "PatientFamilyAccount",
        back_populates="members",
    )


class PatientPreregistration(Base, StandardModelMixin):
    """Pre-registration record submitted from Patient App or Kiosk Intake."""
    __tablename__ = "patient_preregistration"

    booking_ref: Mapped[str] = mapped_column(
        String(6),
        unique=True,
        nullable=False,
        index=True,
        comment="6-character booking reference from alphabet ACDEFGHJKMNPQRTUVWXY2346789",
    )
    source_channel: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="LAN_KIOSK",
        comment="LAN_KIOSK, RELAY_WEB, ABDM_SCAN",
    )
    mobile_phone: Mapped[str] = mapped_column(
        String(15),
        nullable=False,
        index=True,
        comment="Patient contact mobile phone",
    )
    family_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_family_account.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    family_member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_family_member.id", ondelete="SET NULL"),
        nullable=True,
    )
    payload_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Structured demographic & intake payload (Aadhaar, caste, religion strictly banned)",
    )
    consent_snapshot_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="DPDP itemised consent choices snapshot",
    )
    requested_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("department.id", ondelete="SET NULL"),
        nullable=True,
    )
    requested_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="Requested consultation date",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="SUBMITTED",
        index=True,
        comment="SUBMITTED, ARRIVED_LOBBY, VERIFIED_CHECKED_IN, EXPIRED, VOIDED",
    )
    linked_uhid: Mapped[str | None] = mapped_column(
        String(16),
        ForeignKey("patient.uhid", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="UHID assigned or linked during check-in",
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="SET NULL"),
        nullable=True,
        comment="Staff user ID who verified and checked in the pre-registration",
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "booking_ref ~ '^[ACDEFGHJKMNPQRTUVWXY2346789]{6}$'",
            name="chk_prereg_booking_ref_format",
        ),
        CheckConstraint(
            "NOT (payload_jsonb ?| array['aadhaar', 'caste', 'religion', 'uidai', 'Aadhaar', 'Caste', 'Religion'])",
            name="chk_prereg_no_banned_fields",
        ),
    )


class DpdpRightsRequest(Base, StandardModelMixin):
    """DPDP Act 2023 statutory rights, grievance, and consent requests."""
    __tablename__ = "dpdp_rights_request"

    ticket_no: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Ticket tracking number (DPDP-YYMMDD-XXXX)",
    )
    uhid: Mapped[str | None] = mapped_column(
        String(16),
        ForeignKey("patient.uhid", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    mobile_phone: Mapped[str] = mapped_column(
        String(15),
        nullable=False,
        index=True,
    )
    request_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="ACCESS, CORRECTION, ERASURE, NOMINATION, GRIEVANCE, CONSENT_WITHDRAWAL",
    )
    details_jsonb: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Request specific details and payload",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="SUBMITTED",
        comment="SUBMITTED, IN_REVIEW, RESOLVED, REJECTED",
    )
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Statutory resolution ceiling timestamp",
    )
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolution_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )


class PatientPrakritiIntake(Base, StandardModelMixin):
    """Patient-submitted pre-consultation NIMHANS Prakriti questionnaire responses."""

    __tablename__ = "patient_prakriti_intake"
    __table_args__ = (
        CheckConstraint(
            "who_answered IN ('PATIENT', 'ATTENDANT')",
            name="chk_prakriti_intake_who_answered",
        ),
    )

    prereg_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_preregistration.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="system",
        server_default="system",
        index=True,
    )
    updated_by: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="system",
        server_default="system",
    )
    visit_id: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    uhid: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    form_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="NIMHANS_BPI_V1",
        server_default="NIMHANS_BPI_V1",
    )
    answers: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )
    who_answered: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )
    acute_illness: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    language: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="en",
        server_default="en",
    )
    is_consumed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    consumed_by: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )


class PatientNotification(Base, StandardModelMixin):
    """Persistent patient-facing progress, next-step & schedule change notifications."""
    __tablename__ = "patient_notification"

    uhid: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("patient.uhid", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("session.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="NEXT_STEP")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    action_target: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
