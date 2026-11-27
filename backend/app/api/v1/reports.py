"""Reports API Endpoints (WP1.11).

PRD Phase 1:
- Section 3: report:reception_daily, report:registration_audit
- Section 5.1 & 5.2: Search patterns and record view audit
- Section 7: Share of back-entered records per counter
- Section 11 & 12: Acceptance reports match test data
"""

from datetime import UTC, date, datetime, timedelta

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.schemas.report import (
    DowntimeMonthlyReport,
    ReceptionDailyReport,
    RegistrationAuditReport,
    SearchPatternAnomalyReport,
)
from backend.app.services.report_service import (
    get_downtime_monthly_report,
    get_reception_daily_report,
    get_registration_audit_report,
    get_search_pattern_anomaly_report,
)
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

router = APIRouter(prefix="/reports", tags=["Reports & Audit"])


@router.get(
    "/reception-daily",
    response_model=ReceptionDailyReport,
    summary="Daily operational breakdown for reception counters",
)
def reception_daily_report_endpoint(
    report_date: date | None = Query(None, description="Report date (YYYY-MM-DD), defaults to today"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("report:reception_daily", "report:registration_audit")
    ),
) -> ReceptionDailyReport:
    """Breakdown of total visits, new vs returning, service, payment, and LWS (PRD Section 3 & 11)."""
    target_date = report_date or datetime.now(UTC).date()
    return get_reception_daily_report(db=db, report_date=target_date)


@router.get(
    "/registration-audit",
    response_model=RegistrationAuditReport,
    summary="Audit trail of patient registrations, demographic edits, and merges",
)
def registration_audit_report_endpoint(
    from_date: date | None = Query(None, description="Start date (YYYY-MM-DD), defaults to 7 days ago"),
    to_date: date | None = Query(None, description="End date (YYYY-MM-DD), defaults to today"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("report:registration_audit")
    ),
) -> RegistrationAuditReport:
    """Comprehensive registration and demographic edit audit for ADMIN (PRD Section 3 & 11)."""
    today = datetime.now(UTC).date()
    start_date = from_date or (today - timedelta(days=7))
    end_date = to_date or today

    return get_registration_audit_report(db=db, from_date=start_date, to_date=end_date)


@router.get(
    "/search-patterns",
    response_model=SearchPatternAnomalyReport,
    summary="Audit report of user search patterns, volume, and repeated patient views",
)
def search_pattern_report_endpoint(
    from_date: date | None = Query(None, description="Start date (YYYY-MM-DD), defaults to 7 days ago"),
    to_date: date | None = Query(None, description="End date (YYYY-MM-DD), defaults to today"),
    threshold: int = Query(15, ge=1, description="High-volume threshold for anomaly flagging"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("report:registration_audit")
    ),
) -> SearchPatternAnomalyReport:
    """Audit user search frequency, zero-result searches, and repeated views (PRD Section 5.1 & 5.2)."""
    today = datetime.now(UTC).date()
    start_date = from_date or (today - timedelta(days=7))
    end_date = to_date or today

    return get_search_pattern_anomaly_report(
        db=db,
        from_date=start_date,
        to_date=end_date,
        high_volume_threshold=threshold,
    )


@router.get(
    "/downtime-monthly",
    response_model=DowntimeMonthlyReport,
    summary="Monthly breakdown of paper downtime visits per counter",
)
def downtime_monthly_report_endpoint(
    year: int | None = Query(None, description="Year (e.g. 2026), defaults to current year"),
    month: int | None = Query(None, ge=1, le=12, description="Month (1-12), defaults to current month"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("report:registration_audit", "report:reception_daily")
    ),
) -> DowntimeMonthlyReport:
    """Share of back-entered downtime records per counter (PRD Section 7)."""
    now = datetime.now(UTC)
    target_year = year or now.year
    target_month = month or now.month

    return get_downtime_monthly_report(db=db, year=target_year, month=target_month)
