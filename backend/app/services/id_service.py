"""AyurSutra Identifier Generation Service.

PRD Section 6.5 (P0-ID-1 to P0-ID-5):
- Single ID service used by all hospital phases.
- Counters live in a table and are taken with row lock (FOR UPDATE).
- Verhoeff check digits for UHID (P0-ID-1).
- UHID merge alias preservation (P0-ID-2).
- Reserved downtime UHID range (P0-ID-3).
- Gap-free series for bill numbers (P0-ID-4).
- Booking reference from secure unambiguous character set.
- Visit IDs (V-YYMMDD-NNNN) and Prescription IDs (RX-YYMMDD-NNNN).
- Daily queue tokens (1 to 999 per counter).
"""

import re
import secrets
from datetime import date, datetime, timedelta, timezone

from backend.app.core.verhoeff import compute_verhoeff_check_digit, validate_verhoeff
from backend.app.models.id_counter import UhidAlias
from sqlalchemy import select, text
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))

# 31-character unambiguous alphabet (excludes B, I, L, O, S, Z, 0, 1, 5, 8)
BOOKING_REF_ALPHABET = "ACDEFGHJKMNPQRTUVWXY2346789"
BOOKING_REF_LENGTH = 6
BOOKING_REF_REGEX = re.compile(r"^[ACDEFGHJKMNPQRTUVWXY2346789]{6}$")


def get_current_ist_date() -> date:
    """Return today's date in Indian Standard Time (IST +05:30)."""
    return datetime.now(IST).date()


def get_financial_year_key(date_val: date | None = None) -> str:
    """Return Indian Financial Year key (1 April - 31 March). Example: 'FY2627'."""
    d = date_val or get_current_ist_date()
    if d.month >= 4:
        y1 = d.year % 100
        y2 = (d.year + 1) % 100
    else:
        y1 = (d.year - 1) % 100
        y2 = d.year % 100
    return f"FY{y1:02d}{y2:02d}"


def get_next_counter(session: Session, series: str, period_key: str = "global") -> int:
    """Retrieve and increment counter atomically under row-level database lock.

    PRD Section 6.5:
    'Counters live in a table and are taken with a row lock so two requests never get the same number.'
    """
    stmt = text("""
        INSERT INTO id_counter (id, series, period_key, last_value)
        VALUES (gen_random_uuid(), :series, :period_key, 1)
        ON CONFLICT (series, period_key)
        DO UPDATE SET last_value = id_counter.last_value + 1, updated_at = CURRENT_TIMESTAMP
        RETURNING last_value;
    """)
    val = session.execute(stmt, {"series": series, "period_key": period_key}).scalar_one()
    return int(val)


def generate_uhid(
    session: Session,
    prefix: str = "AS-",
    is_downtime: bool = False,
    downtime_offset: int = 9000000,
) -> str:
    """Generate a unique UHID with Verhoeff check digit.

    PRD Section 6.5:
    Format: prefix + 7 digits + 1 check digit (e.g., AS-00000018).
    Live counter starts from 1; downtime range starts at offset to guarantee separation.
    """
    if is_downtime:
        counter_val = downtime_offset + get_next_counter(session, "uhid_downtime", "global")
    else:
        counter_val = get_next_counter(session, "uhid", "global")

    digits_7 = f"{counter_val:07d}"
    check_digit = compute_verhoeff_check_digit(digits_7)
    return f"{prefix}{digits_7}{check_digit}"


def validate_uhid(uhid_str: str, expected_prefix: str = "AS-") -> bool:
    """Validate UHID format and Verhoeff check digit (P0-ID-1)."""
    if not uhid_str or not isinstance(uhid_str, str):
        return False

    if not uhid_str.startswith(expected_prefix):
        return False

    suffix = uhid_str[len(expected_prefix) :]
    # Expect exactly 8 digits: 7 payload digits + 1 check digit
    if len(suffix) != 8 or not suffix.isdigit():
        return False

    return validate_verhoeff(suffix)


def generate_booking_reference(length: int = BOOKING_REF_LENGTH) -> str:
    """Generate random booking reference from secure 31-character set (PRD Section 6.5)."""
    return "".join(secrets.choice(BOOKING_REF_ALPHABET) for _ in range(length))


def generate_visit_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Visit ID in format V-YYMMDD-NNNN (PRD Section 6.5)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "visit", period_key)
    return f"V-{period_key}-{counter:04d}"


def generate_prescription_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Prescription ID in format RX-YYMMDD-NNNN (PRD Section 6.5)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "prescription", period_key)
    return f"RX-{period_key}-{counter:04d}"


def generate_consultation_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Consultation ID in format C-YYMMDD-NNNN (PRD Section 6.3)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "consultation", period_key)
    return f"C-{period_key}-{counter:04d}"


def generate_token(session: Session, counter_id: str, date_val: date | None = None) -> int:
    """Generate daily integer token (1 to 999) per service counter (PRD Section 6.5)."""
    d = date_val or get_current_ist_date()
    period_key = f"{counter_id}_{d.strftime('%y%m%d')}"
    token_num = get_next_counter(session, "token", period_key)
    return token_num


def generate_course_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Course ID in format CRS-YYMMDD-NNNN (PRD Phase 2 Section 8)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "course", period_key)
    return f"CRS-{period_key}-{counter:04d}"


def generate_session_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Session ID in format SES-YYMMDD-NNNN (PRD Phase 2 Section 8)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "session", period_key)
    return f"SES-{period_key}-{counter:04d}"


def generate_assessment_id(session: Session, date_val: date | None = None) -> str:
    """Generate daily Prakriti Assessment ID in format PRAK-YYMMDD-NNNN (PRD Phase 2 Section 10)."""
    d = date_val or get_current_ist_date()
    period_key = d.strftime("%y%m%d")
    counter = get_next_counter(session, "assessment", period_key)
    return f"PRAK-{period_key}-{counter:04d}"


def format_course_id(uhid: str, course_num: int) -> str:
    """Format therapy Course ID (e.g., C-AS-00000018-1)."""
    return f"C-{uhid}-{course_num}"


def format_session_id(course_id: str, day: int, sitting: int) -> str:
    """Format therapy Session ID (e.g., S-C-AS-00000018-1-3-1)."""
    return f"S-{course_id}-{day}-{sitting}"


def generate_bill_number(session: Session, date_val: date | None = None) -> str:
    """Generate gap-free financial year bill number (P0-ID-4).

    PRD Section 6.5 (P0-ID-4):
    'Gap-free series (bill numbers) never skip on a failed transaction.'
    """
    fy_key = get_financial_year_key(date_val)
    counter = get_next_counter(session, "bill", fy_key)
    return f"BILL-{fy_key}-{counter:06d}"


def record_patient_merge_alias(
    session: Session,
    primary_uhid: str,
    alias_uhid: str,
    reason: str | None = None,
) -> UhidAlias:
    """Record a deprecated UHID as a permanent alias of the primary UHID (P0-ID-2)."""
    alias_record = UhidAlias(
        primary_uhid=primary_uhid,
        alias_uhid=alias_uhid,
        reason=reason,
    )
    session.add(alias_record)
    session.flush()
    return alias_record


def resolve_uhid(session: Session, query_uhid: str) -> str:
    """Resolve a UHID, following aliases if merged (P0-ID-2)."""
    stmt = select(UhidAlias.primary_uhid).where(UhidAlias.alias_uhid == query_uhid)
    primary = session.scalars(stmt).first()
    return primary if primary else query_uhid
