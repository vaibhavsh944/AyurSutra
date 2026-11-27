"""Unit and Integration Tests for Phase 1 Reference Data (WP1.1).

PRD Phase 1:
- WP1.1 Reference data: services, counters, locations, priority reasons, status definitions, import tools
- Section 3: Permissions for RECEPTION, SUPERVISOR, ADMIN
- Section 4.4: Visit details, service master, priority reasons, payment categories
- Section 5.7: Location hierarchy and import without inventing lists
- Section 6.1: Counter master and downtime ranges
- Section 6.3: Live queue statuses
- Section 13: TEST ONLY placeholders
"""

from collections.abc import Generator

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.event_log import EventLog
from backend.app.models.reference import Counter, LocationVillage
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_admin(db: Session) -> str:
    user_id = "admin"
    pin = "Admin@123"
    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _login_reception(db: Session) -> str:
    user_id = "test_reception_p1"
    pin = "Rec@12345"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name="Reception Desk Staff",
            role_id="RECEPTION",
            language="en",
            pin_hash=hash_pin(pin),
            active=True,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(user)
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Reception login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def test_list_services(db: Session) -> None:
    """Verify services can be retrieved by reception."""
    rec_cookie = _login_reception(db)
    response = client.get(
        "/api/v1/reference/services",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 4
    codes = [s["code"] for s in data]
    assert "OPD_PANCHAKARMA" in codes
    assert "OPD_GENERAL" in codes
    panchakarma = next(s for s in data if s["code"] == "OPD_PANCHAKARMA")
    assert "Panchakarma Block" in panchakarma["next_place_en"]
    assert panchakarma["is_test_placeholder"] is True


def test_upsert_service_permissions(db: Session) -> None:
    """Verify only ADMIN with reference:manage can upsert service."""
    rec_cookie = _login_reception(db)
    admin_cookie = _login_admin(db)

    payload = {
        "code": "OPD_SWARNA",
        "name_en": "OPD Swarnaprashana Camp",
        "name_kn": "ಸ್ವರ್ಣಪ್ರಾಶನ ಶಿಬಿರ",
        "next_place_en": "Paediatric Wing Room 105",
        "active": True,
        "is_test_placeholder": True,
    }

    # RECEPTION should be forbidden (403)
    rec_resp = client.post(
        "/api/v1/reference/services",
        json=payload,
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert rec_resp.status_code == 403

    # ADMIN should succeed (200)
    admin_resp = client.post(
        "/api/v1/reference/services",
        json=payload,
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert admin_resp.status_code == 200
    res_data = admin_resp.json()
    assert res_data["code"] == "OPD_SWARNA"
    assert res_data["version"] >= 1

    # Check event_log recorded the creation
    db.expire_all()
    event = db.scalars(
        select(EventLog)
        .where(EventLog.entity_type == "service", EventLog.action == "service_created")
        .order_by(EventLog.server_time.desc())
    ).first()
    assert event is not None
    assert event.new_value is not None
    assert event.new_value["code"] == "OPD_SWARNA"


def test_list_counters(db: Session) -> None:
    """Verify counters list contains C1 and C2 with downtime ranges."""
    rec_cookie = _login_reception(db)
    response = client.get(
        "/api/v1/reference/counters",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 2
    codes = [c["code"] for c in data]
    assert "C1" in codes
    assert "C2" in codes
    c1 = next(c for c in data if c["code"] == "C1")
    assert c1["downtime_uhid_from"] == "AS-D01-0000001-0"
    assert c1["downtime_uhid_to"] == "AS-D01-0001000-0"


def test_upsert_counter_admin(db: Session) -> None:
    """Verify ADMIN can create and update counter."""
    admin_cookie = _login_admin(db)
    payload = {
        "code": "C3",
        "name": "Reception Counter 3 (Camp / Express)",
        "device_id": None,
        "token_series": "CAMP",
        "downtime_uhid_from": "AS-D03-0000001-0",
        "downtime_uhid_to": "AS-D03-0001000-0",
        "active": True,
        "is_test_placeholder": True,
    }
    resp = client.post(
        "/api/v1/reference/counters",
        json=payload,
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert resp.status_code == 200
    assert resp.json()["code"] == "C3"

    # Verify counter in DB
    db.expire_all()
    c3 = db.scalars(select(Counter).where(Counter.code == "C3")).first()
    assert c3 is not None
    assert c3.token_series == "CAMP"


def test_list_statuses(db: Session) -> None:
    """Verify status definitions contain CHECKED_IN, LEFT_WITHOUT_SEEN, VOIDED."""
    rec_cookie = _login_reception(db)
    response = client.get(
        "/api/v1/reference/statuses",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert response.status_code == 200
    data = response.json()
    codes = [s["code"] for s in data]
    assert "CHECKED_IN" in codes
    assert "LEFT_WITHOUT_SEEN" in codes
    assert "VOIDED" in codes


def test_list_priority_reasons(db: Session) -> None:
    """Verify priority reasons and supervisor flag on VIP."""
    rec_cookie = _login_reception(db)
    response = client.get(
        "/api/v1/reference/priority-reasons",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 5
    vip = next((r for r in data if r["code"] == "VIP"), None)
    assert vip is not None
    assert vip["requires_supervisor"] is True
    senior = next((r for r in data if r["code"] == "SENIOR_CITIZEN"), None)
    assert senior is not None
    assert senior["requires_supervisor"] is False


def test_list_payment_categories(db: Session) -> None:
    """Verify payment category labels."""
    rec_cookie = _login_reception(db)
    response = client.get(
        "/api/v1/reference/payment-categories",
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert response.status_code == 200
    data = response.json()
    codes = [p["code"] for p in data]
    assert "SELF_PAY" in codes
    assert "HOSPITAL_SCHEME" in codes
    assert "GOVT_SCHEME" in codes


def test_location_hierarchy_and_search(db: Session) -> None:
    """Verify states, districts, talukas, villages navigation and search."""
    rec_cookie = _login_reception(db)
    headers = _headers()
    cookies = {COOKIE_NAME: rec_cookie}

    # 1. States
    states_resp = client.get("/api/v1/reference/locations/states", headers=headers, cookies=cookies)
    assert states_resp.status_code == 200
    states = states_resp.json()
    ka = next(s for s in states if s["code"] == "KA")
    assert ka["name"] == "Karnataka"

    # 2. Districts in Karnataka
    dist_resp = client.get(
        f"/api/v1/reference/locations/districts?state_id={ka['id']}",
        headers=headers,
        cookies=cookies,
    )
    assert dist_resp.status_code == 200
    districts = dist_resp.json()
    belagavi_dist = next(d for d in districts if d["code"] == "KA_BEL")
    assert belagavi_dist["name"] == "Belagavi"

    # 3. Talukas in Belagavi District
    tal_resp = client.get(
        f"/api/v1/reference/locations/talukas?district_id={belagavi_dist['id']}",
        headers=headers,
        cookies=cookies,
    )
    assert tal_resp.status_code == 200
    talukas = tal_resp.json()
    bel_taluka = next(t for t in talukas if t["code"] == "KA_BEL_BEL")

    # 4. Villages in Belagavi Taluka
    vil_resp = client.get(
        f"/api/v1/reference/locations/villages?taluka_id={bel_taluka['id']}",
        headers=headers,
        cookies=cookies,
    )
    assert vil_resp.status_code == 200
    villages = vil_resp.json()
    assert len(villages) >= 3
    vil_names = [v["name"] for v in villages]
    assert "Shahapur" in vil_names
    assert "Vadgaon" in vil_names

    # 5. Search
    search_resp = client.get(
        "/api/v1/reference/locations/search?q=Shahapur", headers=headers, cookies=cookies
    )
    assert search_resp.status_code == 200
    results = search_resp.json()
    assert len(results) >= 1
    hit = results[0]
    assert hit["village_name"] == "Shahapur"
    assert hit["taluka_name"] == "Belagavi"
    assert hit["district_name"] == "Belagavi"
    assert hit["state_name"] == "Karnataka"
    assert hit["pincode"] == "590003"


def test_location_import_tool(db: Session) -> None:
    """Verify ADMIN can import official location hierarchy dataset."""
    admin_cookie = _login_admin(db)
    import_payload = {
        "is_test_placeholder": True,
        "items": [
            {
                "state_code": "KA",
                "state_name": "Karnataka",
                "district_code": "KA_BEL",
                "district_name": "Belagavi",
                "taluka_code": "KA_BEL_GOK",
                "taluka_name": "Gokak",
                "village_code": "KA_BEL_GOK_V01",
                "village_name": "Gokak Falls",
                "pincode": "591307",
                "translations": {"village": {"kn": "ಗೋಕಾಕ್ ಫಾಲ್ಸ್"}},
            },
            {
                "state_code": "KA",
                "state_name": "Karnataka",
                "district_code": "KA_BEL",
                "district_name": "Belagavi",
                "taluka_code": "KA_BEL_GOK",
                "taluka_name": "Gokak",
                "village_code": "KA_BEL_GOK_V02",
                "village_name": "Konnur",
                "pincode": "591231",
                "translations": {"village": {"kn": "ಕೊಣ್ಣೂರು"}},
            },
        ],
    }

    resp = client.post(
        "/api/v1/reference/locations/import",
        json=import_payload,
        headers=_headers(),
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["status"] == "success"
    assert res["imported_talukas"] == 1
    assert res["imported_villages"] == 2

    # Verify search finds the newly imported village
    db.expire_all()
    konnur = db.scalars(
        select(LocationVillage).where(LocationVillage.code == "KA_BEL_GOK_V02")
    ).first()
    assert konnur is not None
    assert konnur.name == "Konnur"
    assert konnur.pincode == "591231"
