"""End-to-end tests for Bidirectional Patient Availability Sync, Strict Sunday-Only / Blocked Dates Enforcement,
Supervisor Sittings Decision & Booked Conflict Realignment, and Automatic Floor Turnover Notifications + Queue-Next.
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
from backend.app.models.depth_scheduling import (
    DoctorAlert,
    PatientInformTask,
    ScheduleChangeSet,
    ScheduleChangeSetItem,
    SessionSegment,
    StaffNotification,
)
from backend.app.models.device import Device
from backend.app.models.floor import Precheck, ProcedureConsent, SessionEvent
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.patient_app import PatientFamilyMember, PatientNotification
from backend.app.models.scheduling import (
    Course,
    PatientAvailability,
    Reservation,
    Resource,
    ScheduleAgreement,
    Session as SchedSession,
)
from backend.app.services.id_service import generate_uhid
from backend.app.services.scheduler_service import reserve_direct_panchakarma_slot, today_ist
from sqlalchemy import delete, select


def _staff_login(user_id: str, password: str = "Test@123") -> tuple[TestClient, dict[str, str]]:
    dev_id = "DEV-QA-SYNC-01"
    dev_token = "qa_sync_device_token_2026"
    with SyncSessionLocal() as db:
        dev = db.get(Device, dev_id)
        if not dev:
            db.add(
                Device(
                    id=dev_id,
                    name="QA Sync Console",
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


def _create_patient_account_with_uhid(full_name: str, gender: str = "FEMALE") -> tuple[TestClient, dict[str, str], str]:
    pat_client = TestClient(app)
    suffix = str(uuid.uuid4().int)[-6:]
    phone = f"9766{suffix}"
    pat_client.post("/api/v1/patient-app/auth/otp-request", json={"mobile_phone": phone})
    ver = pat_client.post("/api/v1/patient-app/auth/otp-verify", json={"mobile_phone": phone, "otp": "123456"})
    assert ver.status_code == 200, ver.text
    pat_headers = {"Authorization": f"Bearer {ver.json()['access_token']}"}

    mem_res = pat_client.post(
        "/api/v1/patient-app/family/members",
        headers=pat_headers,
        json={"full_name": full_name, "relationship": "SELF", "gender": gender, "age_years": 36},
    )
    assert mem_res.status_code in (200, 201), mem_res.text
    mem_id = uuid.UUID(mem_res.json()["id"])

    with SyncSessionLocal() as db:
        uhid = generate_uhid(db)
        pat = Patient(
            uhid=uhid,
            name_original=full_name,
            name_latin=full_name,
            phonetic_key=full_name.lower(),
            estimated_age_years=36,
            gender=gender,
            created_by="qa_sync",
            created_device="qa_sync",
            updated_by="qa_sync",
        )
        db.add(pat)
        mem = db.get(PatientFamilyMember, mem_id)
        assert mem is not None
        mem.linked_uhid = uhid
        db.commit()

    return pat_client, pat_headers, uhid


def _cleanup_uhids(uhids: list[str]) -> None:
    if not uhids:
        return
    with SyncSessionLocal() as db:
        courses = db.scalars(select(Course).where(Course.patient_uhid.in_(uhids))).all()
        course_ids = [c.id for c in courses]
        if course_ids:
            ses_ids = [
                s.id for s in db.scalars(select(SchedSession).where(SchedSession.course_id.in_(course_ids))).all()
            ]
            if ses_ids:
                db.execute(delete(PatientInformTask).where(PatientInformTask.session_id.in_(ses_ids)))
                db.execute(delete(SessionSegment).where(SessionSegment.session_id.in_(ses_ids)))
                db.execute(delete(Precheck).where(Precheck.session_id.in_(ses_ids)))
                db.execute(delete(ScheduleChangeSetItem).where(ScheduleChangeSetItem.session_id.in_(ses_ids)))
                db.execute(delete(SessionEvent).where(SessionEvent.session_id.in_(ses_ids)))
                db.execute(delete(Reservation).where(Reservation.session_id.in_(ses_ids)))
                db.execute(delete(PatientNotification).where(PatientNotification.session_id.in_(ses_ids)))
                db.execute(delete(StaffNotification).where(StaffNotification.session_id.in_(ses_ids)))
                db.execute(delete(SchedSession).where(SchedSession.id.in_(ses_ids)))
            db.execute(delete(ScheduleAgreement).where(ScheduleAgreement.course_id.in_(course_ids)))
            db.execute(delete(DoctorAlert).where(DoctorAlert.course_id.in_(course_ids)))
            db.execute(delete(StaffNotification).where(StaffNotification.course_id.in_(course_ids)))
            db.execute(delete(Course).where(Course.id.in_(course_ids)))
        db.execute(delete(ProcedureConsent).where(ProcedureConsent.patient_uhid.in_(uhids)))
        db.execute(delete(PatientInformTask).where(PatientInformTask.patient_uhid.in_(uhids)))
        db.execute(delete(PatientContact).where(PatientContact.patient_uhid.in_(uhids)))
        db.execute(delete(StaffNotification).where(StaffNotification.patient_uhid.in_(uhids)))
        db.execute(delete(PatientNotification).where(PatientNotification.uhid.in_(uhids)))
        db.execute(delete(PatientAvailability).where(PatientAvailability.patient_uhid.in_(uhids)))
        mems = db.scalars(select(PatientFamilyMember).where(PatientFamilyMember.linked_uhid.in_(uhids))).all()
        acct_ids = [m.family_group_id for m in mems]
        for m in mems:
            m.linked_uhid = None
        db.flush()
        if mems:
            db.execute(delete(PatientFamilyMember).where(PatientFamilyMember.id.in_([m.id for m in mems])))
        if acct_ids:
            from backend.app.models.patient_app import PatientFamilyAccount
            db.execute(delete(PatientFamilyAccount).where(PatientFamilyAccount.id.in_(acct_ids)))
        db.execute(delete(Patient).where(Patient.uhid.in_(uhids)))
        db.commit()


def test_sunday_only_availability_sync_and_horizon():
    sup_client, sup_headers = _staff_login("supervisor_01")
    uhids: list[str] = []

    try:
        pat_client, pat_headers, uhid = _create_patient_account_with_uhid("Sunday Sync Patient", gender="FEMALE")
        uhids.append(uhid)

        today_d = today_ist()
        cid = f"CRS-SYNC-{uuid.uuid4().hex[:6].upper()}"
        with SyncSessionLocal() as db:
            db.add(
                Course(
                    course_id=cid,
                    patient_uhid=uhid,
                    procedure_code="KATI_BASTI",
                    total_sittings=7,
                    doctor_ordered_sittings=7,
                    status="PROPOSED",
                    doctor_id="doctor_01",
                    priority="ROUTINE",
                    frequency="DAILY",
                    preferred_start_date=today_d + datetime.timedelta(days=1),
                    preferred_window="MORNING",
                    booking_source="DOCTOR_ORDER",
                    created_by="doctor_01",
                    created_device="qa_sync",
                    updated_by="doctor_01",
                )
            )
            db.commit()

        # 1. Generate proposal BEFORE availability is set (reproduces stale weekday cache from screenshot 2!)
        pre_prop = sup_client.get(f"/api/v1/scheduling/courses/{cid}/proposal", headers=sup_headers)
        assert pre_prop.status_code == 200, pre_prop.text
        assert pre_prop.json()["scheduled_count"] == 7

        # 2. Patient sets SUN-only 08:00-10:30 AND blocks the very first upcoming Sunday
        days_to_sun = (6 - today_d.weekday()) % 7 or 7
        first_sun = today_d + datetime.timedelta(days=days_to_sun)
        avail_res = pat_client.put(
            "/api/v1/patient-app/panchakarma/availability",
            headers=pat_headers,
            json={
                "patient_uhid": uhid,
                "available_days": ["SUN"],
                "preferred_start_time": "08:00",
                "preferred_end_time": "10:30",
                "blocked_dates": [first_sun.isoformat()],
                "notes": "Sundays morning only",
            },
        )
        assert avail_res.status_code == 200, avail_res.text
        avail_body = avail_res.json()
        assert cid in avail_body["regenerated_courses"]
        assert avail_body["conflicting_scheduled_count"] == 0

        # 3. Verify Supervisor receives automatic StaffNotification & Patient gets confirmation
        sup_notifs = sup_client.get("/api/v1/scheduling/notifications?role=SUPERVISOR", headers=sup_headers)
        assert sup_notifs.status_code == 200, sup_notifs.text
        n_rows = sup_notifs.json()["notifications"]
        assert any(
            n["kind"] == "PATIENT_AVAILABILITY_CHANGED" and n.get("patient_uhid") == uhid
            for n in n_rows
        )

        # 4. Supervisor views proposal WITHOUT force_regenerate -> NO stale weekday sittings; strictly 7 non-blocked Sundays!
        post_prop = sup_client.get(f"/api/v1/scheduling/courses/{cid}/proposal", headers=sup_headers)
        assert post_prop.status_code == 200, post_prop.text
        pdata = post_prop.json()
        assert pdata["scheduled_count"] == 7, pdata
        assert pdata["partial_scheduled"] is False
        for s in pdata["sessions"]:
            sd = datetime.date.fromisoformat(s["session_date"])
            assert sd.weekday() == 6, f"Non-Sunday slipped into proposal: {s}"
            assert s["weekday"] == "SUN"
            assert sd != first_sun, f"Blocked Sunday {first_sun} was proposed!"
            assert s["matches_patient_availability"] is True
            assert s["start_time"] >= "08:00"
            eh, em = [int(x) for x in s["end_time"].split(":")]
            stay_end_mins = eh * 60 + em + int(s.get("planned_bath_minutes") or 0)
            assert stay_end_mins <= 10 * 60 + 30, f"Therapy+bath exceeded 10:30 window: {s}"

        # 5. Brand-new family member with NO prior linked UHID can save availability directly & get Direct Booking pref hints
        fresh_client = TestClient(app)
        fresh_phone = f"9768{str(uuid.uuid4().int)[-6:]}"
        fresh_client.post("/api/v1/patient-app/auth/otp-request", json={"mobile_phone": fresh_phone})
        fver = fresh_client.post("/api/v1/patient-app/auth/otp-verify", json={"mobile_phone": fresh_phone, "otp": "123456"})
        assert fver.status_code == 200
        f_headers = {"Authorization": f"Bearer {fver.json()['access_token']}"}
        fmem = fresh_client.post(
            "/api/v1/patient-app/family/members",
            headers=f_headers,
            json={"full_name": "Fresh ZeroUHID Pat", "relationship": "SELF", "gender": "FEMALE", "age_years": 31},
        )
        assert fmem.status_code in (200, 201)
        fmem_id = fmem.json()["id"]
        assert fmem.json().get("linked_uhid") is None

        favail = fresh_client.put(
            "/api/v1/patient-app/panchakarma/availability",
            headers=f_headers,
            json={
                "available_days": ["SUN"],
                "preferred_start_time": "08:00",
                "preferred_end_time": "10:30",
                "blocked_dates": [],
            },
        )
        assert favail.status_code == 200, favail.text
        fresh_uhid = favail.json()["patient_uhid"]
        uhids.append(fresh_uhid)

        fslots = fresh_client.get(
            f"/api/v1/patient-app/panchakarma/slots?procedure_code=ABHYANGA&target_date={first_sun.isoformat()}&family_member_id={fmem_id}",
            headers=f_headers,
        )
        assert fslots.status_code == 200, fslots.text
        fsdata = fslots.json()
        assert fsdata["patient_availability"]["available_days"] == ["SUN"]
        assert len(fsdata["next_matching_dates"]) > 0
        assert fsdata["date_matches_patient_availability"] is True

        # 6. Narrow time window too tight for therapy+bath (08:00..08:20) -> honest partial 0/7, NO fallback outside window!
        tight_res = pat_client.put(
            "/api/v1/patient-app/panchakarma/availability",
            headers=pat_headers,
            json={
                "patient_uhid": uhid,
                "available_days": ["SUN"],
                "preferred_start_time": "08:00",
                "preferred_end_time": "08:20",
                "blocked_dates": [],
            },
        )
        assert tight_res.status_code == 200, tight_res.text
        tight_prop = sup_client.get(f"/api/v1/scheduling/courses/{cid}/proposal", headers=sup_headers)
        assert tight_prop.status_code == 200, tight_prop.text
        assert tight_prop.json()["scheduled_count"] == 0
        assert tight_prop.json()["partial_scheduled"] is True
    finally:
        _cleanup_uhids(uhids)


def test_supervisor_plan_decision_and_booked_conflict_realignment():
    sup_client, sup_headers = _staff_login("supervisor_01")
    uhids: list[str] = []

    try:
        pat_client, pat_headers, uhid = _create_patient_account_with_uhid("Plan Realign Patient", gender="MALE")
        uhids.append(uhid)

        today_d = today_ist()
        cid = f"CRS-PLAN-{uuid.uuid4().hex[:6].upper()}"
        with SyncSessionLocal() as db:
            db.add(
                Course(
                    course_id=cid,
                    patient_uhid=uhid,
                    procedure_code="ABHYANGA",
                    total_sittings=7,
                    doctor_ordered_sittings=7,
                    status="PROPOSED",
                    doctor_id="doctor_01",
                    priority="ROUTINE",
                    frequency="DAILY",
                    preferred_start_date=today_d + datetime.timedelta(days=2),
                    preferred_window="MORNING",
                    booking_source="DOCTOR_ORDER",
                    created_by="doctor_01",
                    created_device="qa_sync",
                    updated_by="doctor_01",
                )
            )
            db.commit()

        # 1. Patient sets MON/WED/FRI 09:00-12:00
        r_av1 = pat_client.put(
            "/api/v1/patient-app/panchakarma/availability",
            headers=pat_headers,
            json={
                "patient_uhid": uhid,
                "available_days": ["MON", "WED", "FRI"],
                "preferred_start_time": "09:00",
                "preferred_end_time": "12:00",
                "blocked_dates": [],
            },
        )
        assert r_av1.status_code == 200, r_av1.text

        # 2. Supervisor decides 4 sittings on AVAILABLE_DAYS cadence based on patient availability
        plan_res = sup_client.put(
            f"/api/v1/scheduling/courses/{cid}/plan-config",
            headers=sup_headers,
            json={
                "total_sittings": 4,
                "frequency": "AVAILABLE_DAYS",
                "preferred_window": "PATIENT_PREF",
                "custom_duration_minutes": 30,
                "supervisor_notes": "Adjusted to 4 sittings matching MWF morning slot",
            },
        )
        assert plan_res.status_code == 200, plan_res.text
        plan_data = plan_res.json()
        assert plan_data["total_sittings"] == 4
        assert plan_data["doctor_ordered_sittings"] == 7
        assert plan_data["scheduled_count"] == 4
        for s in plan_data["sessions"]:
            assert s["weekday"] in ("MON", "WED", "FRI")
            assert s["matches_patient_availability"] is True

        # Verify DoctorAlert was recorded for sittings change
        with SyncSessionLocal() as db:
            crs_obj = db.scalars(select(Course).where(Course.course_id == cid)).first()
            alert = db.scalars(
                select(DoctorAlert).where(
                    DoctorAlert.course_id == crs_obj.id,
                    DoctorAlert.alert_type == "PLAN_MODIFIED_BY_SUPERVISOR",
                )
            ).first()
            assert alert is not None

        # 3. Supervisor accepts & reserves those 4 sittings as SCHEDULED
        acc_res = sup_client.post(
            f"/api/v1/scheduling/courses/{cid}/accept",
            headers=sup_headers,
            json={"patient_agreed": True, "agreed_by_name": "Plan Realign Patient"},
        )
        assert acc_res.status_code == 200, acc_res.text
        assert acc_res.json()["status"] in ("SUCCESS", "SCHEDULED")

        # 4. Patient changes availability AFTER booking to SAT/SUN 08:00-11:30
        r_av2 = pat_client.put(
            "/api/v1/patient-app/panchakarma/availability",
            headers=pat_headers,
            json={
                "patient_uhid": uhid,
                "available_days": ["SAT", "SUN"],
                "preferred_start_time": "08:00",
                "preferred_end_time": "11:30",
                "blocked_dates": [],
            },
        )
        assert r_av2.status_code == 200, r_av2.text
        assert r_av2.json()["conflicting_scheduled_count"] == 4

        # Verify Patient Portal reflects the 4 conflicts immediately & Supervisor has AVAILABILITY_CONFLICT alert
        pat_sched = pat_client.get("/api/v1/patient-app/panchakarma/schedule", headers=pat_headers)
        assert pat_sched.status_code == 200, pat_sched.text
        assert pat_sched.json()["availability_conflicts_count"] == 4

        sup_notifs = sup_client.get("/api/v1/scheduling/notifications?role=SUPERVISOR", headers=sup_headers)
        assert any(
            n["kind"] == "AVAILABILITY_CONFLICT"
            and n["action_type"] == "REALIGN_CONFLICTS"
            and n.get("patient_uhid") == uhid
            for n in sup_notifs.json()["notifications"]
        )

        # 5. Supervisor triggers 1-click realignment -> moves all 4 booked sittings strictly onto SAT/SUN
        real_res = sup_client.post(f"/api/v1/scheduling/courses/{cid}/realign-availability", headers=sup_headers)
        assert real_res.status_code == 200, real_res.text
        rdata = real_res.json()
        assert rdata["moved_count"] == 4
        assert rdata["unmoved_sittings"] == []

        with SyncSessionLocal() as db:
            crs = db.scalars(select(Course).where(Course.course_id == cid)).first()
            assert crs.availability_sync_status == "SYNCED"
            moved_rows = db.scalars(
                select(SchedSession).where(SchedSession.course_id == crs.id, SchedSession.voided_at.is_(None))
            ).all()
            assert len(moved_rows) == 4
            for s in moved_rows:
                assert s.session_date.weekday() in (5, 6), f"Realigned sitting not SAT/SUN: {s.session_date}"
                assert s.is_changed is True
    finally:
        _cleanup_uhids(uhids)


def test_automatic_treatment_and_cleaning_notifications_and_queue_next():
    sup_client, sup_headers = _staff_login("supervisor_01")
    ther_client, ther_headers = _staff_login("therapist_01")
    uhids: list[str] = []

    try:
        today_d = today_ist()

        with SyncSessionLocal() as db:
            u1, u2 = generate_uhid(db), generate_uhid(db)
            uhids.extend([u1, u2])
            for u, nm, g in [(u1, "Turnover ActiveP1", "MALE"), (u2, "Turnover NextP2", "FEMALE")]:
                db.add(
                    Patient(
                        uhid=u,
                        name_original=nm,
                        name_latin=nm,
                        phonetic_key=nm.lower(),
                        estimated_age_years=35,
                        gender=g,
                        created_by="qa_turnover",
                        created_device="qa_turnover",
                        updated_by="qa_turnover",
                    )
                )
            db.commit()

            # Find a room & therapist without existing conflict at two clean times on today_d
            rooms = db.scalars(
                select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE", Resource.voided_at.is_(None))
            ).all()
            th1 = db.scalars(select(Resource).where(Resource.code == "THER-01")).first()
            th2 = db.scalars(select(Resource).where(Resource.code == "THER-02")).first()
            assert rooms and th1 and th2

            chosen_room = None
            t1, t2 = datetime.time(8, 0), datetime.time(9, 0)
            for rm in rooms:
                busy = db.scalars(
                    select(SchedSession).where(
                        SchedSession.room_id == rm.id,
                        SchedSession.session_date == today_d,
                        SchedSession.voided_at.is_(None),
                        SchedSession.status.notin_(["CANCELLED"]),
                    )
                ).all()
                if not busy:
                    chosen_room = rm
                    break
            if chosen_room is None:
                chosen_room = rooms[-1]

            b1 = reserve_direct_panchakarma_slot(
                db=db,
                patient_uhid=u1,
                procedure_code="ABHYANGA",
                session_date=today_d,
                start_time=t1,
                sittings_count=1,
                preferred_room_id=chosen_room.id,
                preferred_therapist_id=th1.id,
                user_id="qa_turnover",
                device_id="qa_turnover",
            )
            b2 = reserve_direct_panchakarma_slot(
                db=db,
                patient_uhid=u2,
                procedure_code="ABHYANGA",
                session_date=today_d,
                start_time=t2,
                sittings_count=1,
                preferred_room_id=chosen_room.id,
                preferred_therapist_id=th2.id,
                user_id="qa_turnover",
                device_id="qa_turnover",
            )
            ses1_id = b1["sessions"][0]["id"]
            ses2_id = b2["sessions"][0]["id"]
            room_id_str = str(chosen_room.id)

        # 1. Start Session 1 -> backdate actual_start_time 35m ago (beyond 30m therapy) -> automatic TREATMENT_TIME_OVER!
        pre1 = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/precheck",
            headers=ther_headers,
            json={
                "identity_confirmed": True,
                "last_meal_time": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).isoformat(),
                "last_meal_type": "LIGHT",
                "arrival_bp_sys": 120,
                "arrival_bp_dia": 80,
                "arrival_pulse": 72,
                "arrival_temp_c": 36.7,
                "auto_confirm_consent": True,
            },
        )
        assert pre1.status_code == 200, pre1.text
        for ev in ("ARRIVED", "START"):
            tr = ther_client.post(
                f"/api/v1/floor/sessions/{ses1_id}/tap",
                headers=ther_headers,
                json={"session_id": ses1_id, "event_type": ev},
            )
            assert tr.status_code == 200, tr.text

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        with SyncSessionLocal() as db:
            s1_obj = db.get(SchedSession, uuid.UUID(ses1_id))
            assert s1_obj is not None
            s1_obj.actual_start_time = now_utc - datetime.timedelta(minutes=35)
            db.commit()

        nf1 = sup_client.get("/api/v1/scheduling/notifications?role=SUPERVISOR", headers=sup_headers)
        assert nf1.status_code == 200, nf1.text
        assert any(
            n["kind"] == "TREATMENT_TIME_OVER" and n.get("session_id") == ses1_id
            for n in nf1.json()["notifications"]
        )

        # 2. Transition to WASHROOM + backdate start 45m ago (> 30+10+2m grace) -> automatic LONG_BATH_OVERRUN!
        tr_w = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/tap",
            headers=ther_headers,
            json={"session_id": ses1_id, "event_type": "WASHROOM_IN"},
        )
        assert tr_w.status_code == 200, tr_w.text
        with SyncSessionLocal() as db:
            s1_obj = db.get(SchedSession, uuid.UUID(ses1_id))
            s1_obj.actual_start_time = now_utc - datetime.timedelta(minutes=45)
            db.commit()

        nf2 = sup_client.get("/api/v1/scheduling/notifications?role=SUPERVISOR", headers=sup_headers)
        assert any(
            n["kind"] == "LONG_BATH_OVERRUN" and n.get("session_id") == ses1_id
            for n in nf2.json()["notifications"]
        )

        # 3. Finish bath -> WASHROOM_OUT starts CLEANING; backdate cleaning_started_at 11m ago -> CLEANING_DONE_QUEUE_NEXT!
        tr_c = ther_client.post(
            f"/api/v1/floor/sessions/{ses1_id}/tap",
            headers=ther_headers,
            json={"session_id": ses1_id, "event_type": "WASHROOM_OUT"},
        )
        assert tr_c.status_code == 200, tr_c.text
        with SyncSessionLocal() as db:
            s1_obj = db.get(SchedSession, uuid.UUID(ses1_id))
            assert s1_obj.status == "CLEANING"
            s1_obj.cleaning_started_at = now_utc - datetime.timedelta(minutes=11)
            db.commit()

        nf3 = sup_client.get("/api/v1/scheduling/notifications?role=SUPERVISOR", headers=sup_headers)
        assert any(
            n["kind"] == "CLEANING_DONE_QUEUE_NEXT"
            and n.get("session_id") == ses1_id
            and n.get("next_session_id") == ses2_id
            for n in nf3.json()["notifications"]
        )

        # Verify Floor Board shows 0s cleaning remaining & Patient 2 received ROOM_READY_NEXT
        fb = sup_client.get("/api/v1/floor/board", headers=sup_headers)
        assert fb.status_code == 200, fb.text
        room_tile = next(t for t in fb.json() if t["room_id"] == room_id_str)
        assert room_tile["cleaning_remaining_seconds"] == 0
        assert room_tile["next_session_id"] == ses2_id

        with SyncSessionLocal() as db:
            pat_ready = db.scalars(
                select(PatientNotification).where(
                    PatientNotification.session_id == uuid.UUID(ses2_id),
                    PatientNotification.kind == "ROOM_READY_NEXT",
                )
            ).first()
            assert pat_ready is not None

        # 4. Supervisor clicks Queue Next Patient Available -> finalizes S1 COMPLETED & notifies S2 YOUR_TURN_ROOM_READY
        qn = sup_client.post(
            f"/api/v1/scheduling/rooms/{room_id_str}/queue-next",
            headers=sup_headers,
            json={},
        )
        assert qn.status_code == 200, qn.text
        qdata = qn.json()
        assert qdata["completed_session_id"] == ses1_id
        assert qdata["queued_patient"]["session_id"] == ses2_id
        assert qdata["queued_patient"]["status"] == "ARRIVED"

        with SyncSessionLocal() as db:
            s1_final = db.get(SchedSession, uuid.UUID(ses1_id))
            assert s1_final.status == "COMPLETED"
            pat_turn = db.scalars(
                select(PatientNotification).where(
                    PatientNotification.session_id == uuid.UUID(ses2_id),
                    PatientNotification.kind == "YOUR_TURN_ROOM_READY",
                )
            ).first()
            assert pat_turn is not None
    finally:
        _cleanup_uhids(uhids)
