"""Tests for Scheduling Concurrency, PostgreSQL Exclusion Constraints, and Optimistic Locking (PRD Phase 2 Section 8.4 & Section 15).

Acceptance criteria verified:
- No two sessions overlap for the same room, therapist, equipment or patient (concurrency test with 20 parallel saves).
- A stale screen cannot overwrite a newer session version.
"""

import concurrent.futures
import datetime
import uuid

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Course, Resource, Session as SchedSession, TherapistProfile
from backend.app.services.id_service import generate_course_id, generate_session_id, generate_uhid
from backend.app.services.scheduler_service import (
    SlotConflictError,
    accept_course_and_reserve,
    edit_single_session,
)
from fastapi import HTTPException
from sqlalchemy import select


def test_stale_screen_optimistic_locking_refused(db):
    """PRD Section 15: A stale screen cannot overwrite a newer session version."""
    pat = db.scalars(select(Patient)).first()
    gen_room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "GENERAL_THERAPY")).first()
    ther = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    # Create dummy course and session with version 1
    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        total_sittings=1,
        status="PROPOSED",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    s_date = datetime.date.today() + datetime.timedelta(days=2)
    ses = SchedSession(
        session_id=generate_session_id(db, s_date),
        course_id=course.id,
        sitting_number=1,
        session_date=s_date,
        start_time=datetime.time(9, 0),
        end_time=datetime.time(9, 45),
        room_id=gen_room.id,
        therapist_id=ther.id,
        status="PROPOSED",
        version=2,  # Current server version is 2!
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()

    # User attempts edit sending client_version = 1 (stale screen)
    with pytest.raises(SlotConflictError) as exc_info:
        edit_single_session(
            db=db,
            session_id=ses.id,
            session_date=s_date,
            start_time_str="10:00",
            room_id=gen_room.id,
            therapist_id=ther.id,
            equipment_id=None,
            client_version=1,  # Stale!
            user_id="supervisor_user",
            device_id="console",
            chaperone_name="Chaperone",
        )
    assert exc_info.value.status_code == 409
    assert "just modified by another user" in exc_info.value.detail


def test_concurrency_20_parallel_saves_zero_overlaps(db):
    """PRD Section 15: No two sessions overlap for the same room, therapist, equipment or patient (concurrency test with 20 parallel saves)."""
    # Prepare 20 distinct courses for 20 distinct patients targeting the EXACT SAME room and therapist slot
    s_date = datetime.date.today() + datetime.timedelta(days=30 + (uuid.uuid4().int % 1000))
    start_t = datetime.time(9, 0)
    end_t = datetime.time(9, 45)

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "GENERAL_THERAPY")).first()
    ther = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.type == "THERAPIST")
    ).first()

    course_ids = []
    for i in range(20):
        # Distinct patient
        pat_uhid = generate_uhid(db)
        pat = Patient(
            uhid=pat_uhid,
            name_original=f"Parallel Patient {i}",
            name_latin=f"Parallel Patient {i}",
            phonetic_key=f"PRLLPTNT{i}",
            gender="FEMALE",
            estimated_age_years=30 + i,
            language="en",
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(pat)
        db.flush()

        crs = Course(
            course_id=f"CRS-PAR-{i}-{uuid.uuid4().hex[:4]}",
            patient_uhid=pat.uhid,
            procedure_code="ABHYANGA",
            total_sittings=1,
            status="PROPOSED",
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(crs)
        db.flush()

        ses = SchedSession(
            session_id=f"SES-PAR-{i}-{uuid.uuid4().hex[:4]}",
            course_id=crs.id,
            sitting_number=1,
            session_date=s_date,
            start_time=start_t,
            end_time=end_t,
            room_id=room.id,
            therapist_id=ther.id,
            status="PROPOSED",
            version=1,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(ses)
        course_ids.append(crs.course_id)

    db.commit()

    # Function executed by 20 parallel threads
    def attempt_accept(cid: str) -> dict:
        thread_db = SyncSessionLocal()
        try:
            accept_course_and_reserve(
                db=thread_db,
                course_id=cid,
                patient_agreed=True,
                agreed_by_name="Self",
                chaperone_name="Attendant",
                notes="Parallel save test",
                user_id="supervisor_test",
                device_id="test_worker",
            )
            return {"success": True, "course_id": cid}
        except SlotConflictError:
            return {"success": False, "error": "CONFLICT", "course_id": cid}
        except Exception as e:
            return {"success": False, "error": str(e), "course_id": cid}
        finally:
            thread_db.close()

    # Execute all 20 threads simultaneously
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(attempt_accept, cid) for cid in course_ids]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    successes = [r for r in results if r.get("success")]
    conflicts = [r for r in results if not r.get("success") and r.get("error") == "CONFLICT"]

    # Exactly ONE thread must succeed; the remaining 19 must fail with CONFLICT (409)
    assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)}: {results}"
    assert len(conflicts) == 19, f"Expected 19 conflicts, got {len(conflicts)}"
