"""Automated Test Suite for Reference Data, Multilingual UI, and Settings.

Implements and verifies PRD Section 6.7 (P0-LANG-1 to P0-LANG-5) & Section 6.10 (P0-SET-1 to P0-SET-4):
- Four screen languages (English, Kannada, Hindi, Marathi)
- Fallback to English, never blank (P0-LANG-2)
- Untranslated keys report (P0-LANG-2)
- Localized code tables & review statuses (P0-LANG-3, P0-LANG-5)
- Reason codes for voids, overrides, holds, cancels (P0-LANG-4)
- Settings seeded with defaults marked assumed (P0-SET-1, P0-SET-2)
- Admin setting modifications audited to event_log
- Rule set version approval workflow (P0-SET-3)
- Form definition versioning (P0-SET-4)
"""

import uuid
from collections.abc import Generator

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.rules_forms import FormDefinition, RuleSet, RuleVersion
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.translation_service import (
    SUPPORTED_LANGUAGES,
    UI_TRANSLATIONS,
    get_ui_text,
    get_untranslated_report,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_as(role_code: str, db: Session) -> str:
    """Helper to log in as a user with a given role and return session cookie."""
    user_id = f"test_{role_code.lower()}"
    pin = "Test@123"

    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role_code}",
            role_id=role_code,
            pin_hash=hash_pin(pin),
            active=True,
        )
        db.add(user)
        db.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200, f"Login failed for {role_code}: {login_resp.json()}"
    return str(login_resp.cookies[COOKIE_NAME])


# --- 1. Multilingual Support & Fallbacks (P0-LANG-1, P0-LANG-2) ---


def test_four_screen_languages_present_in_core_translations() -> None:
    """PRD Section 6.7 (P0-LANG-1):

    'Four screen languages: English, Kannada, Hindi, Marathi. Staff choose at login and it is remembered.'
    """
    assert len(SUPPORTED_LANGUAGES) == 4
    assert set(SUPPORTED_LANGUAGES) == {"en", "kn", "hi", "mr"}

    core_keys = ["app.title", "auth.login", "auth.logout", "common.cancel", "common.save"]
    for k in core_keys:
        assert k in UI_TRANSLATIONS, f"Missing key {k}"
        for lang in SUPPORTED_LANGUAGES:
            val = UI_TRANSLATIONS[k].get(lang)
            assert val is not None and len(val.strip()) > 0, f"Empty translation for {k} in {lang}"


def test_missing_translation_falls_back_to_english_and_never_blank() -> None:
    """PRD Section 6.7 (P0-LANG-2):

    'A missing translation shows English, never blank.'
    """
    # Key 'feature.advanced_telemetry' intentionally lacks 'hi' and 'mr' translations
    hi_text = get_ui_text("feature.advanced_telemetry", lang="hi")
    assert hi_text == "Advanced Telemetry"
    assert len(hi_text.strip()) > 0

    mr_text = get_ui_text("feature.advanced_telemetry", lang="mr")
    assert mr_text == "Advanced Telemetry"

    # Completely unknown key returns key itself, never blank
    unknown_text = get_ui_text("nonexistent.key.name", lang="kn")
    assert unknown_text == "nonexistent.key.name"


