"""Pydantic Schemas for Paper Downtime Back-Entry and Reconciliation (WP1.10).

PRD Phase 1 Section 7 & Section 9.
"""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BackentryVisitRequest(BaseModel):
    counter_code: str = Field(..., description="Counter code, e.g. C1 or C2")
    paper_uhid: str = Field(..., description="Pre-printed paper UHID inside counter's reserved range")
    paper_form_number: str = Field(..., description="Physical paper slip number, e.g. FORM-0042")
    original_paper_time: datetime = Field(..., description="Timestamp written on paper slip")
    patient_name: str = Field(..., min_length=2, max_length=256)
    gender: str = Field("MALE", description="MALE, FEMALE, OTHER, PREFER_NOT_TO_SAY")
    estimated_age_years: int | None = Field(None, ge=0, le=120)
    service_code: str = Field("OPD_GENERAL")
    visit_type: str = Field("OPD", description="OPD, PRIORITY, VIP, EMERGENCY")
    payment_category_code: str = Field("SELF_PAY")
    phone: str | None = None
    village_name: str | None = None


class BackentryVisitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    visit_id: str
    patient_uhid: str
    counter_code: str
    paper_form_number: str
    token_number: int
    token_colour: str
    token_symbol: str
    source: str
    original_paper_time: str


class ReconcileRequest(BaseModel):
    counter_code: str = Field(..., description="Counter code, e.g. C1")
    session_date: date = Field(..., description="Date of the paper downtime session")
    paper_forms_counted: int = Field(..., ge=0, description="Physical paper forms count counted by supervisor")
    reason_for_difference: str | None = Field(None, description="Required explanation if discrepancy exists")


class ReconcileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reconciliation_id: str
    counter_code: str
    session_date: str
    paper_forms_counted: int
    digital_records_count: int
    difference: int
    status: str
    reason_for_difference: str | None
    supervisor_user_id: str
    recorded_visits: list[dict[str, Any]]
