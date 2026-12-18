"""End-to-end tests for Dual-Path 6-Room Panchakarma Scheduling (~50 patients/day),
Break/Closing/Cleaning controls, Long-Bath Overrun Cascade, and Progress Notifications.
"""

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
from backend.app.models.clinical import Consultation, DiagnosisEntry, PatientAllergyStatus
from backend.app.models.device import Device
from backend.app.models.patient import Patient
from backend.app.models.patient_app import (
    PatientFamilyAccount,
    PatientFamilyMember,
    PatientNotification,
)
from backend.app.models.scheduling import Course, Reservation, Session as SchedSession
from backend.app.models.visit import Visit
from backend.app.services.id_service import generate_uhid, generate_visit_id
from backend.app.services.scheduler_service import reserve_direct_panchakarma_slot
from sqlalchemy import delete, select

client = TestClient(app)


def _staff_login(user_id: str, password: str = "Test@123") -> tuple[TestClient, dict[str, str]]:
    dev_id = "DEV-QA-PK6-01"
    dev_token = "qa_pk6_device_token_2026"
    with SyncSessionLocal() as db:
        dev = db.get(Device, dev_id)
        if not dev:
            db.add(
                Device(
                    id=dev_id,
                    name="QA PK6 Console",
                    type="desktop",
                    location="Panchakarma Desk",
                    status="active",
                    token_hash=hash_token(dev_token),
                )
            )
            db.commit()
    tc = TestClient(app)
    headers = {"X-Device-Id": dev_id, "X-Device-Token": dev_token}
    res = tc.post("/api/v1/auth/login", headers=headers, json={"user_id": user_id, "pin": password})
    assert res.status_code == 200, res.text
    return tc, headers


def _cleanup_uhids(uhids: list[str]) -> None:
    if not uhids:
        return
    from backend.app.models.depth_scheduling import StaffNotification
    from backend.app.models.scheduling import PatientAvailability

    with SyncSessionLocal() as db:
        course_ids = [
            c.id
            for c in db.scalars(select(Course).where(Course.patient_uhid.in_(uhids))).all()
        ]
        if course_ids:
            ses_ids = [
                s.id
                for s in db.scalars(select(SchedSession).where(SchedSession.course_id.in_(course_ids))).all()
            ]
            if ses_ids:
                db.execute(delete(Reservation).where(Reservation.session_id.in_(ses_ids)))
                db.execute(delete(PatientNotification).where(PatientNotification.session_id.in_(ses_ids)))
                db.execute(delete(StaffNotification).where(StaffNotification.session_id.in_(ses_ids)))
                db.execute(delete(SchedSession).where(SchedSession.id.in_(ses_ids)))
            db.execute(delete(StaffNotification).where(StaffNotification.course_id.in_(course_ids)))
            db.execute(delete(Course).where(Course.id.in_(course_ids)))
        db.execute(delete(StaffNotification).where(StaffNotification.patient_uhid.in_(uhids)))
        db.execute(delete(PatientNotification).where(PatientNotification.uhid.in_(uhids)))
        db.execute(delete(PatientAvailability).where(PatientAvailability.patient_uhid.in_(uhids)))
        db.commit()


