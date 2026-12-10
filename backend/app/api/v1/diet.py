"""Phase 5 Dietician & Samsarjana Krama API Endpoints."""

from __future__ import annotations

from datetime import UTC, date, datetime
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.clinical_depth import ShuddhiAssessment
from backend.app.models.device import Device
from backend.app.models.hospital_ops import DietPlan, IpdAdmission
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event

router = APIRouter(prefix="/diet", tags=["Dietician & Samsarjana Krama"])


def build_samsarjana_template(grade: str | None) -> dict[str, Any]:
    """Build classical Ayurvedic Samsarjana Krama schedule mapped to Shuddhi grade."""
    normalized = (grade or "MADHYAMA").upper()
    if normalized == "PRAVARA":
        duration_days = 7
        annakala = 3
        stages = [
            ("Peya", "Thin rice gruel cooked with dry ginger & long pepper (zero fat/salt)"),
            ("Vilepi", "Thick soft-cooked rice gruel without oil/ghee"),
            ("Akrita Yusha", "Unseasoned green-gram (Mudga) soup"),
            ("Krita Yusha", "Lightly seasoned green-gram soup with rock salt & cumin"),
            ("Akrita Mamsarasa / Mudga", "Unseasoned nourishing broth / thick lentil preparation"),
            ("Krita Mamsarasa / Mudga", "Lightly spiced wholesome broth with soft rice"),
            ("Pathya Ahara (Normal Light Diet)", "Gradual transition to warm freshly cooked regular meals"),
        ]
    elif normalized == "AVARA":
        duration_days = 3
        annakala = 1
        stages = [
            ("Peya", "Thin warm rice gruel for digestive fire restoration"),
            ("Vilepi / Akrita Yusha", "Thick rice gruel morning, light green-gram soup evening"),
            ("Krita Yusha -> Normal Light Diet", "Seasoned lentil soup morning, warm light Pathya meal evening"),
        ]
    else:
        normalized = "MADHYAMA"
        duration_days = 5
        annakala = 2
        stages = [
            ("Peya", "Warm thin rice gruel (Peya) to kindle Mandagni"),
            ("Vilepi", "Warm thick rice gruel without added ghee or oil"),
            ("Akrita Yusha", "Unseasoned green-gram soup (Mudga Yusha)"),
            ("Krita Yusha", "Lightly seasoned green-gram soup with Saindhava & cumin"),
            ("Krita Mamsarasa / Normal Pathya", "Transition from seasoned nourishing broth to soft regular diet"),
        ]

    meals = []
    for idx, (stage_title, desc) in enumerate(stages, start=1):
        meals.append(
            {
                "day": idx,
                "stage": stage_title,
                "morning": f"{stage_title}: {desc}",
                "evening": f"{stage_title}: {desc}",
                "hydration": "Warm boiled water (Ushnodaka) in small sips throughout day",
            }
        )

    return {
        "shuddhi_grade": normalized,
        "duration_days": duration_days,
        "annakala_count": annakala,
        "restrictions": "Avoid cold water, curd, fermented foods, heavy fried items, daytime sleep (Diwaswapna), and excess physical/mental exertion.",
        "meals": meals,
    }


class DietMealDayIn(BaseModel):
    day: int
    stage: str
    morning: str
    evening: str
    hydration: str | None = None


class DietPlanCreateIn(BaseModel):
    patient_uhid: str
    admission_id: uuid.UUID | None = None
    shuddhi_assessment_id: uuid.UUID | None = None
    plan_type: str = Field("SAMSARJANA_KRAMA", description="SAMSARJANA_KRAMA, PATHYA, IPD_DIET, THERAPEUTIC")
    shuddhi_grade: str | None = None
    duration_days: int = Field(5, ge=1, le=30)
    annakala_count: int = Field(2, ge=1, le=3)
    start_date: date | None = None
    meals: list[DietMealDayIn] = Field(default_factory=list)
    restrictions: str | None = None
    notes: str | None = None


class DietPlanUpdateIn(BaseModel):
    meals: list[DietMealDayIn] | None = None
    restrictions: str | None = None
    notes: str | None = None
    status: str | None = None
    duration_days: int | None = Field(None, ge=1, le=30)


@router.get("/samsarjana-template")
def get_samsarjana_template(
    grade: str = Query("MADHYAMA", description="PRAVARA, MADHYAMA, or AVARA"),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("diet:view", "clinical:view")),
) -> dict[str, Any]:
    """Return classical Samsarjana Krama meal progression template for a Shuddhi grade."""
    return build_samsarjana_template(grade)


