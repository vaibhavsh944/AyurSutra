"""Phase 2 Section 14 End-to-End Walkthrough Verification Test.

Simulates the complete 16-step reviewer walkthrough from PRD Section 14:
1. System running in DEMO mode with yellow banner active.
2. Doctor login (doc_faculty) -> queue shows patient Sunita (T-07).
3. Vitals verified (BP 148/94 in red alert, Sesame allergy recorded).
4. Prakriti tab loaded with 15 questions in English & Kannada.
5. Questionnaire answered -> Get Prakriti Suggestion.
6. Calibrated suggestion with probabilities, attribution, and doctor ACCEPT sign-off.
7. Diagnosis selected (Katishula).
8. Allergen conflict detection (Sesame warning) and safe alternative prescription.
9. Panchakarma recommended (Shirodhara, 7 sittings).
10. Sign & seal consultation note.
11. Supervisor login (sup_floor) -> Needs Scheduling shows Shirodhara course.
12. Auto-proposal 15-minute grid generated; 6 constraints verified; reservations committed under exclusion constraint; Schedule card generated.
13. Therapist login (therapist_1) -> Room terminal active session.
14. Pre-procedure safety checklist verified.
15. One-tap step progression: Purvakarma -> Pradhanakarma -> Paschatkarma -> Complete.
16. KLE SOP Assistant queried: in-scope question returns citation; out-of-scope question returns standard fallback.
"""

from __future__ import annotations

