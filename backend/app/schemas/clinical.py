"""Phase 2 Clinical Schemas (Milestone 2A).

PRD Section 6, 7, 12:
- DoctorQueueItem: Checked-in visits with wait times, priority, assigned/consulting doctor
- VitalsCreate / VitalsResponse: Vital signs validation, BMI calculation, alert flags
- AllergyStatusUpdate, AllergyEntryCreate, AllergyStatusResponse
- PregnancyStatusUpdate, PregnancyStatusResponse
- DiagnosisItem, DiagnosisEntryCreate
- MedicineItem, PrescriptionLineCreate, SafetyCheckResult
- ProcedureItem, FitnessChecklistItemResponse, ChecklistResponseItem
- PlanCreate, PlanResponse, OverrideRecordCreate
- ConsultationCreate, ConsultationUpdate, ConsultationResponse, AddendumCreate
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


# --- 1. Doctor Queue ---
class DoctorQueueItem(BaseModel):
    visit_id: str
    patient_uhid: str
    patient_name: str
    patient_gender: str
    patient_age: int | None
    visit_type: str
    token_number: int
    token_series: str
    token_colour: str
    token_symbol: str
    status: str
    check_in_time: str
    minutes_waiting: int
    assigned_doctor_id: str | None = None
    assigned_doctor_name: str | None = None
    department_code: str | None = None
    consulting_doctor_id: str | None = None
    consulting_doctor_name: str | None = None
    consultation_started_at: str | None = None


# --- 2. Vitals ---
class VitalsCreate(BaseModel):
    weight_kg: Decimal = Field(..., ge=1, le=250, description="Weight in kg (1 to 250)")
    height_cm: Decimal = Field(..., ge=30, le=220, description="Height in cm (30 to 220)")
    systolic_bp: int = Field(..., ge=50, le=300, description="Systolic BP (50 to 300 mmHg)")
    diastolic_bp: int = Field(..., ge=30, le=200, description="Diastolic BP (30 to 200 mmHg)")
    pulse_bpm: int = Field(..., ge=20, le=250, description="Pulse rate (20 to 250 bpm)")
    temperature_val: Decimal = Field(..., description="Temperature value")
    temperature_unit: str = Field("C", description="'C' for Celsius, 'F' for Fahrenheit")
    spo2_percent: int = Field(..., ge=50, le=100, description="SpO2 percentage (50 to 100)")
    respiratory_rate: int | None = Field(
        None, ge=6, le=60, description="Respiratory rate (6 to 60 breaths/min)"
    )
    random_blood_sugar_mg_dl: int | None = Field(
        None, ge=10, le=1000, description="Optional random blood sugar (10 to 1000 mg/dL)"
    )
    supersedes_vitals_id: UUID | None = Field(
        None, description="ID of prior vitals entry being corrected"
    )
    correction_reason: str | None = Field(
        None, max_length=256, description="Audit reason when correcting an existing measurement"
    )

    @model_validator(mode="after")
    def validate_clinical_bounds(self) -> "VitalsCreate":
        if self.diastolic_bp >= self.systolic_bp:
            raise ValueError("Systolic BP must be strictly greater than Diastolic BP.")

        unit = self.temperature_unit.upper()
        if unit not in ("C", "F"):
            raise ValueError("temperature_unit must be 'C' or 'F'.")
        if unit == "F":
            c_val = (self.temperature_val - Decimal("32")) * Decimal("5") / Decimal("9")
        else:
            c_val = self.temperature_val

        if c_val < Decimal("30.0") or c_val > Decimal("45.0"):
            raise ValueError(
                f"Temperature {self.temperature_val}°{unit} (equivalent to {c_val:.1f}°C) is outside physiological bounds (30°C to 45°C)."
            )
        return self


class VitalsResponse(BaseModel):
    id: UUID
    patient_uhid: str
    visit_id: str
    recorded_by: str
    recorded_by_name: str | None = None
    weight_kg: Decimal
    height_cm: Decimal
    bmi: Decimal | None
    systolic_bp: int
    diastolic_bp: int
    pulse_bpm: int
    temperature_c: Decimal
    temperature_f: Decimal | None = None
    temperature_unit_entered: str = "C"
    spo2_percent: int
    respiratory_rate: int | None = None
    random_blood_sugar_mg_dl: int | None
    alert_flags: dict[str, Any]
    supersedes_vitals_id: UUID | None = None
    correction_reason: str | None = None
    recorded_at: str | None = None
    created_at: str


# --- 3. Allergies ---
class AllergyEntryCreate(BaseModel):
    allergen_type: str = Field(..., description="DRUG, FOOD, SUBSTANCE, OTHER")
    allergen_code: str = Field(..., description="Allergen code (e.g. SESAME, COW_MILK)")
    allergen_name: str = Field(..., description="Allergen name (e.g. Sesame Oil)")
    reaction: str | None = Field(None, max_length=256, description="Clinical reaction observed")
    severity: str = Field("MODERATE", description="MILD, MODERATE, SEVERE")
    reaction_notes: str | None = None


class AllergyStatusUpdate(BaseModel):
    status: str = Field(
        ...,
        description="NOT_ASSESSED, NO_KNOWN, NO_KNOWN_ALLERGIES, UNKNOWN, ALLERGIC, RECORDED_LIST, UNABLE_TO_CONFIRM",
    )
    notes: str | None = None
    allergies: list[AllergyEntryCreate] = Field(default_factory=list)


class AllergyStatusResponse(BaseModel):
    patient_uhid: str
    status: str
    recorded_by: str
    recorded_by_name: str | None = None
    recorded_at: str
    notes: str | None = None
    has_active_allergy: bool
    allergies: list[dict[str, Any]]
    audit_history: list[dict[str, Any]] = Field(default_factory=list)


# --- 4. Pregnancy ---
class PregnancyStatusUpdate(BaseModel):
    status: str = Field(..., description="NOT_PREGNANT, PREGNANT, LACTATING, UNKNOWN, NOT_APPLICABLE")
    notes: str | None = None


class PregnancyStatusResponse(BaseModel):
    patient_uhid: str
    visit_id: str | None
    status: str
    recorded_by: str
    recorded_at: str
    notes: str | None


# --- 5. Diagnoses & Formulary ---
class DiagnosisItem(BaseModel):
    code: str
    name_en: str
    name_kn: str | None = None
    name_hi: str | None = None
    name_mr: str | None = None
    icd11_code: str | None = None
    namaste_code: str | None = None


class DiagnosisEntryCreate(BaseModel):
    diagnosis_code: str
    is_primary: bool = False
    diagnosis_type: str = Field("PROVISIONAL", description="PROVISIONAL or CONFIRMED")
    modern_code: str | None = None
    notes: str | None = None


class MedicineItem(BaseModel):
    code: str
    name: str
    dosage_form: str
    allergen_codes: list[str]
    standard_dose: str | None = None
    default_timing: str | None = None
    default_anupana: str | None = None
    is_schedule_e1: bool = False
    schedule_e1_caution_en: str | None = None
    schedule_e1_caution_hi: str | None = None


class SevanaKalaItem(BaseModel):
    code: str
    display_en: str
    display_kn: str | None = None
    display_hi: str | None = None
    display_mr: str | None = None
    description: str | None = None


class PendingSignoffItem(BaseModel):
    consultation_id: str
    visit_id: str
    patient_uhid: str
    patient_name: str | None = None
    doctor_id: str
    doctor_name: str | None = None
    created_at: str
    signed_at: str | None = None
    diagnoses: list[str] = Field(default_factory=list)


class PrescriptionLineCreate(BaseModel):
    medicine_code: str
    dose: str
    unit: str | None = None
    route: str | None = "ORAL"
    timing: str
    sevana_kala: str | None = None
    anupana: str
    duration_days: int = Field(..., ge=1, le=365)
    special_instructions: str | None = None


class SafetyCheckResult(BaseModel):
    status: str  # PASS, SOFT_WARNING, HARD_STOP
    rule_type: str  # ALLERGY, CONTRAINDICATION, VITAL_LIMIT, DUPLICATE_MEDICINE
    message: str
    rule_version: str = "1.0"
    can_override: bool = False
    requires_second_approver: bool = False


# --- 6. Procedure & Treatment Plan ---
class ProcedureItem(BaseModel):
    code: str
    name_en: str
    name_kn: str | None = None
    name_hi: str | None = None
    name_mr: str | None = None
    room_type_needed: str | None = None
    standard_duration_minutes: int | None = None
    rest_days_between: int = 0
    is_fitness_checked: bool = False
    is_active: bool = True


class FitnessChecklistItemResponse(BaseModel):
    id: UUID
    procedure_code: str
    item_code: str
    question_text_en: str
    question_text_kn: str | None = None
    question_text_hi: str | None = None
    question_text_mr: str | None = None
    is_absolute_contraindication: bool
    display_order: int


class ChecklistResponseItem(BaseModel):
    checklist_item_id: UUID
    response_value: bool  # True = Clear/Fit, False = Contraindication present
    notes: str | None = None


class PlanCreate(BaseModel):
    procedure_code: str
    number_of_sittings: int = Field(1, ge=1, le=60)
    frequency: str = Field("DAILY", description="DAILY, ALTERNATE_DAY, WEEKLY, CUSTOM")
    start_date: date | None = None
    end_date: date | None = None
    contraindications_notes: str | None = None
    preferred_start_window: str | None = None
    medicine_or_oil_text: str | None = None
    special_instructions: str | None = None
    needs_ground_floor: bool = False
    time_window_override: bool = False
    time_window_override_reason: str | None = None
    custom_duration_minutes: int | None = Field(default=None, ge=10, le=180)
    preferred_slot_time: str | None = None
    preferred_room_id: UUID | None = None
    preferred_therapist_id: UUID | None = None
    assign_immediately: bool = False
    checklist_responses: list[ChecklistResponseItem] = Field(default_factory=list)


class OverrideRecordCreate(BaseModel):
    override_type: str  # ALLERGY, TIME_WINDOW, CONTRAINDICATION, VITAL_LIMIT, GENDER_MATCH
    entity_type: str    # prescription, plan, session
    entity_id: str
    reason_chip: str
    justification: str | None = None
    second_approver_id: str | None = None


# --- 7. Consultation ---
class ComplaintCreate(BaseModel):
    complaint_text: str
    duration_value: int | None = None
    duration_unit: str | None = None
    mapped_code: str | None = None
    confirmed_by_doctor: bool = True


class ConsultationUpdate(BaseModel):
    examination_notes: str | None = None
    advice_notes: str | None = None
    follow_up_date: date | None = None
    complaints: list[ComplaintCreate] = Field(default_factory=list)
    diagnoses: list[DiagnosisEntryCreate] = Field(default_factory=list)
    prescriptions: list[PrescriptionLineCreate] = Field(default_factory=list)
    plans: list[PlanCreate] = Field(default_factory=list)
    overrides: list[OverrideRecordCreate] = Field(default_factory=list)


class AddendumCreate(BaseModel):
    content: str = Field(..., min_length=5, description="Clinical addendum content")


class ConsultationResponse(BaseModel):
    id: UUID
    consultation_id: str
    visit_id: str
    patient_uhid: str
    doctor_id: str
    doctor_name: str | None = None
    status: str
    examination_notes: str | None = None
    advice_notes: str | None = None
    follow_up_date: str | None = None
    signed_at: str | None = None
    signed_by: str | None = None
    is_pg_or_intern: bool = False
    faculty_cosigned_at: str | None = None
    faculty_cosigned_by: str | None = None
    complaints: list[dict[str, Any]] = Field(default_factory=list)
    diagnoses: list[dict[str, Any]] = Field(default_factory=list)
    prescriptions: list[dict[str, Any]] = Field(default_factory=list)
    plans: list[dict[str, Any]] = Field(default_factory=list)
    addenda: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
