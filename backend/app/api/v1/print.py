"""Print Framework API Endpoints.

Implements PRD Section 6.9 (P0-PRINT-1 to P0-PRINT-3):
- /render: Renders template into 80mm slip or A4 PDF, logs to print_log, marks reprints.
- /test-page: Generates test page with Kannada, Hindi, Marathi, English and Zero-PII QR.
- /logs: Audited log of all printed and reprinted documents.
"""

from typing import Annotated

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.schemas.print import PrintLogItem, PrintRequest, PrintResponse
from backend.app.services.print_service import execute_print, get_print_logs
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

router = APIRouter(prefix="/print", tags=["Print Framework"])


@router.post("/render", response_model=PrintResponse)
def render_document(
    payload: PrintRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("print:render")),
    db: Session = Depends(get_sync_db),
) -> PrintResponse:
    """Render a document template into 80mm thermal slip or A4 PDF.

    PRD Section 6.9 (P0-PRINT-1 & P0-PRINT-2):
    - Supports en, kn, hi, mr with local bundled fonts.
    - Prominently marks reprints and logs every print to print_log and event_log.
    """
    user, device, _ = auth

    print_result = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name=payload.template_name,
        document_type=payload.document_type,
        language=payload.language,
        context_reference=payload.context_reference,
        data=payload.data,
        is_reprint_requested=payload.is_reprint_requested,
    )

    entry = print_result.print_log
    return PrintResponse(
        print_id=str(entry.id),
        template_name=entry.template_name,
        document_type=entry.document_type,
        language=entry.language,
        is_reprint=entry.is_reprint,
        reprint_count=entry.reprint_count,
        content_checksum=entry.content_checksum,
        pdf_base64=print_result.pdf_base64,
        raw_thermal_text=print_result.raw_text,
        created_at=entry.created_at.isoformat(),
    )


@router.get("/test-page", response_model=PrintResponse)
def generate_print_test_page(
    document_type: str = Query("thermal_slip_80mm", description="thermal_slip_80mm or a4_pdf"),
    language: str = Query("kn", description="Base language: kn, hi, mr, en"),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("print:render")),
    db: Session = Depends(get_sync_db),
) -> PrintResponse:
    """Generate verification test page (P0-PRINT-3).

    Prints a Kannada, Hindi and Marathi line and a QR from the Zero-PII QR codec,
    allowing hardware printer and font problems to be caught immediately.
    """
    user, device, _ = auth

    print_result = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="test_page",
        document_type=document_type,
        language=language,
        context_reference=f"TEST_PRINT_{device.id}",
        data={
            "title": "AyurSutra System Print Test Page",
            "uhid": "100000000005",
            "visit_id": "VIS-20261122-0042",
        },
    )

    entry = print_result.print_log
    return PrintResponse(
        print_id=str(entry.id),
        template_name=entry.template_name,
        document_type=entry.document_type,
        language=entry.language,
        is_reprint=entry.is_reprint,
        reprint_count=entry.reprint_count,
        content_checksum=entry.content_checksum,
        pdf_base64=print_result.pdf_base64,
        raw_thermal_text=print_result.raw_text,
        created_at=entry.created_at.isoformat(),
    )


@router.get("/test-page/download")
def download_test_page_pdf(
    document_type: str = Query("thermal_slip_80mm", description="thermal_slip_80mm or a4_pdf"),
    language: str = Query("kn", description="kn, hi, mr, en"),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("print:render")),
    db: Session = Depends(get_sync_db),
) -> Response:
    """Download direct PDF bytes of the test page for physical printing."""
    user, device, _ = auth

    print_result = execute_print(
        session=db,
        user=user,
        device_id=device.id,
        template_name="test_page",
        document_type=document_type,
        language=language,
        context_reference=f"TEST_DOWNLOAD_{device.id}",
        data={
            "title": "AyurSutra System Print Test Page",
            "uhid": "100000000005",
            "visit_id": "VIS-20261122-0042",
        },
    )

    pdf_bytes = print_result.pdf_bytes
    filename = (
        "ayursutra_test_slip_80mm.pdf"
        if document_type == "thermal_slip_80mm"
        else "ayursutra_test_a4.pdf"
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/logs", response_model=list[PrintLogItem])
def list_print_logs(
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("print:view_log")),
    db: Session = Depends(get_sync_db),
) -> list[PrintLogItem]:
    """Retrieve audit log of print jobs and reprint histories (P0-PRINT-2)."""
    logs = get_print_logs(db, limit=limit)
    return [
        PrintLogItem(
            id=str(item.id),
            template_name=item.template_name,
            document_type=item.document_type,
            language=item.language,
            is_reprint=item.is_reprint,
            reprint_count=item.reprint_count,
            original_print_id=str(item.original_print_id) if item.original_print_id else None,
            context_reference=item.context_reference,
            content_checksum=item.content_checksum,
            created_at=item.created_at.isoformat(),
            created_by=item.created_by,
            created_device=item.created_device,
        )
        for item in logs
    ]
