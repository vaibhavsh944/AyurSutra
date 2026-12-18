"""Integration tests for Patient Google Auth + Phone Linking + Gmail History and High-Level Panchakarma Room Scheduling."""

from __future__ import annotations

import datetime
import os
import sys
import uuid

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app.core.security import hash_token
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.patient import Patient

client = TestClient(app)


def _staff_login(user_id: str, password: str) -> dict[str, str]:
    dev_id = "DEV-QA-TEST-01"
    dev_token = "qa_device_secret_token_2026"
    with SyncSessionLocal() as db:
        dev = db.get(Device, dev_id)
        if not dev:
            dev = Device(
                id=dev_id,
                name="QA Test Console",
                type="desktop",
                location="Panchakarma Desk",
                status="active",
                token_hash=hash_token(dev_token),
            )
            db.add(dev)
            db.commit()
    headers = {"X-Device-Id": dev_id, "X-Device-Token": dev_token}
    res = client.post(
        "/api/v1/auth/login",
        headers=headers,
        json={"user_id": user_id, "pin": password},
    )
    assert res.status_code == 200, res.text
    return headers


def test_google_auth_phone_linking_merge_and_gmail_history():
    suffix = str(uuid.uuid4().int)[-6:]
    phone = f"9876{suffix}"
    gmail_1 = f"patient.{suffix}@gmail.com"
    gmail_2 = f"patient2.{suffix}@gmail.com"

    # 1. Existing Phone + OTP patient registers first
    otp_req = client.post("/api/v1/patient-app/auth/otp-request", json={"mobile_phone": phone})
    assert otp_req.status_code == 200, otp_req.text
    otp_ver = client.post("/api/v1/patient-app/auth/otp-verify", json={"mobile_phone": phone, "otp": "123456"})
    assert otp_ver.status_code == 200, otp_ver.text
    phone_group_id = otp_ver.json()["family_group_id"]

    # 2. Google Sign-In on a new Gmail creates session with needs_phone=True
    g_res = client.post(
        "/api/v1/patient-app/auth/google-verify",
        json={"demo_email": gmail_1, "demo_name": "Aarav Test"},
    )
    assert g_res.status_code == 200, g_res.text
    g_data = g_res.json()
    assert g_data["needs_phone"] is True
    assert g_data["primary_email"] == gmail_1

    # Preregistration blocked until phone is linked
    blocked_pre = client.post(
        "/api/v1/patient-app/preregistrations",
        headers={"Authorization": f"Bearer {g_data['access_token']}"},
        json={
            "source_channel": "RELAY_WEB",
            "payload": {"full_name": "Aarav Test", "gender": "MALE", "age_years": 32},
            "consent_snapshot": {"general_treatment": True, "health_data_processing": True},
        },
    )
    assert blocked_pre.status_code == 422

    # 3. Link 10-digit mobile -> merges smoothly into existing phone account and preserves Gmail history
    link_res = client.post(
        "/api/v1/patient-app/auth/link-phone",
        headers={"Authorization": f"Bearer {g_data['access_token']}"},
        json={"mobile_phone": phone},
    )
    assert link_res.status_code == 200, link_res.text
    linked_data = link_res.json()
    assert linked_data["needs_phone"] is False
    assert linked_data["family_group_id"] == phone_group_id
    assert linked_data["primary_phone"] == phone
    assert linked_data["primary_email"] == gmail_1

    # 4. Link second Gmail on same session -> saves REPLACED + LINKED history
    link2 = client.post(
        "/api/v1/patient-app/me/link-email",
        headers={"Authorization": f"Bearer {linked_data['access_token']}"},
        json={"demo_email": gmail_2},
    )
    assert link2.status_code == 200, link2.text
    prof = link2.json()
    assert prof["primary_email"] == gmail_2
    emails_seen = {h["email"]: h["event_type"] for h in prof["email_history"]}
    assert gmail_2 in emails_seen
    assert emails_seen[gmail_2] == "LINKED"
    assert len(prof["email_history"]) >= 2

    # 5. Reference departments filtered strictly to PANCHAKARMA
    depts_res = client.get("/api/v1/patient-app/reference/departments")
    assert depts_res.status_code == 200
    depts = depts_res.json()
    assert all(d["code"] == "PANCHAKARMA" for d in depts)


