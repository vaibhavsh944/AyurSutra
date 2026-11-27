"""API Integration Tests for Phase 2 Clinical Routes (WP2.1 to WP2.6).

Tests full HTTP requests with auth cookies and role permissions:
- Doctor Queue & Call Next
- Vitals Recording with Alert Flags
- Allergy Status & Allergen Chips
- Consultation Save, Sign, Faculty Cosign
- Addenda to Signed Notes
- Prescription & Advice Sheet Reprint by Reception (doc:reprint)
"""

from decimal import Decimal
import uuid
from datetime import UTC, datetime

from backend.app.core.security import hash_pin
from backend.app.models.clinical import Diagnosis, Medicine
from backend.app.models.patient import Patient
from backend.app.models.procedure import FitnessChecklistItem, Procedure
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.id_service import generate_visit_id
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def _login(db: Session, client: TestClient, user_id: str, role_id: str) -> str:
    pin = "123456"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"User {user_id}",
            role_id=role_id,
            language="en",
            active=True,
            pin_hash=hash_pin(pin),
            on_duty=True,
            doctor_attributes={"is_faculty": "faculty" in user_id},
            created_by="system",
            created_device="setup",
            updated_by="system",
        )
        db.add(user)
        db.commit()
    else:
        user.pin_hash = hash_pin(pin)
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers=_headers(),
    )
    assert res.status_code == 200, f"Login failed for {user_id}: {res.text}"
    cookie = res.cookies.get(COOKIE_NAME)
    assert cookie is not None
    return cookie


def test_doctor_workflow_end_to_end_via_api(db: Session, client: TestClient) -> None:
    """PRD Section 14 Walkthrough: Call Next, Vitals, Allergy, Consult, Sign, Cosign, Reprint."""
    seed_phase2_demo_data(db, user_id="test_runner")

    # 1. Login accounts
    doc_faculty_cookie = _login(db, client, "doc_faculty", "DOCTOR")
    doc_pg_cookie = _login(db, client, "doc_pg", "DOCTOR")
    rec_cookie = _login(db, client, "rec_front", "RECEPTION")

    # 2. Create patient and checked-in visit
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-9"
    p = Patient(
        uhid=uhid,
        name_original="API Test Patient",
        name_latin="API Test Patient",
        phonetic_key="apipat",
        gender="FEMALE",
        estimated_age_years=29,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    v = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="Green",
        token_symbol="Circle",
        status="CHECKED_IN",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()

    # 3. Doctor calls next patient from queue
    res_call = client.post(
        "/api/v1/clinical/visits/call",
        json={"visit_id": v.visit_id},
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_call.status_code == 200
    assert res_call.json()["visit_status"] == "IN_CONSULTATION"

    # 4. Doctor records vitals
    res_vitals = client.post(
        f"/api/v1/clinical/visits/{v.visit_id}/vitals",
        json={
            "weight_kg": 65.0,
            "height_cm": 165.0,
            "systolic_bp": 120,
            "diastolic_bp": 80,
            "pulse_bpm": 74,
            "temperature_val": 98.6,
            "temperature_unit": "F",
            "spo2_percent": 99,
        },
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_vitals.status_code == 200
    assert float(res_vitals.json()["temperature_c"]) == 37.0

    # 5. Doctor records allergy status: ALLERGIC to SESAME
    res_allergy = client.post(
        f"/api/v1/clinical/patients/{uhid}/allergies",
        json={
            "status": "ALLERGIC",
            "allergies": [
                {
                    "allergen_type": "SUBSTANCE",
                    "allergen_code": "SESAME",
                    "allergen_name": "Sesame Oil",
                    "severity": "MODERATE",
                }
            ],
        },
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_allergy.status_code == 200
    assert res_allergy.json()["allergy_status"] == "ALLERGIC"

    res_preg = client.post(
        f"/api/v1/clinical/patients/{uhid}/pregnancy",
        json={"status": "NOT_PREGNANT", "notes": "Not pregnant"},
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_preg.status_code == 200

    # 6. Safety Check API: Prescribing Mahanarayana Taila (contains SESAME) flags hard stop
    res_safety = client.post(
        "/api/v1/clinical/check-safety",
        json={
            "patient_uhid": uhid,
            "prescriptions": [
                {
                    "medicine_code": "MAHANARAYANA_TAILA",
                    "dose": "20 ml",
                    "timing": "BEFORE_FOOD",
                    "anupana": "Warm water",
                    "duration_days": 7,
                }
            ],
        },
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_safety.status_code == 200
    checks = res_safety.json()
    assert any(c["rule_type"] == "ALLERGY" and c["status"] == "HARD_STOP" for c in checks)

    # 7. Doctor updates consultation with safe medicine (Triphala Guggulu) and Abhyanga plan
    res_save = client.post(
        f"/api/v1/clinical/visits/{v.visit_id}/consultation",
        json={
            "examination_notes": "Mild tenderness at knee joint.",
            "advice_notes": "Drink warm water, gentle morning walk.",
            "complaints": [{"complaint_text": "Joint pain", "duration_value": 2, "duration_unit": "WEEKS"}],
            "diagnoses": [{"diagnosis_code": "SANDHIVATA", "diagnosis_type": "CONFIRMED", "is_primary": True}],
            "prescriptions": [
                {
                    "medicine_code": "TRIPHALA_GUGGULU",
                    "dose": "2 tabs twice daily",
                    "timing": "AFTER_FOOD",
                    "anupana": "Warm water",
                    "duration_days": 14,
                }
            ],
            "plans": [
                {
                    "procedure_code": "ABHYANGA",
                    "number_of_sittings": 7,
                    "preferred_start_window": "MORNING",
                }
            ],
        },
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_save.status_code == 200
    cid = res_save.json()["consultation_id"]

    # 8. PG doctor signs note -> becomes PENDING_FACULTY_SIGNOFF
    res_sign = client.post(
        f"/api/v1/clinical/consultations/{cid}/sign",
        headers=_headers(),
        cookies={COOKIE_NAME: doc_pg_cookie},
    )
    assert res_sign.status_code == 200, res_sign.text
    assert res_sign.json()["consultation_status"] == "PENDING_FACULTY_SIGNOFF"

    # 9. Faculty doctor cosigns note -> becomes SIGNED
    res_cosign = client.post(
        f"/api/v1/clinical/consultations/{cid}/faculty-cosign",
        headers=_headers(),
        cookies={COOKIE_NAME: doc_faculty_cookie},
    )
    assert res_cosign.status_code == 200
    assert res_cosign.json()["consultation_status"] == "SIGNED"

    # 10. Reception reprints prescription sheet (doc:reprint)
    res_rp = client.post(
        f"/api/v1/clinical/consultations/{cid}/reprint",
        json={"reason": "Patient requested duplicate copy"},
        headers=_headers(),
        cookies={COOKIE_NAME: rec_cookie},
    )
    assert res_rp.status_code == 200, f"Reprint failed: {res_rp.text}"
    assert res_rp.json()["status"] == "reprinted"
    assert res_rp.json()["reprint_count"] >= 1
    assert "pdf_base64" in res_rp.json()

    # 11. Addendum to signed note
    res_add = client.post(
        f"/api/v1/clinical/consultations/{cid}/addenda",
        json={"content": "Patient informed about taking medicine with warm water."},
        headers=_headers(),
        cookies={COOKIE_NAME: doc_faculty_cookie},
    )
    assert res_add.status_code == 200
    assert "addendum_id" in res_add.json()
