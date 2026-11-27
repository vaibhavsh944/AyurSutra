"""Phase 1 Patient Administration, Merges, Unmerges, Temporary Records, and Duplicate Review API.

PRD Phase 1:
- Section 4.7: Emergency registration & temporary records (> 24 hours review)
- Section 5.3: Duplicate review list
- Section 5.5: Merge and unmerge
- Section 3: Permissions patient:merge, patient:unmerge, duplicate:review
"""

import uuid

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import PatientMergeLog
from backend.app.models.user import AppUser
from backend.app.schemas.merge import (
    DuplicateDecisionItem,
    MergeRequest,
    MergeResponse,
    TemporaryPatientItem,
    UnmergeRequest,
)
from backend.app.services.merge_service import (
    get_temporary_patients_older_than_24h,
    list_duplicate_decisions,
    merge_patients,
    unmerge_patients,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/admin", tags=["Patient Administration & Merges"])


@router.post(
    "/merges",
    response_model=MergeResponse,
    summary="Merge two patient records into survivor UHID",
)
def create_patient_merge_endpoint(
    body: MergeRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:merge")),
) -> MergeResponse:
    """Merge duplicate patient records in one atomic transaction (PRD Section 5.5)."""
    user, _, device = auth

    try:
        merge_log = merge_patients(
            db=db,
            survivor_uhid=body.survivor_uhid,
            retiring_uhid=body.retiring_uhid,
            reason=body.reason,
            user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()
        return MergeResponse(
            merge_id=str(merge_log.id),
            survivor_uhid=merge_log.survivor_uhid,
            retiring_uhid=merge_log.retiring_uhid,
            reason=merge_log.reason,
            is_undone=merge_log.is_undone,
            created_at=merge_log.created_at.isoformat(),
            undone_at=merge_log.undone_at.isoformat() if merge_log.undone_at else None,
            moved_record_ids=merge_log.moved_record_ids,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


@router.post(
    "/merges/{merge_id}/undo",
    response_model=MergeResponse,
    summary="Reverse a patient merge within 30-day window",
)
def undo_patient_merge_endpoint(
    merge_id: uuid.UUID,
    body: UnmergeRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:unmerge")),
) -> MergeResponse:
    """Reverse a previous merge, restoring all moved records to original retiring UHID (PRD Section 5.5)."""
    user, _, device = auth

    try:
        merge_log = unmerge_patients(
            db=db,
            merge_id=merge_id,
            reason=body.reason,
            user_id=user.user_id,
            device_id=device.id,
        )
        db.commit()
        return MergeResponse(
            merge_id=str(merge_log.id),
            survivor_uhid=merge_log.survivor_uhid,
            retiring_uhid=merge_log.retiring_uhid,
            reason=merge_log.reason,
            is_undone=merge_log.is_undone,
            created_at=merge_log.created_at.isoformat(),
            undone_at=merge_log.undone_at.isoformat() if merge_log.undone_at else None,
            moved_record_ids=merge_log.moved_record_ids,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


@router.get(
    "/merges",
    response_model=list[MergeResponse],
    summary="List patient merge history",
)
def list_patient_merges_endpoint(
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:merge")),
) -> list[MergeResponse]:
    """List recent patient merge events and their undone statuses."""
    stmt = select(PatientMergeLog).order_by(desc(PatientMergeLog.created_at)).limit(limit)
    merges = db.scalars(stmt).all()
    return [
        MergeResponse(
            merge_id=str(m.id),
            survivor_uhid=m.survivor_uhid,
            retiring_uhid=m.retiring_uhid,
            reason=m.reason,
            is_undone=m.is_undone,
            created_at=m.created_at.isoformat(),
            undone_at=m.undone_at.isoformat() if m.undone_at else None,
            moved_record_ids=m.moved_record_ids,
        )
        for m in merges
    ]


@router.get(
    "/temporary-patients",
    response_model=list[TemporaryPatientItem],
    summary="List temporary emergency patient records older than 24 hours",
)
def list_temporary_patients_endpoint(
    cutoff_hours: int = Query(24, ge=1, le=720, description="Minimum age in hours (default 24h)"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("patient:merge")),
) -> list[TemporaryPatientItem]:
    """Retrieve temporary emergency records older than 24 hours for ADMIN review (PRD Section 4.7).

    Shows name, age, village, UHID with phone masked to last 4 digits (PRD Section 3).
    """
    items = get_temporary_patients_older_than_24h(db=db, cutoff_hours=cutoff_hours)
    return [TemporaryPatientItem(**item) for item in items]


@router.get(
    "/duplicates/review",
    response_model=list[DuplicateDecisionItem],
    summary="List suspected duplicate decisions for ADMIN review",
)
def list_duplicate_review_endpoint(
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("duplicate:review")),
) -> list[DuplicateDecisionItem]:
    """List duplicate decisions recorded by reception for ADMIN review (PRD Section 5.3 & Section 3)."""
    items = list_duplicate_decisions(db=db, limit=limit)
    return [DuplicateDecisionItem(**item) for item in items]
