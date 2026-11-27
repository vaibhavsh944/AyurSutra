"""AyurSutra Database CHECK Constraints and Shared Validation Rules.

PRD Section 6.2 (P0-DB-5) & Section 6.6 (P0-VAL-1):
- Phone matches ^\\+91[6-9][0-9]{9}$ (Indian mobile numbers: +91 prefix followed by 6-9 and 9 digits)
- Age between 0 and 120 (0 <= age <= 120)
- End time not before start time (end_time >= start_time)
"""

import re

from sqlalchemy import CheckConstraint

# Exact regex pattern from PRD Section 6.2 (P0-DB-5)
PHONE_REGEX_PATTERN = r"^\+91[6-9][0-9]{9}$"
PHONE_REGEX = re.compile(PHONE_REGEX_PATTERN)

MIN_AGE = 0
MAX_AGE = 120


def is_valid_phone(phone: str) -> bool:
    """Validate phone against Indian mobile number pattern: +91[6-9]XXXXXXXXX."""
    if not phone:
        return False
    return bool(PHONE_REGEX.match(phone))


def is_valid_age(age: int) -> bool:
    """Validate age is between 0 and 120 inclusive."""
    return MIN_AGE <= age <= MAX_AGE


def phone_check_constraint(
    column_name: str = "phone", name: str = "check_valid_phone"
) -> CheckConstraint:
    """PostgreSQL CHECK constraint for Indian phone numbers."""
    return CheckConstraint(
        f"{column_name} ~ '^\\+91[6-9][0-9]{{9}}$'",
        name=name,
    )


def age_check_constraint(
    column_name: str = "age", name: str = "check_valid_age"
) -> CheckConstraint:
    """PostgreSQL CHECK constraint for patient/user age range (0 to 120)."""
    return CheckConstraint(
        f"{column_name} >= {MIN_AGE} AND {column_name} <= {MAX_AGE}",
        name=name,
    )


def time_range_check_constraint(
    start_column: str = "start_time",
    end_column: str = "end_time",
    name: str = "check_valid_time_range",
) -> CheckConstraint:
    """PostgreSQL CHECK constraint ensuring end time is not before start time."""
    return CheckConstraint(
        f"{end_column} >= {start_column}",
        name=name,
    )
