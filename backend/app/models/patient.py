"""Phase 1 Patient, Contact, Attendant, Address, and Alias Models.

PRD Section 4.3, Section 4.8, Section 5.5, Section 5.7, Section 8, Section 11 (WP1.2):
- Patient: Core demographic record. UHID unique, never reused. No Aadhaar/caste/religion.
- PatientAlias: Created at merge, links alias UHID to survivor.
- PatientContact: Historical phone contact list. Closed with valid_to, never deleted.
- Attendant: Attendants and guardians for minors and vulnerable patients.
- PatientAddress: Standard location hierarchy reference plus optional free-text village.
- AdminVillageApproval: Free-text village entries awaiting admin approval/mapping.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Patient(Base, StandardModelMixin):
    """Core patient demographic record.

    PRD Section 4.3 & Section 8:
    UHID unique, never reused.
    Stored with original script name, transliteration, and phonetic search key.
    """

    __tablename__ = "patient"
    __table_args__ = (
        CheckConstraint(
            "uhid ~ '^AS-([0-9]{8}|[0-9]{2,6}-[0-9]{6}-[0-9])$'",
            name="chk_patient_uhid_format",
        ),
    )

    uhid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name_original: Mapped[str] = mapped_column(String(256), nullable=False)
    name_latin: Mapped[str] = mapped_column(String(256), nullable=False)
    name_latin_status: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    phonetic_key: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    father_husband_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    gender: Mapped[str] = mapped_column(String(32), nullable=False)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    dob_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    estimated_age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_age_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    no_phone_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language: Mapped[str] = mapped_column(String(16), default="kn", nullable=False)
    instruction_format: Mapped[str] = mapped_column(String(32), default="TEXT", nullable=False)
    referral_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blood_group: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE", nullable=False, index=True)
    merged_into_uhid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    contacts: Mapped[list["PatientContact"]] = relationship(
        "PatientContact", back_populates="patient", cascade="all, delete-orphan"
    )
    attendants: Mapped[list["Attendant"]] = relationship(
        "Attendant", back_populates="patient", cascade="all, delete-orphan"
    )
    addresses: Mapped[list["PatientAddress"]] = relationship(
        "PatientAddress", back_populates="patient", cascade="all, delete-orphan"
    )
    aliases: Mapped[list["PatientAlias"]] = relationship("PatientAlias", back_populates="patient")

    @property
    def full_name(self) -> str:
        return self.name_original or self.name_latin or ""

    @property
    def primary_language(self) -> str:
        return self.language or "en"


class PatientAlias(Base, StandardModelMixin):
    """Alias UHID pointing to a survivor record following merge.

    PRD Section 5.5: Searching an alias UHID opens the survivor.
    """

    __tablename__ = "patient_alias"

    alias_uhid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(256), nullable=False)
    merged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    patient: Mapped["Patient"] = relationship("Patient", back_populates="aliases")


class PatientContact(Base, StandardModelMixin):
    """Patient phone contact history.

    PRD Section 4.3 & Section 4.8:
    A changed phone number adds a contact row and closes the old one (valid_to).
    Phone history is kept, never overwritten.
    """

    __tablename__ = "patient_contact"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False, index=True
    )
    phone: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    whose_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="contacts")


class Attendant(Base, StandardModelMixin):
    """Attendant, guardian or legal representative for a patient.

    PRD Section 4.3: Required for under 18, over 65, or unable to answer.
    """

    __tablename__ = "attendant"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    relation: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(15), nullable=True)
    is_legal_representative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="attendants")


class PatientAddress(Base, StandardModelMixin):
    """Patient geographical address hierarchy link.

    PRD Section 4.3 & Section 5.7:
    Linked to official state, district, taluka, and village.
    If village is Other, free_text_village is stored.
    """

    __tablename__ = "patient_address"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False, index=True
    )
    state_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_state.id"), nullable=False
    )
    district_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_district.id"), nullable=False
    )
    taluka_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_taluka.id"), nullable=False
    )
    village_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_village.id"), nullable=True
    )
    free_text_village: Mapped[str | None] = mapped_column(String(256), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    address_line: Mapped[str | None] = mapped_column(String(256), nullable=True)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="addresses")


class AdminVillageApproval(Base, StandardModelMixin):
    """Free-text village submitted by reception awaiting Admin review/mapping.

    PRD Section 5.7: A typed Other goes to an Admin approval list.
    """

    __tablename__ = "admin_village_approval"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False
    )
    free_text_village: Mapped[str] = mapped_column(String(256), nullable=False)
    taluka_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_taluka.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    mapped_village_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_village.id"), nullable=True
    )


class DuplicateDecision(Base, StandardModelMixin):
    """Audit log of duplicate check decisions made at New Patient registration.

    PRD Section 5.3 & Section 8:
    Records matched patient, score, choice (SAME_PERSON, DIFFERENT_PERSON), and reason.
    """

    __tablename__ = "duplicate_decision"

    patient_uhid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    matched_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    choice: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(256), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)


class PatientMergeLog(Base, StandardModelMixin):
    """Patient merge tracking log.

    PRD Section 5.5:
    - Retains moved record IDs (visits, contacts, attendants, consents, addresses)
    - Reversible within unmerge window (30 days)
    """

    __tablename__ = "patient_merge_log"

    survivor_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid"), nullable=False, index=True
    )
    retiring_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(String(256), nullable=False)
    moved_record_ids: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    is_undone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    undone_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    undone_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
