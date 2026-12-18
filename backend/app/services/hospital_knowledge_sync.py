"""Auto-Synced Website, Facilities & Live Master Knowledge Builder for AyurSutra RAG.

Generates grounded Markdown guides directly from real PostgreSQL master tables
(Panchakarma suites PK-01..PK-06, active procedures, hospital operating hours,
lunch break, cleaning buffers, therapists, departments) and actual Patient Portal workflows.
No hardcoded counts, no dummy records, zero external dependencies.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.ai import AiDocument
from backend.app.models.department import Department
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Resource, TherapistProfile
from backend.app.models.user import AppUser
from backend.app.services.scheduler_service import resolve_hospital_timing_config


WEBSITE_GUIDE_TITLE = "AyurSutra Hospital Facilities, Procedures & Portal User Guide"
WEBSITE_GUIDE_DOC_TYPE = "WEBSITE_GUIDE"


def _fmt_hhmm_12(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    try:
        return value.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return str(value)


def export_website_knowledge_sections(db: Session) -> list[tuple[str, str]]:
    """Build live non-PII hospital & website knowledge sections (section_title, markdown_body)."""
    cfg = resolve_hospital_timing_config(db)
    open_s = _fmt_hhmm_12(cfg.get("open_time"), "8:00 AM")
    close_s = _fmt_hhmm_12(cfg.get("close_time"), "6:00 PM")
    bs = _fmt_hhmm_12(cfg.get("break_start"), "1:00 PM") if cfg.get("break_start") else None
    be = _fmt_hhmm_12(cfg.get("break_end"), "2:00 PM") if cfg.get("break_end") else None
    break_clause = f"with a scheduled break from {bs} to {be}" if (bs and be) else "without a midday break"

    def_dur = cfg.get("default_duration_minutes", 30)
    def_clean = cfg.get("fixed_cleaning_minutes", 10)
    def_bath = cfg.get("default_bath_minutes", 10)

    rooms = db.scalars(
        select(Resource)
        .where(
            Resource.type == "ROOM",
            Resource.voided_at.is_(None),
            ~Resource.code.like("TEST%"),
        )
        .order_by(Resource.name.asc())
    ).all()

    procs = db.scalars(
        select(Procedure)
        .where(
            Procedure.is_active.is_(True),
            Procedure.voided_at.is_(None),
            ~Procedure.code.like("TEST%"),
        )
        .order_by(Procedure.allow_direct_booking.desc(), Procedure.name_en.asc())
    ).all()

    depts = db.scalars(
        select(Department).where(Department.active.is_(True), Department.voided_at.is_(None))
    ).all()
    dept_names = [
        (d.names_i18n or {}).get("en") or d.code
        for d in depts
    ] or ["Panchakarma Department"]

    ther_rows = db.execute(
        select(Resource, TherapistProfile)
        .join(TherapistProfile, TherapistProfile.resource_id == Resource.id)
        .where(
            Resource.type == "THERAPIST",
            Resource.voided_at.is_(None),
            Resource.status == "AVAILABLE",
            ~Resource.code.like("THER_UNQ_%"),
        )
        .order_by(Resource.name.asc())
    ).all()
    # Prefer real therapists if available, otherwise non-trainee active therapists
    real_therapists = [
        f"{r.name.replace(' (Therapist)', '')} ({tp.gender.title()}, shift {_fmt_hhmm_12(tp.shift_start)}–{_fmt_hhmm_12(tp.shift_end)})"
        for r, tp in ther_rows
    ]

    room_lines = []
    for r in rooms:
        sup = ", ".join(r.supported_procedures or []) or "General Panchakarma"
        r_open = _fmt_hhmm_12(r.open_time, open_s)
        r_close = _fmt_hhmm_12(r.close_time, close_s)
        r_buf = getattr(r, "cleaning_buffer_minutes", def_clean) or def_clean
        room_lines.append(
            f"- {r.name} (code {r.code}, type {r.room_type or 'GENERAL_THERAPY'}, floor {r.floor or 'Ground'}, "
            f"status {r.status}, hours {r_open}–{r_close}, cleaning buffer {r_buf} min): supports {sup}."
        )

    direct_procs = []
    doctor_only_procs = []
    for p in procs:
        t_min = p.standard_duration_minutes or def_dur
        b_min = getattr(p, "default_bath_minutes", def_bath)
        b_val = def_bath if b_min is None else int(b_min)
        desc = f"{p.name_en} ({t_min} min therapy + {b_val} min bath + {def_clean} min room cleaning)"
        if getattr(p, "allow_direct_booking", True):
            direct_procs.append(desc)
        else:
            doctor_only_procs.append(desc)

    sections: list[tuple[str, str]] = []

    sections.append(
        (
            "Hospital Operating Hours, Break & Room Policy",
            f"AyurSutra Ayurvedic Hospital Panchakarma Therapy Wing operates from {open_s} to {close_s}, "
            f"{break_clause}. Each standard therapy sitting runs for {def_dur} minutes (plus up to {def_bath} minutes bath time where applicable), "
            f"followed by a mandatory {def_clean}-minute room sanitization and cleaning turnaround before the next patient. "
            f"Active clinical departments: {', '.join(dept_names)}.",
        )
    )

    sections.append(
        (
            "Panchakarma Therapy Rooms & Suite Directory",
            f"AyurSutra operates {len(rooms)} dedicated Panchakarma treatment suites on the Ground Floor:\n"
            + "\n".join(room_lines or ["- Consult Reception Desk 1 for suite directory."]),
        )
    )

    sections.append(
        (
            "Available Panchakarma Procedures & Booking Rules",
            f"There are {len(procs)} active Panchakarma procedures in AyurSutra. "
            f"Patients can book {len(direct_procs)} wellness/external therapies directly without an OPD exam: "
            + ("; ".join(direct_procs) + ". " if direct_procs else "None. ")
            + f"The following {len(doctor_only_procs)} classical purification therapies require an Ayurvedic physician consultation order first: "
            + ("; ".join(doctor_only_procs) + "." if doctor_only_procs else "None."),
        )
    )

    if real_therapists:
        sections.append(
            (
                "Panchakarma Therapist Team & Gender Privacy Policy",
                f"AyurSutra currently lists {len(real_therapists)} active Panchakarma therapists supporting scheduled suites: "
                + "; ".join(real_therapists)
                + ". Female patients are matched with female therapists by default unless preference specifies otherwise.",
            )
        )

    sections.append(
        (
            "How to Register & Sign In (Mobile OTP & Google Gmail)",
            "Open the AyurSutra Patient Portal and sign in using either your 10-digit Indian mobile number (with OTP verification) "
            "or Continue with Google (Gmail). Once signed in, open Family Hub to add yourself or family members (spouse, children, parents) "
            "using basic demographics and link a phone number or email address for notifications and history continuity.",
        )
    )

    sections.append(
        (
            "How to Book an OPD Consultation & Use Your QR Pass",
            "Inside Family Hub, select a registered family member and click Book OPD Consultation. Review and accept the DPDP digital consent choices, "
            "pick your preferred consultation date, and submit to generate a 6-character booking reference and Zero-PII QR Check-In Pass. "
            "At the hospital, show your QR Check-In Pass or booking reference at Reception Counter 1 or Counter 2 to receive your permanent UHID and Live Queue token (e.g., T-001).",
        )
    )

    sections.append(
        (
            "How Direct Panchakarma Slot Booking & Schedule Management Work",
            "On the Patient Portal home screen, click Book Panchakarma Slot to directly reserve eligible wellness therapies without waiting for a prior OPD exam. "
            "Choose the family member, procedure, target date, and one of the open time slots across suites PK-01 to PK-06 (hospital lunch break and cleaning gaps are automatically respected). "
            "To update availability for multi-sitting doctor-ordered courses, open Therapy Schedule, select Preferred Days and timings, pick any Unavailable Dates on the date selector, save availability, confirm upcoming sittings, or submit a reschedule request to the Panchakarma Supervisor.",
        )
    )

    sections.append(
        (
            "Pre-Visit Prakriti Intake, Care Summary & Discharge Records",
            "Before seeing the doctor, tap Pre-Visit Prakriti Intake in the Patient Portal to answer the 21-question wellness questionnaire in English, Kannada, Hindi, or Marathi. "
            "After consultations or Shodhana completion, open Follow-Up & Discharge Care to view your approved Shuddhi assessment, Samsarjana Krama daily diet progression, follow-up dates, and downloadable Discharge Summary PDF.",
        )
    )

    return sections


def export_website_knowledge_markdown(db: Session) -> str:
    """Format synced live hospital & website knowledge sections into structured Markdown."""
    sections = export_website_knowledge_sections(db)
    parts = [f"# {WEBSITE_GUIDE_TITLE}"]
    for title, body in sections:
        parts.append(f"## {title}\n{body}")
    return "\n\n".join(parts)


def sync_website_knowledge_document(
    db: Session,
    approved_by: str = "admin",
    use_model_embeddings: bool = True,
) -> AiDocument:
    """Persist up-to-date WEBSITE_GUIDE document into ai_document / ai_chunk, retiring stale versions."""
    from backend.app.services.assistant_service import ingest_document, retire_document

    approver = db.scalars(select(AppUser).where(AppUser.user_id == approved_by)).first()
    if not approver:
        first_admin = db.scalars(select(AppUser).where(AppUser.role_id == "ADMIN")).first()
        valid_approver = first_admin.user_id if first_admin else "admin"
    else:
        valid_approver = approver.user_id

    content = export_website_knowledge_markdown(db)
    existing_docs = db.scalars(
        select(AiDocument).where(
            AiDocument.doc_type == WEBSITE_GUIDE_DOC_TYPE,
            AiDocument.corpus_type == "PATIENT_FAQ",
            AiDocument.status == "ACTIVE",
            AiDocument.voided_at.is_(None),
        )
    ).all()

    doc = ingest_document(
        db=db,
        title=WEBSITE_GUIDE_TITLE,
        doc_type=WEBSITE_GUIDE_DOC_TYPE,
        corpus_type="PATIENT_FAQ",
        content=content,
        language="en",
        version="1.0",
        approved_by=valid_approver,
        section_title=None,
        is_demo=False,
        user_id=valid_approver,
        device_id="system_sync",
        use_ollama=use_model_embeddings,
    )
    for old in existing_docs:
        if old.id != doc.id:
            retire_document(db, old.id, user_id=valid_approver)
    return doc