def test_supervisor_timings_6rooms_and_50_patients_capacity():
    sup_client, sup_headers = _staff_login("supervisor_01")

    # 1. Verify exactly 6 active Panchakarma rooms with 10m fixed cleaning
    rm_res = sup_client.get("/api/v1/scheduling/rooms", headers=sup_headers)
    assert rm_res.status_code == 200, rm_res.text
    rooms = rm_res.json()
    assert len(rooms) == 6, f"Expected 6 rooms, found {len(rooms)}: {[r['code'] for r in rooms]}"
    assert all(r["cleaning_buffer_minutes"] == 10 for r in rooms)

    # 2. Verify Supervisor can configure open, break, closing, base 30m & 10m cleaning
    put_res = sup_client.put(
        "/api/v1/scheduling/hospital-timings",
        headers=sup_headers,
        json={
            "open_time": "08:00",
            "break_start": "13:00",
            "break_end": "14:00",
            "close_time": "18:00",
            "default_duration_minutes": 30,
            "default_bath_minutes": 10,
        },
    )
    assert put_res.status_code == 200, put_res.text
    cfg = put_res.json()
    assert cfg["fixed_cleaning_minutes"] == 10
    assert cfg["default_duration_minutes"] == 30

    # 3. Book 50 patients on a clean future date across the 6 rooms (zero overlaps, zero break/closing violations)
    target_date = datetime.date.today() + datetime.timedelta(days=25)
    test_uhids: list[str] = []
    try:
        with SyncSessionLocal() as db:
            for i in range(50):
                u = generate_uhid(db)
                test_uhids.append(u)
                db.add(
                    Patient(
                        uhid=u,
                        name_original=f"CapTest P{i+1}",
                        name_latin=f"CapTest P{i+1}",
                        phonetic_key=f"captest{i+1}",
                        estimated_age_years=32,
                        gender="FEMALE" if i % 2 == 0 else "MALE",
                        created_by="qa",
                        created_device="qa",
                        updated_by="qa",
                    )
                )
            db.commit()

            # Pack using slot finder across the 6 rooms (each sitting = 30m therapy + 10m bath + 10m clean = 50m)
            from backend.app.services.scheduler_service import find_earliest_feasible_slot

            scheduled_rows: list[tuple[datetime.time, datetime.time]] = []
            for idx, uhid in enumerate(test_uhids):
                # Alternate between ABHYANGA (30+10+10=50m) and NASYA (30+0+10=40m) as realistic hospital mix
                p_code = "ABHYANGA" if idx % 3 != 0 else "NASYA"
                slot = find_earliest_feasible_slot(
                    db=db,
                    patient_uhid=uhid,
                    procedure_code=p_code,
                    start_date=target_date,
                    max_days_horizon=1,
                )
                assert slot is not None, f"Failed to fit patient #{idx + 1} on single day across 6 rooms!"
                s_date, s_start, s_end, _rid, _tid, _eq = slot
                assert s_date == target_date
                # Reserve directly
                reserve_direct_panchakarma_slot(
                    db=db,
                    patient_uhid=uhid,
                    procedure_code=p_code,
                    session_date=s_date,
                    start_time=s_start,
                    sittings_count=1,
                    booking_source="DIRECT_PATIENT",
                    user_id="qa_cap",
                    device_id="qa_cap",
                )
                scheduled_rows.append((s_start, s_end))

            assert len(scheduled_rows) == 50
            for st, et in scheduled_rows:
                assert st >= datetime.time(8, 0)
                assert et <= datetime.time(18, 0)
                # Ensure no session crosses break window 13:00-14:00
                assert not (st < datetime.time(14, 0) and et > datetime.time(13, 0))
    finally:
        _cleanup_uhids(test_uhids)


