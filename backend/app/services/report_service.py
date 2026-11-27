"""Report Generation Services (WP1.11).

PRD Phase 1:
- Section 3: report:reception_daily, report:registration_audit
- Section 5.1 & 5.2: Search patterns and record view audit
- Section 7: Share of back-entered records per counter
- Section 11 & 12: Acceptance reports match test data
"""

from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any

from backend.app.models.event_log import EventLog
from backend.app.models.patient import Patient
from backend.app.models.visit import Visit
from backend.app.schemas.report import (
    DowntimeMonthlyReport,
    ReceptionDailyReport,
    RegistrationAuditReport,
    SearchPatternAnomalyReport,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session


def get_reception_daily_report(db: Session, report_date: date) -> ReceptionDailyReport:
    """Generate daily operational report for Reception and Admin (PRD Section 3 & 11)."""
    # 1. Fetch visits for the report date
    visits_stmt = select(Visit).where(
        or_(
            func.date(Visit.check_in_time) == report_date,
            func.date(Visit.original_paper_time) == report_date,
        )
    )
    visits = db.scalars(visits_stmt).all()
    total_visits = len(visits)

    # 2. Count new patients registered on report date
    new_patients_stmt = select(func.count(Patient.id)).where(
        func.date(Patient.created_at) == report_date,
        Patient.voided_at.is_(None),
    )
    new_patients = db.scalar(new_patients_stmt) or 0
    returning_patients = max(0, total_visits - new_patients)

    # 3. Categorize visits
    by_type: dict[str, int] = defaultdict(int)
    by_service: dict[str, int] = defaultdict(int)
    by_payment: dict[str, int] = defaultdict(int)
    by_counter: dict[str, int] = defaultdict(int)
    lws_count = 0
    voided_count = 0
    back_entered_count = 0

    for v in visits:
        by_type[v.visit_type] += 1
        by_service[v.service_code] += 1
        by_payment[v.payment_category_code] += 1
        by_counter[v.counter_code] += 1

        if v.status == "LEFT_WITHOUT_SEEN":
            lws_count += 1
        if v.voided_at is not None:
            voided_count += 1
        if v.source == "BACK_ENTERED":
            back_entered_count += 1

    downtime_share = (
        round((back_entered_count / total_visits) * 100.0, 2)
        if total_visits > 0
        else 0.0
    )

    return ReceptionDailyReport(
        report_date=report_date,
        total_visits=total_visits,
        new_patients=new_patients,
        returning_patients=returning_patients,
        visits_by_type=dict(by_type),
        visits_by_service=dict(by_service),
        visits_by_payment_category=dict(by_payment),
        visits_by_counter=dict(by_counter),
        left_without_seen_count=lws_count,
        voided_count=voided_count,
        back_entered_count=back_entered_count,
        downtime_share_percent=downtime_share,
        generated_at=datetime.now(UTC).isoformat(),
    )


def get_registration_audit_report(
    db: Session,
    from_date: date,
    to_date: date,
) -> RegistrationAuditReport:
    """Generate comprehensive registration audit log for ADMIN (PRD Section 3 & 11)."""
    # Query event logs in the date window
    logs_stmt = (
        select(EventLog)
        .where(
            func.date(EventLog.server_time) >= from_date,
            func.date(EventLog.server_time) <= to_date,
        )
        .order_by(EventLog.server_time.asc())
    )
    logs = db.scalars(logs_stmt).all()

    total_regs = 0
    demographic_edits_count = 0
    merges_count = 0
    unmerges_count = 0
    duplicate_decisions_count = 0
    back_entered_count = 0
    reconciliations_count = 0

    demographic_edits: list[dict[str, Any]] = []
    duplicate_decisions: list[dict[str, Any]] = []

    for log in logs:
        action = log.action
        if action == "PATIENT_CREATE":
            total_regs += 1
        elif action == "DEMOGRAPHICS_UPDATE":
            demographic_edits_count += 1
            changed_keys = []
            if log.old_value and log.new_value:
                changed_keys = [
                    k for k in log.new_value.keys()
                    if log.old_value.get(k) != log.new_value.get(k)
                ]
            demographic_edits.append({
                "server_time": log.server_time.isoformat(),
                "uhid": log.entity_id,
                "user_id": log.user_id,
                "reason_code": log.reason_code,
                "changed_fields": changed_keys,
            })
        elif action == "MERGE_PATIENTS":
            merges_count += 1
        elif action == "UNMERGE_PATIENTS":
            unmerges_count += 1
        elif action in ("DUPLICATE_DECISION", "duplicate_decision_recorded") or log.entity_type == "duplicate_decision":
            duplicate_decisions_count += 1
            nv = log.new_value or {}
            duplicate_decisions.append({
                "server_time": log.server_time.isoformat(),
                "uhid": nv.get("patient_uhid") or nv.get("matched_uhid") or log.entity_id,
                "user_id": log.user_id,
                "score": nv.get("score"),
                "decision": nv.get("choice") or nv.get("decision"),
                "reason": nv.get("reason"),
            })
        elif action == "BACKENTRY_VISIT":
            back_entered_count += 1
        elif action == "BACKENTRY_RECONCILE":
            reconciliations_count += 1

    # Active temporary patients count
    active_temp_stmt = select(func.count(Patient.id)).where(
        Patient.status == "TEMPORARY",
        Patient.voided_at.is_(None),
    )
    active_temp_count = db.scalar(active_temp_stmt) or 0

    return RegistrationAuditReport(
        from_date=from_date,
        to_date=to_date,
        total_registrations=total_regs,
        demographic_edits_count=demographic_edits_count,
        merges_count=merges_count,
        unmerges_count=unmerges_count,
        duplicate_decisions_count=duplicate_decisions_count,
        back_entered_count=back_entered_count,
        reconciliations_count=reconciliations_count,
        active_temporary_patients_count=active_temp_count,
        demographic_edits=demographic_edits,
        duplicate_decisions=duplicate_decisions,
        generated_at=datetime.now(UTC).isoformat(),
    )


def get_search_pattern_anomaly_report(
    db: Session,
    from_date: date,
    to_date: date,
    high_volume_threshold: int = 15,
) -> SearchPatternAnomalyReport:
    """Audit user search patterns and patient record views (PRD Section 5.1, 5.2 & 11).

    Weekly report lists users with unusual patterns (many opens, repeated lookups of one person).
    Search text is strictly absent from logs. Result counts are present.
    """
    logs_stmt = (
        select(EventLog)
        .where(
            func.date(EventLog.server_time) >= from_date,
            func.date(EventLog.server_time) <= to_date,
            EventLog.action.in_(["PATIENT_SEARCH", "RECORD_VIEW"]),
        )
        .order_by(EventLog.server_time.asc())
    )
    logs = db.scalars(logs_stmt).all()

    total_searches = 0
    total_views = 0
    zero_results = 0

    searches_by_user: dict[str, int] = defaultdict(int)
    search_result_totals: dict[str, int] = defaultdict(int)
    views_by_user: dict[str, int] = defaultdict(int)
    user_patient_views: dict[tuple[str, str], int] = defaultdict(int)
    user_patient_last_view: dict[tuple[str, str], datetime] = {}

    for log in logs:
        user = log.user_id or "anonymous"
        if log.action == "PATIENT_SEARCH":
            total_searches += 1
            searches_by_user[user] += 1
            res_count = (log.new_value or {}).get("result_count", 0)
            search_result_totals[user] += res_count
            if res_count == 0:
                zero_results += 1
        elif log.action == "RECORD_VIEW":
            total_views += 1
            views_by_user[user] += 1
            pair = (user, log.entity_id)
            user_patient_views[pair] += 1
            user_patient_last_view[pair] = log.server_time

    # Flag repeated patient views (>=3 lookups of the same person)
    repeated_patient_views: list[dict[str, Any]] = []
    for (usr, uhid), cnt in user_patient_views.items():
        if cnt >= 3:
            repeated_patient_views.append({
                "user_id": usr,
                "patient_uhid": uhid,
                "view_count": cnt,
                "last_viewed": user_patient_last_view[(usr, uhid)].isoformat(),
            })

    # Flag high volume searchers
    high_volume_searchers: list[dict[str, Any]] = []
    for usr, cnt in searches_by_user.items():
        if cnt >= high_volume_threshold:
            total_res = search_result_totals.get(usr, 0)
            avg_res = round(total_res / cnt, 1) if cnt > 0 else 0.0
            high_volume_searchers.append({
                "user_id": usr,
                "search_count": cnt,
                "avg_results": avg_res,
            })

    return SearchPatternAnomalyReport(
        from_date=from_date,
        to_date=to_date,
        total_searches=total_searches,
        total_record_views=total_views,
        searches_by_user=dict(searches_by_user),
        views_by_user=dict(views_by_user),
        repeated_patient_views=repeated_patient_views,
        high_volume_searchers=high_volume_searchers,
        zero_result_searches_count=zero_results,
        generated_at=datetime.now(UTC).isoformat(),
    )


def get_downtime_monthly_report(
    db: Session,
    year: int,
    month: int,
) -> DowntimeMonthlyReport:
    """Monthly report showing the share of back-entered records per counter (PRD Section 7)."""
    visits_stmt = select(Visit).where(
        func.extract("year", Visit.check_in_time) == year,
        func.extract("month", Visit.check_in_time) == month,
    )
    visits = db.scalars(visits_stmt).all()

    total_visits = len(visits)
    total_back_entered = 0
    counter_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "back_entered": 0, "share_percent": 0.0}
    )

    for v in visits:
        c = v.counter_code
        counter_stats[c]["total"] += 1
        if v.source == "BACK_ENTERED":
            total_back_entered += 1
            counter_stats[c]["back_entered"] += 1

    for c, stats in counter_stats.items():
        if stats["total"] > 0:
            stats["share_percent"] = round(
                (stats["back_entered"] / stats["total"]) * 100.0, 2
            )

    overall_share = (
        round((total_back_entered / total_visits) * 100.0, 2)
        if total_visits > 0
        else 0.0
    )

    return DowntimeMonthlyReport(
        year=year,
        month=month,
        total_visits=total_visits,
        total_back_entered=total_back_entered,
        overall_downtime_share_percent=overall_share,
        by_counter=dict(counter_stats),
        generated_at=datetime.now(UTC).isoformat(),
    )
