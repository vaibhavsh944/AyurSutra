"""AyurSutra Phase 0 WP0.6 ID Service, Verhoeff, and QR Codec Tests.

Verifies PRD Section 6.5 (P0-ID-1 to P0-ID-5) & Section 11 Acceptance Tests:
1. Verhoeff algorithm catches 100% of single-digit and adjacent-swap errors for 10,000 random UHIDs (P0-ID-1).
2. Two simultaneous requests for the same ID series never return the same number (1,000-request concurrency test).
3. The QR encoder strictly refuses any field other than UHID and Visit ID (P0-ID-5).
4. Corrupted or tampered QR payload fails checksum verification (P0-ID-5).
5. Gap-free series (bill numbers) never skip on a failed transaction (P0-ID-4).
6. Downtime UHID range is partitioned from live range (P0-ID-3).
7. Merging two patients preserves old UHID as an alias (P0-ID-2).
8. Visit ID, Prescription ID, Token, Course ID, and Session ID formatting.
"""

import random
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, timezone

import pytest
from backend.app.core.qr_codec import decode_qr_payload, encode_qr_payload
from backend.app.core.verhoeff import compute_verhoeff_check_digit, validate_verhoeff
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.id_service import (
    BOOKING_REF_ALPHABET,
    format_course_id,
    format_session_id,
    generate_bill_number,
    generate_booking_reference,
    generate_prescription_id,
    generate_token,
    generate_uhid,
    generate_visit_id,
    get_next_counter,
    record_patient_merge_alias,
    resolve_uhid,
    validate_uhid,
)
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

client = TestClient(app)
IST = timezone(timedelta(hours=5, minutes=30))

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# --- 1. Verhoeff Algorithm 10,000-Random-UHID Proof (P0-ID-1, Section 11) ---


def test_verhoeff_10000_uhids_single_digit_and_adjacent_swaps() -> None:
    """Rigorous proof: Verhoeff catches 100% of single-digit and adjacent-swap errors across 10,000 UHIDs.

    PRD Section 6.5 (P0-ID-1):
    'A test proves this over all single-digit and adjacent-swap errors for 10,000 random UHIDs.'
    """
    random.seed(42)  # Deterministic test seed

    # Sample 10,000 random 7-digit numbers
    sample_size = 10_000
    for _ in range(sample_size):
        # Generate random 7-digit payload
        num_val = random.randint(0, 9_999_999)
        payload_7 = f"{num_val:07d}"

        # 1. Compute check digit
        check_digit = compute_verhoeff_check_digit(payload_7)
        full_8 = f"{payload_7}{check_digit}"

        # Valid number must pass validation
        assert validate_verhoeff(full_8) is True, f"Valid UHID {full_8} failed verification"

        # 2. Test ALL single-digit errors (for each of 8 positions, test all 9 substitutions)
        # 8 positions * 9 substitutions = 72 tests per UHID
        full_chars = list(full_8)
        for pos in range(8):
            orig_digit = int(full_chars[pos])
            for alt_digit in range(10):
                if alt_digit == orig_digit:
                    continue
                corrupted = full_chars.copy()
                corrupted[pos] = str(alt_digit)
                corrupted_str = "".join(corrupted)
                assert validate_verhoeff(corrupted_str) is False, (
                    f"Verhoeff missed single-digit substitution: original {full_8}, corrupted {corrupted_str}"
                )

        # 3. Test ALL adjacent transposition errors (swap digits at pos and pos+1)
        for pos in range(7):
            if full_chars[pos] == full_chars[pos + 1]:
                # Swapping identical neighbouring digits produces identical number
                continue
            swapped = full_chars.copy()
            swapped[pos], swapped[pos + 1] = swapped[pos + 1], swapped[pos]
            swapped_str = "".join(swapped)
            assert validate_verhoeff(swapped_str) is False, (
                f"Verhoeff missed adjacent swap: original {full_8}, swapped {swapped_str}"
            )


# --- 2. 1,000 Concurrent Requests Test for ID Counter (Section 11) ---


