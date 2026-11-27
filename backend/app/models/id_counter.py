"""ID Counter and UHID Alias Models.

PRD Section 6.5 & Section 7:
- Counters live in a table and are taken with row lock (P0-ID-1 to P0-ID-5).
- Table id_counter: series, period_key, last_value.
- Table uhid_alias: primary_uhid, alias_uhid, reason.
"""

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import BigInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class IdCounter(Base, StandardModelMixin):
    __tablename__ = "id_counter"
    __table_args__ = (UniqueConstraint("series", "period_key", name="uq_id_counter_series_period"),)

    series: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="Identifier series: uhid, uhid_downtime, visit, prescription, bill, token",
    )

    period_key: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="global",
        index=True,
        comment="Period grouping: 'global', YYMMDD, or FYXXXX",
    )

    last_value: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        comment="Current counter value, incremented under row-level lock",
    )


class UhidAlias(Base, StandardModelMixin):
    __tablename__ = "uhid_alias"

    primary_uhid: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="Surviving UHID after patient merge",
    )

    alias_uhid: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Deprecated UHID maintained as permanent alias (P0-ID-2)",
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Merge reason code or auditor note",
    )
