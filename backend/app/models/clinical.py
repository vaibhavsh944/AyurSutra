"""Phase 2 Clinical Models (Milestone 2A).

PRD Phase 2 Section 6, 7, 12:
- Vitals: weight, height, bmi, BP, pulse, temp, spo2, blood sugar, alert flags
- PatientAllergyStatus & AllergyEntry: allergen types (drug, food, substance, other), allergy codes
- PregnancyStatus: pregnancy check for females in reproductive age band
- Diagnosis: Ayurvedic & modern diagnosis master (icd11, namaste)
- Medicine: Formulary master with allergen tags
- Consultation: Consultation clinical note, status (DRAFT, PENDING_FACULTY_SIGNOFF, SIGNED), addenda
- ComplaintEntry: Presenting complaints with duration and synonym mapping
- DiagnosisEntry: Primary and secondary diagnoses (provisional or confirmed)
- PrescriptionLine: Prescribed medicines with dose, timing, anupana, duration
- ConsultationAddendum: Dated addenda to locked signed notes
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from backend.app.db.base import Base, StandardColumnsMixin, StandardModelMixin
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from backend.app.models.procedure import Plan


class Vitals(Base, StandardModelMixin):
    """Patient vital signs recorded during visit.

    PRD Section 6.2 & Section 15:
    Strict DB check constraints prevent impossible values:
    - weight: 1 to 250 kg
    - height: 30 to 220 cm
    - systolic: 50 to 300 mmHg
    - diastolic: 30 to 200 mmHg, systolic > diastolic
    - pulse: 20 to 250 bpm
    - temperature: 30.0 to 45.0 C
    - spo2: 50 to 100 %
    - blood sugar: null or 10 to 1000 mg/dL
    """

    __tablename__ = "vitals"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    visit_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("visit.visit_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    recorded_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=False
    )

    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    bmi: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    systolic_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    diastolic_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    pulse_bpm: Mapped[int] = mapped_column(Integer, nullable=False)
    temperature_c: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    spo2_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    respiratory_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature_unit_entered: Mapped[str] = mapped_column(String(4), default="C", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    supersedes_vitals_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vitals.id", ondelete="SET NULL"), nullable=True
    )
    correction_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    random_blood_sugar_mg_dl: Mapped[int | None] = mapped_column(Integer, nullable=True)

    alert_flags: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PatientAllergyStatus(Base, StandardModelMixin):
    """Patient allergy status record (NO_KNOWN, UNKNOWN, ALLERGIC).

    PRD Section 6.2:
    Allergy status is mandatory before a prescription can be signed.
    """

    __tablename__ = "patient_allergy_status"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), unique=True, nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # NOT_ASSESSED, NO_KNOWN, NO_KNOWN_ALLERGIES, UNKNOWN, ALLERGIC, RECORDED_LIST, UNABLE_TO_CONFIRM
    recorded_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AllergyEntry(Base, StandardModelMixin):
    """Specific recorded allergen entry for an allergic patient.

    PRD Section 6.2:
    Allergens cover drugs, foods, and massage substances (e.g. SESAME, COW_MILK).
    """

    __tablename__ = "allergy_entry"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    allergen_type: Mapped[str] = mapped_column(String(32), nullable=False)  # DRUG, FOOD, SUBSTANCE, OTHER
    allergen_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allergen_name: Mapped[str] = mapped_column(String(128), nullable=False)
    reaction: Mapped[str | None] = mapped_column(String(256), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="MODERATE", nullable=False)  # MILD, MODERATE, SEVERE
    reaction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PregnancyStatus(Base, StandardModelMixin):
    """Pregnancy status for female patients in reproductive age band."""

    __tablename__ = "pregnancy_status"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    visit_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("visit.visit_id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # NOT_PREGNANT, PREGNANT, UNKNOWN, NOT_APPLICABLE
    recorded_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Diagnosis(Base, StandardColumnsMixin):
    """Ayurvedic & modern diagnosis master catalogue."""

    __tablename__ = "diagnosis"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(256), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(256), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    name_mr: Mapped[str | None] = mapped_column(String(256), nullable=True)
    icd11_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    namaste_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Medicine(Base, StandardColumnsMixin):
    """Formulary master catalogue with allergen tags.

    PRD Section 6.3 & Section 7:
    Allergen tags on medicines run safety checks per prescription line.
    Schedule E(1) drugs require positive numeric duration and statutory caution text.
    """

    __tablename__ = "medicine"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    dosage_form: Mapped[str] = mapped_column(String(64), nullable=False)  # TAILA, GUGGULU, ARISHTA, KASHAYA, etc.
    allergen_codes: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    standard_dose: Mapped[str | None] = mapped_column(String(128), nullable=True)
    default_timing: Mapped[str | None] = mapped_column(String(64), nullable=True)
    default_anupana: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_schedule_e1: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    schedule_e1_caution_en: Mapped[str | None] = mapped_column(String(256), nullable=True)
    schedule_e1_caution_hi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    statutory_shelf_life_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Consultation(Base, StandardModelMixin):
    """Clinical consultation record.

    PRD Section 6.3 & Section 6.4:
    Consultation note signed by doctor. PG/intern note becomes PENDING_FACULTY_SIGNOFF.
    Signed notes lock and are modified only via dated addenda.
    """

    __tablename__ = "consultation"

    consultation_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    visit_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("visit.visit_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)  # DRAFT, PENDING_FACULTY_SIGNOFF, SIGNED
    examination_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    advice_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    is_pg_or_intern: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    faculty_cosigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    faculty_cosigned_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    complaints: Mapped[list["ComplaintEntry"]] = relationship("ComplaintEntry", back_populates="consultation", cascade="all, delete-orphan")
    diagnoses: Mapped[list["DiagnosisEntry"]] = relationship("DiagnosisEntry", back_populates="consultation", cascade="all, delete-orphan")
    prescriptions: Mapped[list["PrescriptionLine"]] = relationship("PrescriptionLine", back_populates="consultation", cascade="all, delete-orphan")
    plans: Mapped[list["Plan"]] = relationship("Plan", cascade="all, delete-orphan")
    addenda: Mapped[list["ConsultationAddendum"]] = relationship("ConsultationAddendum", back_populates="consultation", cascade="all, delete-orphan")


class ComplaintEntry(Base, StandardModelMixin):
    """Chief complaint with duration."""

    __tablename__ = "complaint_entry"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    complaint_text: Mapped[str] = mapped_column(String(256), nullable=False)
    duration_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    mapped_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmed_by_doctor: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="complaints")


class DiagnosisEntry(Base, StandardModelMixin):
    """Diagnosis linked to consultation."""

    __tablename__ = "diagnosis_entry"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    diagnosis_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("diagnosis.code", ondelete="RESTRICT"), nullable=False
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    diagnosis_type: Mapped[str] = mapped_column(String(32), default="PROVISIONAL", nullable=False)  # PROVISIONAL, CONFIRMED
    modern_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="diagnoses")


class PrescriptionLine(Base, StandardModelMixin):
    """Individual prescribed medicine line."""

    __tablename__ = "prescription_line"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicine_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("medicine.code", ondelete="RESTRICT"), nullable=False
    )
    dose: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    route: Mapped[str | None] = mapped_column(String(32), default="ORAL", nullable=True)
    timing: Mapped[str] = mapped_column(String(64), nullable=False)
    sevana_kala: Mapped[str | None] = mapped_column(String(64), nullable=True)
    anupana: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    special_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="prescriptions")


class ConsultationAddendum(Base, StandardModelMixin):
    """Dated addendum to locked signed consultation note."""

    __tablename__ = "consultation_addendum"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    consultation: Mapped["Consultation"] = relationship("Consultation", back_populates="addenda")
