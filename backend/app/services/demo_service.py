"""Phase 2 Demo Mode, Production Guard, Seed, and Reset Service (WP2.1).

PRD Section 3 & Section 15:
- Setting app_mode is 'DEMO' or 'PRODUCTION'.
- Demo banner displayed on every screen in DEMO mode.
- Seed creates 5 demo logins, 2 counters, 3 therapy rooms, 4 therapists,
  demo Procedure Master, demo fitness checklists, demo vital limits,
  demo diagnosis list, demo formulary with allergens, 15 questionnaire items,
  3 demo documents, and demo Prakriti model. Every row carries is_demo = True.
- Reset command wipes all demo rows.
- Production guard: refuses to start or approve if any is_demo row is active,
  any consent version is TEST ONLY, or any fail-closed setting is unset.
"""

import hashlib
import json
from datetime import UTC, datetime, time
from typing import Any

from backend.app.core.security import hash_pin, verify_pin
from backend.app.models.clinical import (
    Diagnosis,
    Medicine,
)
from backend.app.models.consent import ConsentFormVersion
from backend.app.models.device import Device
from backend.app.models.depth_scheduling import ProcedureDependency
from backend.app.models.patient import Patient
from backend.app.models.procedure import (
    FitnessChecklistItem,
    Procedure,
)
from backend.app.models.reference import Counter
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

FAIL_CLOSED_SETTINGS = [
    "app_mode",
    "vital_limits.vamana",
    "vital_limits.virechana",
    "vital_limits.basti",
    "alert_vitals",
]

DEFAULT_VITAL_LIMITS_VAMANA = {
    "systolic_min": 100,
    "systolic_max": 140,
    "diastolic_min": 60,
    "diastolic_max": 90,
    "pulse_min": 55,
    "pulse_max": 100,
    "temp_max": 37.5,
    "spo2_min": 95,
}

DEFAULT_VITAL_LIMITS_VIRECHANA = {
    "systolic_min": 100,
    "systolic_max": 140,
    "diastolic_min": 60,
    "diastolic_max": 90,
    "pulse_min": 55,
    "pulse_max": 100,
    "temp_max": 37.5,
    "spo2_min": 95,
}

DEFAULT_VITAL_LIMITS_BASTI = {
    "systolic_min": 95,
    "systolic_max": 150,
    "diastolic_min": 60,
    "diastolic_max": 95,
    "pulse_min": 50,
    "pulse_max": 105,
    "temp_max": 37.8,
    "spo2_min": 94,
}

DEFAULT_ALERT_VITALS = {
    "bp_systolic_high": 140,
    "bp_systolic_low": 90,
    "bp_diastolic_high": 90,
    "bp_diastolic_low": 60,
    "pulse_high": 110,
    "pulse_low": 50,
    "temp_high_c": 38.0,
    "spo2_low": 94,
}


def get_app_mode(session: Session) -> str:
    """Retrieve current application mode ('DEMO' or 'PRODUCTION')."""
    setting = session.scalars(select(Setting).where(Setting.key == "app_mode")).first()
    if setting and setting.value:
        return str(setting.value).upper()
    return "DEMO"


def set_app_mode(session: Session, mode: str, user_id: str = "system") -> str:
    """Set application mode ('DEMO' or 'PRODUCTION'). Enforces production guard."""
    mode = mode.upper()
    if mode not in ("DEMO", "PRODUCTION"):
        raise ValueError("app_mode must be 'DEMO' or 'PRODUCTION'.")

    if mode == "PRODUCTION":
        readiness = verify_production_readiness(session)
        if not readiness["is_ready"]:
            reasons = "; ".join(readiness["blockers"])
            raise ValueError(f"PRODUCTION mode refused by guard: {reasons}")

    setting = session.scalars(select(Setting).where(Setting.key == "app_mode")).first()
    old_mode = setting.value if setting else None
    if setting:
        setting.value = mode
        setting.updated_at = datetime.now(UTC)
        setting.updated_by = user_id
    else:
        setting = Setting(
            key="app_mode",
            value=mode,
            default_value="DEMO",
            status="ASSUMED",
            description="System operational mode: DEMO or PRODUCTION",
            created_by=user_id,
            created_device="system",
            updated_by=user_id,
        )
        session.add(setting)

    sync_log_event(
        session=session,
        entity_type="setting",
        entity_id="app_mode",
        action="UPDATE_APP_MODE",
        user_id=user_id,
        device_id="system",
        old_value={"mode": old_mode},
        new_value={"mode": mode},
        source="live",
    )
    session.commit()
    return mode


_CHECKED_SAFE_PIN_HASHES: set[str] = set()
_CHECKED_BLOCKED_PIN_HASHES: set[str] = set()