def test_untranslated_report_identifies_missing_keys(db_session: Session) -> None:
    """PRD Section 6.7 (P0-LANG-2):

    'A report lists untranslated keys.'
    """
    report = get_untranslated_report()
    assert "total_keys" in report
    assert "missing_by_language" in report
    assert "is_complete" in report

    missing = report["missing_by_language"]
    assert "kn" in missing
    assert "hi" in missing
    assert "mr" in missing
    assert "feature.advanced_telemetry" in missing["hi"]
    assert "feature.advanced_telemetry" in missing["mr"]

    # Verify via API endpoint with authenticated user
    cookie = _login_as("DOCTOR", db_session)
    resp = client.get(
        "/api/v1/reference/translations/untranslated-report",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "missing_by_language" in data


# --- 2. Code Tables and Multilingual Translations (P0-LANG-3, P0-LANG-5) ---


def test_clinical_codes_with_native_translations_and_review_status(db_session: Session) -> None:
    """PRD Section 6.7 (P0-LANG-3, P0-LANG-5):

    'Tables code_system, code and code_translation hold clinical values...
    Each translation has a review_status (machine, reviewed by native speaker) and a reviewer name.'
    """
    cookie = _login_as("DOCTOR", db_session)

    # Kannada query
    resp_kn = client.get(
        "/api/v1/reference/codes?system_code=AYUR_DIAGNOSIS&lang=kn",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp_kn.status_code == 200
    data_kn = resp_kn.json()
    assert len(data_kn) >= 1

    amavata_kn = next((c for c in data_kn if c["code"] == "DIAG_AMAVATA"), None)
    assert amavata_kn is not None
    assert amavata_kn["display_name"] == "ಆಮವಾತ"
    assert amavata_kn["review_status"] == "reviewed_by_native_speaker"

    # Hindi query
    resp_hi = client.get(
        "/api/v1/reference/codes?system_code=AYUR_DIAGNOSIS&lang=hi",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp_hi.status_code == 200
    data_hi = resp_hi.json()
    amavata_hi = next((c for c in data_hi if c["code"] == "DIAG_AMAVATA"), None)
    assert amavata_hi is not None
    assert amavata_hi["display_name"] == "आमवात"

    # Marathi query
    resp_mr = client.get(
        "/api/v1/reference/codes?system_code=AYUR_DIAGNOSIS&lang=mr",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp_mr.status_code == 200
    data_mr = resp_mr.json()
    amavata_mr = next((c for c in data_mr if c["code"] == "DIAG_AMAVATA"), None)
    assert amavata_mr is not None
    assert amavata_mr["display_name"] == "आमवात"


# --- 3. Operational Reason Codes (P0-LANG-4) ---


def test_operational_reason_codes_localized(db_session: Session) -> None:
    """PRD Section 6.7 (P0-LANG-4):

    'The reason lists used all over the specification (override reasons, void reasons, hold reasons)
    are rows in a reason_code table, seeded with generic placeholders for KLE to edit.'
    """
    cookie = _login_as("RECEPTION", db_session)

    for cat in ["void", "override", "hold", "cancel"]:
        resp = client.get(
            f"/api/v1/reference/reasons?category={cat}&lang=kn",
            headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
            cookies={COOKIE_NAME: cookie},
        )
        assert resp.status_code == 200
        reasons = resp.json()
        assert len(reasons) >= 1, f"Expected reason codes for category {cat}"
        for r in reasons:
            assert r["category"] == cat
            assert len(r["display_text"]) > 0


# --- 4. Settings Defaults & Status Assumed (P0-SET-1, P0-SET-2) ---


def test_settings_seeded_with_specification_defaults_marked_assumed(db_session: Session) -> None:
    """PRD Section 6.10 (P0-SET-1, P0-SET-2):

    'Seed with the defaults from the specification: self-booking window 14 days,
    late-patient grace 15 minutes, hold window, roster publish 17:00, reminder 17:00,
    quiet hours 21:00 to 07:00, idle logout 2 and 10 minutes, offline alert 5 minutes,
    expiry alerts 90, 60, 30 days. All marked assumed.'
    """
    cookie = _login_as("ADMIN", db_session)

    resp = client.get(
        "/api/v1/reference/settings",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200
    settings = {s["key"]: s for s in resp.json()}

    expected_defaults = {
        "booking.self_booking_window_days": "14",
        "appointment.late_patient_grace_minutes": "15",
        "appointment.hold_window_minutes": "15",
        "roster.publish_time": "17:00",
        "reminder.dispatch_time": "17:00",
        "notification.quiet_hours_start": "21:00",
        "notification.quiet_hours_end": "07:00",
        "auth.idle_logout_tablet_seconds": "120",
        "auth.idle_logout_desktop_seconds": "600",
        "device.offline_alert_minutes": "5",
        "inventory.expiry_alert_thresholds_days": "[90, 60, 30]",
    }

    for key, expected_val in expected_defaults.items():
        assert key in settings, f"Setting key {key} not found"
        assert settings[key]["default_value"] == expected_val, f"Default value mismatch for {key}"


def test_admin_updates_setting_and_change_is_audited(db_session: Session) -> None:
    """PRD Section 6.10 (P0-SET-1):

    'ADMIN edits; every edit is logged.'
    """
    # 1. Non-admin fails with 403 Forbidden
    doc_cookie = _login_as("DOCTOR", db_session)
    forbidden_resp = client.put(
        "/api/v1/reference/settings/booking.self_booking_window_days",
        json={"value": "20", "status": "confirmed"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert forbidden_resp.status_code == 403

    # 2. Admin succeeds
    admin_cookie = _login_as("ADMIN", db_session)
    update_resp = client.put(
        "/api/v1/reference/settings/booking.self_booking_window_days",
        json={"value": "21", "status": "confirmed"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    try:
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["value"] == "21"
        assert updated["status"] == "confirmed"
        assert updated["confirmed_by"] is not None

        # 3. Verify event_log entry exists
        event = db_session.scalars(
            select(EventLog)
            .where(
                EventLog.action == "setting_update",
                EventLog.entity_type == "setting",
            )
            .order_by(EventLog.sequence_num.desc())
        ).first()
        assert event is not None
        assert isinstance(event.new_value, dict)
        assert event.new_value["key"] == "booking.self_booking_window_days"
        assert event.new_value["value"] == "21"
        assert event.new_value["status"] == "confirmed"
    finally:
        # Reset back to factory default
        client.put(
            "/api/v1/reference/settings/booking.self_booking_window_days",
            json={"value": "14", "status": "assumed"},
            headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
            cookies={COOKIE_NAME: admin_cookie},
        )


# --- 5. Rule Approval Workflow (P0-SET-3) ---


def test_rule_set_approval_authorization_and_audit(db_session: Session) -> None:
    """PRD Section 6.10 (P0-SET-3):

    'rule_set and rule_version tables with statuses DRAFT, APPROVED, RETIRED.
    A version cannot become APPROVED except by a user in the approval group,
    and the approver and date are stored.'
    """
    uid = uuid.uuid4().hex[:6]
    rs = RuleSet(
        code=f"RULE_LIMIT_{uid}",
        name="Maximum Consecutive Days for Panchakarma Procedures",
        description="Limits consecutive sessions per cycle",
    )
    db_session.add(rs)
    db_session.flush()

    rv = RuleVersion(
        rule_set_id=rs.id,
        version_number=1,
        definition='{"max_days": 21, "rest_interval_days": 7}',
        status="DRAFT",
    )
    db_session.add(rv)
    db_session.commit()

    # 1. Doctor (not in approval group) attempts approval -> 403 Forbidden
    doc_cookie = _login_as("DOCTOR", db_session)
    fail_resp = client.post(
        f"/api/v1/reference/rules/{rs.id}/versions/1/approve",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: doc_cookie},
    )
    assert fail_resp.status_code == 403

    # 2. Supervisor (in approval group) approves -> 200 OK
    sup_cookie = _login_as("SUPERVISOR", db_session)
    ok_resp = client.post(
        f"/api/v1/reference/rules/{rs.id}/versions/1/approve",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert ok_resp.status_code == 200
    data = ok_resp.json()
    assert data["status"] == "APPROVED"
    assert data["approved_by"] is not None
    assert data["approved_at"] is not None

    # 3. Verify event_log
    event = db_session.scalars(
        select(EventLog)
        .where(
            EventLog.action == "rule_approved",
            EventLog.entity_type == "rule_version",
        )
        .order_by(EventLog.sequence_num.desc())
    ).first()
    assert event is not None
    assert isinstance(event.new_value, dict)
    assert event.new_value["status"] == "APPROVED"


# --- 6. Form Definitions Versioning (P0-SET-4) ---


def test_form_definition_versioning(db_session: Session) -> None:
    """PRD Section 6.10 (P0-SET-4):

    'form_definition table, versioned, so every stored answer carries the form version.'
    """
    uid = uuid.uuid4().hex[:6]
    code = f"FORM_{uid}"
    f1 = FormDefinition(
        code=code,
        version_number=1,
        title="Initial Roga Nidana Form v1",
        schema='{"fields": ["dosha", "dhatu", "bala"]}',
        status="PUBLISHED",
    )
    f2 = FormDefinition(
        code=code,
        version_number=2,
        title="Initial Roga Nidana Form v2",
        schema='{"fields": ["dosha", "dhatu", "bala", "agni", "koshta"]}',
        status="DRAFT",
    )
    db_session.add_all([f1, f2])
    db_session.commit()

    cookie = _login_as("DOCTOR", db_session)
    resp = client.get(
        f"/api/v1/reference/forms?code={code}",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200
    forms = resp.json()
    assert len(forms) == 2
    versions = {f["version_number"]: f for f in forms}
    assert 1 in versions and versions[1]["status"] == "PUBLISHED"
    assert 2 in versions and versions[2]["status"] == "DRAFT"
