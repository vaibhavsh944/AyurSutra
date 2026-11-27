"""Phase 1 Downtime Back-Entry and Reconciliation API Endpoints (WP1.10).

PRD Phase 1:
- Section 7: Downtime and back-entry
    - Pre-numbered paper forms from counter's reserved downtime range.
    - Records saved with source='BACK_ENTERED' and original_paper_time.
    - Reconcile tool: count physical paper forms against digital records.
- Section 3: Permissions:
    - RECEPTION: backentry:create
    - SUPERVISOR / ADMIN: backentry:reconcile
"""

from datetime import date
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.schemas.backentry import (
    BackentryVisitRequest,
    BackentryVisitResponse,
    ReconcileRequest,
    ReconcileResponse,
)
from backend.app.services.backentry_service import (
    create_backentry_visit,
    list_backentry_visits_for_reconciliation,
    reconcile_downtime,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

router = APIRouter(prefix="/backentry", tags=["Downtime Back-Entry & Reconciliation"])


@router.post(
    "/visits",
    response_model=BackentryVisitResponse,
    summary="Back-enter a paper downtime registration and visit",
)
def backentry_visit_endpoint(
    body: BackentryVisitRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("backentry:create")),
) -> BackentryVisitResponse:
    """Record a paper downtime form into the digital system (PRD Section 7 & 12)."""
    user, _, device = auth

    try:
        _, visit = create_backentry_visit(
            db=db,
            counter_code=body.counter_code,
            paper_uhid=body.paper_uhid,
            paper_form_number=body.paper_form_number,
            original_paper_time=body.original_paper_time,
            patient_name=body.patient_name,
            gender=body.gender,
            estimated_age_years=body.estimated_age_years,
            service_code=body.service_code,
            visit_type=body.visit_type,
            payment_category_code=body.payment_category_code,
            phone=body.phone,
            village_name=body.village_name,
            user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()

        return BackentryVisitResponse(
            visit_id=visit.visit_id,
            patient_uhid=visit.patient_uhid,
            counter_code=visit.counter_code,
            paper_form_number=visit.paper_form_number or "",
            token_number=visit.token_number,
            token_colour=visit.token_colour,
            token_symbol=visit.token_symbol,
            source=visit.source,
            original_paper_time=visit.original_paper_time.isoformat()
            if visit.original_paper_time
            else "",
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve)) from ve


@router.post(
    "/reconcile",
    response_model=ReconcileResponse,
    summary="Reconcile paper downtime forms against digital records",
)
def reconcile_endpoint(
    body: ReconcileRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("backentry:reconcile")),
) -> ReconcileResponse:
    """Compare counted physical paper forms against digital back-entered visits (PRD Section 7 & 12)."""
    user, _, device = auth

    reconciliation = reconcile_downtime(
        db=db,
        counter_code=body.counter_code,
        session_date=body.session_date,
        paper_forms_counted=body.paper_forms_counted,
        supervisor_user_id=user.user_id,
        device_id=device.id,
        reason_for_difference=body.reason_for_difference,
    )
    db.commit()

    visits = list_backentry_visits_for_reconciliation(
        db=db,
        counter_code=body.counter_code,
        session_date=body.session_date,
    )

    return ReconcileResponse(
        reconciliation_id=str(reconciliation.id),
        counter_code=reconciliation.counter_code,
        session_date=reconciliation.session_date.isoformat(),
        paper_forms_counted=reconciliation.paper_forms_counted,
        digital_records_count=reconciliation.digital_records_count,
        difference=reconciliation.difference,
        status=reconciliation.status,
        reason_for_difference=reconciliation.reason_for_difference,
        supervisor_user_id=reconciliation.supervisor_user_id,
        recorded_visits=visits,
    )


@router.get(
    "/visits",
    summary="List back-entered visits for a counter session date",
)
def list_backentered_visits_endpoint(
    counter_code: str = Query(..., description="Counter code, e.g. C1"),
    session_date: date = Query(..., description="Date of downtime session"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("backentry:reconcile")),
) -> list[dict[str, Any]]:
    """List all back-entered visits for supervisor verification."""
    return list_backentry_visits_for_reconciliation(
        db=db,
        counter_code=counter_code,
        session_date=session_date,
    )