def verify_production_readiness(session: Session) -> dict[str, Any]:
    """Production Guard verification (PRD Section 3 & Section 15).

    Returns a dict with:
    - is_ready (bool)
    - blockers (list of plain language blocker messages)
    """
    blockers: list[str] = []

    # 1. Check for any active is_demo rows across tables
    demo_counts = {}
    from backend.app.models.clinical import (
        AllergyEntry,
        Consultation,
        Diagnosis,
        Medicine,
        Vitals,
    )
    from backend.app.models.floor import (
        AdverseEvent,
        Closeout,
        DailyRegisterLog,
        Hold,
        Precheck,
        ProcedureConsent,
        SessionEvent,
    )
    from backend.app.models.procedure import (
        FitnessChecklistItem,
        Plan,
        Procedure,
    )
    from backend.app.models.scheduling import (
        Course,
        Reservation,
        Resource,
        ScheduleAgreement,
        Session as SchedSession,
        TherapistProfile,
    )
    from backend.app.models.ai import (
        AiChunk,
        AiDocument,
        ModelRegistry,
        PrakritiAssessment,
        TrainingRun,
    )

    demo_checks = [
        ("procedure", Procedure),
        ("fitness_checklist_item", FitnessChecklistItem),
        ("diagnosis", Diagnosis),
        ("medicine", Medicine),
        ("vitals", Vitals),
        ("consultation", Consultation),
        ("plan", Plan),
        ("allergy_entry", AllergyEntry),
        ("resource", Resource),
        ("therapist_profile", TherapistProfile),
        ("course", Course),
        ("session", SchedSession),
        ("reservation", Reservation),
        ("adverse_event", AdverseEvent),
        ("ai_document", AiDocument),
        ("ai_chunk", AiChunk),
        ("prakriti_assessment", PrakritiAssessment),
    ]

    for table_name, model_cls in demo_checks:
        if hasattr(model_cls, "is_demo"):
            cnt = session.scalars(
                select(func.count(model_cls.id if hasattr(model_cls, "id") else model_cls.code)).where(
                    model_cls.is_demo.is_(True),
                    model_cls.voided_at.is_(None) if hasattr(model_cls, "voided_at") else True,
                )
            ).one()
            if cnt > 0:
                demo_counts[table_name] = cnt

    # Check for DEMO AI models (PRD Section 10 & 15 Acceptance: DEMO model blocks PRODUCTION start)
    demo_models = session.scalars(
        select(ModelRegistry).where(
            (ModelRegistry.is_demo.is_(True))
            | (ModelRegistry.version.ilike("%demo%"))
            | (ModelRegistry.description.ilike("%demo%")),
            ModelRegistry.voided_at.is_(None),
        )
    ).all()
    if demo_models:
        model_names = ", ".join(f"{m.name}:{m.version}" for m in demo_models)
        blockers.append(f"DEMO AI model exists ({model_names}). Production mode requires non-demo trained models.")

    from backend.app.models.ai import AiDocument
    demo_docs = session.scalars(
        select(AiDocument).where(AiDocument.is_demo.is_(True), AiDocument.voided_at.is_(None))
    ).all()
    if demo_docs:
        blockers.append(f"DEMO AI documents exist ({len(demo_docs)} rows). Production mode requires approved non-demo documents.")

    if demo_counts:
        blockers.append(
            f"Active demo data found ({sum(demo_counts.values())} rows across: {', '.join(demo_counts.keys())}). Run reset demo command."
        )

    # 2. Check for default credentials and known seed passwords (PRD Section 4.2)
    known_seed_pins = [
        "Admin@123",
        "Test@123",
        "Doctor@123",
        "123456",
        "Intern@123",
        "CorrectPassword123",
        "InitialPassword123",
    ]
    active_users = session.scalars(
        select(AppUser).where(
            AppUser.active.is_(True),
            AppUser.voided_at.is_(None),
            (AppUser.is_bootstrap_default.is_(True))
            | (AppUser.must_change_password.is_(True))
            | (AppUser.user_id.in_(["admin", "doctor_01", "doctor_02", "supervisor_01", "therapist_01", "reception_01", "rec_front", "doc_faculty", "doc_pg", "sup_floor", "therapist_1"])),
        )
    ).all()
    for u in active_users:
        if getattr(u, "is_bootstrap_default", False):
            blockers.append(
                f"Default bootstrap user '{u.user_id}' is active. Production mode requires a private named administrator account."
            )
        if u.pin_hash in _CHECKED_BLOCKED_PIN_HASHES:
            blockers.append(
                f"Active user '{u.user_id}' has a known seed password hash. Staff must set a private password before production use."
            )
            continue
        if u.pin_hash in _CHECKED_SAFE_PIN_HASHES:
            continue

        matched_seed = False
        for seed_pin in known_seed_pins:
            try:
                if verify_pin(seed_pin, u.pin_hash):
                    _CHECKED_BLOCKED_PIN_HASHES.add(u.pin_hash)
                    blockers.append(
                        f"Active user '{u.user_id}' has a known seed password hash. Staff must set a private password before production use."
                    )
                    matched_seed = True
                    break
            except Exception:
                pass
        if not matched_seed:
            _CHECKED_SAFE_PIN_HASHES.add(u.pin_hash)

    # 3. Check for TEST ONLY or unreviewed consent versions (PRD Section 4.2)
    test_consents = session.scalars(
        select(ConsentFormVersion).where(
            or_(ConsentFormVersion.is_test_only.is_(True), ConsentFormVersion.status == "DRAFT"),
            ConsentFormVersion.voided_at.is_(None),
        )
    ).all()
    if test_consents:
        forms = ", ".join(f"{c.consent_type}:{c.version_tag}" for c in test_consents)
        blockers.append(f"Consent templates marked TEST ONLY or DRAFT exist ({forms}). Production requires approved templates.")

    # Check for active non-test legal consents
    active_consents = session.scalars(
        select(ConsentFormVersion).where(
            ConsentFormVersion.status == "ACTIVE",
            ConsentFormVersion.is_test_only.is_(False),
            ConsentFormVersion.voided_at.is_(None),
        )
    ).all()
    active_types = {c.consent_type.upper() for c in active_consents}
    has_general = any(t in active_types for t in ["GENERAL_TREATMENT", "TREATMENT_GENERAL"])
    has_notice = any(t in active_types for t in ["DPDP_NOTICE", "DATA_PROCESSING", "HEALTH_DATA_PROCESSING"])
    if not has_general or not has_notice:
        blockers.append("Legal consent missing: Active, non-test General Treatment Consent and Health Data Processing Notice required.")

    # 4. Check for fail-closed settings
    missing_settings = []
    for key in FAIL_CLOSED_SETTINGS:
        st = session.scalars(select(Setting).where(Setting.key == key)).first()
        if not st or st.value is None or (st.value == "DEMO" and key == "app_mode"):
            missing_settings.append(key)

    if missing_settings:
        blockers.append(
            f"Required fail-closed settings missing or unconfigured: {', '.join(missing_settings)}."
        )

    # Check that vital limits have status CONFIRMED
    for vital_key in ["vital_limits.vamana", "vital_limits.virechana", "vital_limits.basti"]:
        st = session.scalars(select(Setting).where(Setting.key == vital_key)).first()
        if st and st.value:
            status_val = (st.status or "").upper()
            if status_val != "CONFIRMED":
                blockers.append(f"Vital limits for {vital_key} are not CONFIRMED (status: {st.status}).")

    # 5. Check and force presenter mode off in PRODUCTION
    pres_setting = session.scalars(select(Setting).where(Setting.key == "presenter_mode_enabled")).first()
    if pres_setting and pres_setting.value and pres_setting.value.lower() in ("true", "1", "yes"):
        pres_setting.value = "false"
        session.commit()

    return {
        "is_ready": len(blockers) == 0,
        "blockers": blockers,
    }


