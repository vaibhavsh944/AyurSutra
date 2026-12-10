"""Pydantic Schemas for Patient Registration, Visits, Consents, and Live Queue.

PRD Phase 1 Section 4, Section 5, Section 6, Section 9.
"""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# --- Patient Schemas ---


class PatientCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=256, description="Full name in any script")
    father_husband_name: str | None = Field(None, max_length=256)
    gender: str = Field(..., description="MALE, FEMALE, OTHER, PREFER_NOT_TO_SAY")
    dob: date | None = None
    estimated_age_years: int | None = Field(None, ge=0, le=120)
    phone: str | None = None
    whose_phone: str | None = "SELF"
    no_phone_reason: str | None = None
    alternate_contact_phone: str | None = None
    alternate_contact_relation: str | None = None
    state_id: uuid.UUID | None = None
    district_id: uuid.UUID | None = None
    taluka_id: uuid.UUID | None = None
    village_id: uuid.UUID | None = None
    free_text_village: str | None = None
    language: str = Field("kn", description="kn, en, hi, mr, other")
    instruction_format: str = Field("TEXT", description="TEXT, PICTURES_AUDIO")
    attendant_name: str | None = None
    attendant_relation: str | None = None
    attendant_phone: str | None = None
    who_is_answering: str = Field("PATIENT", description="PATIENT or ATTENDANT")
    referral_source: str | None = None
    blood_group: str | None = None

    # Duplicate resolution fields (PRD Section 5.3)
    duplicate_choice: str | None = Field(None, description="SAME_PERSON or DIFFERENT_PERSON")
    duplicate_reason: str | None = Field(None, description="Reason if different person, e.g. twins")
    matched_uhid: str | None = None


class PatientDemographicUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=256)
    father_husband_name: str | None = None
    gender: str | None = None
    dob: date | None = None
    estimated_age_years: int | None = Field(None, ge=0, le=120)
    language: str | None = None
    instruction_format: str | None = None
    reason_code: str = Field(..., description="Reason for demographic correction")


class ContactAddRequest(BaseModel):
    phone: str = Field(..., description="Mobile number: +91[6-9]XXXXXXXXX")
    whose_phone: str = Field("SELF", description="SELF, SPOUSE, CHILD, RELATIVE, NEIGHBOUR, OTHER")
    is_primary: bool = True


class PatientSearchItem(BaseModel):
    uhid: str
    name: str
    name_latin: str
    age: int | None = None
    dob: str | None = None
    dob_estimated: bool = False
    gender: str
    village: str | None = None
    last_visit_date: str | None = None
    status: str


class PatientDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uhid: str
    name_original: str
    name_latin: str
    name_latin_status: str
    gender: str
    dob: date | None = None
    dob_estimated: bool = False
    estimated_age_years: int | None = None
    language: str
    instruction_format: str
    status: str
    phone: str | None = None
    whose_phone: str | None = None
    village: str | None = None
    taluka: str | None = None
    district: str | None = None
    state: str | None = None
    contacts_history: list[dict[str, Any]] = Field(default_factory=list)


# --- Consent Schemas ---


class ConsentRecordRequest(BaseModel):
    consent_type: str = Field(
        ..., description="GENERAL_TREATMENT, DATA_NOTICE, COMMUNICATION, RESEARCH_AI"
    )
    form_version_id: uuid.UUID
    language: str = "kn"
    granted: bool = True
    given_by_name: str
    relation: str = "SELF"
    representative_reason: str | None = None
    signature_base64: str | None = None


class ConsentWithdrawRequest(BaseModel):
    reason: str = Field(..., min_length=3, description="Reason for withdrawal")


# --- Visit & Queue Schemas ---


class VisitCreateRequest(BaseModel):
    patient_uhid: str
    service_code: str
    department_code: str | None = None
    assigned_doctor_id: str | None = None
    visit_type: str = Field("OPD", description="OPD, PRIORITY, VIP, EMERGENCY, IPD")
    priority_reason_code: str | None = None
    payment_category_code: str = Field(
        "SELF_PAY", description="SELF_PAY, HOSPITAL_SCHEME, GOVT_SCHEME, etc."
    )
    counter_code: str = Field("C1", description="Counter code e.g. C1, C2")
    who_answered: str = Field("PATIENT", description="PATIENT or ATTENDANT")
    verbal_identity_confirmed: bool = Field(
        ...,
        description="Mandatory verbal identity verification gate (PRD Section 4.1 Step 3 & Section 12)",
    )
    allow_duplicate_encounter: bool = Field(
        False, description="Authorized override to create a second same-day visit"
    )
    duplicate_override_reason: str | None = Field(
        None, description="Mandatory reason when creating a legitimate second visit on the same day"
    )
    flow_started_at: datetime | None = None
    check_in_pressed_at: datetime | None = None
    patient_kind: str = Field("RETURNING", description="NEW, RETURNING, EMERGENCY")


class DoctorReassignRequest(BaseModel):
    assigned_doctor_id: str | None = None
    department_code: str | None = None
    reason: str = Field(..., min_length=3, max_length=256)


class VisitResponse(BaseModel):
    visit_id: str
    patient_uhid: str
    token_number: int
    token_series: str
    token_colour: str
    token_symbol: str
    service_code: str
    department_code: str | None = None
    assigned_doctor_id: str | None = None
    assigned_doctor_name: str | None = None
    status: str
    check_in_time: str
    slip_pdf_base64: str | None = None
    slip_raw_text: str | None = None


class QueueItemResponse(BaseModel):
    visit_id: str
    patient_uhid: str | None = None
    token_number: int
    token_series: str
    token_colour: str
    token_symbol: str
    name: str
    age: int | None = None
    gender: str
    visit_type: str
    priority_flag: bool
    priority_reason: str | None = None
    service: str
    department_code: str | None = None
    assigned_doctor_id: str | None = None
    assigned_doctor_name: str | None = None
    consulting_doctor_id: str | None = None
    consulting_doctor_name: str | None = None
    minutes_waiting: int
    status: str
    check_in_time: str
