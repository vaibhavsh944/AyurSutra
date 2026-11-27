"""Pydantic Schemas for Patient Merge, Unmerge, Temporary Records, and Duplicate Review (WP1.9).

PRD Phase 1 Section 4.7, 5.3, 5.5.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MergeRequest(BaseModel):
    survivor_uhid: str = Field(..., description="Surviving UHID that keeps all history")
    retiring_uhid: str = Field(..., description="Retiring duplicate UHID to be converted to alias")
    reason: str = Field(..., min_length=3, max_length=256, description="Mandatory reason for patient merge")


class UnmergeRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=256, description="Mandatory reason for reversing merge")


class MergeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    merge_id: str
    survivor_uhid: str
    retiring_uhid: str
    reason: str
    is_undone: bool
    created_at: str
    undone_at: str | None = None
    moved_record_ids: dict[str, Any]


class TemporaryPatientItem(BaseModel):
    uhid: str
    name: str
    name_latin: str
    gender: str
    estimated_age_years: int | None = None
    village: str | None = None
    masked_phone: str | None = None
    status: str
    created_at: str


class DuplicateDecisionItem(BaseModel):
    id: str
    patient_uhid: str
    matched_uhid: str
    score: int
    choice: str
    reason: str
    user_id: str
    created_at: str
