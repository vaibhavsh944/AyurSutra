"""Foundational Business Record Model.

Demonstrates and enforces PRD Section 6.2 rules:
- P0-DB-3: Standard columns and optimistic locking.
- P0-DB-4: Void-with-reason pattern (nothing deleted).
- P0-DB-5: Database CHECK constraints:
    1. Phone matches ^\\+91[6-9][0-9]{9}$
    2. Age between 0 and 120 (0 <= age <= 120)
    3. End time not before start time (end_time >= start_time)
"""

from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from backend.app.db.constraints import (
    age_check_constraint,
    phone_check_constraint,
    time_range_check_constraint,
)
from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class BusinessRecord(Base, StandardModelMixin):
    __tablename__ = "business_record"
    __table_args__ = (
        phone_check_constraint(column_name="phone", name="check_business_record_phone"),
        age_check_constraint(column_name="age", name="check_business_record_age"),
        time_range_check_constraint(
            start_column="start_time",
            end_column="end_time",
            name="check_business_record_time_range",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    phone: Mapped[str] = mapped_column(
        String(15),
        nullable=False,
        index=True,
        comment="Indian mobile format: +91[6-9]XXXXXXXXX",
    )

    age: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Age between 0 and 120 inclusive",
    )

    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    end_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True,
    )
