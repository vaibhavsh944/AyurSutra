"""Automated Test Suite for Phase 1 WP1.7: Thermal Slip, Reprint Log, and Zero-PII QR.

PRD Section 6.1, Section 6.2, Section 11 (WP1.7), Section 12:
- Real slip prints in all four languages (Kannada, English, Hindi, Marathi).
- The QR payload contains only UHID, Visit ID, and checksum (Zero PII).
- A reprint is labelled as a reprint in the log and has prominent reprint banner.
- Second tear-off slip carries token, symbol, and colour.
"""

from collections.abc import Generator

import pytest
from backend.app.core.qr_codec import decode_qr_payload
from backend.app.db.session import SyncSessionLocal
from backend.app.models.print_log import PrintLog
from backend.app.models.user import AppUser
from backend.app.services.print_service import (
    execute_print,
    render_patient_visit_slip_80mm,
)
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_thermal_slip_renders_in_all_four_languages() -> None:
    """Real slip prints in all four languages.

    PRD Section 6.2 & Section 12:
    'Real slip prints in all four languages.'
    """
    languages = ["kn", "en", "hi", "mr"]
    slip_data = {
        "name": "Basavaraj Patil",
        "age": 45,
        "gender": "MALE",
        "uhid": "AS-261122-000001-1",
        "visit_id": "V-261122-0001",
        "service_name": "OPD Panchakarma",
        "next_place": "Panchakarma Block A, Room 101",
        "token_number": 12,
        "token_series": "MAIN",
        "token_colour": "Red",
        "token_symbol": "Lotus",
    }

    for lang in languages:
        pdf_bytes, raw_text = render_patient_visit_slip_80mm(
            language=lang,
            is_reprint=False,
            reprint_count=0,
            data=slip_data,
            timestamp_ist="2026-11-22 10:30:00 IST",
            device_id="DEV-C1",
        )
        assert len(pdf_bytes) > 5000, f"PDF generation failed for language {lang}"
        assert pdf_bytes.startswith(b"%PDF-"), f"Output is not a valid PDF for language {lang}"
        assert "TOKEN: 012" in raw_text
        assert "Lotus" in raw_text
        assert "Red" in raw_text
        assert "V-261122-0001" in raw_text


def test_zero_pii_qr_payload_verification() -> None:
    """The QR payload contains only UHID, Visit ID, and checksum.

    PRD Section 6.2 & Section 12:
    'The QR payload contains only UHID, Visit ID and checksum.'
    """
    slip_data = {
        "name": "Lakshmi Kulkarni",
        "age": 36,
        "gender": "FEMALE",
        "uhid": "AS-261122-000002-2",
        "visit_id": "V-261122-0002",
        "token_number": 5,
        "token_colour": "Orange",
        "token_symbol": "Moon",
    }

    _, raw_text = render_patient_visit_slip_80mm(
        language="en",
        is_reprint=False,
        reprint_count=0,
        data=slip_data,
        timestamp_ist="2026-11-22 11:00:00 IST",
        device_id="DEV-C1",
    )

    # Extract QR payload from raw text
    lines = raw_text.splitlines()
    qr_line = next(line for line in lines if "Zero-PII QR" in line)
    qr_payload = qr_line.split("Zero-PII QR:")[1].strip()

    decoded = decode_qr_payload(qr_payload)
    assert decoded["uhid"] == "AS-261122-000002-2"
    assert decoded["visit_id"] == "V-261122-0002"
    # Raw payload structure is AYUR:<uhid>:<visit_id>:<checksum>
    parts = qr_payload.split(":")
    assert len(parts) == 4
    assert parts[0] == "AYUR"
    assert len(parts[3]) == 8  # 8-char hex checksum

    # ZERO PII Assertion: Must not contain name, phone, age, diagnosis, village
    assert "Lakshmi" not in qr_payload
    assert "Kulkarni" not in qr_payload
    assert "FEMALE" not in qr_payload
    assert "Panchakarma" not in qr_payload


def test_reprint_logged_and_banner_rendered(db: Session) -> None:
    """A reprint is labelled as a reprint in the log and prints with a reprint banner.

    PRD Section 6.2 & Section 12:
    'A reprint is labelled as a reprint in the log.'
    """
    import uuid

    user = db.scalars(select(AppUser).where(AppUser.user_id == "admin")).first()
    assert user is not None

    suffix = uuid.uuid4().hex[:6]
    visit_id = f"V-261122-{suffix}"
    context_ref = f"visit:{visit_id}"
    slip_data = {
        "name": "Shivaji Rao",
        "age": 52,
        "gender": "MALE",
        "uhid": "AS-261122-000099-9",
        "visit_id": visit_id,
        "token_number": 8,
        "token_series": "MAIN",
        "token_colour": "Blue",
        "token_symbol": "Conch",
    }

    # 1. Initial print
    res1 = execute_print(
        session=db,
        template_name="patient_visit_slip",
        document_type="thermal_slip_80mm",
        language="en",
        data=slip_data,
        context_reference=context_ref,
        user=user,
        device_id="DEV-C1",
    )
    assert res1.print_log.is_reprint is False
    assert res1.print_log.reprint_count == 0
    assert "[REPRINT" not in res1.raw_text

    # 2. Reprint request
    res2 = execute_print(
        session=db,
        template_name="patient_visit_slip",
        document_type="thermal_slip_80mm",
        language="en",
        data=slip_data,
        context_reference=context_ref,
        user=user,
        device_id="DEV-C1",
        is_reprint_requested=True,
    )
    assert res2.print_log.is_reprint is True
    assert res2.print_log.reprint_count == 1
    assert "[REPRINT #1]" in res2.raw_text

    # Verify reprint is persisted in print_log table
    db.expire_all()
    logs = list(
        db.scalars(
            select(PrintLog)
            .where(PrintLog.context_reference == context_ref)
            .order_by(PrintLog.created_at.asc())
        ).all()
    )
    assert len(logs) == 2
    assert logs[0].is_reprint is False
    assert logs[1].is_reprint is True
    assert logs[1].reprint_count == 1
