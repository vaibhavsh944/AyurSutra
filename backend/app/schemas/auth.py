"""Authentication and User Request/Response Schemas."""

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    user_id: str = Field(..., min_length=1, description="Unique account user ID")
    pin: str = Field(..., min_length=6, description="Argon2id PIN or password (min 6 characters)")


class UserResponse(BaseModel):
    user_id: str
    staff_id: str | None = None
    name: str
    role_id: str
    language: str
    must_change_pin: bool = False
    must_change_password: bool = False
    active: bool
    end_date: date | None = None
    job_title: str | None = None
    cadre: str | None = None
    qualifications: str | None = None
    council_reg_number: str | None = None
    supervising_faculty_id: str | None = None
    in_approval_group: bool = False
    department_id: str | None = None
    therapist_gender: str | None = None
    doctor_attributes: dict[str, Any] | None = None
    permissions: list[str] = Field(default_factory=list)


class LoginResponse(BaseModel):
    user: UserResponse
    device_id: str
    device_name: str
    device_type: str
    idle_timeout_seconds: int
    session_id: str
    must_change_password: bool = False
    message: str = "Login successful"


class ChangePinRequest(BaseModel):
    new_pin: str = Field(..., min_length=6, description="New Argon2id PIN (min 6 characters)")


class ChangePasswordRequest(BaseModel):
    new_password: str | None = Field(None, description="New Argon2id password or PIN")
    new_pin: str | None = None
    old_password: str | None = None
    old_pin: str | None = None


class CreateUserRequest(BaseModel):
    user_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=128)
    role_id: str = Field(
        ..., description="Role code: ADMIN, DOCTOR, SUPERVISOR, THERAPIST, RECEPTION, ACCOUNTANT"
    )
    pin: str = Field(..., min_length=6, description="Initial PIN or password")
    language: str = Field("en", max_length=8)
    end_date: date | None = Field(None, description="Optional account expiration end date")
    doctor_attributes: dict[str, Any] | None = None


class ResetPinRequest(BaseModel):
    temporary_pin: str = Field(
        ..., min_length=6, description="Temporary PIN (forces change at next login)"
    )


class RegisterDeviceRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=128)
    type: str = Field(..., description="desktop, tablet, wall_screen, printer_host")
    location: str = Field(..., min_length=2, max_length=128)


class RegisterDeviceResponse(BaseModel):
    device_id: str
    name: str
    type: str
    location: str
    device_token: str
    message: str = "Device registered successfully. Store device token securely on device."