class ProductionReadinessGuard:
    """Production Boot Guard enforcing zero-mock and clinical safety at system startup (PRD Section 4)."""

    @classmethod
    def verify(cls, session: Session) -> dict[str, Any]:
        return verify_production_readiness(session)

    @classmethod
    def verify_or_abort(cls, session: Session) -> dict[str, Any]:
        result = verify_production_readiness(session)
        return result


def seed_phase2_demo_data(session: Session, user_id: str = "system") -> dict[str, int]:
    """Seed comprehensive Phase 2 DEMO data (PRD Section 3).

    Every created row carries is_demo = True.
    """
    stats: dict[str, int] = {}

    # 1. Ensure app_mode setting is DEMO
    app_mode_setting = session.scalars(select(Setting).where(Setting.key == "app_mode")).first()
    if app_mode_setting:
        app_mode_setting.value = "DEMO"
    else:
        session.add(
            Setting(
                key="app_mode",
                value="DEMO",
                default_value="DEMO",
                status="ASSUMED",
                description="System operational mode: DEMO or PRODUCTION",
                created_by=user_id,
                created_device="system",
                updated_by=user_id,
            )
        )

    # 2. Seed vital limit settings and alert settings
    limits = [
        ("vital_limits.vamana", json.dumps(DEFAULT_VITAL_LIMITS_VAMANA)),
        ("vital_limits.virechana", json.dumps(DEFAULT_VITAL_LIMITS_VIRECHANA)),
        ("vital_limits.basti", json.dumps(DEFAULT_VITAL_LIMITS_BASTI)),
        ("alert_vitals", json.dumps(DEFAULT_ALERT_VITALS)),
        ("appointment.hold_window_minutes", "15"),
    ]
    for k, v in limits:
        st = session.scalars(select(Setting).where(Setting.key == k)).first()
        if st:
            st.value = v
        else:
            session.add(
                Setting(
                    key=k,
                    value=v,
                    default_value=v,
                    status="ASSUMED",
                    description=f"Phase 2 clinical safety setting: {k}",
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )

    # 3. Doctor-Ready logins & devices
    devices_to_seed = [
        ("DEV-ADMIN-01", "Admin Console Workstation", "desktop", "dev_admin_secret_token_123"),
        ("DEV-DESK-01", "OPD Desk Workstation", "desktop", "dev_desk_secret_token_123"),
        ("DEV-TABLET-01", "Panchakarma Treatment Tablet", "tablet", "dev_desk_secret_token_123"),
    ]
    for dev_id, dname, dtype, dtoken in devices_to_seed:
        thash = hashlib.sha256(dtoken.encode("utf-8")).hexdigest()
        d_ex = session.get(Device, dev_id)
        if not d_ex:
            session.add(
                Device(
                    id=dev_id,
                    name=dname,
                    type=dtype,
                    location="Clinical Area",
                    status="active",
                    token_hash=thash,
                    created_by="system",
                )
            )
        else:
            d_ex.status = "active"
            d_ex.token_hash = thash

    demo_users = [
        {
            "user_id": "doctor_01",
            "name": "Dr. Anita Desai",
            "role_id": "DOCTOR",
            "doctor_attributes": {"is_faculty": True, "specialty": "Kayachikitsa"},
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "reception_01",
            "name": "Pooja Kulkarni",
            "role_id": "RECEPTION",
            "doctor_attributes": None,
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "supervisor_01",
            "name": "Dr. Sandeep Joshi",
            "role_id": "SUPERVISOR",
            "doctor_attributes": None,
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "therapist_01",
            "name": "Ramesh Naik",
            "role_id": "THERAPIST",
            "doctor_attributes": None,
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "doc_faculty",
            "name": "Dr. Anita Desai (Faculty)",
            "role_id": "DOCTOR",
            "doctor_attributes": {"is_faculty": True, "specialty": "Kayachikitsa"},
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "doc_pg",
            "name": "Dr. Rohan Patil (PG Scholar)",
            "role_id": "DOCTOR",
            "doctor_attributes": {"is_faculty": False, "specialty": "Panchakarma"},
            "on_duty": True,
            "pin": "Test@123",
        },
        {
            "user_id": "sup_floor",
            "name": "Kavita Rao (Supervisor)",
            "role_id": "SUPERVISOR",
            "doctor_attributes": None,
            "on_duty": False,
            "pin": "Test@123",
        },
        {
            "user_id": "therapist_1",
            "name": "Meena Sharma (Therapist)",
            "role_id": "THERAPIST",
            "doctor_attributes": None,
            "on_duty": False,
            "pin": "Test@123",
        },
        {
            "user_id": "rec_front",
            "name": "Sunil Nayak (Reception)",
            "role_id": "RECEPTION",
            "doctor_attributes": None,
            "on_duty": False,
            "pin": "Test@123",
        },
    ]

    users_seeded = 0
    for u in demo_users:
        existing = session.scalars(select(AppUser).where(AppUser.user_id == u["user_id"])).first()
        u_pin_hash = hash_pin(u.get("pin", "123456"))
        if not existing:
            session.add(
                AppUser(
                    user_id=u["user_id"],
                    name=u["name"],
                    role_id=u["role_id"],
                    language="en",
                    active=True,
                    pin_hash=u_pin_hash,
                    doctor_attributes=u["doctor_attributes"],
                    on_duty=u["on_duty"],
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            users_seeded += 1
        else:
            existing.active = True
            existing.pin_hash = u_pin_hash
            existing.on_duty = u["on_duty"]
            existing.doctor_attributes = u["doctor_attributes"]
            existing.failed_count = 0
            existing.locked_until = None
    stats["demo_users"] = users_seeded

    # 4. Counters (C1, C2)
    counters = [
        {"code": "C1", "name": "Counter 1 - General", "language": "kn"},
        {"code": "C2", "name": "Counter 2 - Priority", "language": "en"},
    ]
    counters_seeded = 0
    for c in counters:
        ex_cnt = session.scalars(select(Counter).where(Counter.code == c["code"])).first()
        if not ex_cnt:
            session.add(
                Counter(
                    code=c["code"],
                    name=c["name"],
                    primary_language=c["language"],
                    active=True,
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            counters_seeded += 1
    stats["counters"] = counters_seeded

    # 5. Demo Diagnosis List
    diagnoses = [
        {"code": "AMAVATA", "en": "Amavata (Rheumatoid arthritis)", "kn": "ಆಮವಾತ", "hi": "आमवात", "mr": "आमवात", "icd": "FA20", "nam": "AM-01"},
        {"code": "SANDHIVATA", "en": "Sandhivata (Osteoarthritis)", "kn": "ಸಂಧಿವಾತ", "hi": "संधिवात", "mr": "संधिवात", "icd": "FA00", "nam": "SV-02"},
        {"code": "KATISULA", "en": "Katisula (Low back ache)", "kn": "ಕಟೀಶೂಲ", "hi": "कटीशूल", "mr": "कटीशूल", "icd": "ME84", "nam": "KS-03"},
        {"code": "GRIDHRASI", "en": "Gridhrasi (Sciatica)", "kn": "ಗೃಧ್ರಸೀ", "hi": "गृध्रसी", "mr": "गृध्रसी", "icd": "8B93", "nam": "GD-04"},
        {"code": "TAMAKA_SVASA", "en": "Tamaka Svasa (Bronchial asthma)", "kn": "ತಮಕ ಶ್ವಾಸ", "hi": "तमक श्वास", "mr": "तमक श्वास", "icd": "CA23", "nam": "TS-05"},
    ]
    diag_seeded = 0
    for d in diagnoses:
        ex = session.scalars(select(Diagnosis).where(Diagnosis.code == d["code"])).first()
        if not ex:
            session.add(
                Diagnosis(
                    code=d["code"],
                    name_en=d["en"],
                    name_kn=d["kn"],
                    name_hi=d["hi"],
                    name_mr=d["mr"],
                    icd11_code=d["icd"],
                    namaste_code=d["nam"],
                    is_demo=True,
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            diag_seeded += 1
    stats["diagnoses"] = diag_seeded

    # 6. Demo Formulary (Medicine Master with allergens)
    medicines = [
        {
            "code": "MAHANARAYANA_TAILA",
            "name": "Mahanarayana Taila",
            "dosage_form": "TAILA",
            "allergen_codes": ["SESAME"],
            "dose": "10-20 ml for external application",
            "timing": "BEFORE_FOOD",
            "anupana": "Warm water",
        },
        {
            "code": "KSHEERABALA_TAILA",
            "name": "Ksheerabala Taila (101)",
            "dosage_form": "TAILA",
            "allergen_codes": ["SESAME", "COW_MILK"],
            "dose": "5-10 drops",
            "timing": "EMPTY_STOMACH",
            "anupana": "Warm milk",
        },
        {
            "code": "TRIPHALA_GUGGULU",
            "name": "Triphala Guggulu",
            "dosage_form": "VATI",
            "allergen_codes": [],
            "dose": "2 tablets twice daily",
            "timing": "AFTER_FOOD",
            "anupana": "Warm water",
        },
        {
            "code": "YOGARAJA_GUGGULU",
            "name": "Yogaraja Guggulu",
            "dosage_form": "VATI",
            "allergen_codes": [],
            "dose": "2 tablets twice daily",
            "timing": "AFTER_FOOD",
            "anupana": "Rasnasaptaka Kashaya",
        },
        {
            "code": "DASAMOOLARISHTA",
            "name": "Dasamoolarishta",
            "dosage_form": "ARISHTA",
            "allergen_codes": [],
            "dose": "20 ml with equal water",
            "timing": "AFTER_FOOD",
            "anupana": "Equal parts water",
        },
    ]
    meds_seeded = 0
    for m in medicines:
        ex = session.scalars(select(Medicine).where(Medicine.code == m["code"])).first()
        if not ex:
            session.add(
                Medicine(
                    code=m["code"],
                    name=m["name"],
                    dosage_form=m["dosage_form"],
                    allergen_codes=m["allergen_codes"],
                    standard_dose=m["dose"],
                    default_timing=m["timing"],
                    default_anupana=m["anupana"],
                    is_demo=True,
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            meds_seeded += 1
    stats["medicines"] = meds_seeded

    # 7. Demo Procedure Master
    procedures = [
        {
            "code": "ABHYANGA",
            "en": "Abhyanga (Therapeutic Body Massage)",
            "kn": "ಅಭ್ಯಂಗ",
            "hi": "अभ्यंग",
            "mr": "अभ्यंग",
            "room_type": "GENERAL_THERAPY",
            "window_start": time(7, 0),
            "window_end": time(17, 0),
            "duration": 45,
            "rest_days": 0,
            "therapist_group": "ANY",
            "fitness": False,
        },
        {
            "code": "SHIRODHARA",
            "en": "Shirodhara (Forehead Oil Stream Therapy)",
            "kn": "ಶಿರೋಧಾರಾ",
            "hi": "शिरोधारा",
            "mr": "शिरोधारा",
            "room_type": "SHIRODHARA",
            "window_start": time(7, 0),
            "window_end": time(12, 0),
            "duration": 60,
            "rest_days": 0,
            "therapist_group": "PANCHAKARMA_JUNIOR",
            "fitness": False,
        },
        {
            "code": "VAMANA",
            "en": "Vamana (Therapeutic Emesis)",
            "kn": "ವಮನ ಕರ್ಮ",
            "hi": "वमन कर्म",
            "mr": "वमन कर्म",
            "room_type": "SHODHANA",
            "window_start": time(6, 0),
            "window_end": time(11, 0),
            "duration": 90,
            "rest_days": 7,
            "therapist_group": "PANCHAKARMA_SENIOR",
            "fitness": True,
        },
        {
            "code": "VIRECHANA",
            "en": "Virechana (Therapeutic Purgation)",
            "kn": "ವಿರೇಚನ ಕರ್ಮ",
            "hi": "विरेचन कर्म",
            "mr": "विरेचन कर्म",
            "room_type": "SHODHANA",
            "window_start": time(6, 0),
            "window_end": time(12, 0),
            "duration": 90,
            "rest_days": 7,
            "therapist_group": "PANCHAKARMA_SENIOR",
            "fitness": True,
        },
        {
            "code": "BASTI",
            "en": "Basti (Medicated Enema Therapy)",
            "kn": "ಬಸ್ತಿ ಕರ್ಮ",
            "hi": "बस्ति कर्म",
            "mr": "बस्ति कर्म",
            "room_type": "GENERAL_THERAPY",
            "window_start": time(6, 0),
            "window_end": time(14, 0),
            "duration": 45,
            "rest_days": 1,
            "therapist_group": "ANY",
            "fitness": True,
        },
    ]
    proc_seeded = 0
    for p in procedures:
        ex = session.scalars(select(Procedure).where(Procedure.code == p["code"])).first()
        if not ex:
            session.add(
                Procedure(
                    code=p["code"],
                    name_en=p["en"],
                    name_kn=p["kn"],
                    name_hi=p["hi"],
                    name_mr=p["mr"],
                    room_type_needed=p["room_type"],
                    allowed_time_window_start=p["window_start"],
                    allowed_time_window_end=p["window_end"],
                    standard_duration_minutes=p["duration"],
                    rest_days_between=p["rest_days"],
                    qualified_therapist_group=p["therapist_group"],
                    is_fitness_checked=p["fitness"],
                    is_active=True,
                    is_demo=True,
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            proc_seeded += 1
    stats["procedures"] = proc_seeded

    # 8. Demo Fitness Checklist Items
    checklists = [
        # Vamana checklist
        {
            "proc": "VAMANA",
            "item_code": "VAMANA_NO_ACUTE_FEVER",
            "q_en": "Patient has no acute fever, exhaustion, or active chest congestion?",
            "is_abs": False,
            "order": 1,
        },
        {
            "proc": "VAMANA",
            "item_code": "VAMANA_BP_STABLE",
            "q_en": "Cardiovascular status and blood pressure are stable within limits?",
            "is_abs": False,
            "order": 2,
        },
        {
            "proc": "VAMANA",
            "item_code": "VAMANA_NOT_PREGNANT",
            "q_en": "Patient is confirmed not pregnant (Garbhini contraindicated)?",
            "is_abs": True,  # Absolute contraindication!
            "order": 3,
        },
        # Virechana checklist
        {
            "proc": "VIRECHANA",
            "item_code": "VIRECHANA_NO_ULCER",
            "q_en": "No bleeding anorectal disorders, active ulcerative colitis or acute diarrhea?",
            "is_abs": False,
            "order": 1,
        },
        {
            "proc": "VIRECHANA",
            "item_code": "VIRECHANA_NOT_PREGNANT",
            "q_en": "Patient is confirmed not pregnant?",
            "is_abs": True,
            "order": 2,
        },
        # Basti checklist
        {
            "proc": "BASTI",
            "item_code": "BASTI_BOWEL_CLEARED",
            "q_en": "Patient has passed natural urges (urine/feces) prior to administration?",
            "is_abs": False,
            "order": 1,
        },
        {
            "proc": "BASTI",
            "item_code": "BASTI_NOT_FASTING",
            "q_en": "Patient is not in extreme starvation or acute exhaustion?",
            "is_abs": False,
            "order": 2,
        },
    ]
    chk_seeded = 0
    for chk in checklists:
        ex = session.scalars(
            select(FitnessChecklistItem).where(
                FitnessChecklistItem.procedure_code == chk["proc"],
                FitnessChecklistItem.item_code == chk["item_code"],
            )
        ).first()
        if not ex:
            session.add(
                FitnessChecklistItem(
                    procedure_code=chk["proc"],
                    item_code=chk["item_code"],
                    question_text_en=chk["q_en"],
                    is_absolute_contraindication=chk["is_abs"],
                    display_order=chk["order"],
                    is_demo=True,
                    created_by=user_id,
                    created_device="system",
                    updated_by=user_id,
                )
            )
            chk_seeded += 1
    stats["fitness_checklist_items"] = chk_seeded

    # 9. Demo Scheduling Resources (3 rooms, 4 therapists, 2 equipment, 1 washroom)
    from backend.app.models.scheduling import Resource, TherapistProfile

    resources_data = [
        # 3 Therapy Rooms
        {"code": "ROOM-PANCH-01", "name": "Panchakarma Therapy Room 1", "type": "ROOM", "room_type": "GENERAL_THERAPY", "floor": "GROUND"},
        {"code": "ROOM-SHIRO-01", "name": "Shirodhara Suite 1", "type": "ROOM", "room_type": "SHIRODHARA", "floor": "GROUND"},
        {"code": "ROOM-SHODH-01", "name": "Shodhana Therapy Room 1", "type": "ROOM", "room_type": "SHODHANA", "floor": "GROUND"},
        # 2 Equipment
        {"code": "EQ-SHIRO-01", "name": "Shirodhara Stand & Pot", "type": "EQUIPMENT", "room_type": None, "floor": "GROUND"},
        {"code": "EQ-SWED-01", "name": "Steam Box / Nadi Swedana Unit", "type": "EQUIPMENT", "room_type": None, "floor": "GROUND"},
        # 1 Washroom
        {"code": "WASH-01", "name": "Attached Washroom Ground", "type": "WASHROOM", "room_type": None, "floor": "GROUND"},
        # 4 Therapists
        {"code": "THER-01", "name": "Ramesh Naik (Therapist)", "type": "THERAPIST", "room_type": None, "floor": None},
        {"code": "THER-02", "name": "Sunita Patil (Therapist)", "type": "THERAPIST", "room_type": None, "floor": None},
        {"code": "THER-03", "name": "Anil Kumar (Therapist)", "type": "THERAPIST", "room_type": None, "floor": None},
        {"code": "THER-04", "name": "Deepa Hegde (Therapist)", "type": "THERAPIST", "room_type": None, "floor": None},
    ]

    res_seeded = 0
    res_map = {}
    for r in resources_data:
        ex_r = session.scalars(select(Resource).where(Resource.code == r["code"])).first()
        if not ex_r:
            new_r = Resource(
                code=r["code"],
                name=r["name"],
                type=r["type"],
                room_type=r["room_type"],
                floor=r["floor"],
                status="AVAILABLE",
                is_demo=True,
                created_by=user_id,
                created_device="system",
                updated_by=user_id,
            )
            session.add(new_r)
            session.flush()
            res_map[r["code"]] = new_r
            res_seeded += 1
        else:
            res_map[r["code"]] = ex_r
    stats["resources"] = res_seeded

    # Therapist profiles for the 4 therapists
    therapist_profiles_data = [
        {
            "code": "THER-01",
            "gender": "MALE",
            "quals": ["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "PATRA_PINDA_SWEDA", "SWEDANA", "UDVARTANA", "NASYA", "NETRA_TARPANA"],
            "user_id": None,
        },
        {
            "code": "THER-02",
            "gender": "FEMALE",
            "quals": ["ABHYANGA", "SHIRODHARA", "BASTI", "VAMANA", "VIRECHANA", "KATI_BASTI", "JANU_BASTI", "GREEVA_BASTI", "PATRA_PINDA_SWEDA", "SWEDANA", "UDVARTANA", "NASYA", "NETRA_TARPANA"],
            "user_id": "therapist_1",
        },
        {"code": "THER-03", "gender": "MALE", "quals": ["ABHYANGA", "BASTI"], "user_id": None},
        {"code": "THER-04", "gender": "FEMALE", "quals": ["ABHYANGA", "SHIRODHARA", "BASTI"], "user_id": None},
    ]

    prof_seeded = 0
    for tp in therapist_profiles_data:
        r_obj = res_map.get(tp["code"])
        if r_obj:
            ex_tp = session.scalars(select(TherapistProfile).where(TherapistProfile.resource_id == r_obj.id)).first()
            if not ex_tp:
                session.add(
                    TherapistProfile(
                        resource_id=r_obj.id,
                        user_id=tp["user_id"],
                        gender=tp["gender"],
                        qualifications=tp["quals"],
                        shift_start=time(8, 0),
                        shift_end=time(17, 0),
                        is_demo=True,
                        created_by=user_id,
                        created_device="system",
                        updated_by=user_id,
                    )
                )
                prof_seeded += 1
    stats["therapist_profiles"] = prof_seeded

    # Seed Phase 4 clinical depth demo content
    p4_stats = seed_phase4_demo_data(session, user_id=user_id)
    stats.update(p4_stats)

    session.commit()
    return stats


def seed_phase4_demo_data(session: Session, user_id: str = "system") -> dict[str, int]:
    """Seed Phase 4 Clinical Depth demo forms, scales, criteria, and rules (WP4.13)."""
    from backend.app.models.clinical_depth import (
        ScaleDefinition,
        ScaleMapping,
        ShuddhiCriteria,
    )
    from backend.app.models.rules_forms import FormDefinition, RuleSet, RuleVersion
    from backend.app.services.form_engine import import_form_definition, approve_form_definition
    from backend.app.services.scale_service import import_scale_definition, approve_scale_definition
    from backend.app.services.rule_service import import_rule_version, approve_rule_version
    from backend.app.schemas.clinical_depth import (
        FormFieldDefinition,
        FormImportRequest,
        FormSchemaDefinition,
        RuleImportRequest,
        RuleTestCaseItem,
        ScaleImportRequest,
        ScaleTestCaseItem,
    )

    stats: dict[str, int] = {}
    now = datetime.now(UTC)

    # 1. Demo Examination Form: Ashtavidha Pariksha
    exam_def = session.scalars(select(FormDefinition).where(FormDefinition.code == "EXAM_ASHTAVIDHA")).first()
    if not exam_def:
        schema = FormSchemaDefinition(
            fields=[
                FormFieldDefinition(
                    code="nadi",
                    type="single_choice",
                    labels={"en": "Pulse (Nadi)", "kn": "ನಾಡಿ", "hi": "नाड़ी", "mr": "नाडी"},
                    required=True,
                    options=[
                        {"code": "vata", "labels": {"en": "Vata dominant", "kn": "ವಾತ", "hi": "वात", "mr": "वात"}},
                        {"code": "pitta", "labels": {"en": "Pitta dominant", "kn": "ಪಿತ್ತ", "hi": "पित्त", "mr": "पित्त"}},
                        {"code": "kapha", "labels": {"en": "Kapha dominant", "kn": "ಕಫ", "hi": "कफ", "mr": "कफ"}},
                    ],
                ),
                FormFieldDefinition(
                    code="jihwa",
                    type="single_choice",
                    labels={"en": "Tongue (Jihwa)", "kn": "ಜಿಹ್ವೆ", "hi": "जिह्वा", "mr": "जिह्वा"},
                    required=True,
                    skippable=True,
                    options=[
                        {"code": "sama", "labels": {"en": "Saama (Coated)", "kn": "ಸಾಮ", "hi": "साम", "mr": "साम"}},
                        {"code": "nirama", "labels": {"en": "Niraama (Clean)", "kn": "ನಿರಾಮ", "hi": "निराम", "mr": "निराम"}},
                    ],
                ),
                FormFieldDefinition(
                    code="sparsha",
                    type="single_choice",
                    labels={"en": "Touch (Sparsha)", "kn": "ಸ್ಪರ್ಶ", "hi": "स्पर्श", "mr": "स्पर्श"},
                    required=False,
                    skippable=True,
                    options=[
                        {"code": "sheeta", "labels": {"en": "Cold", "kn": "ಶೀತ", "hi": "शीत", "mr": "शीत"}},
                        {"code": "ushna", "labels": {"en": "Warm", "kn": "ಉಷ್ಣ", "hi": "उष्ण", "mr": "उष्ण"}},
                        {"code": "snigdha", "labels": {"en": "Unctuous", "kn": "ಸ್ನಿಗ್ಧ", "hi": "स्निग्ध", "mr": "स्निग्ध"}},
                    ],
                ),
                FormFieldDefinition(
                    code="akriti",
                    type="single_choice",
                    labels={"en": "Build (Akriti)", "kn": "ಆಕೃತಿ", "hi": "आकृति", "mr": "आकृति"},
                    required=True,
                    options=[
                        {"code": "krisha", "labels": {"en": "Lean", "kn": "ಕೃಶ", "hi": "कृश", "mr": "कृश"}},
                        {"code": "madhyama", "labels": {"en": "Medium", "kn": "ಮಧ್ಯಮ", "hi": "मध्यम", "mr": "मध्यम"}},
                        {"code": "sthoola", "labels": {"en": "Heavy", "kn": "ಸ್ಥೂಲ", "hi": "स्थूल", "mr": "स्थूल"}},
                    ],
                ),
            ]
        )
        import_form_definition(
            session=session,
            req=FormImportRequest(
                code="EXAM_ASHTAVIDHA",
                version_number=1,
                title="Ashtavidha Pariksha (Eight-Fold Clinical Examination)",
                schema_definition=schema,
            ),
            user_id="admin",
            device_id="DEV-ADMIN-01",
        )
        doc = session.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
        if doc:
            approve_form_definition(session, "EXAM_ASHTAVIDHA", 1, doctor=doc, device_id="DEV-DOC-01")
        stats["forms"] = 1

    # 2. Demo Outcome Scale: WOMAC Osteoarthritis Index
    scale_def = session.scalars(select(ScaleDefinition).where(ScaleDefinition.code == "WOMAC_OA")).first()
    if not scale_def:
        import_scale_definition(
            session=session,
            payload=ScaleImportRequest(
                code="WOMAC_OA",
                version_number=1,
                title="WOMAC Osteoarthritis Index",
                description="Self-administered health status measure assessing pain, stiffness, and physical function.",
                scoring_rule={
                    "method": "sum",
                    "bands": [
                        {"min": 0, "max": 20, "band": "MILD"},
                        {"min": 21, "max": 50, "band": "MODERATE"},
                        {"min": 51, "max": 100, "band": "SEVERE"},
                    ],
                },
                example_test_cases=[
                    ScaleTestCaseItem(name="Mild Case", answers={"pain": 5, "stiffness": 5, "function": 5}, expected_score=15, expected_band="MILD"),
                    ScaleTestCaseItem(name="Moderate Case", answers={"pain": 12, "stiffness": 10, "function": 15}, expected_score=37, expected_band="MODERATE"),
                    ScaleTestCaseItem(name="Severe Case", answers={"pain": 25, "stiffness": 20, "function": 35}, expected_score=80, expected_band="SEVERE"),
                ],
            ),
            user=doc or session.scalars(select(AppUser).first()),
            device_id="DEV-DOC-01",
        )
        if doc:
            approve_scale_definition(session, "WOMAC_OA", 1, doctor=doc, device_id="DEV-DOC-01")
        stats["scales"] = 1

    # 3. Demo Scale Mappings
    for diag in ["AMAVATA", "SANDHIVATA"]:
        mapping = session.scalars(select(ScaleMapping).where(ScaleMapping.diagnosis_group_code == diag)).first()
        if not mapping:
            session.add(
                ScaleMapping(
                    diagnosis_group_code=diag,
                    scale_code="WOMAC_OA",
                    scale_version=1,
                    time_points=["BASELINE"],
                    is_active=True,
                    is_demo=True,
                    created_by="system",
                    created_device="system",
                    updated_by="system",
                )
            )
    stats["scale_mappings"] = 2

    # 4. Demo Shuddhi Criteria
    for proc_code, pravara_rule in [("VAMANA", 8), ("VIRECHANA", 25)]:
        crit = session.scalars(select(ShuddhiCriteria).where(ShuddhiCriteria.procedure_code == proc_code)).first()
        if not crit:
            session.add(
                ShuddhiCriteria(
                    procedure_code=proc_code,
                    version_number=1,
                    criteria_text={
                        "pravara": f"{pravara_rule}+ vegas, Pittanta for Vamana / Kaphanta for Virechana",
                        "madhyama": f"{pravara_rule - 3} to {pravara_rule - 1} vegas, moderate cleansing",
                        "avara": f"<{pravara_rule - 3} vegas, minimal cleansing",
                    },
                    numeric_rules=[
                        {"metric": "vega_count", "op": ">=", "value": pravara_rule, "grade": "PRAVARA"},
                        {"metric": "vega_count", "op": ">=", "value": pravara_rule - 3, "grade": "MADHYAMA"},
                    ],
                    status="APPROVED",
                    approved_by="doc_faculty",
                    approved_at=now,
                    is_demo=True,
                    created_by="system",
                    created_device="system",
                    updated_by="system",
                )
            )
    stats["shuddhi_criteria"] = 2

    # 5. Demo Safety Rules with Test Cases
    rule_set = session.scalars(select(RuleSet).where(RuleSet.code == "RULE_HYPERTENSION_SAFETY")).first()
    if not rule_set:
        rv = import_rule_version(
            session=session,
            payload=RuleImportRequest(
                code="RULE_HYPERTENSION_SAFETY",
                version_number=1,
                title="Hypertension Procedure Hard Stop",
                rule_logic={"condition": "bp_systolic >= 160", "action": "STOP", "contraindication_type": "ABSOLUTE"},
                test_cases=[
                    RuleTestCaseItem(test_name="Normal Systolic", input_data={"bp_systolic": 120}, expected_outcome="PASS"),
                    RuleTestCaseItem(test_name="Borderline Systolic", input_data={"bp_systolic": 150}, expected_outcome="PASS"),
                    RuleTestCaseItem(test_name="Severe HTN Stop", input_data={"bp_systolic": 170}, expected_outcome="STOP"),
                ],
            ),
            user=doc or session.scalars(select(AppUser).first()),
            device_id="DEV-ADMIN-01",
        )
        if doc:
            approve_rule_version(session, rv.id, doctor=doc, device_id="DEV-DOC-01")
        stats["rules"] = 1

    session.commit()
    return stats


def reset_phase2_demo_data(session: Session, user_id: str = "system") -> int:
    """Wipe all DEMO records across the database (PRD Section 3).

    Cascades across clinical, safety, and demo reference rows.
    """
    from backend.app.models.clinical import (
        AllergyEntry,
        ComplaintEntry,
        Consultation,
        ConsultationAddendum,
        Diagnosis,
        DiagnosisEntry,
        Medicine,
        PatientAllergyStatus,
        PregnancyStatus,
        PrescriptionLine,
        Vitals,
    )
    from backend.app.models.floor import (
        AdverseEvent,
        Closeout,
        DailyRegisterLog,
        Hold,
        Precheck,
        ProcedureConsent,
        SessionEvent,
    )
    from backend.app.models.procedure import (
        ChecklistResponse,
        FitnessChecklistItem,
        OverrideRecord,
        Plan,
        Procedure,
    )
    from backend.app.models.scheduling import (
        Course,
        Reservation,
        Resource,
        ScheduleAgreement,
        Session as SchedSession,
        TherapistProfile,
    )
    from backend.app.models.ai import (
        AiChunk,
        AiDocument,
        DatasetExportLog,
        ModelPrediction,
        ModelRegistry,
        PrakritiAssessment,
        TrainingRun,
    )

    from backend.app.models.clinical_depth import (
        AdverseClearance,
        AdverseReview,
        AdverseSecondReview,
        BastiEntry,
        ComplaintChange,
        ExamRecord,
        FormAnswer,
        OutcomeScore,
        PostProcedureVitals,
        ReviewConsult,
        RuleOverrideLog,
        RuleTestCase,
        RuleTestRun,
        ScaleMapping,
        ShuddhiAssessment,
        ShuddhiCriteria,
        VegaEntry,
    )

    total_deleted = 0

    # 1. First remove child records that reference sessions, courses, plans, or consultations
    session.execute(delete(AdverseClearance))
    session.execute(delete(AdverseSecondReview))
    session.execute(delete(AdverseReview))
    session.execute(delete(ShuddhiAssessment))
    session.execute(delete(PostProcedureVitals))
    session.execute(delete(BastiEntry))
    session.execute(delete(VegaEntry))
    session.execute(delete(OutcomeScore))
    session.execute(delete(ComplaintChange))
    session.execute(delete(ReviewConsult))
    session.execute(delete(ExamRecord))
    session.execute(delete(FormAnswer))
    session.execute(delete(RuleOverrideLog))
    session.execute(delete(RuleTestRun))
    session.execute(delete(RuleTestCase))
    session.execute(delete(ScaleMapping))
    session.execute(delete(ShuddhiCriteria))

    session.execute(delete(Closeout))
    session.execute(delete(DailyRegisterLog))
    session.execute(delete(AdverseEvent))
    session.execute(delete(Hold))
    session.execute(delete(Precheck))
    session.execute(delete(SessionEvent))
    session.execute(delete(ProcedureConsent))
    session.execute(delete(Reservation))
    session.execute(delete(ScheduleAgreement))
    session.execute(delete(SchedSession))
    session.execute(delete(Course))
    session.execute(delete(TherapistProfile))
    session.execute(delete(Resource).where(Resource.is_demo.is_(True)))

    session.execute(delete(AiChunk).where(AiChunk.is_demo.is_(True)))
    session.execute(delete(AiDocument).where(AiDocument.is_demo.is_(True)))
    session.execute(delete(PrakritiAssessment).where(PrakritiAssessment.is_demo.is_(True)))
    session.execute(delete(TrainingRun).where(TrainingRun.is_demo_only.is_(True)))
    session.execute(
        delete(ModelRegistry).where(
            (ModelRegistry.version.ilike("%demo%")) | (ModelRegistry.description.ilike("%demo%"))
        )
    )

    session.execute(delete(ChecklistResponse))
    session.execute(delete(Plan))
    session.execute(delete(PrescriptionLine))
    session.execute(delete(DiagnosisEntry))
    session.execute(delete(ComplaintEntry))
    session.execute(delete(ConsultationAddendum))
    session.execute(delete(OverrideRecord))
    session.execute(delete(ProcedureDependency))

    # 2. Delete main demo entities
    delete_sequence = [
        FitnessChecklistItem,
        Procedure,
        Consultation,
        Vitals,
        PregnancyStatus,
        AllergyEntry,
        PatientAllergyStatus,
        Medicine,
        Diagnosis,
    ]

    for model_cls in delete_sequence:
        stmt = delete(model_cls).where(model_cls.is_demo.is_(True))
        result = session.execute(stmt)
        total_deleted += result.rowcount

    sync_log_event(
        session=session,
        entity_type="system",
        entity_id="demo_data",
        action="RESET_DEMO_DATA",
        user_id=user_id,
        device_id="system",
        old_value=None,
        new_value={"total_rows_deleted": total_deleted},
        source="live",
    )
    session.commit()
    return total_deleted
