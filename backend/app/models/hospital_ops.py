"""Phase 5 Hospital Operations Models: IPD Wards/Beds, Nursing MAR/Tasks, Diet & Samsarjana, Discharge & Follow-Up."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Ward(Base, StandardModelMixin):
    __tablename__ = "ward"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    gender_restriction: Mapped[str] = mapped_column(String(16), nullable=False, default="ANY")
    floor: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")

    beds: Mapped[list["Bed"]] = relationship("Bed", back_populates="ward")


class Bed(Base, StandardModelMixin):
    __tablename__ = "bed"

    bed_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    ward_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ward.id", ondelete="CASCADE"), nullable=False)
    bed_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AVAILABLE")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    ward: Mapped["Ward"] = relationship("Ward", back_populates="beds")


class IpdAdmission(Base, StandardModelMixin):
    __tablename__ = "ipd_admission"

    admission_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    bed_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bed.id"), nullable=False)
    attending_doctor_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    department_code: Mapped[str] = mapped_column(String(32), nullable=False, default="PANCHAKARMA")
    admission_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ADMITTED")
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    bed: Mapped["Bed"] = relationship("Bed")


class NurseObservation(Base, StandardModelMixin):
    __tablename__ = "nurse_observation"

    admission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id", ondelete="CASCADE"), nullable=False
    )
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    nurse_id: Mapped[str] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    systolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diastolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pulse_bpm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    spo2_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    respiratory_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intake_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shift_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicationAdminLog(Base, StandardModelMixin):
    __tablename__ = "medication_admin_log"

    admission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id", ondelete="CASCADE"), nullable=False
    )
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dose: Mapped[str] = mapped_column(String(64), nullable=False)
    route: Mapped[str] = mapped_column(String(32), nullable=False, default="ORAL")
    scheduled_time: Mapped[str | None] = mapped_column(String(64), nullable=True)
    administered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    administered_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SCHEDULED")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class NursingTask(Base, StandardModelMixin):
    __tablename__ = "nursing_task"

    admission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id", ondelete="CASCADE"), nullable=False
    )
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    task_title: Mapped[str] = mapped_column(String(160), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, default="GENERAL_CARE")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DietPlan(Base, StandardModelMixin):
    __tablename__ = "diet_plan"

    plan_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id"), nullable=True
    )
    shuddhi_assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shuddhi_assessment.id"), nullable=True
    )
    plan_type: Mapped[str] = mapped_column(String(32), nullable=False, default="SAMSARJANA_KRAMA")
    shuddhi_grade: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    annakala_count: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    meals_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    prescribed_by: Mapped[str] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")


class DischargeSummary(Base, StandardModelMixin):
    __tablename__ = "discharge_summary"

    discharge_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    admission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    doctor_id: Mapped[str] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=False)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    diagnosis_summary: Mapped[str] = mapped_column(Text, nullable=False)
    treatment_given: Mapped[str] = mapped_column(Text, nullable=False)
    panchakarma_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    discharge_medications: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    diet_advice: Mapped[str | None] = mapped_column(Text, nullable=True)
    followup_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    followup_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    billing_clearance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="CLEARED")
    billing_cleared_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nursing_clearance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")


class FollowUpPlan(Base, StandardModelMixin):
    __tablename__ = "followup_plan"

    followup_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    patient_uhid: Mapped[str] = mapped_column(String(64), ForeignKey("patient.uhid"), nullable=False)
    consultation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id"), nullable=True
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ipd_admission.id"), nullable=True
    )
    recommended_date: Mapped[date] = mapped_column(Date, nullable=False)
    department_code: Mapped[str] = mapped_column(String(32), nullable=False, default="KAYACHIKITSA")
    doctor_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    linked_visit_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
