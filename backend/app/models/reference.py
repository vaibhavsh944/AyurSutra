"""Phase 1 Reference Data Models.

PRD Section 4.4, Section 5.7, Section 6.1, Section 8:
- Service
- Counter
- StatusDefinition
- PriorityReason
- PaymentCategory
- LocationState, LocationDistrict, LocationTaluka, LocationVillage
"""

import uuid
from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Service(Base, StandardModelMixin):
    """Clinical / hospital service master.

    PRD Section 4.4: From service master (e.g. OPD Panchakarma, OPD General).
    Decides the Next place to go printed on slip.
    """

    __tablename__ = "service"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(128), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(128), nullable=True)
    name_mr: Mapped[str | None] = mapped_column(String(128), nullable=True)

    next_place_en: Mapped[str] = mapped_column(String(256), nullable=False)
    next_place_kn: Mapped[str | None] = mapped_column(String(256), nullable=True)
    next_place_hi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    next_place_mr: Mapped[str | None] = mapped_column(String(256), nullable=True)

    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Counter(Base, StandardModelMixin):
    """Registration counter tied to registered device.

    PRD Section 6.1 & Section 7:
    Tokens restart daily per counter, 1 to 999.
    Holds reserved downtime UHID range.
    """

    __tablename__ = "counter"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    device_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("device.id"), nullable=True
    )
    token_series: Mapped[str] = mapped_column(String(16), default="MAIN", nullable=False)
    downtime_uhid_from: Mapped[str] = mapped_column(String(32), nullable=False)
    downtime_uhid_to: Mapped[str] = mapped_column(String(32), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StatusDefinition(Base, StandardModelMixin):
    """Visit / workflow status definition reference table.

    PRD Section 6.3: Reference table so later phases only add rows.
    CHECKED_IN, LEFT_WITHOUT_SEEN, VOIDED in Phase 1.
    """

    __tablename__ = "status_definition"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    label_en: Mapped[str] = mapped_column(String(128), nullable=False)
    label_kn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_hi: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_mr: Mapped[str | None] = mapped_column(String(128), nullable=True)
    phase_added: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_terminal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PriorityReason(Base, StandardModelMixin):
    """Priority reasons for expedited care.

    PRD Section 4.4: senior citizen, disabled, pregnant, travelled >100 km, doctor request.
    VIP requires supervisor login.
    """

    __tablename__ = "priority_reason"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    label_en: Mapped[str] = mapped_column(String(128), nullable=False)
    label_kn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_hi: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_mr: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requires_supervisor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PaymentCategory(Base, StandardModelMixin):
    """Payment category label.

    PRD Section 4.4: self-pay, hospital scheme, government scheme, staff, charity.
    Label only in Phase 1.
    """

    __tablename__ = "payment_category"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    label_en: Mapped[str] = mapped_column(String(128), nullable=False)
    label_kn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_hi: Mapped[str | None] = mapped_column(String(128), nullable=True)
    label_mr: Mapped[str | None] = mapped_column(String(128), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LocationState(Base, StandardModelMixin):
    """State reference table for location hierarchy."""

    __tablename__ = "location_state"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    districts: Mapped[list["LocationDistrict"]] = relationship(
        "LocationDistrict", back_populates="state", cascade="all, delete-orphan"
    )


class LocationDistrict(Base, StandardModelMixin):
    """District reference table for location hierarchy."""

    __tablename__ = "location_district"

    state_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_state.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    state: Mapped["LocationState"] = relationship("LocationState", back_populates="districts")
    talukas: Mapped[list["LocationTaluka"]] = relationship(
        "LocationTaluka", back_populates="district", cascade="all, delete-orphan"
    )


class LocationTaluka(Base, StandardModelMixin):
    """Taluka / Sub-district reference table for location hierarchy."""

    __tablename__ = "location_taluka"

    district_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_district.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    district: Mapped["LocationDistrict"] = relationship(
        "LocationDistrict", back_populates="talukas"
    )
    villages: Mapped[list["LocationVillage"]] = relationship(
        "LocationVillage", back_populates="taluka", cascade="all, delete-orphan"
    )


class LocationVillage(Base, StandardModelMixin):
    """Village / Town reference table for location hierarchy."""

    __tablename__ = "location_village"

    taluka_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("location_taluka.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_test_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    taluka: Mapped["LocationTaluka"] = relationship("LocationTaluka", back_populates="villages")