@router.get("/candidates")
def list_diet_candidates(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("diet:view")),
    db: Session = Depends(get_sync_db),
) -> list[dict[str, Any]]:
    """List patients with completed Shuddhi assessments or active IPD admissions needing diet plans."""
    assessments = db.scalars(
        select(ShuddhiAssessment)
        .where(ShuddhiAssessment.voided_at.is_(None))
        .order_by(ShuddhiAssessment.assessed_at.desc())
    ).all()
    admissions = db.scalars(
        select(IpdAdmission)
        .where(IpdAdmission.status == "ADMITTED", IpdAdmission.voided_at.is_(None))
        .order_by(IpdAdmission.admission_date.desc())
    ).all()

    existing_plans = db.scalars(
        select(DietPlan).where(DietPlan.voided_at.is_(None), DietPlan.status == "ACTIVE")
    ).all()
    plans_by_assess = {str(p.shuddhi_assessment_id): p.plan_id for p in existing_plans if p.shuddhi_assessment_id}
    plans_by_uhid = {p.patient_uhid: p.plan_id for p in existing_plans}

    uhids = {a.patient_uhid for a in assessments} | {adm.patient_uhid for adm in admissions}
    pat_map = (
        {p.uhid: p for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()}
        if uhids
        else {}
    )
    adm_by_uhid = {adm.patient_uhid: adm for adm in admissions}

    results: list[dict[str, Any]] = []
    seen_uhids: set[str] = set()

    for a in assessments:
        pat = pat_map.get(a.patient_uhid)
        adm = adm_by_uhid.get(a.patient_uhid)
        results.append(
            {
                "source": "SHUDDHI_ASSESSMENT",
                "patient_uhid": a.patient_uhid,
                "patient_name": pat.full_name if pat else a.patient_uhid,
                "patient_age": pat.estimated_age_years if pat else None,
                "patient_gender": pat.gender if pat else None,
                "shuddhi_assessment_id": str(a.id),
                "procedure_code": a.procedure_code,
                "shuddhi_grade": a.grade,
                "assessed_at": a.assessed_at.isoformat() if a.assessed_at else None,
                "admission_id": str(adm.id) if adm else None,
                "admission_code": adm.admission_id if adm else None,
                "existing_plan_id": plans_by_assess.get(str(a.id)) or plans_by_uhid.get(a.patient_uhid),
            }
        )
        seen_uhids.add(a.patient_uhid)

    for adm in admissions:
        if adm.patient_uhid in seen_uhids:
            continue
        pat = pat_map.get(adm.patient_uhid)
        results.append(
            {
                "source": "IPD_ADMISSION",
                "patient_uhid": adm.patient_uhid,
                "patient_name": pat.full_name if pat else adm.patient_uhid,
                "patient_age": pat.estimated_age_years if pat else None,
                "patient_gender": pat.gender if pat else None,
                "shuddhi_assessment_id": None,
                "procedure_code": None,
                "shuddhi_grade": None,
                "assessed_at": adm.admission_date.isoformat() if adm.admission_date else None,
                "admission_id": str(adm.id),
                "admission_code": adm.admission_id,
                "existing_plan_id": plans_by_uhid.get(adm.patient_uhid),
            }
        )

    return results


