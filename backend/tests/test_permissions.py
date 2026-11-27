"""AyurSutra Phase 0 WP0.5 Roles, Permissions, Deny-by-Default, Phone Masking, Break-Glass Tests.

Verifies PRD Section 5.1, Section 5.2 & Section 11:
- Every route without a declared permission fails the pipeline (Section 10 & 11).
- Deny by default: unprivileged roles receive 403 Forbidden.
- ADMIN cannot open any clinical record view (tested with stub clinical route).
- DOCTOR can open clinical records, logging clinical_record_view to event_log.
- Break-glass: DOCTOR may open a record outside their list with Emergency Access & reason.
- Non-doctors cannot invoke break-glass.
- Phone masking helper: any role without full-phone permission sees only last 4 digits.
- Roles are data: new role and permission dynamically added via database with zero code changes.
"""

from collections.abc import Generator
from datetime import timedelta, timezone

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.break_glass import BreakGlassLog
from backend.app.models.event_log import EventLog
from backend.app.models.permission import Permission, RolePermission
from backend.app.models.role import Role
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.permission import mask_phone
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

client = TestClient(app)
IST = timezone(timedelta(hours=5, minutes=30))

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"

PUBLIC_ROUTES_ALLOWLIST = {
    "/health",
    "/api/v1/health",
    "/api/v1/auth/login",
    "/api/v1/openapi.json",
    "/api/v1/docs",
    "/api/v1/redoc",
}


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def find_declared_permission(route: APIRoute) -> str | None:
    """Helper to detect PermissionChecker on a route."""
    # 1. Check router-level / route-level dependencies
    for dep in route.dependencies:
        code = getattr(dep.dependency, "permission_code", None)
        if code is not None:
            return str(code)

    # 2. Check parameter dependencies on route endpoint
    if route.dependant:
        for param_dep in route.dependant.dependencies:
            code = getattr(param_dep.call, "permission_code", None)
            if code is not None:
                return str(code)
            # Check nested dependencies
            for sub_dep in param_dep.dependencies:
                sub_code = getattr(sub_dep.call, "permission_code", None)
                if sub_code is not None:
                    return str(sub_code)
    return None


# --- 1. Route-Without-Permission Fails The Build (Section 10 & 11) ---


def test_every_route_declares_permission_or_fails_pipeline() -> None:
    """Assert every registered API route declares its permission or is in the public allowlist.

    PRD Section 5.2, Section 10 & Section 11:
    'Every route without a declared permission fails the pipeline.'
    """
    unprotected_routes: list[str] = []

    for route in app.routes:
        if isinstance(route, APIRoute):
            path = route.path
            # Check if route is public
            if (
                path in PUBLIC_ROUTES_ALLOWLIST
                or path.startswith("/api/v1/docs")
                or path.startswith("/api/v1/redoc")
            ):
                continue

            perm = find_declared_permission(route)
            if perm is None:
                unprotected_routes.append(f"{route.methods} {path}")

    assert not unprotected_routes, (
        f"Route-without-permission gate failed! The following routes do not declare a permission: {unprotected_routes}"
    )


def test_dummy_unprotected_route_fails_verification() -> None:
    """Negative test: verify that adding a route without permission is caught by the validator."""
    dummy_app = FastAPI()

    @dummy_app.get("/api/v1/unprotected-test")
    def unprotected_endpoint() -> dict[str, str]:
        return {"status": "unprotected"}

    # Run check on dummy_app
    dummy_route = next(
        r
        for r in dummy_app.routes
        if isinstance(r, APIRoute) and r.path == "/api/v1/unprotected-test"
    )
    perm = find_declared_permission(dummy_route)
    assert perm is None, "Validator should detect that unprotected route has no declared permission"


# --- 2. ADMIN Cannot Open Clinical Record View (Section 5.1 & Section 11) ---