def test_patient_direct_booking_and_manual_duration_override():
    sup_client, sup_headers = _staff_login("supervisor_01")
    pat_client = TestClient(app)
    suffix = str(uuid.uuid4().int)[-6:]
    phone = f"9765{suffix}"
    uhid_to_clean: list[str] = []

    try:
        # 1. Patient logs in via Phone OTP & creates a profile (no UHID yet)
        pat_client.post("/api/v1/patient-app/auth/otp-request", json={"mobile_phone": phone})
        ver = pat_client.post("/api/v1/patient-app/auth/otp-verify", json={"mobile_phone": phone, "otp": "123456"})
        assert ver.status_code == 200, ver.text
        pat_headers = {"Authorization": f"Bearer {ver.json()['access_token']}"}

        mem_res = pat_client.post(
            "/api/v1/patient-app/family/members",
            headers=pat_headers,
            json={"full_name": "Meera Direct", "relationship": "SELF", "gender": "FEMALE", "age_years": 34},
        )
        assert mem_res.status_code in (200, 201), mem_res.text
        member_id = mem_res.json()["id"]

        # 2. Check procedures list & verify VAMANA rejects direct booking while ABHYANGA allows it
        procs_res = pat_client.get("/api/v1/patient-app/panchakarma/procedures", headers=pat_headers)
        assert procs_res.status_code == 200
        procs_map = {p["code"]: p for p in procs_res.json()["procedures"]}
        assert procs_map["ABHYANGA"]["allow_direct_booking"] is True
        assert procs_map["VAMANA"]["allow_direct_booking"] is False

        target_date = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
        vam_fail = pat_client.post(
            "/api/v1/patient-app/panchakarma/direct-book",
            headers=pat_headers,
            json={
                "family_member_id": member_id,
                "procedure_code": "VAMANA",
                "session_date": target_date,
                "start_time": "09:00",
                "sittings_count": 1,
            },
        )
        assert vam_fail.status_code == 422

        # 3. Query real open slots & verify NO break window (13:00-14:00) overlap
        slots_res = pat_client.get(
            f"/api/v1/patient-app/panchakarma/slots?procedure_code=ABHYANGA&target_date={target_date}&family_member_id={member_id}",
            headers=pat_headers,
        )
        assert slots_res.status_code == 200, slots_res.text
        slots = slots_res.json()["slots"]
        assert len(slots) > 0
        for sl in slots:
            assert not (sl["start_time"] < "14:00" and sl["room_block_end_time"] > "13:00"), f"Break leaked into slot {sl}"

        # 4. Book a direct morning slot -> auto-creates Patient UHID + Scheduled Course + Notification
        book_res = pat_client.post(
            "/api/v1/patient-app/panchakarma/direct-book",
            headers=pat_headers,
            json={
                "family_member_id": member_id,
                "procedure_code": "ABHYANGA",
                "session_date": target_date,
                "start_time": "09:00",
                "sittings_count": 1,
            },
        )
        assert book_res.status_code == 200, book_res.text
        booked = book_res.json()
        assert booked["booking_source"] == "DIRECT_PATIENT"
        assert booked["booked_count"] == 1
        ses_id = booked["sessions"][0]["id"]
        cid = booked["course_id"]

        with SyncSessionLocal() as db:
            crs = db.scalars(select(Course).where(Course.course_id == cid)).first()
            assert crs is not None
            uhid_to_clean.append(crs.patient_uhid)

        # 5. Duplicate booking same time for same patient yields 409 Conflict
        dup_res = pat_client.post(
            "/api/v1/patient-app/panchakarma/direct-book",
            headers=pat_headers,
            json={
                "family_member_id": member_id,
                "procedure_code": "KATI_BASTI",
                "session_date": target_date,
                "start_time": "09:00",
                "sittings_count": 1,
            },
        )
        assert dup_res.status_code == 409

        # 6. Supervisor manually changes course duration from 30m base to 45m -> updates session end_time & reservations
        dur_res = sup_client.put(
            f"/api/v1/scheduling/courses/{cid}/duration",
            headers=sup_headers,
            json={"custom_duration_minutes": 45},
        )
        assert dur_res.status_code == 200, dur_res.text

        ses_patch = sup_client.patch(
            f"/api/v1/scheduling/sessions/{ses_id}/duration",
            headers=sup_headers,
            json={"planned_duration_minutes": 25},
        )
        assert ses_patch.status_code == 200, ses_patch.text
        assert ses_patch.json()["planned_duration_minutes"] == 25
        assert ses_patch.json()["end_time"] == "09:25"
    finally:
        _cleanup_uhids(uhid_to_clean)


