"""Automated Test Suite for Print Framework and Test Page.

Implements and verifies PRD Section 6.9 (P0-PRINT-1 to P0-PRINT-3) & Section 11:
- P0-PRINT-1: Renders templates into thermal-slip layout (80 mm) and A4 PDF in
  all four languages (English, Kannada, Hindi, Marathi) using bundled fonts.
- P0-PRINT-2: Every print is logged. A reprint is clearly marked as a reprint.
- P0-PRINT-3: Test page prints Kannada, Hindi and Marathi lines and a QR from
  the Zero-PII QR codec.
"""

import uuid
from collections.abc import Generator

import pytest
from backend.app.core.qr_codec import decode_qr_payload
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.print_service import (
    execute_print,
    render_a4_pdf,
    render_thermal_slip_80mm,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_as(role_code: str, db: Session) -> str:
    """Helper to log in as a user with a given role and return session cookie."""
    user_id = f"test_{role_code.lower()}_print"
    pin = "Test@123"

    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role_code} Print",
            role_id=role_code,
            pin_hash=hash_pin(pin),
            active=True,
        )
        db.add(user)
        db.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200, f"Login failed for {role_code}: {login_resp.json()}"
    return str(login_resp.cookies[COOKIE_NAME])


# --- 1. Thermal Slip (80 mm) and A4 PDF Rendering in 4 Languages (P0-PRINT-1) ---


def test_thermal_slip_80mm_renders_in_all_four_languages() -> None:
    """PRD P0-PRINT-1: Thermal-slip layout (80 mm) renders in en, kn, hi, mr with local fonts."""
    languages = ["en", "kn", "hi", "mr"]
    data = {"uhid": "100000000005", "visit_id": "VIS-20261122-0042"}

    for lang in languages:
        pdf_bytes, raw_text = render_thermal_slip_80mm(
            template_name="token_slip",
            language=lang,
            is_reprint=False,
            reprint_count=0,
            data=data,
            timestamp_ist="2026-11-22 10:00:00 IST",
            device_id=ADMIN_DEVICE_ID,
        )

        # PDF header validation
        assert pdf_bytes.startswith(b"%PDF-"), f"Failed for {lang}: invalid PDF bytes"
        assert len(pdf_bytes) > 1000

        # ESC/POS raw text must include all four native scripts (P0-PRINT-3)
        assert "ಕನ್ನಡ: ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ಪರೀಕ್ಷೆ" in raw_text
        assert "हिन्दी: आयुर्सूत्र अस्पताल परीक्षण" in raw_text
        assert "मराठी: आयुर्सूत्र रुग्णालय चाचणी" in raw_text
        assert "AYUR:100000000005:VIS-20261122-0042" in raw_text


def test_a4_pdf_renders_in_all_four_languages() -> None:
    """PRD P0-PRINT-1: A4 PDF layout renders in en, kn, hi, mr."""
    languages = ["en", "kn", "hi", "mr"]
    data = {
        "title": "Clinical Summary Report",
        "uhid": "100000000005",
        "visit_id": "VIS-20261122-0042",
    }

    for lang in languages:
        pdf_bytes, raw_text = render_a4_pdf(
            template_name="consultation_summary",
            language=lang,
            is_reprint=False,
            reprint_count=0,
            data=data,
            timestamp_ist="2026-11-22 10:00:00 IST",
            device_id=ADMIN_DEVICE_ID,
        )

        assert pdf_bytes.startswith(b"%PDF-")
        assert len(pdf_bytes) > 2000
        assert "A4 DOCUMENT: Clinical Summary Report" in raw_text


# --- 2. Print Logging & Reprint Tracking (P0-PRINT-2) ---


