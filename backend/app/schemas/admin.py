"""Pydantic schemas for Admin Console and Governance."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

# --- Admin User Schemas ---


class AdminUserItem(BaseModel):
    id: str
    user_id: str
    staff_id: str | None = None
    name: str
    role_id: str
    language: str
    active: bool
    end_date: date | None = None
    must_change_pin: bool = False
    must_change_password: bool = False
    job_title: str | None = None
    cadre: str | None = None
    qualifications: str | None = None
    council_reg_number: str | None = None
    reg_valid_until: date | None = None
    supervising_faculty_id: str | None = None
    in_approval_group: bool = False
    department_id: str | None = None
    consultation_room_id: str | None = None
    therapist_gender: str | None = None
    max_sessions_per_shift: int = 6
    attendance_status: str = "PRESENT"
    is_bootstrap_default: bool = False
    biometric_emp_code: str | None = None
    failed_count: int = 0
    version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AdminUserUpdateRequest(BaseModel):
    version: int
    name: str | None = None
    role_id: str | None = None
    language: str | None = None
    active: bool | None = None
    end_date: date | None = None


class UpdateUserRequest(BaseModel):
    name: str | None = None
    role_id: str | None = None
    language: str | None = None
    end_date: date | None = None
    active: bool | None = None
    job_title: str | None = None
    cadre: str | None = None
    qualifications: str | None = None
    council_reg_number: str | None = None
    reg_valid_until: date | None = None
    supervising_faculty_id: str | None = None
    in_approval_group: bool | None = None
    department_id: str | None = None
    consultation_room_id: str | None = None
    therapist_gender: str | None = None
    max_sessions_per_shift: int | None = None
    attendance_status: str | None = None


class StaffCreateRequest(BaseModel):
    user_id: str = Field(..., min_length=2, max_length=64, description="Staff ID / unique login handle")
    name: str = Field(..., min_length=2, max_length=128, description="Full staff name")
    role_id: str = Field(..., description="Role code: ADMIN, DOCTOR, SUPERVISOR, THERAPIST, RECEPTION")
    pin: str | None = Field(None, description="Initial temporary password/PIN. Generated if omitted.")
    language: str = Field("en", max_length=8)
    end_date: date | None = None
    job_title: str | None = None
    cadre: str | None = None
    qualifications: str | None = None
    council_reg_number: str | None = None
    reg_valid_until: date | None = None
    supervising_faculty_id: str | None = None
    in_approval_group: bool = False
    department_id: str | None = None
    consultation_room_id: str | None = None
    therapist_gender: str | None = None
    max_sessions_per_shift: int = 6
    biometric_emp_code: str | None = None
    doctor_attributes: dict[str, Any] | None = None


class StaffResetPinRequest(BaseModel):
    temporary_pin: str | None = Field(None, min_length=6, description="Temporary PIN. Generated if omitted.")
    new_pin: str | None = None
    reason_code: str = Field("FORGOTTEN_PIN", description="FORGOTTEN_PIN, LOCKOUT_RECOVERY, SUSPECTED_COMPROMISE")


class StaffDisableRequest(BaseModel):
    reason_code: str = Field("END_OF_ROTATION", description="RESIGNED, TRANSFERRED, SUSPENDED, END_OF_ROTATION")


class StaffBulkImportRow(BaseModel):
    user_id: str
    name: str
    role_id: str
    job_title: str | None = None
    cadre: str | None = None
    qualifications: str | None = None
    council_reg_number: str | None = None
    reg_valid_until: date | None = None
    supervising_faculty_id: str | None = None
    department_id: str | None = None
    therapist_gender: str | None = None
    language: str = "en"
    temporary_pin: str | None = None


class StaffBulkImportRequest(BaseModel):
    dry_run: bool = True
    rows: list[StaffBulkImportRow] = []
    csv_content: str | None = None


class StaffBulkImportResponse(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    valid_count: int = 0
    error_count: int = 0
    created_count: int = 0
    errors: list[dict[str, Any]] = []
    preview: list[dict[str, Any]] = []
    created_staff_ids: list[str] = []


class BootstrapInitializeRequest(BaseModel):
    setup_token: str = Field(..., description="Single-use setup token from server startup log")
    admin_user_id: str = Field(..., min_length=2, max_length=64)
    admin_name: str = Field(..., min_length=2, max_length=128)
    admin_password: str = Field(..., min_length=10, description="10+ chars, mixed case, digit, symbol")
    admin_mobile: str | None = None
    language: str = Field("en", max_length=8)


# --- Admin Role and Permission Schemas ---


class AdminPermissionItem(BaseModel):
    code: str
    description: str


class PermissionItem(BaseModel):
    code: str
    description: str


class AdminRoleItem(BaseModel):
    role_id: str
    name: str
    description: str | None = None
    permissions: list[str] = []


class RoleWithPermissions(BaseModel):
    role_id: str
    name: str
    description: str | None = None
    permissions: list[str] = []


class RolePermissionsUpdateRequest(BaseModel):
    permissions: list[str]


class RolePermissionAssignRequest(BaseModel):
    permission_code: str


# --- Admin Device Schemas ---


class AdminDeviceItem(BaseModel):
    id: str
    name: str
    type: str
    location: str | None = None
    status: str
    last_seen: datetime | None = None
    queue_count: int = 0
    version: int = 1


class DeviceListItem(BaseModel):
    id: str
    name: str
    type: str
    location: str | None = None
    status: str
    last_seen: datetime | None = None
    queue_count: int = 0


# --- Admin Settings Schemas ---


class SettingItem(BaseModel):
    key: str
    value: str
    default: str | None = None
    status: str
    confirmed_by: str | None = None
    confirmed_on: datetime | None = None


class UpdateSettingRequest(BaseModel):
    value: str
    status: str = Field("confirmed", description="'assumed' or 'confirmed'")


# --- Admin Audit Log Schemas ---


class AdminEventLogItem(BaseModel):
    sequence_num: int
    event_id: str
    server_time: datetime
    user_id: str | None = None
    device_id: str | None = None
    entity_type: str
    entity_id: str
    action: str
    old_value: dict[str, Any] | None = None
    new_value: dict[str, Any] | None = None
    reason_code: str | None = None
    source: str
    request_id: str | None = None
    prev_hash: str | None = None
    row_hash: str | None = None


class EventLogSearchItem(BaseModel):
    sequence_num: int
    event_id: uuid.UUID
    server_time: datetime
    user_id: str | None = None
    device_id: str | None = None
    entity_type: str
    entity_id: str
    action: str
    old_value: dict[str, Any] | None = None
    new_value: dict[str, Any] | None = None
    reason_code: str | None = None
    source: str
    row_hash: str | None = None


class EventLogListResponse(BaseModel):
    events: list[EventLogSearchItem]
    total_count: int


class ChainVerificationResponse(BaseModel):
    is_valid: bool
    total_events_checked: int = 0
    first_sequence_num: int | None = None
    last_sequence_num: int | None = None
    last_hash: str | None = None
    error_type: str | None = None
    failed_sequence_num: int | None = None
    failed_event_id: str | None = None
    message: str = "Hash chain verification passed."


# --- Admin Sync Status Schemas ---


class DeviceSyncStatusItem(BaseModel):
    device_id: str
    device_name: str
    device_type: str
    status: str
    last_seen: datetime | None = None
    queue_count: int = 0
    pending_conflicts: int = 0