@router.get("/plans")
def list_diet_plans(
    patient_uhid: str | None = None,
    plan_status: Annotated[str | None, Query(alias="status")] = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("diet:view", "clinical:view", "nurse:view")),
    db: Session = Depends(get_sync_db),
) -> list[dict[str, Any]]:
    """List persisted Diet & Samsarjana Krama plans."""
    stmt = select(DietPlan).where(DietPlan.voided_at.is_(None)).order_by(DietPlan.created_at.desc())
    if patient_uhid:
        stmt = stmt.where(DietPlan.patient_uhid == patient_uhid)
    if plan_status:
        stmt = stmt.where(DietPlan.status == plan_status)

    rows = db.scalars(stmt).all()
    uhids = {r.patient_uhid for r in rows}
    doc_ids = {r.prescribed_by for r in rows}
    pat_map = {p.uhid: p.full_name for p in db.scalars(select(Patient).where(Patient.uhid.in_(uhids))).all()} if uhids else {}
    user_map = {u.user_id: u.name for u in db.scalars(select(AppUser).where(AppUser.user_id.in_(doc_ids))).all()} if doc_ids else {}

    return [
        {
            "id": str(r.id),
            "plan_id": r.plan_id,
            "patient_uhid": r.patient_uhid,
            "patient_name": pat_map.get(r.patient_uhid, r.patient_uhid),
            "admission_id": str(r.admission_id) if r.admission_id else None,
            "shuddhi_assessment_id": str(r.shuddhi_assessment_id) if r.shuddhi_assessment_id else None,
            "plan_type": r.plan_type,
            "shuddhi_grade": r.shuddhi_grade,
            "duration_days": r.duration_days,
            "annakala_count": r.annakala_count,
            "start_date": r.start_date.isoformat(),
            "meals": r.meals_json or [],
            "restrictions": r.restrictions,
            "notes": r.notes,
            "prescribed_by": r.prescribed_by,
            "prescribed_by_name": user_map.get(r.prescribed_by, r.prescribed_by),
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_diet_plan(
    payload: DietPlanCreateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("diet:manage")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Create a Diet Plan or Samsarjana Krama regimen linked to patient & optional Shuddhi grading."""
    user, device, _ = auth
    pat = db.scalars(select(Patient).where(Patient.uhid == payload.patient_uhid)).first()
    if not pat:
        raise HTTPException(status_code=404, detail=f"Patient '{payload.patient_uhid}' not found.")

    grade = payload.shuddhi_grade
    if payload.shuddhi_assessment_id:
        sa = db.get(ShuddhiAssessment, payload.shuddhi_assessment_id)
        if not sa or sa.voided_at is not None:
            raise HTTPException(status_code=404, detail="Referenced Shuddhi assessment not found.")
        grade = grade or sa.grade

    meals_payload = [m.model_dump() for m in payload.meals]
    restrictions = payload.restrictions
    duration_days = payload.duration_days
    annakala_count = payload.annakala_count

    if not meals_payload and payload.plan_type.upper() == "SAMSARJANA_KRAMA":
        tpl = build_samsarjana_template(grade)
        meals_payload = tpl["meals"]
        duration_days = tpl["duration_days"]
        annakala_count = tpl["annakala_count"]
        restrictions = restrictions or tpl["restrictions"]
        grade = tpl["shuddhi_grade"]

    plan = DietPlan(
        plan_id=f"DIET-{datetime.now(UTC).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=payload.patient_uhid,
        admission_id=payload.admission_id,
        shuddhi_assessment_id=payload.shuddhi_assessment_id,
        plan_type=payload.plan_type.upper(),
        shuddhi_grade=grade,
        duration_days=duration_days,
        annakala_count=annakala_count,
        start_date=payload.start_date or date.today(),
        meals_json=meals_payload,
        restrictions=restrictions,
        notes=payload.notes,
        prescribed_by=user.user_id,
        status="ACTIVE",
        created_by=user.user_id,
        created_device=device.id,
        updated_by=user.user_id,
    )
    db.add(plan)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="diet_plan",
        entity_id=plan.plan_id,
        action="DIET_PLAN_CREATED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"patient_uhid": plan.patient_uhid, "plan_type": plan.plan_type, "shuddhi_grade": plan.shuddhi_grade},
    )
    db.commit()

    return {
        "id": str(plan.id),
        "plan_id": plan.plan_id,
        "patient_uhid": plan.patient_uhid,
        "patient_name": pat.full_name,
        "plan_type": plan.plan_type,
        "shuddhi_grade": plan.shuddhi_grade,
        "duration_days": plan.duration_days,
        "annakala_count": plan.annakala_count,
        "start_date": plan.start_date.isoformat(),
        "meals": plan.meals_json,
        "restrictions": plan.restrictions,
        "status": plan.status,
    }


@router.put("/plans/{plan_id}")
def update_diet_plan(
    plan_id: str,
    payload: DietPlanUpdateIn,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("diet:manage")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Update meals, restrictions, notes, or status on an existing DietPlan."""
    user, device, _ = auth
    plan = db.scalars(select(DietPlan).where(DietPlan.plan_id == plan_id, DietPlan.voided_at.is_(None))).first()
    if not plan:
        try:
            plan = db.get(DietPlan, uuid.UUID(plan_id))
        except ValueError:
            plan = None
    if not plan or plan.voided_at is not None:
        raise HTTPException(status_code=404, detail="Diet plan not found.")

    if payload.meals is not None:
        plan.meals_json = [m.model_dump() for m in payload.meals]
    if payload.restrictions is not None:
        plan.restrictions = payload.restrictions
    if payload.notes is not None:
        plan.notes = payload.notes
    if payload.duration_days is not None:
        plan.duration_days = payload.duration_days
    if payload.status is not None:
        valid = {"ACTIVE", "COMPLETED", "DISCONTINUED"}
        if payload.status.upper() not in valid:
            raise HTTPException(status_code=422, detail=f"Status must be one of {sorted(valid)}.")
        plan.status = payload.status.upper()
    plan.updated_by = user.user_id
    plan.updated_at = datetime.now(UTC)

    sync_log_event(
        session=db,
        entity_type="diet_plan",
        entity_id=plan.plan_id,
        action="DIET_PLAN_UPDATED",
        user_id=user.user_id,
        device_id=device.id,
        new_value={"status": plan.status, "duration_days": plan.duration_days},
    )
    db.commit()
    return {"plan_id": plan.plan_id, "status": plan.status, "duration_days": plan.duration_days}