def test_1000_concurrent_requests_never_collide() -> None:
    """Verify 1,000 concurrent requests for the same ID series never return duplicate values.

    PRD Section 11:
    'Two simultaneous requests for the same ID series never return the same number (1,000-request test).'
    """
    series_name = f"test_concurrency_{uuid.uuid4().hex[:12]}"
    num_requests = 1000
    results: list[int] = []

    def fetch_counter() -> int:
        session: Session = SyncSessionLocal()
        try:
            val = get_next_counter(session, series=series_name, period_key="global")
            session.commit()
            return val
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(fetch_counter) for _ in range(num_requests)]
        for f in futures:
            results.append(f.result())

    # Assert exactly 1,000 unique sequential values
    assert len(results) == num_requests
    unique_results = set(results)
    assert len(unique_results) == num_requests, (
        f"Concurrency collision detected! Expected {num_requests} unique values, got {len(unique_results)}"
    )
    assert min(results) == 1
    assert max(results) == num_requests


# --- 3. Strict Zero-PII QR Codec (P0-ID-5 & Section 11) ---


def test_qr_encoder_refuses_any_personal_field() -> None:
    """Assert QR encoder strictly rejects any field other than UHID and Visit ID (P0-ID-5).

    PRD Section 6.5 & Section 11:
    'The QR encoder refuses any field other than UHID, Visit ID and checksum.'
    """
    uhid = "AS-00000018"
    visit_id = "V-261122-0001"

    # 1. Valid invocation: only UHID and Visit ID
    payload = encode_qr_payload(uhid=uhid, visit_id=visit_id)
    assert payload.startswith("AYUR:AS-00000018:V-261122-0001:")

    # 2. Refuses 'name'
    with pytest.raises(ValueError, match="Zero-PII Violation"):
        encode_qr_payload(uhid=uhid, visit_id=visit_id, name="Patient Name")

    # 3. Refuses 'phone'
    with pytest.raises(ValueError, match="Zero-PII Violation"):
        encode_qr_payload(uhid=uhid, visit_id=visit_id, phone="+919876543210")

    # 4. Refuses 'age'
    with pytest.raises(ValueError, match="Zero-PII Violation"):
        encode_qr_payload(uhid=uhid, visit_id=visit_id, age=35)

    # 5. Refuses 'diagnosis'
    with pytest.raises(ValueError, match="Zero-PII Violation"):
        encode_qr_payload(uhid=uhid, visit_id=visit_id, diagnosis="Amavata")


def test_qr_decoder_validates_checksum_and_catches_tampering() -> None:
    """Assert QR decoder verifies checksum and rejects corrupted/tampered payloads (P0-ID-5)."""
    uhid = "AS-00000018"
    visit_id = "V-261122-0001"

    # 1. Successful encode and decode roundtrip
    encoded = encode_qr_payload(uhid=uhid, visit_id=visit_id)
    decoded = decode_qr_payload(encoded)
    assert decoded["uhid"] == uhid
    assert decoded["visit_id"] == visit_id

    # 2. Corrupting UHID breaks checksum
    tampered_uhid = encoded.replace("AS-00000018", "AS-00000019")
    with pytest.raises(ValueError, match="checksum verification failed"):
        decode_qr_payload(tampered_uhid)

    # 3. Corrupting checksum directly
    tampered_checksum = encoded[:-2] + ("00" if encoded[-2:] != "00" else "11")
    with pytest.raises(ValueError, match="checksum verification failed"):
        decode_qr_payload(tampered_checksum)


# --- 4. Gap-Free Bill Series Never Skips on Rollback (P0-ID-4) ---


def test_gap_free_bill_number_on_rollback(db_session: Session) -> None:
    """Verify bill number counter does not advance if a transaction fails (P0-ID-4).

    PRD Section 6.5 (P0-ID-4):
    'Gap-free series (bill numbers) never skip on a failed transaction.'
    """
    fixed_date = date(2026, 11, 22)

    # Read current counter or seed
    _ = generate_bill_number(db_session, date_val=fixed_date)
    db_session.commit()

    # Next attempt rolls back
    try:
        c2 = generate_bill_number(db_session, date_val=fixed_date)
        # Simulate business failure
        raise RuntimeError("Simulated transaction failure during bill creation")
    except RuntimeError:
        db_session.rollback()

    # Next transaction must receive c2 value (no gap!)
    c3 = generate_bill_number(db_session, date_val=fixed_date)
    db_session.commit()

    assert c2 == c3, f"Bill series skipped on failed transaction! Expected {c2}, got {c3}"