def test_every_print_logged_and_reprints_marked_prominently(db_session: Session) -> None:
    """PRD P0-PRINT-2:

    'Every print is logged. A reprint is marked as a reprint.'
    """
    user = db_session.scalars(select(AppUser).where(AppUser.user_id == "admin")).first()
    assert user is not None

    context_ref = f"VIS-PRINT-{uuid.uuid4().hex[:8]}"

    # 1. First Print (Original)
    print_1_result = execute_print(
        session=db_session,
        user=user,
        device_id=ADMIN_DEVICE_ID,
        template_name="token_slip",
        document_type="thermal_slip_80mm",
        language="kn",
        context_reference=context_ref,
        data={"uhid": "100000000005", "visit_id": "VIS-001"},
        is_reprint_requested=False,
    )
    print_1 = print_1_result.print_log

    assert print_1.is_reprint is False
    assert print_1.reprint_count == 0
    assert print_1.original_print_id is None
    assert print_1.created_by == "admin"
    assert print_1.created_device == ADMIN_DEVICE_ID

    # Verify event_log entry for original print
    event_1 = db_session.scalars(
        select(EventLog).where(
            EventLog.entity_type == "print_log",
            EventLog.entity_id == str(print_1.id),
        )
    ).first()
    assert event_1 is not None
    assert event_1.action == "PRINT"
    assert event_1.new_value is not None
    assert event_1.new_value["is_reprint"] is False

    # 2. Second Print with Same Context Reference -> Must be automatically marked as REPRINT
    print_2_result = execute_print(
        session=db_session,
        user=user,
        device_id=ADMIN_DEVICE_ID,
        template_name="token_slip",
        document_type="thermal_slip_80mm",
        language="kn",
        context_reference=context_ref,
        data={"uhid": "100000000005", "visit_id": "VIS-001"},
    )
    print_2 = print_2_result.print_log

    assert print_2.is_reprint is True
    assert print_2.reprint_count == 1
    assert str(print_2.original_print_id) == str(print_1.id)

    # Verify raw thermal text contains reprint banner
    assert "[REPRINT #1]" in print_2_result.raw_text

    # 3. Third Print -> Increment reprint count to 2
    print_3_result = execute_print(
        session=db_session,
        user=user,
        device_id=ADMIN_DEVICE_ID,
        template_name="token_slip",
        document_type="thermal_slip_80mm",
        language="hi",
        context_reference=context_ref,
        data={"uhid": "100000000005", "visit_id": "VIS-001"},
    )
    print_3 = print_3_result.print_log

    assert print_3.is_reprint is True
    assert print_3.reprint_count == 2
    assert str(print_3.original_print_id) == str(print_1.id)


# --- 3. Test Page with Kannada, Hindi, Marathi and QR Code (P0-PRINT-3 & Section 11) ---


def test_print_test_page_endpoint_generates_multilingual_qr_slip(db_session: Session) -> None:
    """PRD Section 11 & Section 6.9 (P0-PRINT-3):

    'A test page prints a Kannada, Hindi and Marathi line and a QR from the QR codec,
    so printer and font problems are found now.'
    """
    cookie = _login_as("RECEPTION", db_session)

    resp = client.get(
        "/api/v1/print/test-page?document_type=thermal_slip_80mm&language=kn",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200, resp.json()
    body = resp.json()

    assert body["template_name"] == "test_page"
    assert body["document_type"] == "thermal_slip_80mm"
    assert body["language"] == "kn"
    assert len(body["pdf_base64"]) > 500

    raw_text = body["raw_thermal_text"]
    assert "ಕನ್ನಡ: ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ಪರೀಕ್ಷೆ" in raw_text
    assert "हिन्दी: आयुर्सूत्र अस्पताल परीक्षण" in raw_text
    assert "मराठी: आयुर्सूत्र रुग्णालय चाचणी" in raw_text
    assert "AYUR:100000000005:VIS-20261122-0042" in raw_text

    # Decode Zero-PII QR code payload from raw slip to ensure validity
    for line in raw_text.splitlines():
        if line.startswith("AYUR:"):
            decoded = decode_qr_payload(line)
            assert decoded["uhid"] == "100000000005"
            assert decoded["visit_id"] == "VIS-20261122-0042"

    # Verify binary download endpoint
    dl_resp = client.get(
        "/api/v1/print/test-page/download?document_type=thermal_slip_80mm",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert dl_resp.status_code == 200
    assert dl_resp.headers["content-type"] == "application/pdf"
    assert dl_resp.content.startswith(b"%PDF-")


def test_print_logs_endpoint_audit_trail(db_session: Session) -> None:
    """PRD P0-PRINT-2: Audit viewer for print logs."""
    cookie = _login_as("ADMIN", db_session)

    resp = client.get(
        "/api/v1/print/logs?limit=10",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200, resp.json()
    items = resp.json()
    assert isinstance(items, list)
    assert len(items) > 0

    first = items[0]
    assert "id" in first
    assert "template_name" in first
    assert "content_checksum" in first
    assert "is_reprint" in first
