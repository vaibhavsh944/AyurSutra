"""AyurSutra Reference Data, Translations, and Configuration API Endpoints.

Implements PRD Section 6.7 (P0-LANG-1 to P0-LANG-5) & Section 6.10 (P0-SET-1 to P0-SET-4):
- Localized UI text and untranslated report
- Clinical codes and multilingual translations (Kn, Hi, Mr)
- Reason codes (void, override, hold, cancel)
- Settings management with event logging (admin only)
- Rule set version approval (approval group only)
- Versioned form definitions
"""

import uuid
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.rules_forms import RuleSet
from backend.app.models.user import AppUser
from backend.app.schemas.reference import (
    CounterCreate,
    CounterResponse,
    LocationDistrictResponse,
    LocationImportRequest,
    LocationSearchResult,
    LocationStateResponse,
    LocationTalukaResponse,
    LocationVillageResponse,
    PaymentCategoryCreate,
    PaymentCategoryResponse,
    PriorityReasonCreate,
    PriorityReasonResponse,
    ServiceCreate,
    ServiceResponse,
    StatusDefinitionResponse,
)
from backend.app.services.reference_service import (
    import_location_hierarchy,
    list_counters,
    list_districts,
    list_payment_categories,
    list_priority_reasons,
    list_services,
    list_states,
    list_statuses,
    list_talukas,
    list_villages,
    search_locations,
    upsert_counter,
    upsert_payment_category,
    upsert_priority_reason,
    upsert_service,
)
from backend.app.services.settings_service import (
    approve_rule_version,
    get_all_settings,
    get_form_definitions,
    get_setting,
    update_setting,
)
from backend.app.services.translation_service import (
    UI_TRANSLATIONS,
    get_localized_codes,
    get_localized_reasons,
    get_untranslated_report,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/reference", tags=["Reference Data & Languages"])


# --- Schemas ---


class SettingUpdateRequest(BaseModel):
    value: str = Field(..., description="New setting configuration value")
    status: str = Field("confirmed", description="Status: assumed or confirmed")


# --- UI Translations & Reports (P0-LANG-1, P0-LANG-2) ---


@router.get("/translations/ui", summary="Retrieve UI translations")
def get_ui_translations(
    lang: str | None = Query(None, description="Optional language filter (en, kn, hi, mr)"),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> dict[str, Any]:
    """Retrieve UI translation catalog with fallback to English."""
    if lang:
        return {
            key: trans.get(lang) or trans.get("en", key) for key, trans in UI_TRANSLATIONS.items()
        }
    return UI_TRANSLATIONS


@router.get("/translations/untranslated-report", summary="Report untranslated UI keys")
def get_translation_coverage_report(
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> dict[str, Any]:
    """Report untranslated keys across supported languages (P0-LANG-2)."""
    return get_untranslated_report()


# --- Clinical Codes & Reason Codes (P0-LANG-3, P0-LANG-4, P0-LANG-5) ---


@router.get("/codes", summary="Retrieve localized clinical codes")
def list_codes(
    system_code: str | None = Query(
        None, description="Filter by code system (e.g. AYUR_DIAGNOSIS)"
    ),
    category: str | None = Query(None, description="Filter by category"),
    lang: str = Query("en", description="Target language: en, kn, hi, mr"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[dict[str, Any]]:
    """Retrieve active codes with multilingual translation fallback (P0-LANG-3)."""
    return get_localized_codes(db, system_code=system_code, category=category, lang=lang)


@router.get("/reasons", summary="Retrieve operational reason codes")
def list_reasons(
    category: str | None = Query(None, description="Category: void, override, hold, cancel"),
    lang: str = Query("en", description="Target language: en, kn, hi, mr"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[dict[str, Any]]:
    """Retrieve operational reason codes with native language support (P0-LANG-4)."""
    return get_localized_reasons(db, category=category, lang=lang)


# --- Settings Management (P0-SET-1, P0-SET-2) ---


@router.get("/settings", summary="List all system settings")
def list_settings(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("admin:manage_settings")
    ),
) -> list[dict[str, Any]]:
    """Retrieve all configuration settings (ADMIN only)."""
    return get_all_settings(db)


@router.get("/settings/{key}", summary="Get single setting")
def fetch_setting(
    key: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("admin:manage_settings")
    ),
) -> dict[str, Any]:
    """Retrieve a single setting by key."""
    s = get_setting(db, key)
    if not s:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Setting '{key}' not found",
        )
    return s


@router.put("/settings/{key}", summary="Update setting value and audit log")
def modify_setting(
    key: str,
    body: SettingUpdateRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("admin:manage_settings")
    ),
) -> dict[str, Any]:
    """Update setting value and log event to event_log (P0-SET-1)."""
    user, _, device = auth
    try:
        return update_setting(
            db=db,
            key=key,
            value=body.value,
            status=body.status,
            user_id=user.user_id,
            device_id=device.id,
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err


# --- Rule Sets & Version Approval (P0-SET-3) ---


@router.get("/rules", summary="List rule families and versions")
def list_rules(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[dict[str, Any]]:
    """List rule sets with their version statuses."""
    rule_sets = db.query(RuleSet).all()
    output = []
    for rs in rule_sets:
        output.append(
            {
                "id": str(rs.id),
                "code": rs.code,
                "name": rs.name,
                "description": rs.description,
                "versions": [
                    {
                        "id": str(v.id),
                        "version_number": v.version_number,
                        "definition": v.definition,
                        "status": v.status,
                        "approved_by": v.approved_by,
                        "approved_at": v.approved_at.isoformat() if v.approved_at else None,
                    }
                    for v in rs.versions
                ],
            }
        )
    return output


@router.post(
    "/rules/{rule_set_id}/versions/{version_number}/approve", summary="Approve a rule version"
)
def approve_rule(
    rule_set_id: uuid.UUID,
    version_number: int,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("rules:approve")),
) -> dict[str, Any]:
    """Approve a rule version with strict authorization and audit logging (P0-SET-3)."""
    user, _, device = auth
    try:
        return approve_rule_version(
            db=db,
            rule_set_id=rule_set_id,
            version_number=version_number,
            approver_user_id=user.user_id,
            device_id=device.id,
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err


# --- Form Definitions (P0-SET-4) ---


@router.get("/forms", summary="List versioned form definitions")
def list_forms(
    code: str | None = Query(None, description="Optional form code filter"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[dict[str, Any]]:
    """Retrieve versioned forms (P0-SET-4)."""
    return get_form_definitions(db, code=code)


# --- Phase 1: Clinical Services Master (PRD Section 4.4, Section 11 WP1.1) ---


@router.get("/services", response_model=list[ServiceResponse], summary="List active services")
def get_services(
    active_only: bool = Query(True, description="Filter only active services"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[ServiceResponse]:
    """Retrieve services master list (e.g. OPD Panchakarma, OPD General)."""
    services = list_services(db, active_only=active_only)
    return [ServiceResponse.model_validate(s) for s in services]


@router.post("/services", response_model=ServiceResponse, summary="Upsert service")
def save_service(
    body: ServiceCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:manage")),
) -> ServiceResponse:
    """Create or update a service entry (ADMIN only)."""
    user, _, device = auth
    svc = upsert_service(db, body, user_id=user.user_id, device_id=device.id)
    return ServiceResponse.model_validate(svc)


# --- Phase 1: Registration Counters (PRD Section 6.1, Section 7) ---


@router.get("/counters", response_model=list[CounterResponse], summary="List registration counters")
def get_counters(
    active_only: bool = Query(True, description="Filter only active counters"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[CounterResponse]:
    """Retrieve registration counters with token series and downtime ranges."""
    counters = list_counters(db, active_only=active_only)
    return [CounterResponse.model_validate(c) for c in counters]


@router.post("/counters", response_model=CounterResponse, summary="Upsert counter")
def save_counter(
    body: CounterCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:manage")),
) -> CounterResponse:
    """Create or update a registration counter (ADMIN only)."""
    user, _, device = auth
    counter = upsert_counter(db, body, user_id=user.user_id, device_id=device.id)
    return CounterResponse.model_validate(counter)


# --- Phase 1: Status Definitions (PRD Section 6.3) ---


@router.get(
    "/statuses", response_model=list[StatusDefinitionResponse], summary="List visit statuses"
)
def get_statuses(
    active_only: bool = Query(True, description="Filter only active statuses"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[StatusDefinitionResponse]:
    """Retrieve all visit status definitions."""
    statuses = list_statuses(db, active_only=active_only)
    return [StatusDefinitionResponse.model_validate(s) for s in statuses]


# --- Phase 1: Priority Reasons (PRD Section 4.4) ---


@router.get(
    "/priority-reasons",
    response_model=list[PriorityReasonResponse],
    summary="List priority reasons",
)
def get_priority_reasons(
    active_only: bool = Query(True, description="Filter only active priority reasons"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[PriorityReasonResponse]:
    """Retrieve priority reasons for expedited care."""
    reasons = list_priority_reasons(db, active_only=active_only)
    return [PriorityReasonResponse.model_validate(r) for r in reasons]


@router.post(
    "/priority-reasons", response_model=PriorityReasonResponse, summary="Upsert priority reason"
)
def save_priority_reason(
    body: PriorityReasonCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:manage")),
) -> PriorityReasonResponse:
    """Create or update a priority reason (ADMIN only)."""
    user, _, device = auth
    reason = upsert_priority_reason(db, body, user_id=user.user_id, device_id=device.id)
    return PriorityReasonResponse.model_validate(reason)


# --- Phase 1: Payment Categories (PRD Section 4.4) ---


@router.get(
    "/payment-categories",
    response_model=list[PaymentCategoryResponse],
    summary="List payment categories",
)
def get_payment_categories(
    active_only: bool = Query(True, description="Filter only active categories"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[PaymentCategoryResponse]:
    """Retrieve payment category labels."""
    categories = list_payment_categories(db, active_only=active_only)
    return [PaymentCategoryResponse.model_validate(c) for c in categories]


@router.post(
    "/payment-categories", response_model=PaymentCategoryResponse, summary="Upsert payment category"
)
def save_payment_category(
    body: PaymentCategoryCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:manage")),
) -> PaymentCategoryResponse:
    """Create or update a payment category (ADMIN only)."""
    user, _, device = auth
    cat = upsert_payment_category(db, body, user_id=user.user_id, device_id=device.id)
    return PaymentCategoryResponse.model_validate(cat)


# --- Phase 1: Location Hierarchy & Import (PRD Section 5.7, Section 8, Section 11) ---


@router.get("/locations/states", response_model=list[LocationStateResponse], summary="List states")
def get_states(
    active_only: bool = Query(True, description="Filter only active states"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[LocationStateResponse]:
    """Retrieve all active states."""
    states = list_states(db, active_only=active_only)
    return [LocationStateResponse.model_validate(s) for s in states]


@router.get(
    "/locations/districts", response_model=list[LocationDistrictResponse], summary="List districts"
)
def get_districts(
    state_id: uuid.UUID | None = Query(None, description="Filter by state ID"),
    active_only: bool = Query(True, description="Filter only active districts"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[LocationDistrictResponse]:
    """Retrieve districts filtered by state."""
    districts = list_districts(db, state_id=state_id, active_only=active_only)
    return [LocationDistrictResponse.model_validate(d) for d in districts]


@router.get(
    "/locations/talukas", response_model=list[LocationTalukaResponse], summary="List talukas"
)
def get_talukas(
    district_id: uuid.UUID | None = Query(None, description="Filter by district ID"),
    active_only: bool = Query(True, description="Filter only active talukas"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[LocationTalukaResponse]:
    """Retrieve talukas filtered by district."""
    talukas = list_talukas(db, district_id=district_id, active_only=active_only)
    return [LocationTalukaResponse.model_validate(t) for t in talukas]


@router.get(
    "/locations/villages", response_model=list[LocationVillageResponse], summary="List villages"
)
def get_villages(
    taluka_id: uuid.UUID | None = Query(None, description="Filter by taluka ID"),
    active_only: bool = Query(True, description="Filter only active villages"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[LocationVillageResponse]:
    """Retrieve villages filtered by taluka."""
    villages = list_villages(db, taluka_id=taluka_id, active_only=active_only)
    return [LocationVillageResponse.model_validate(v) for v in villages]


@router.get(
    "/locations/search", response_model=list[LocationSearchResult], summary="Search locations"
)
def search_location_entities(
    q: str = Query(..., min_length=2, description="Search term for village, taluka, or pincode"),
    limit: int = Query(20, ge=1, le=100, description="Max search results"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:view")),
) -> list[LocationSearchResult]:
    """Search village and taluka hierarchy for patient address entry."""
    return search_locations(db, query_text=q, limit=limit)


@router.post("/locations/import", summary="Import location hierarchy")
def import_locations(
    body: LocationImportRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(require_permission("reference:manage")),
) -> dict[str, Any]:
    """Import official location hierarchy from prepared dataset (ADMIN only)."""
    user, _, device = auth
    return import_location_hierarchy(
        db,
        items=body.items,
        is_test_placeholder=body.is_test_placeholder,
        user_id=user.user_id,
        device_id=device.id,
    )


@router.get("/doctors", summary="List active hospital consulting physicians")
def list_active_doctors(
    department_code: str | None = Query(None, description="Optional department filter"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("reference:view", "queue:view", "patient:search")
    ),
) -> list[dict[str, Any]]:
    """Retrieve active hospital doctors for reception assignment and queue routing."""
    from sqlalchemy import func, select

    q = select(AppUser).where(
        AppUser.role_id == "DOCTOR",
        AppUser.active.is_(True),
        AppUser.voided_at.is_(None),
        AppUser.name.is_not(None),
        func.length(func.trim(AppUser.name)) >= 2,
        ~AppUser.user_id.like("dr_%"),
        ~AppUser.user_id.like("intern_%"),
        ~AppUser.user_id.like("test_%"),
        ~AppUser.user_id.like("perm_%"),
        ~AppUser.user_id.like("doc_pg_%"),
        ~AppUser.user_id.like("faculty_%"),
        ~AppUser.user_id.like("usr_%"),
    )
    docs = db.scalars(q.order_by(AppUser.name.asc(), AppUser.user_id.asc())).all()
    if department_code:
        dept_docs = [d for d in docs if not d.department_id or d.department_id == department_code]
        if dept_docs:
            docs = dept_docs
    return [
        {
            "user_id": d.user_id,
            "name": d.name,
            "cadre": d.cadre or ("Faculty" if d.user_id in ("doctor_01", "doc_faculty") else "Physician"),
            "qualifications": d.qualifications or "BAMS",
            "department_id": d.department_id or "KAYACHIKITSA",
            "consultation_room_id": d.consultation_room_id,
        }
        for d in docs
    ]


@router.get("/departments", summary="List active hospital departments")
def list_active_departments(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, LoginSession, Device] = Depends(
        require_permission("reference:view", "queue:view", "patient:search")
    ),
) -> list[dict[str, Any]]:
    from backend.app.models.department import Department
    from sqlalchemy import select

    depts = db.scalars(
        select(Department)
        .where(Department.active.is_(True), Department.voided_at.is_(None))
        .order_by(Department.code)
    ).all()
    return [
        {
            "code": d.code,
            "name_en": (d.names_i18n or {}).get("en") or d.code,
            "name_kn": (d.names_i18n or {}).get("kn"),
            "name_hi": (d.names_i18n or {}).get("hi"),
            "name_mr": (d.names_i18n or {}).get("mr"),
        }
        for d in depts
    ]