def test_panchakarma_high_level_scheduling_and_room_creation():
    sup_headers = _staff_login("supervisor_01", "Test@123")

    # 1. Procedure master endpoint
    proc_res = client.get("/api/v1/scheduling/procedures", headers=sup_headers)
    assert proc_res.status_code == 200, proc_res.text
    procs = proc_res.json()
    assert any(p["code"] == "ABHYANGA" for p in procs)

    # 2. Supervisor creates configurable Panchakarma room with shared washroom & 25m cleaning buffer
    room_code = f"ROOM-TST-{uuid.uuid4().hex[:5].upper()}"
    uhid: str | None = None
    try:
        rm_res = client.post(
            "/api/v1/scheduling/rooms",
            headers=sup_headers,
            json={
                "code": room_code,
                "name": "Test Panchakarma Suite",
                "room_type": "PANCHAKARMA",
                "floor": "Ground Floor",
                "washroom_type": "SHARED",
                "shared_washroom_id": "WASH-TST-01",
                "cleaning_buffer_minutes": 25,
                "supported_procedures": ["ABHYANGA"],
            },
        )
        assert rm_res.status_code == 201, rm_res.text

        # 3. Direct Panchakarma booking in FIXED_TIME_SAME_THERAPIST mode
        u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
        uhid = f"AS-01-{u_val:06d}-3"
        with SyncSessionLocal() as db:
            pat = Patient(
                uhid=uhid,
                name_original="Panchakarma Room Test",
                name_latin="Panchakarma Room Test",
                phonetic_key="panchakarmatest",
                estimated_age_years=35,
                gender="FEMALE",
                created_by="qa",
                created_device="qa",
                updated_by="qa",
            )
            db.add(pat)
            db.commit()

        crs_res = client.post(
            "/api/v1/scheduling/courses/direct",
            headers=sup_headers,
            json={
                "patient_uhid": uhid,
                "procedure_code": "ABHYANGA",
                "total_sittings": 3,
                "frequency": "DAILY",
                "preferred_start_date": (datetime.date.today() + datetime.timedelta(days=2)).isoformat(),
                "scheduling_mode": "FIXED_TIME_SAME_THERAPIST",
            },
        )
        assert crs_res.status_code == 201, crs_res.text
        cid = crs_res.json()["course_id"]

        # 4. Verify proposal aligns all 3 sittings at same time & therapist
        prop_res = client.get(f"/api/v1/scheduling/courses/{cid}/proposal", headers=sup_headers)
        assert prop_res.status_code == 200, prop_res.text
        prop = prop_res.json()
        assert len(prop["sessions"]) == 3
        times = {s["start_time"] for s in prop["sessions"]}
        therapists = {s["therapist_id"] for s in prop["sessions"]}
        assert len(times) == 1
        assert len(therapists) == 1
    finally:
        from sqlalchemy import delete as sql_delete, select as sql_select
        from backend.app.models.scheduling import Course, Reservation, Resource, Session as SchedSession

        with SyncSessionLocal() as db:
            if uhid:
                c_ids = [c.id for c in db.scalars(sql_select(Course).where(Course.patient_uhid == uhid)).all()]
                if c_ids:
                    s_ids = [s.id for s in db.scalars(sql_select(SchedSession).where(SchedSession.course_id.in_(c_ids))).all()]
                    if s_ids:
                        db.execute(sql_delete(Reservation).where(Reservation.session_id.in_(s_ids)))
                        db.execute(sql_delete(SchedSession).where(SchedSession.id.in_(s_ids)))
                    db.execute(sql_delete(Course).where(Course.id.in_(c_ids)))
                db.execute(sql_delete(Patient).where(Patient.uhid == uhid))
            db.execute(sql_delete(Resource).where(Resource.code == room_code))
            db.commit()
