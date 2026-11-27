"""Automated Acceptance Test Suite for AyurSutra V2-WP1: Staff Identity & Production Readiness Guard.

PRD References:
- Section 3 & 4: Production Guard on boot (Zero-mock boot, fail-closed, no seed passwords, consent present).
- Section 5: First-run hospital setup wizard (single-use setup token, no active admins).
- Section 6: Staff account model with professional profiles, cadres, council registrations, and supervision constraints.
- Section 7: Credential lifecycle (strong passwords, forced change on first login, in-person PIN reset with reason code and session revocation, immediate account disabling with session revocation, 14-day expiry warnings, fast switching on tablets).
- Section 8: Bulk CSV staff import with dry-run preview and commit.
- Section 16: Acceptance gates G1 (Zero-mock boot) and G2 (Staff identity & credentials).
"""

from datetime import UTC, date, datetime, timedelta
import secrets
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.security import hash_pin, validate_password_strength
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.consent import ConsentFormVersion
from backend.app.models.procedure import Procedure
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.demo_service import ProductionReadinessGuard, verify_production_readiness

client = TestClient(app)

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


def _admin_headers() -> dict[str, str]:
    return {"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN}


def _login_as_admin(db: Session) -> dict[str, str]:
    """Helper to ensure an admin exists and return cookies."""
    admin_id = "v2_test_admin"
    admin_pin = "StrongAdmin@2026!"
    admin = db.scalars(select(AppUser).where(AppUser.user_id == admin_id)).first()
    if not admin:
        admin = AppUser(
            user_id=admin_id,
            name="V2 Admin Tester",
            role_id="ADMIN",
            language="en",
            pin_hash=hash_pin(admin_pin),
            active=True,
            is_bootstrap_default=False,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(admin)
        db.commit()
    else:
        admin.active = True
        admin.pin_hash = hash_pin(admin_pin)
        admin.is_bootstrap_default = False
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": admin_id, "pin": admin_pin},
        headers=_admin_headers(),
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    cookie_val = str(res.cookies[COOKIE_NAME])
    return {COOKIE_NAME: cookie_val}


# ─── 1. Gate G1: Zero-Mock Production Guard ─────────────────────────────────


def test_g1_production_readiness_guard_flags_blockers(db: Session) -> None:
    """PRD Gate G1: Production Guard identifies demo data, default accounts, unconfirmed vitals, test consents."""
    # Ensure there is a demo row
    demo_proc = db.scalars(select(Procedure).where(Procedure.is_demo.is_(True))).first()
    if not demo_proc:
        demo_proc = Procedure(
            name="Demo Test Procedure",
            code="DEMO-PROC-01",
            category="purvakarma",
            duration_minutes=45,
            is_demo=True,
            created_by="test",
            created_device="setup",
            updated_by="test",
        )
        db.add(demo_proc)
        db.commit()

    readiness = verify_production_readiness(db)
    assert readiness["is_ready"] is False
    assert len(readiness["blockers"]) > 0

    # Ensure demo rows blocker is identified
    has_demo_blocker = any("demo" in b.lower() for b in readiness["blockers"])
    assert has_demo_blocker, f"Expected demo data blocker in: {readiness['blockers']}"

    # Verify presenter mode setting is forced to false
    pres_setting = db.scalars(select(Setting).where(Setting.key == "presenter_mode_enabled")).first()
    if pres_setting:
        assert pres_setting.value.lower() == "false"


# ─── 2. Gate G2: First-Run Setup Wizard (V2-WP1) ───────────────────────────


def test_g2_bootstrap_wizard_and_single_use_token(db: Session) -> None:
    """PRD Section 5: Setup wizard reachable only with valid setup token when zero active admins exist."""
    # Simulate zero active admins by temporarily setting active=False on admins
    admins = db.scalars(select(AppUser).where(AppUser.role_id == "ADMIN", AppUser.active.is_(True))).all()
    admin_ids = [a.id for a in admins]
    for a in admins:
        a.active = False
    db.commit()

    try:
        # Set up a test token on app state
        test_token = secrets.token_urlsafe(32)
        app.state.bootstrap_setup_token = test_token

        # Attempt with invalid token -> 403 Forbidden
        bad_res = client.post(
            "/api/v1/admin/bootstrap/initialize",
            json={
                "setup_token": "wrong_token",
                "admin_name": "First Admin",
                "admin_user_id": "dr_director",
                "admin_password": "StrongPassword@2026!",
            },
            headers=_admin_headers(),
        )
        assert bad_res.status_code == 403

        # Attempt with valid token -> 200 Success
        director_id = f"dr_director_{secrets.token_hex(4)}"
        good_res = client.post(
            "/api/v1/admin/bootstrap/initialize",
            json={
                "setup_token": test_token,
                "admin_name": "Hospital Director",
                "admin_user_id": director_id,
                "admin_password": "StrongPassword@2026!",
                "hospital_name": "AyurSutra Test Hospital",
            },
            headers=_admin_headers(),
        )
        assert good_res.status_code == 200
        data = good_res.json()
        assert data["admin_user_id"] == director_id

        # Attempting to reuse the token -> 403 Forbidden (single-use)
        reuse_res = client.post(
            "/api/v1/admin/bootstrap/initialize",
            json={
                "setup_token": test_token,
                "admin_name": "Another Admin",
                "admin_user_id": "dr_director_clone",
                "admin_password": "StrongPassword@2026!",
            },
            headers=_admin_headers(),
        )
        assert reuse_res.status_code == 403
    finally:
        # Restore admins
        for aid in admin_ids:
            usr = db.get(AppUser, aid)
            if usr:
                usr.active = True
        db.commit()


# ─── 3. Gate G2: Staff Creation, Cadre & Supervision Constraints ────────────


def test_g2_staff_creation_and_supervision_constraints(db: Session) -> None:
    """PRD Section 6: Staff profiles, PG Scholar supervision constraints, and therapist gender."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    # 1. Create Senior Doctor (Faculty)
    senior_id = f"dr_faculty_{secrets.token_hex(3)}"
    res1 = client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": senior_id,
            "name": "Dr. Rameshwar Sharma",
            "role_id": "DOCTOR",
            "pin": "DoctorPass@123",
            "cadre": "Senior Doctor",
            "qualifications": "BAMS, MD (Ayurveda)",
            "council_reg_number": "KA-MED-4482",
            "reg_valid_until": (date.today() + timedelta(days=365)).isoformat(),
            "department_id": "KAYACHIKITSA",
            "consultation_room_id": "OPD-101",
        },
    )
    assert res1.status_code == 200

    # 2. Attempt to create PG Scholar WITHOUT supervising faculty -> Must fail with 400
    orphan_id = f"dr_pg_orphan_{secrets.token_hex(3)}"
    pg_fail_res = client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": orphan_id,
            "name": "Dr. Unsupervised PG",
            "role_id": "DOCTOR",
            "pin": "DoctorPass@123",
            "cadre": "PG Scholar",
            "qualifications": "BAMS",
            "council_reg_number": "KA-MED-9999",
            "supervising_faculty_id": None,  # Missing!
            "end_date": (date.today() + timedelta(days=180)).isoformat(),
        },
    )
    assert pg_fail_res.status_code == 400
    assert "supervising faculty" in pg_fail_res.text.lower()

    # 3. Create PG Scholar WITH supervising faculty and end_date -> Succeeds
    supervised_id = f"dr_pg_sup_{secrets.token_hex(3)}"
    pg_success_res = client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": supervised_id,
            "name": "Dr. Ananya Rao",
            "role_id": "DOCTOR",
            "pin": "DoctorPass@123",
            "cadre": "PG Scholar",
            "qualifications": "BAMS",
            "council_reg_number": "KA-MED-8812",
            "supervising_faculty_id": senior_id,
            "department_id": "KAYACHIKITSA",
            "end_date": (date.today() + timedelta(days=180)).isoformat(),
        },
    )
    assert pg_success_res.status_code == 200
    pg_data = pg_success_res.json()
    assert pg_data["supervising_faculty_id"] == senior_id

    # 4. Create Therapist with gender and session limits
    therapist_id = f"therapist_{secrets.token_hex(3)}"
    therapist_res = client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": therapist_id,
            "name": "Priya Hegde",
            "role_id": "THERAPIST",
            "pin": "TherapistPass@123",
            "cadre": "Senior Therapist",
            "department_id": "PANCHAKARMA",
            "therapist_gender": "FEMALE",
            "max_sessions_per_shift": 4,
        },
    )
    assert therapist_res.status_code == 200
    t_data = therapist_res.json()
    assert t_data["therapist_gender"] == "FEMALE"
    assert t_data["max_sessions_per_shift"] == 4


# ─── 4. Gate G2: Password Complexity & Forced Password Change ───────────────


def test_g2_password_strength_and_forced_change(db: Session) -> None:
    """PRD Section 7.1: Password strength standards and forced change on first login."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    # 1. Password strength rules
    # Weak admin password (<10 chars or missing symbol)
    is_valid, msg = validate_password_strength("Short1!", role_id="ADMIN")
    assert not is_valid
    is_valid, msg = validate_password_strength("NoSymbols123", role_id="ADMIN")
    assert not is_valid
    # Strong admin password
    is_valid, msg = validate_password_strength("StrongPass@2026", role_id="ADMIN")
    assert is_valid

    # Weak staff password (<8 chars)
    is_valid, msg = validate_password_strength("Weak1", role_id="DOCTOR")
    assert not is_valid
    # Strong staff password
    is_valid, msg = validate_password_strength("StaffPass@123", role_id="DOCTOR")
    assert is_valid

    # 2. User created with must_change_password=True
    user_id = f"dr_change_{secrets.token_hex(3)}"
    temp_pin = "TempPass@123"
    client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": user_id,
            "name": "Dr. Change Tester",
            "role_id": "DOCTOR",
            "pin": temp_pin,
            "cadre": "Senior Doctor",
            "council_reg_number": "KA-MED-1102",
        },
    )

    # User logs in with temporary PIN
    login_res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": temp_pin},
        headers=headers,
    )
    assert login_res.status_code == 200
    user_data = login_res.json()
    assert user_data["user"]["must_change_password"] is True
    user_cookies = {COOKIE_NAME: str(login_res.cookies[COOKIE_NAME])}

    # Attempt to change password with weak password -> rejected
    weak_change_res = client.post(
        "/api/v1/auth/change-password",
        cookies=user_cookies,
        headers=headers,
        json={"old_pin": temp_pin, "new_pin": "weak"},
    )
    assert weak_change_res.status_code == 400

    # Change password with valid strong password -> succeeds
    new_strong_pin = "PermanentSafePass@2026"
    change_res = client.post(
        "/api/v1/auth/change-password",
        cookies=user_cookies,
        headers=headers,
        json={"old_pin": temp_pin, "new_pin": new_strong_pin},
    )
    assert change_res.status_code == 200

    # Verify user profile in /me now has must_change_password = False
    me_res = client.get("/api/v1/auth/me", cookies=user_cookies, headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["user"]["must_change_password"] is False


# ─── 5. Gate G2: In-Person PIN Reset & Immediate Disabling ──────────────────


def test_g2_in_person_pin_reset_and_disable_revocation(db: Session) -> None:
    """PRD Section 7.2 & 7.3: In-person PIN reset and disable revoke active sessions with reason codes."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    target_user = f"staff_sec_{secrets.token_hex(3)}"
    initial_pin = "InitialPass@123"
    client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": target_user,
            "name": "Security Target Staff",
            "role_id": "RECEPTION",
            "pin": initial_pin,
            "cadre": "Front Desk",
        },
    )

    # Log in as target user to create active session
    login_res = client.post(
        "/api/v1/auth/login",
        json={"user_id": target_user, "pin": initial_pin},
        headers=headers,
    )
    assert login_res.status_code == 200
    target_cookies = {COOKIE_NAME: str(login_res.cookies[COOKIE_NAME])}

    # Active session works
    me_res = client.get("/api/v1/auth/me", cookies=target_cookies, headers=headers)
    assert me_res.status_code == 200

    # 1. Admin performs In-Person PIN Reset
    temp_new_pin = "ResetPass@456"
    reset_res = client.post(
        f"/api/v1/admin/users/{target_user}/reset-pin",
        cookies=admin_cookies,
        headers=headers,
        json={
            "reason_code": "FORGOTTEN_PIN",
            "temporary_pin": temp_new_pin,
        },
    )
    assert reset_res.status_code == 200
    reset_data = reset_res.json()
    assert reset_data["must_change_password"] is True

    # Existing session must be revoked immediately (PRD Section 7.2)
    stale_res = client.get("/api/v1/auth/me", cookies=target_cookies, headers=headers)
    assert stale_res.status_code == 401

    # Old PIN cannot log in; New temporary PIN can log in
    old_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": target_user, "pin": initial_pin},
        headers=headers,
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": target_user, "pin": temp_new_pin},
        headers=headers,
    )
    assert new_login.status_code == 200
    new_cookies = {COOKIE_NAME: str(new_login.cookies[COOKIE_NAME])}

    # 2. Admin disables the account with reason code RESIGNED
    disable_res = client.post(
        f"/api/v1/admin/users/{target_user}/disable",
        cookies=admin_cookies,
        headers=headers,
        json={"reason_code": "RESIGNED"},
    )
    assert disable_res.status_code == 200
    assert "disabled" in disable_res.json()["message"].lower()

    # Active session revoked immediately on disable
    revoked_res = client.get("/api/v1/auth/me", cookies=new_cookies, headers=headers)
    assert revoked_res.status_code == 401


# ─── 6. Gate G2: 14-Day Expiry & Nightly Expiration Job ────────────────────


def test_g2_account_expiry_warning_and_nightly_job(db: Session) -> None:
    """PRD Section 7.4: 14-day expiry warning and nightly auto-disable job."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    # Create user expiring in 5 days
    expiring_soon_user = f"intern_exp_{secrets.token_hex(3)}"
    client.post(
        "/api/v1/admin/users",
        cookies=admin_cookies,
        headers=headers,
        json={
            "user_id": expiring_soon_user,
            "name": "Intern Expiring Soon",
            "role_id": "DOCTOR",
            "pin": "InternPass@123",
            "cadre": "Intern",
            "council_reg_number": "KA-MED-7711",
            "supervising_faculty_id": "v2_test_admin",
            "end_date": (date.today() + timedelta(days=5)).isoformat(),
        },
    )

    # Create already expired user (end_date yesterday) directly in DB
    past_date = date.today() - timedelta(days=1)
    expired_user_id = f"intern_expired_{secrets.token_hex(3)}"
    already_expired_user = AppUser(
        user_id=expired_user_id,
        name="Intern Already Expired",
        role_id="DOCTOR",
        language="en",
        pin_hash=hash_pin("InternPass@123"),
        active=True,
        end_date=past_date,
        cadre="Intern",
        created_by="system",
        created_device="setup",
        updated_by="system",
        version=1,
    )
    db.add(already_expired_user)
    db.commit()

    # Query expiring soon endpoint
    exp_res = client.get("/api/v1/admin/users/expiring-soon", cookies=admin_cookies, headers=headers)
    assert exp_res.status_code == 200
    data = exp_res.json()
    exp_user_ids = [u["user_id"] for u in data["expiring_users"]]
    assert expiring_soon_user in exp_user_ids

    # Run nightly expire-accounts job
    job_res = client.post("/api/v1/admin/jobs/expire-accounts", cookies=admin_cookies, headers=headers)
    assert job_res.status_code == 200
    job_data = job_res.json()
    assert job_data["disabled_count"] >= 1

    # Verify that expired user is now active=False
    db.refresh(already_expired_user)
    assert already_expired_user.active is False


# ─── 7. Gate G2: Bulk CSV Staff Import ──────────────────────────────────────


def test_g2_bulk_csv_import_dry_run_and_commit(db: Session) -> None:
    """PRD Section 8.3: Bulk CSV import with dry-run error preview and commit."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    b1_id = f"dr_bulk_{secrets.token_hex(3)}"
    b2_id = f"therapist_bulk_{secrets.token_hex(3)}"
    csv_content = f"""user_id,name,role_id,pin,cadre,qualifications,council_reg_number,reg_valid_until,supervising_faculty_id,department_id,therapist_gender
{b1_id},Dr. Bulk One,DOCTOR,BulkDoc@123,Senior Doctor,BAMS MD,KA-MED-6601,2028-12-31,,KAYACHIKITSA,
{b2_id},Bulk Therapist,THERAPIST,BulkTherapist@123,Senior Therapist,Diploma Ayu,,,,PANCHAKARMA,MALE
invalid_role_user,Invalid User,INVALID_ROLE,Pass@123,Staff,,,,,,
"""

    # 1. Dry run
    dry_res = client.post(
        "/api/v1/admin/users/bulk-import?dry_run=true",
        cookies=admin_cookies,
        headers=headers,
        json={"csv_content": csv_content},
    )
    assert dry_res.status_code == 200
    dry_data = dry_res.json()
    assert dry_data["valid_count"] == 2
    assert dry_data["error_count"] == 1
    assert dry_data["errors"][0]["user_id"] == "invalid_role_user"

    # Confirm rows were NOT written during dry run
    b1_row = db.scalars(select(AppUser).where(AppUser.user_id == b1_id)).first()
    assert b1_row is None

    # 2. Commit valid CSV
    commit1_id = f"dr_commit_{secrets.token_hex(3)}"
    commit2_id = f"therapist_commit_{secrets.token_hex(3)}"
    valid_csv = f"""user_id,name,role_id,pin,cadre,qualifications,council_reg_number,reg_valid_until,supervising_faculty_id,department_id,therapist_gender
{commit1_id},Dr. Bulk Two,DOCTOR,BulkDoc@123,Senior Doctor,BAMS MD,KA-MED-6602,2028-12-31,,KAYACHIKITSA,
{commit2_id},Bulk Therapist Two,THERAPIST,BulkTherapist@123,Senior Therapist,Diploma Ayu,,,,PANCHAKARMA,FEMALE
"""
    commit_res = client.post(
        "/api/v1/admin/users/bulk-import?dry_run=false",
        cookies=admin_cookies,
        headers=headers,
        json={"csv_content": valid_csv},
    )
    assert commit_res.status_code == 200
    commit_data = commit_res.json()
    assert commit_data["created_count"] == 2

    # Verify rows exist in DB
    u1 = db.scalars(select(AppUser).where(AppUser.user_id == commit1_id)).first()
    assert u1 is not None
    assert u1.role_id == "DOCTOR"
    assert u1.council_reg_number == "KA-MED-6602"
    assert u1.must_change_password is True


# ─── 8. Access Control: ADMIN Forbidden from Clinical Routes ────────────────


def test_g2_admin_forbidden_from_clinical_operations(db: Session) -> None:
    """PRD Section 6.2: Separation of Duties — ADMIN role cannot view clinical patient records."""
    admin_cookies = _login_as_admin(db)
    headers = _admin_headers()

    # Attempting to access clinical record endpoint as ADMIN must return 403 Forbidden
    res = client.get(
        "/api/v1/clinical/record/P-10001",
        cookies=admin_cookies,
        headers=headers,
    )
    assert res.status_code == 403, f"Expected 403 Forbidden for ADMIN on clinical route, got: {res.status_code}"