# --- 5. Downtime Range Separation & UHID Alias (P0-ID-2, P0-ID-3) ---


def test_downtime_uhid_partition(db_session: Session) -> None:
    """Verify downtime UHIDs are partitioned from live UHIDs (P0-ID-3)."""
    live_uhid = generate_uhid(db_session, prefix="AS-", is_downtime=False)
    downtime_uhid = generate_uhid(db_session, prefix="AS-", is_downtime=True)
    db_session.commit()

    assert validate_uhid(live_uhid) is True
    assert validate_uhid(downtime_uhid) is True

    # Live suffix < 9000000, downtime suffix >= 9000000
    live_num = int(live_uhid[3:-1])
    downtime_num = int(downtime_uhid[3:-1])
    assert live_num < 5_000_000
    assert downtime_num >= 9_000_000


def test_patient_merge_preserves_uhid_alias(db_session: Session) -> None:
    """Verify merged patient preserves old UHID as permanent alias (P0-ID-2)."""
    primary = f"AS-P-{uuid.uuid4().hex[:6]}"
    old_alias = f"AS-A-{uuid.uuid4().hex[:6]}"

    # Record merge
    record_patient_merge_alias(
        db_session, primary_uhid=primary, alias_uhid=old_alias, reason="Duplicate merge"
    )
    db_session.commit()

    # Resolving old alias yields primary
    assert resolve_uhid(db_session, old_alias) == primary
    # Resolving unrelated returns itself
    assert resolve_uhid(db_session, "AS-99999999") == "AS-99999999"


# --- 6. Formatted Daily Identifiers & Helpers (PRD Section 6.5) ---


def test_booking_reference_alphabet() -> None:
    """Verify booking reference is 6 characters from the 31-character unambiguous set."""
    ref = generate_booking_reference()
    assert len(ref) == 6
    assert all(c in BOOKING_REF_ALPHABET for c in ref)
    # Ambiguous characters excluded by PRD Section 6.5 must NEVER appear
    for ambiguous in "BILOSZ015":
        assert ambiguous not in ref


def test_formatted_id_helpers(db_session: Session) -> None:
    """Verify Visit ID, Prescription ID, Token, Course ID, and Session ID formats."""
    test_d = date(2026, 11, 22)

    # Visit ID: V-YYMMDD-NNNN
    v_id = generate_visit_id(db_session, date_val=test_d)
    assert v_id.startswith("V-261122-")

    # Prescription ID: RX-YYMMDD-NNNN
    rx_id = generate_prescription_id(db_session, date_val=test_d)
    assert rx_id.startswith("RX-261122-")

    # Token: integer 1 to 999
    token = generate_token(db_session, counter_id="RECEPTION_1", date_val=test_d)
    assert 1 <= token <= 999

    # Course ID and Session ID helpers
    course_id = format_course_id("AS-00000018", 1)
    assert course_id == "C-AS-00000018-1"

    session_id = format_session_id(course_id, day=3, sitting=1)
    assert session_id == "S-C-AS-00000018-1-3-1"


# --- 7. HTTP API Identifier Routes ---


def test_identifiers_api_endpoints() -> None:
    """Verify HTTP API identifier endpoints enforce permissions and return valid data."""
    # Login as admin
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    admin_cookie = login_resp.cookies[COOKIE_NAME]

    # QR encode endpoint (zero-PII)
    qr_resp = client.post(
        "/api/v1/identifiers/qr/encode",
        json={"uhid": "AS-00000018", "visit_id": "V-261122-0001"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert qr_resp.status_code == 200
    qr_payload = qr_resp.json()["payload"]

    # QR decode endpoint
    dec_resp = client.post(
        "/api/v1/identifiers/qr/decode",
        json={"payload": qr_payload},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["uhid"] == "AS-00000018"
    assert dec_resp.json()["visit_id"] == "V-261122-0001"

    # QR encode rejects personal data (forbidden extra fields)
    bad_qr_resp = client.post(
        "/api/v1/identifiers/qr/encode",
        json={"uhid": "AS-00000018", "visit_id": "V-261122-0001", "name": "Patient Name"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert bad_qr_resp.status_code == 422  # Rejected by schema extra="forbid"
