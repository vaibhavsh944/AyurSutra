"""Pydantic Schemas for Reception Daily and Registration Audit Reports (WP1.11).

PRD Phase 1:
- Section 3: report:reception_daily, report:registration_audit
- Section 5.1 & 5.2: Search patterns and record view audit
- Section 7: Share of back-entered records per counter
- Section 11 & 12: Acceptance reports match test data
"""

from datetime import date
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class ReceptionDailyReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    report_date: date
    total_visits: int
    new_patients: int
    returning_patients: int
    visits_by_type: dict[str, int]
    visits_by_service: dict[str, int]
    visits_by_payment_category: dict[str, int]
    visits_by_counter: dict[str, int]
    left_without_seen_count: int
    voided_count: int
    back_entered_count: int
    downtime_share_percent: float
    generated_at: str


class RegistrationAuditReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_date: date
    to_date: date
    total_registrations: int
    demographic_edits_count: int
    merges_count: int
    unmerges_count: int
    duplicate_decisions_count: int
    back_entered_count: int
    reconciliations_count: int
    active_temporary_patients_count: int
    demographic_edits: list[dict[str, Any]]
    duplicate_decisions: list[dict[str, Any]]
    generated_at: str


class SearchPatternAnomalyReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_date: date
    to_date: date
    total_searches: int
    total_record_views: int
    searches_by_user: dict[str, int]
    views_by_user: dict[str, int]
    repeated_patient_views: list[dict[str, Any]]
    high_volume_searchers: list[dict[str, Any]]
    zero_result_searches_count: int
    generated_at: str


class DowntimeMonthlyReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year: int
    month: int
    total_visits: int
    total_back_entered: int
    overall_downtime_share_percent: float
    by_counter: dict[str, dict[str, Any]]
    generated_at: str