def test_admin_cannot_open_clinical_record() -> None:
    """Verify ADMIN receives 403 Forbidden when attempting to view clinical records.

    PRD Section 5.1 & Section 11:
    'ADMIN cannot open any clinical record view (test with a stub clinical route).'
    """
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200
    admin_cookie = login_resp.cookies[COOKIE_NAME]

    resp = client.get(
        "/api/v1/clinical/record/P-10001",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"
    assert resp.json()["detail"]["permission_required"] == "clinical:view"


# --- 3. DOCTOR Can Open Clinical Record & Access is Audited (P0-LOG-1) ---


def test_doctor_can_open_clinical_record_and_event_is_logged(db_session: Session) -> None:
    """Verify DOCTOR can view clinical record and access is written to event_log."""
    doc_id = "dr_sharma"
    doc_pin = "Doctor@123"

    # Ensure doctor account exists
    user = db_session.scalars(select(AppUser).where(AppUser.user_id == doc_id)).first()
    if user is None:
        user = AppUser(
            user_id=doc_id,
            name="Dr. Rajesh Sharma",
            role_id="DOCTOR",
            pin_hash=hash_pin(doc_pin),
            active=True,
        )
        db_session.add(user)
        db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": doc_id, "pin": doc_pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200
    doc_cookie = login_resp.cookies[COOKIE_NAME]

    resp = client.get(
        "/api/v1/clinical/record/P-10001",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["patient_id"] == "P-10001"
    assert data["prakriti"] == "Vata-Pitta"
    assert data["viewed_by"] == doc_id

    # Verify event_log recorded clinical_record_view
    stmt = (
        select(EventLog)
        .where(
            EventLog.entity_type == "clinical_record",
            EventLog.entity_id == "P-10001",
            EventLog.action == "clinical_record_view",
        )
        .order_by(EventLog.sequence_num.desc())
    )
    evt = db_session.scalars(stmt).first()
    assert evt is not None
    assert evt.user_id == doc_id


# --- 4. Break-Glass Emergency Access (Section 5.2) ---


def test_doctor_break_glass_emergency_access(db_session: Session) -> None:
    """Verify DOCTOR can invoke Emergency Access with reason and it is logged.

    PRD Section 5.2:
    'Break-glass: a DOCTOR may open a record outside their list by choosing Emergency Access with a reason.'
    """
    doc_id = "dr_sharma"
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": doc_id, "pin": "Doctor@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    doc_cookie = login_resp.cookies[COOKIE_NAME]

    # 1. Doctor invokes break-glass
    bg_payload = {
        "patient_id": "P-10002",
        "reason": "Patient presented with acute chest pain; primary physician dr_patil off duty",
        "reason_code": "EMERGENCY_UNASSIGNED_PATIENT",
    }
    bg_resp = client.post(
        "/api/v1/clinical/break-glass",
        json=bg_payload,
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert bg_resp.status_code == 200
    data = bg_resp.json()
    assert data["patient_id"] == "P-10002"
    assert data["doctor_id"] == doc_id

    # 2. Verify break_glass_log table
    stmt = (
        select(BreakGlassLog)
        .where(
            BreakGlassLog.patient_id == "P-10002",
            BreakGlassLog.doctor_id == doc_id,
        )
        .order_by(BreakGlassLog.created_at.desc())
    )
    bg_log = db_session.scalars(stmt).first()
    assert bg_log is not None
    assert bg_log.reason == bg_payload["reason"]
    assert bg_log.reason_code == bg_payload["reason_code"]

    # 3. Verify event_log recorded emergency_access
    evt_stmt = (
        select(EventLog)
        .where(
            EventLog.entity_type == "patient",
            EventLog.entity_id == "P-10002",
            EventLog.action == "emergency_access",
        )
        .order_by(EventLog.sequence_num.desc())
    )
    evt = db_session.scalars(evt_stmt).first()
    assert evt is not None
    assert evt.user_id == doc_id
    assert evt.reason_code == "EMERGENCY_UNASSIGNED_PATIENT"


def test_non_doctor_cannot_invoke_break_glass() -> None:
    """Verify non-doctors (e.g. ADMIN) are rejected when attempting break-glass."""
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    admin_cookie = admin_login.cookies[COOKIE_NAME]

    resp = client.post(
        "/api/v1/clinical/break-glass",
        json={"patient_id": "P-10001", "reason": "Admin attempting emergency access"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"
    assert resp.json()["detail"]["permission_required"] == "clinical:emergency_access"


# --- 5. Phone Masking Helper (Section 5.2) ---


def test_phone_masking_unit() -> None:
    """Unit test phone masking logic across different phone patterns."""
    # With full permission: returns unmasked phone
    assert mask_phone("+919876543210", has_full_permission=True) == "+919876543210"

    # Without full permission: only last 4 digits exposed
    assert mask_phone("+919876543210", has_full_permission=False) == "+91******3210"
    assert mask_phone("9876543210", has_full_permission=False) == "******3210"
    assert mask_phone("1234", has_full_permission=False) == "****"
    assert mask_phone("", has_full_permission=False) == ""


def test_reception_sees_full_phone_other_roles_see_masked(db_session: Session) -> None:
    """Verify RECEPTION sees unmasked phone, but other roles see masked phone (Section 5.2)."""
    rec_id = "reception_staff_01"
    rec_pin = "Reception@123"

    user = db_session.scalars(select(AppUser).where(AppUser.user_id == rec_id)).first()
    if user is None:
        user = AppUser(
            user_id=rec_id,
            name="Receptionist Priya",
            role_id="RECEPTION",
            pin_hash=hash_pin(rec_pin),
            active=True,
        )
        db_session.add(user)
        db_session.commit()

    # 1. RECEPTION views contact: unmasked (+919876543210)
    rec_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": rec_id, "pin": rec_pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    rec_cookie = rec_login.cookies[COOKIE_NAME]

    rec_resp = client.get(
        "/api/v1/clinical/patient/P-10001/contact",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["phone"] == "+919876543210"
    assert rec_resp.json()["is_phone_masked"] is False

    # 2. DOCTOR views contact: masked (+91******3210)
    doc_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "dr_sharma", "pin": "Doctor@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    doc_cookie = doc_login.cookies[COOKIE_NAME]

    doc_resp = client.get(
        "/api/v1/clinical/patient/P-10001/contact",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert doc_resp.status_code == 200
    assert doc_resp.json()["phone"] == "+91******3210"
    assert doc_resp.json()["is_phone_masked"] is True


# --- 6. Roles Are Data, Not Code (Section 5.2) ---


def test_dynamic_role_and_permission_without_code_changes(db_session: Session) -> None:
    """Verify a new role and permission can be created as database rows without code deployment."""
    custom_role_code = "RESEARCHER"
    custom_perm_code = "research:view_aggregates"
    custom_uid = "usr_researcher_01"

    # 1. Clean up test records if present
    db_session.execute(delete(RolePermission).where(RolePermission.role_id == custom_role_code))
    db_session.execute(delete(AppUser).where(AppUser.user_id == custom_uid))
    db_session.execute(delete(Role).where(Role.role_id == custom_role_code))
    db_session.execute(delete(Permission).where(Permission.code == custom_perm_code))
    db_session.commit()

    # 2. Insert new role and permission into DB (Roles are data)
    new_role = Role(role_id=custom_role_code, name="Clinical Research Fellow")
    new_perm = Permission(code=custom_perm_code, description="View anonymized clinical aggregates")
    db_session.add(new_role)
    db_session.add(new_perm)
    db_session.commit()

    # 3. Grant permission to role + auth:session
    db_session.add(RolePermission(role_id=custom_role_code, permission_code=custom_perm_code))
    db_session.add(RolePermission(role_id=custom_role_code, permission_code="auth:session"))
    db_session.add(RolePermission(role_id=custom_role_code, permission_code="patient:search"))

    # 4. Create user with new role
    researcher = AppUser(
        user_id=custom_uid,
        name="Dr. Research Fellow",
        role_id=custom_role_code,
        pin_hash=hash_pin("Research@123"),
        active=True,
    )
    db_session.add(researcher)
    db_session.commit()

    # 5. Login as researcher and verify permission check succeeds
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": custom_uid, "pin": "Research@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200
    researcher_cookie = login_resp.cookies[COOKIE_NAME]

    # Allowed route (patient:search)
    contact_resp = client.get(
        "/api/v1/clinical/patient/P-10001/contact",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: researcher_cookie},
    )
    assert contact_resp.status_code == 200

    # Denied route (clinical:view) -> 403
    clin_resp = client.get(
        "/api/v1/clinical/record/P-10001",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: researcher_cookie},
    )
    assert clin_resp.status_code == 403
    assert clin_resp.json()["detail"]["code"] == "FORBIDDEN"