def test_doctor_live_availability_bath_overrun_and_progress_notifications():
    doc_client, doc_headers = _staff_login("doctor_01")
    ther_client, ther_headers = _staff_login("therapist_01")
    uhids_to_clean: list[str] = []

    try:
        # 1. Doctor checks live 6-room availability endpoint
        target_date = datetime.date.today()
        avail_res = doc_client.get(
            f"/api/v1/clinical/panchakarma/availability?procedure_code=ABHYANGA&target_date={target_date.isoformat()}",
            headers=doc_headers,
        )
        assert avail_res.status_code == 200, avail_res.text
        avail_data = avail_res.json()
        assert avail_data["summary"]["total_rooms"] == 6
        assert avail_data["hospital_timings"]["fixed_cleaning_minutes"] == 10

        # 2. Schedule Patient A (09:00-09:30, bath+clean -> 09:50) & Patient B (09:50-10:20) in PK-01 with THER-01 & THER-02
        with SyncSessionLocal() as db:
            u1, u2 = generate_uhid(db), generate_uhid(db)
            uhids_to_clean.extend([u1, u2])
            for u, nm, g in [(u1, "LongBath PatA", "MALE"), (u2, "NextPat PatB", "FEMALE")]:
                db.add(
                    Patient(
                        uhid=u, name_original=nm, name_latin=nm, phonetic_key=nm.lower(),
                        estimated_age_years=40, gender=g, created_by="qa", created_device="qa", updated_by="qa",
                    )
                )
            db.commit()

            pk1 = db.execute(select(Course)).scalars().all()
            from backend.app.models.scheduling import Resource
            room1 = db.scalars(select(Resource).where(Resource.code == "ROOM-PANCH-01")).first()
            th1 = db.scalars(select(Resource).where(Resource.code == "THER-01")).first()
            th2 = db.scalars(select(Resource).where(Resource.code == "THER-02")).first()

            test_d = datetime.date.today() + datetime.timedelta(days=10)
            b1 = reserve_direct_panchakarma_slot(
                db=db, patient_uhid=u1, procedure_code="ABHYANGA", session_date=test_d,
                start_time=datetime.time(9, 0), sittings_count=1,
                preferred_room_id=room1.id, preferred_therapist_id=th1.id,
                user_id="qa", device_id="qa",
            )
            b2 = reserve_direct_panchakarma_slot(
                db=db, patient_uhid=u2, procedure_code="ABHYANGA", session_date=test_d,
                start_time=datetime.time(9, 50), sittings_count=1,
                preferred_room_id=room1.id, preferred_therapist_id=th2.id,
                user_id="qa", device_id="qa",
            )
            ses1_id = b1["sessions"][0]["id"]
            ses2_id = b2["sessions"][0]["id"]

        # 3. Therapist runs Direct Arrival Precheck (with baseline vitals & consent) -> START -> WASHROOM_IN
        pre_res = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/precheck",
            headers=ther_headers,
            json={
                "identity_confirmed": True,
                "last_meal_time": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).isoformat(),
                "last_meal_type": "LIGHT",
                "arrival_bp_sys": 122,
                "arrival_bp_dia": 82,
                "arrival_pulse": 74,
                "arrival_temp_c": 36.8,
                "auto_confirm_consent": True,
            },
        )
        assert pre_res.status_code == 200, pre_res.text
        assert pre_res.json()["passed"] is True

        for ev in ("ARRIVED", "START", "WASHROOM_IN"):
            tap_r = ther_client.post(
                f"/api/v1/floor/sessions/{ses1_id}/tap",
                headers=ther_headers,
                json={"session_id": ses1_id, "event_type": ev},
            )
            assert tap_r.status_code == 200, tap_r.text

        # 4. Patient A takes long in bath! Therapist extends bath +15m -> protects 10m cleaning & resolves colliding Patient B!
        ext_res = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/extend-bath",
            headers=ther_headers,
            json={"extra_minutes": 15, "reason": "Patient resting in warm bath"},
        )
        assert ext_res.status_code == 200, ext_res.text
        ext_data = ext_res.json()
        assert ext_data["bath_extended_minutes"] == 15
        assert ext_data["cleaning_preserved_minutes"] == 10
        assert len(ext_data["affected_downstream"]) == 1
        assert ext_data["affected_downstream"][0]["action"] in ("TRANSFERRED_ROOM", "SHIFTED_TIME")

        # 5. Complete Sitting #1 & record Progress + Patient "Next Step" Notification
        for ev in ("WASHROOM_OUT", "CLEANING_DONE", "ROOM_READY"):
            tr = ther_client.post(
                f"/api/v1/floor/sessions/{ses1_id}/tap",
                headers=ther_headers,
                json={"session_id": ses1_id, "event_type": ev},
            )
            assert tr.status_code == 200, tr.text

        prog_res = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/progress",
            headers=ther_headers,
            json={
                "progress_rating": "ON_TRACK",
                "therapist_progress_notes": "Tolerated Bala Ashwagandha oil well.",
                "patient_next_step": "Drink warm cumin water and rest 45 mins.",
                "actual_bath_minutes": 25,
            },
        )
        assert prog_res.status_code == 200, prog_res.text

        # 6. Verify Patient Notifications were persisted for both Patient A (completed + next step) & Patient B (room/time update)
        with SyncSessionLocal() as db:
            notifs_a = db.scalars(select(PatientNotification).where(PatientNotification.uhid == u1)).all()
            notifs_b = db.scalars(select(PatientNotification).where(PatientNotification.uhid == u2)).all()
            assert any(n.kind in ("NEXT_STEP", "SESSION_COMPLETED") for n in notifs_a)
            assert any(n.kind == "SCHEDULE_DELAYED" for n in notifs_b)
    finally:
        _cleanup_uhids(uhids_to_clean)
