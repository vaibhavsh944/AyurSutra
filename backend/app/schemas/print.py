"""Print Framework Schemas.

PRD Section 6.9 (P0-PRINT-1 to P0-PRINT-3).
"""

from typing import Any

from pydantic import BaseModel, Field


class PrintRequest(BaseModel):
    template_name: str = Field(
        ...,
        description="Template name: test_page, token_slip, consultation_summary, treatment_order",
    )
    document_type: str = Field(
        "thermal_slip_80mm",
        description="Document format: thermal_slip_80mm or a4_pdf",
    )
    language: str = Field("en", description="Document language: en, kn, hi, mr")
    context_reference: str = Field(
        ...,
        description="Context tracking identifier: e.g. TEST_PAGE, UHID, Visit ID, Token ID",
    )
    data: dict[str, Any] = Field(
        default_factory=dict,
        description="Template variables (e.g. uhid, visit_id, token_number, doctor_name)",
    )
    is_reprint_requested: bool = Field(
        False,
        description="Explicit request to mark document as reprint",
    )


class PrintResponse(BaseModel):
    print_id: str
    template_name: str
    document_type: str
    language: str
    is_reprint: bool
    reprint_count: int
    content_checksum: str
    pdf_base64: str
    raw_thermal_text: str
    created_at: str


class PrintLogItem(BaseModel):
    id: str
    template_name: str
    document_type: str
    language: str
    is_reprint: bool
    reprint_count: int
    original_print_id: str | None
    context_reference: str
    content_checksum: str
    created_at: str
    created_by: str | None
    created_device: str | None