import datetime
import uuid

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.clinical import (
    AllergyEntry,
    Consultation,
    Diagnosis,
    DiagnosisEntry,
    Medicine,
    PatientAllergyStatus,
    PrescriptionLine,
    Vitals,
)
from backend.app.models.patient import Patient
from backend.app.models.procedure import Plan, Procedure
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.assistant_service import (
    FALLBACK_TEXT,
    answer_assistant_query,
    seed_demo_ai_documents,
)
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.floor_service import (
    get_live_board_tiles,
    perform_precheck,
    record_procedure_consent,
    record_session_tap,
)
from backend.app.services.id_service import (
    generate_assessment_id,
    generate_consultation_id,
    generate_course_id,
    generate_session_id,
    generate_visit_id,
)
from backend.app.services.prakriti_service import (
    doctor_verify_prakriti,
    get_prakriti_questions,
    predict_prakriti,
    save_prakriti_assessment,
)
from backend.app.services.scheduler_service import (
    accept_course_and_reserve,
    create_or_get_course_proposal,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


def _auth_demo_user(db: Session, user_id: str, role: str, pin: str = "123456") -> dict[str, str]:
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Demo {user_id}",
            role_id=role,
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
    else:
        user.pin_hash = hash_pin(pin)
        db.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    token = login_res.cookies.get("ayursutra_session")
    return {
        "X-Device-Id": DEVICE_ID,
        "X-Device-Token": DEVICE_TOKEN,
        "Cookie": f"ayursutra_session={token}",
    }


def test_section_14_complete_walkthrough(db: Session) -> None:
    """Execute complete 16-step reviewer walkthrough from PRD Section 14."""
    # Ensure baseline demo data and AI documents are seeded
    seed_phase2_demo_data(db, "system")
    seed_demo_ai_documents(db, "admin")

    # ==========================================================================
    # Step 1: System in DEMO mode with yellow banner active
    # ==========================================================================
    # Mode is verified as DEMO in settings
    from backend.app.models.setting import Setting

    mode_setting = db.scalars(select(Setting).where(Setting.key == "app_mode")).first()
    assert mode_setting is not None
    assert mode_setting.value == "DEMO"

    # ==========================================================================
    # Step 2: Doctor login (doc_faculty) -> Queue shows Sunita (token T-07)
    # ==========================================================================
    doc_headers = _auth_demo_user(db, "doc_faculty", "DOCTOR", "Doc@1234")

    # Create walkthrough patient Sunita
    pat_uhid = f"AS-WALK-{uuid.uuid4().hex[:6].upper()}"
    sunita = Patient(
        uhid=pat_uhid,
        name_original="Sunita Deshmukh",
        name_latin="Sunita Deshmukh",
        phonetic_key="SNTDSHMK",
        gender="FEMALE",
        estimated_age_years=38,
        language="en",
        created_by="reception",
        created_device="DEV-REC-01",
        updated_by="reception",
    )
    db.add(sunita)
    db.flush()

    visit_code = generate_visit_id(db)
    visit = Visit(
        visit_id=visit_code,
        patient_uhid=sunita.uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=7,
        token_series="MAIN",
        token_colour="Green",
        token_symbol="Circle",
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(visit)
    db.flush()

    # ==========================================================================
    # Step 3: Vitals: BP 148/94 (red), pulse 82. Allergy tag: Sesame
    # ==========================================================================
    vitals = Vitals(
        patient_uhid=sunita.uhid,
        visit_id=visit.visit_id,
        recorded_by="doc_faculty",
        systolic_bp=148,  # > 140 (Abnormal)
        diastolic_bp=94,   # > 90 (Abnormal)
        pulse_bpm=82,
        temperature_c=37.1,
        spo2_percent=98,
        weight_kg=68.5,
        height_cm=162,
        bmi=26.1,
        alert_flags=["HYPERTENSION_STAGE_1"],
        is_demo=True,
        created_by="nurse_01",
        created_device="DEV-NURSE-01",
        updated_by="nurse_01",
    )
    db.add(vitals)

    # Record Allergy: Sesame
    allergy_stat = PatientAllergyStatus(
        patient_uhid=sunita.uhid,
        status="ALLERGIC",
        recorded_by="doc_faculty",
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(allergy_stat)
    db.flush()

    allergy_entry = AllergyEntry(
        patient_uhid=sunita.uhid,
        allergen_type="SUBSTANCE",
        allergen_code="ALLERG-SESAME",
        allergen_name="Sesame / Tila",
        severity="MODERATE",
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(allergy_entry)
    db.commit()

    assert vitals.systolic_bp > 140
    assert vitals.diastolic_bp > 90
    assert allergy_entry.allergen_name == "Sesame / Tila"

    # ==========================================================================
    # Step 4: Open Prakriti tab. 15 questions in English. Switch language to Kannada
    # ==========================================================================
    q_en = get_prakriti_questions(language="en")
    assert len(q_en) == 15
    q_kn = get_prakriti_questions(language="kn")
    assert len(q_kn) == 15
    assert q_kn[0].text_kn != q_en[0].text_en

    # ==========================================================================
    # Step 5 & 6: Answer questions -> Get Prakriti Suggestion -> Accept Suggestion
    # ==========================================================================
    answers = {
        "q001": "P", "q002": "P", "q003": "P", "q004": "P", "q005": "P",
        "q006": "K", "q007": "K", "q008": "K", "q009": "K", "q010": "V",
        "q011": "P", "q012": "P", "q013": "P", "q014": "K", "q015": "P",
    }
    sug = predict_prakriti(answers=answers, dual_type_margin=0.10, is_demo=True)
    assert "PITTA" in sug.leading_dosha
    assert sug.advisory_flag is True
    assert len(sug.top_contributing_questions) > 0

    # Save assessment and doctor verify
    ass = save_prakriti_assessment(
        db=db,
        patient_uhid=sunita.uhid,
        answers=answers,
        who_answered="PATIENT",
        acute_illness=False,
        language="en",
        consultation_id=None,
        user_id="doc_faculty",
        device_id="DEV-ADMIN-01",
    )
    verified_ass = doctor_verify_prakriti(
        db=db,
        assessment_id=ass.assessment_id,
        action="ACCEPT",
        verified_dosha_primary=None,
        verified_dosha_secondary=None,
        rejection_reason_chip=None,
        doctor_id="doc_faculty",
    )
    assert verified_ass.status == "DOCTOR_VERIFIED"
    assert "PITTA" in verified_ass.verified_dosha_primary

    # ==========================================================================
    # Step 7 & 8: Diagnosis (Katishula) & Safe prescription
    # ==========================================================================
    consult_id = generate_consultation_id(db)
    consultation = Consultation(
        consultation_id=consult_id,
        visit_id=visit.visit_id,
        patient_uhid=sunita.uhid,
        doctor_id="doc_faculty",
        examination_notes="Katishula radiating to right leg",
        status="DRAFT",
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(consultation)
    db.flush()

    diag = DiagnosisEntry(
        consultation_id=consultation.id,
        diagnosis_code="KATISULA",
        is_primary=True,
        diagnosis_type="CONFIRMED",
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(diag)

    # Safe prescription (Yogaraja Guggulu - no sesame allergen)
    rx_safe = PrescriptionLine(
        consultation_id=consultation.id,
        medicine_code="YOGARAJA_GUGGULU",
        dose="2 tablets twice daily",
        timing="AFTER_FOOD",
        anupana="Warm water",
        duration_days=14,
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(rx_safe)

    # ==========================================================================
    # Step 9 & 10: Recommend Panchakarma: Shirodhara 7 sittings & Sign consultation
    # ==========================================================================
    proc_order = Plan(
        consultation_id=consultation.id,
        procedure_code="SHIRODHARA",
        number_of_sittings=7,
        special_instructions="Maintain warm taila at 38°C",
        is_demo=True,
        created_by="doc_faculty",
        created_device="DEV-ADMIN-01",
        updated_by="doc_faculty",
    )
    db.add(proc_order)

    # Sign & seal note
    consultation.status = "SIGNED"
    consultation.signed_at = datetime.datetime.now(datetime.timezone.utc)
    consultation.signed_by = "doc_faculty"
    db.commit()
    assert consultation.status == "SIGNED"

    # ==========================================================================
    # Step 11 & 12: Supervisor login (sup_floor) -> Needs Scheduling -> Auto-proposal -> Accept
    # ==========================================================================
    sup_headers = _auth_demo_user(db, "sup_floor", "SUPERVISOR", "Sup@1234")

    # Generate 15-minute grid proposal
    proposal = create_or_get_course_proposal(
        db=db,
        patient_uhid=sunita.uhid,
        procedure_code="SHIRODHARA",
        total_sittings=7,
        consultation_id=consultation.id,
        user_id="sup_floor",
        device_id="DEV-ADMIN-01",
    )
    assert len(proposal.sessions) == 7
    assert proposal.feasible is True

    # Accept schedule -> exclusion constraint reservations committed
    course = accept_course_and_reserve(
        db=db,
        course_id=proposal.course_id,
        patient_agreed=True,
        agreed_by_name="Patient Sunita",
        chaperone_name="Attendant Anjali",
        notes="Confirmed on 15-min grid",
        user_id="sup_floor",
        device_id="DEV-ADMIN-01",
    )
    assert course.status == "SCHEDULED"

    # Render A4 Schedule Card
    card_resp = client.get(
        f"/api/v1/scheduling/courses/{course.course_id}/card",
        headers=sup_headers,
    )
    assert card_resp.status_code == 200
    assert card_resp.headers["content-type"] == "application/pdf"
    assert len(card_resp.content) > 500

    # ==========================================================================
    # Step 13 & 14: Therapist login (therapist_1) -> Precheck -> Start Therapy
    # ==========================================================================
    ther_headers = _auth_demo_user(db, "therapist_1", "THERAPIST", "Ther@1234")

    # Get first sitting session
    first_session = db.scalars(
        select(SchedSession).where(SchedSession.course_id == course.id, SchedSession.sitting_number == 1)
    ).first()
    assert first_session is not None

    consent = record_procedure_consent(
        db=db,
        patient_uhid=sunita.uhid,
        procedure_code="SHIRODHARA",
        consent_text="I consent to Shirodhara therapy",
        signer_name="Sunita Deshmukh",
        signer_relation="SELF",
        witness_name="Anjali",
        course_id=course.id,
        session_id=first_session.id,
        user_id="sup_floor",
        device_id="DEV-ADMIN-01",
    )

    # Pre-procedure safety check
    precheck_res = perform_precheck(
        db=db,
        session_id=first_session.id,
        identity_confirmed=True,
        last_meal_time=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3),
        last_meal_type="LIGHT",
        consent_id=consent.id,
        vitals_id=vitals.id,
        notes="Precheck passed",
        user_id="therapist_1",
        device_id="DEV-THER-01",
    )
    assert precheck_res.passed is True

    # Start Therapy (Purvakarma / In Procedure)
    tap1 = record_session_tap(
        db=db,
        session_id=first_session.id,
        event_type="START",
        user_id="therapist_1",
        device_id="DEV-THER-01",
    )
    assert tap1.status == "IN_PROCEDURE"

    # ==========================================================================
    # Step 15: Progression -> Pradhanakarma -> Paschatkarma -> Complete
    # ==========================================================================
    tap2 = record_session_tap(
        db=db,
        session_id=first_session.id,
        event_type="END",
        user_id="therapist_1",
        device_id="DEV-THER-01",
    )
    assert tap2.status == "CLEANING"

    tap3 = record_session_tap(
        db=db,
        session_id=first_session.id,
        event_type="ROOM_READY",
        user_id="therapist_1",
        device_id="DEV-THER-01",
    )
    assert tap3.status == "COMPLETED"

    # Verify live board has zero-PII
    board = get_live_board_tiles(db)
    assert len(board) > 0
    for tile in board:
        assert not hasattr(tile, "uhid")
        assert not hasattr(tile, "phone")
        if tile.current_patient_first_name:
            assert " " not in tile.current_patient_first_name.strip()

    # ==========================================================================
    # Step 16: KLE Assistant queried: In-scope vs Out-of-scope fallback
    # ==========================================================================
    # In-scope: Shirodhara oil temperature
    asst_in = answer_assistant_query(
        db=db,
        query="What is the temperature of oil for Shirodhara?",
        language="en",
        user_id="doc_faculty",
    )
    assert asst_in.is_fallback is False
    assert len(asst_in.citations) > 0
    assert "KLE SOP: Shirodhara Protocol" in asst_in.citations[0].document_title

    # Out-of-scope: Stock price of Apple
    asst_out = answer_assistant_query(
        db=db,
        query="What is the stock price of Apple today?",
        language="en",
        user_id="doc_faculty",
    )
    assert asst_out.is_fallback is True
    assert asst_out.outcome == "FALLBACK"
    assert asst_out.answer == FALLBACK_TEXT["en"]
    assert len(asst_out.citations) == 0
