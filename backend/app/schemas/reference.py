"""Phase 1 Reference Data Pydantic Schemas.

PRD Section 4.4, Section 5.7, Section 6.1, Section 8.
"""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# --- Service Schemas ---
class ServiceBase(BaseModel):
    code: str = Field(..., max_length=64, description="Unique code for service")
    name_en: str = Field(..., max_length=128, description="English name")
    name_kn: str | None = Field(None, max_length=128, description="Kannada name")
    name_hi: str | None = Field(None, max_length=128, description="Hindi name")
    name_mr: str | None = Field(None, max_length=128, description="Marathi name")
    next_place_en: str = Field(
        ..., max_length=256, description="Destination printed on slip (English)"
    )
    next_place_kn: str | None = Field(
        None, max_length=256, description="Destination printed on slip (Kannada)"
    )
    next_place_hi: str | None = Field(
        None, max_length=256, description="Destination printed on slip (Hindi)"
    )
    next_place_mr: str | None = Field(
        None, max_length=256, description="Destination printed on slip (Marathi)"
    )
    active: bool = True
    is_test_placeholder: bool = True


class ServiceCreate(ServiceBase):
    pass


class ServiceResponse(ServiceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int


# --- Counter Schemas ---
class CounterBase(BaseModel):
    code: str = Field(..., max_length=32, description="Counter code, e.g. C1, C2")
    name: str = Field(..., max_length=128, description="Counter display name")
    device_id: str | None = Field(None, max_length=64, description="Associated device ID")
    token_series: str = Field("MAIN", max_length=16, description="Token series code")
    downtime_uhid_from: str = Field(
        ..., max_length=32, description="Reserved start UHID for paper downtime"
    )
    downtime_uhid_to: str = Field(
        ..., max_length=32, description="Reserved end UHID for paper downtime"
    )
    active: bool = True
    is_test_placeholder: bool = True


class CounterCreate(CounterBase):
    pass


class CounterResponse(CounterBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int


# --- Status Definition Schemas ---
class StatusDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    label_en: str
    label_kn: str | None = None
    label_hi: str | None = None
    label_mr: str | None = None
    phase_added: int
    is_terminal: bool
    active: bool


# --- Priority Reason Schemas ---
class PriorityReasonBase(BaseModel):
    code: str = Field(..., max_length=64)
    label_en: str = Field(..., max_length=128)
    label_kn: str | None = Field(None, max_length=128)
    label_hi: str | None = Field(None, max_length=128)
    label_mr: str | None = Field(None, max_length=128)
    requires_supervisor: bool = False
    active: bool = True
    is_test_placeholder: bool = True


class PriorityReasonCreate(PriorityReasonBase):
    pass


class PriorityReasonResponse(PriorityReasonBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


# --- Payment Category Schemas ---
class PaymentCategoryBase(BaseModel):
    code: str = Field(..., max_length=64)
    label_en: str = Field(..., max_length=128)
    label_kn: str | None = Field(None, max_length=128)
    label_hi: str | None = Field(None, max_length=128)
    label_mr: str | None = Field(None, max_length=128)
    active: bool = True
    is_test_placeholder: bool = True


class PaymentCategoryCreate(PaymentCategoryBase):
    pass


class PaymentCategoryResponse(PaymentCategoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


# --- Location Schemas ---
class LocationStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    translations: dict[str, Any]
    active: bool


class LocationDistrictResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    state_id: uuid.UUID
    code: str
    name: str
    translations: dict[str, Any]
    active: bool


class LocationTalukaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    district_id: uuid.UUID
    code: str
    name: str
    translations: dict[str, Any]
    active: bool


class LocationVillageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    taluka_id: uuid.UUID
    code: str
    name: str
    translations: dict[str, Any]
    pincode: str | None = None
    active: bool


class LocationSearchResult(BaseModel):
    village_id: uuid.UUID
    village_name: str
    taluka_id: uuid.UUID
    taluka_name: str
    district_id: uuid.UUID
    district_name: str
    state_id: uuid.UUID
    state_name: str
    pincode: str | None = None
    translations: dict[str, Any] = Field(default_factory=dict)


class LocationImportItem(BaseModel):
    state_code: str
    state_name: str
    district_code: str
    district_name: str
    taluka_code: str
    taluka_name: str
    village_code: str
    village_name: str
    pincode: str | None = None
    translations: dict[str, Any] = Field(default_factory=dict)


class LocationImportRequest(BaseModel):
    items: list[LocationImportItem]
    is_test_placeholder: bool = False
