"""Live Read-Only Hospital & Patient-Scoped Portal Query Handlers for AyurSutra RAG.

Handles operational & personal portal queries safely from real Postgres state:
1. LIVE_SLOTS_AND_ROOMS:
   - Real Panchakarma suites (PK-01..PK-06), active procedures, break/closing hours,
     direct-booking eligibility, and live open slots via scheduler_service.generate_bookable_slots.
2. LIVE_MY_PORTAL_STATUS:
   - Strictly isolated to the authenticated PatientFamilyAccount's linked UHIDs:
     live OPD queue token, upcoming scheduled Panchakarma sessions, diet/Samsarjana plans,
     and follow-up dates. Zero cross-patient leakage and zero dummy data.
"""

from __future__ import annotations

import datetime
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.hospital_ops import DietPlan, FollowUpPlan
from backend.app.models.patient_app import PatientFamilyAccount, PatientFamilyMember, PatientPreregistration
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.visit import Visit
from backend.app.schemas.ai import AssistantQueryResponse, CitationChip
from backend.app.services.scheduler_service import generate_bookable_slots, resolve_hospital_timing_config, today_ist

LIVE_SYSTEM_DOC_ID = uuid.UUID("a1100000-0000-4000-8000-000000000001")


def _fmt_time_12(t: Any) -> str:
    if t is None:
        return ""
    if isinstance(t, str):
        parts = t.split(":")
        try:
            t = datetime.time(int(parts[0]), int(parts[1]))
        except Exception:
            return t
    return t.strftime("%I:%M %p").lstrip("0")


def _live_citation(section: str, passage_text: str) -> CitationChip:
    return CitationChip(
        document_title="AyurSutra Live Hospital Operations & Schedule",
        version="Live",
        section=section,
        chunk_id=LIVE_SYSTEM_DOC_ID,
        passage_text=passage_text,
    )


def _match_procedure(db: Session, query: str) -> Procedure | None:
    q_low = query.lower()
    procs = db.scalars(
        select(Procedure).where(Procedure.is_active.is_(True), Procedure.voided_at.is_(None), ~Procedure.code.like("TEST%"))
    ).all()
    for p in procs:
        code_space = p.code.lower().replace("_", " ")
        short_name = p.name_en.split("(")[0].strip().lower()
        if code_space in q_low or short_name in q_low:
            return p
    return None


def answer_live_rooms_and_slots(db: Session, query: str, language: str = "en") -> AssistantQueryResponse:
    """Answer live hospital room, procedure, timing, or open slot questions directly from Postgres."""
    q_low = query.lower()
    cfg = resolve_hospital_timing_config(db)
    open_s = _fmt_time_12(cfg["open_time"])
    close_s = _fmt_time_12(cfg["close_time"])
    bs = _fmt_time_12(cfg["break_start"]) if cfg.get("break_start") else None
    be = _fmt_time_12(cfg["break_end"]) if cfg.get("break_end") else None
    break_txt = f" with a lunch break from {bs} to {be}" if (bs and be) else ""

    rooms = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.voided_at.is_(None), ~Resource.code.like("TEST%")).order_by(Resource.name.asc())
    ).all()

    proc = _match_procedure(db, query)
    wants_slots = any(k in q_low for k in ("slot", "free", "available", "empty", "book", "open time", "tomorrow", "today", "morning", "afternoon", "evening"))
    target_date = today_ist() + datetime.timedelta(days=1) if "tomorrow" in q_low else today_ist()

    pk_match = re.search(r"\bpk-?0?([1-6])\b", q_low)
    wants_room_overview = any(k in q_low for k in ("how many", "all room", "all suite", "list room", "room directory"))

    # Direct-bookable vs doctor-ordered therapy catalog inquiry (exclude suite-specific or slot-time queries)
    wants_therapy_list = (
        not pk_match
        and not wants_room_overview
        and any(
            k in q_low
            for k in (
                "direct", "without doctor", "without a doctor", "which therap", "what therap",
                "what panchakarma therap", "which procedure", "what procedure", "list of therap", "therapies can i book",
            )
        )
        and not any(k in q_low for k in ("tomorrow", "today", "slot", "slots", "8:00", "9:00"))
    )
    if wants_therapy_list:
        all_procs = db.scalars(
            select(Procedure)
            .where(Procedure.is_active.is_(True), Procedure.voided_at.is_(None), ~Procedure.code.like("TEST%"))
            .order_by(Procedure.name_en.asc())
        ).all()
        direct_procs = [p for p in all_procs if getattr(p, "allow_direct_booking", False)]
        doc_procs = [p for p in all_procs if not getattr(p, "allow_direct_booking", False)]
        direct_list = ", ".join(
            f"{p.name_en.split('(')[0].strip()} ({p.standard_duration_minutes or 30}m)"
            for p in direct_procs
        )
        doc_list = ", ".join(p.name_en.split("(")[0].strip() for p in doc_procs)
        msg = (
            f"You can book {len(direct_procs)} Panchakarma wellness therapies directly without a prior doctor consultation: "
            f"{direct_list} ({open_s}–{close_s}{break_txt}, 10-min room cleaning buffer) [Source 1]. "
        )
        if doc_procs:
            msg += (
                f"Classical purification procedures requiring a physician consultation order first ({len(doc_procs)}): {doc_list}."
            )
        return AssistantQueryResponse(
            answer=msg,
            citations=[_live_citation("Live Panchakarma Procedure Directory", msg)],
            is_fallback=False,
            degraded_mode=False,
            outcome="ANSWERED",
            model_version="live-hospital-router",
            advisory_badge=True,
        )

    # Specific room inquiry (e.g. "PK-02" or "how many rooms")
    if pk_match and not wants_slots:
        pk_tag = f"PK-0{pk_match.group(1)}"
        matched_r = next((r for r in rooms if pk_tag in (r.name or "")), None)
        if matched_r:
            sup = ", ".join(matched_r.supported_procedures or [])
            prefix = (
                f"AyurSutra operates {len(rooms)} active Panchakarma suites on the Ground Floor ({open_s}–{close_s}{break_txt}). "
                if wants_room_overview
                else ""
            )
            summary = (
                f"{prefix}{matched_r.name} (Floor: {matched_r.floor or 'Ground'}, status: {matched_r.status}, "
                f"{matched_r.cleaning_buffer_minutes}-min cleaning buffer) supports: {sup} [Source 1]."
            )
            return AssistantQueryResponse(
                answer=summary,
                citations=[_live_citation(matched_r.name, summary)],
                is_fallback=False,
                degraded_mode=False,
                outcome="ANSWERED",
                model_version="live-hospital-router",
                advisory_badge=True,
            )

    # Specific slot availability inquiry
    if wants_slots and ("slot" in q_low or proc is not None or "tomorrow" in q_low or "today" in q_low or "free" in q_low):
        chosen_proc = proc
        if chosen_proc is None:
            chosen_proc = db.scalars(
                select(Procedure).where(Procedure.code == "ABHYANGA", Procedure.is_active.is_(True), Procedure.voided_at.is_(None))
            ).first()
        if chosen_proc and not getattr(chosen_proc, "allow_direct_booking", True):
            msg = (
                f"{chosen_proc.name_en} requires an Ayurvedic physician consultation order before scheduling [Source 1]. "
                f"You can book an OPD consultation in Family Hub, or directly book wellness therapies like Abhyanga, Shirodhara, or Kati Basti under Book Panchakarma Slot."
            )
            return AssistantQueryResponse(
                answer=msg,
                citations=[_live_citation("Doctor-Ordered Shodhana Policy", msg)],
                is_fallback=False,
                degraded_mode=False,
                outcome="ANSWERED",
                model_version="live-hospital-router",
                advisory_badge=True,
            )

        if chosen_proc:
            try:
                slot_data = generate_bookable_slots(db=db, target_date=target_date, procedure_code=chosen_proc.code, step_minutes=30)
                avail_slots = [
                    s for s in (slot_data.get("slots") or [])
                    if (s.get("available_room_count", 0) > 0 and s.get("available_therapist_count", 0) > 0) or s.get("available")
                ]
                date_lbl = f"{target_date.isoformat()}"
                if not avail_slots:
                    msg = (
                        f"No open slots remain for {chosen_proc.name_en} on {date_lbl} "
                        f"(operating hours {open_s}–{close_s}{break_txt}). Try another date in Book Panchakarma Slot [Source 1]."
                    )
                else:
                    picked: list[dict[str, Any]] = []
                    for sl in avail_slots:
                        if not picked or abs(int(sl["start_time"][:2]) * 60 + int(sl["start_time"][3:5]) - (int(picked[-1]["start_time"][:2]) * 60 + int(picked[-1]["start_time"][3:5]))) >= 60:
                            picked.append(sl)
                        if len(picked) >= 6:
                            break
                    slot_strs = [
                        f"{_fmt_time_12(sl['start_time'])} ({(sl.get('sample_room_name') or sl.get('room_name') or '').split('·')[0].strip()})"
                        for sl in picked
                    ]
                    msg = (
                        f"For {chosen_proc.name_en} on {date_lbl}, there are {len(avail_slots)} open time windows across {open_s}–{close_s}"
                        f"{break_txt}. Sample open times include: {', '.join(slot_strs)} [Source 1]. "
                        f"Open Book Panchakarma Slot on your home screen to reserve one directly."
                    )
                return AssistantQueryResponse(
                    answer=msg,
                    citations=[_live_citation(f"Live Slots ({chosen_proc.name_en})", msg)],
                    is_fallback=False,
                    degraded_mode=False,
                    outcome="ANSWERED",
                    model_version="live-hospital-router",
                    advisory_badge=True,
                )
            except Exception:
                pass

    # Room inventory overview
    room_summary = "; ".join(f"{r.name} ({r.status})" for r in rooms)
    msg = (
        f"AyurSutra currently operates {len(rooms)} active Panchakarma suites on the Ground Floor ({open_s} to {close_s}{break_txt}, "
        f"{cfg['fixed_cleaning_minutes']}-minute cleaning turnaround): {room_summary} [Source 1]."
    )
    return AssistantQueryResponse(
        answer=msg,
        citations=[_live_citation("Live Panchakarma Suites", msg)],
        is_fallback=False,
        degraded_mode=False,
        outcome="ANSWERED",
        model_version="live-hospital-router",
        advisory_badge=True,
    )


def answer_patient_portal_status(
    db: Session,
    patient_account: PatientFamilyAccount | None,
    query: str,
    language: str = "en",
) -> AssistantQueryResponse:
    """Safely summarize ONLY the authenticated patient's own live queue token, therapy sessions, diet & follow-ups."""
    if patient_account is None:
        msg = "Please sign in to the Patient Portal and ask from your authenticated session to check your personal token, therapy sittings, or follow-up status."
        return AssistantQueryResponse(
            answer=msg,
            citations=[],
            is_fallback=True,
            degraded_mode=False,
            outcome="FALLBACK",
            model_version="live-portal-guard",
            advisory_badge=True,
        )

    from backend.app.models.patient import PatientContact

    uhids: list[str] = []
    for mem in db.scalars(select(PatientFamilyMember).where(PatientFamilyMember.family_group_id == patient_account.id, PatientFamilyMember.voided_at.is_(None))).all():
        if mem.linked_uhid and mem.linked_uhid not in uhids:
            uhids.append(mem.linked_uhid)
    for pre in db.scalars(select(PatientPreregistration).where(PatientPreregistration.family_group_id == patient_account.id, PatientPreregistration.voided_at.is_(None))).all():
        if pre.linked_uhid and pre.linked_uhid not in uhids:
            uhids.append(pre.linked_uhid)
    clean_digits = re.sub(r"\D", "", patient_account.primary_phone or "")[-10:]
    if clean_digits:
        for ct in db.scalars(select(PatientContact).where(PatientContact.phone.like(f"%{clean_digits}"), PatientContact.voided_at.is_(None))).all():
            if ct.patient_uhid and ct.patient_uhid not in uhids:
                uhids.append(ct.patient_uhid)

    if not uhids:
        msg = "No registered patient profile is linked to your account yet. Open Family Hub and tap Register Patient first, then book an OPD consultation or Direct Panchakarma slot [Source 1]."
        return AssistantQueryResponse(
            answer=msg,
            citations=[_live_citation("Patient Family Hub Status", msg)],
            is_fallback=False,
            degraded_mode=False,
            outcome="ANSWERED",
            model_version="live-portal-router",
            advisory_badge=True,
        )

    q_low = query.lower()
    today_d = today_ist()
    parts: list[str] = []

    # 1. Check upcoming / published Panchakarma sessions
    if any(k in q_low for k in ("session", "sitting", "therapy", "schedule", "panchakarma", "room", "therapist", "appointment", "next", "reschedule", "book")):
        courses = db.scalars(select(Course).where(Course.patient_uhid.in_(uhids), Course.voided_at.is_(None), Course.status != "CANCELLED")).all()
        c_ids = [c.id for c in courses]
        if c_ids:
            upcoming = db.scalars(
                select(SchedSession)
                .where(
                    SchedSession.course_id.in_(c_ids),
                    SchedSession.session_date >= today_d,
                    SchedSession.status.in_(["PROPOSED", "SCHEDULED", "ARRIVED", "PRECHECK_PENDING", "READY", "IN_PROGRESS"]),
                    SchedSession.voided_at.is_(None),
                )
                .order_by(SchedSession.session_date.asc(), SchedSession.start_time.asc())
            ).all()
            if upcoming:
                nx = upcoming[0]
                rm = db.get(Resource, nx.room_id) if nx.room_id else None
                th = db.get(Resource, nx.therapist_id) if nx.therapist_id else None
                parts.append(
                    f"Your next Panchakarma sitting (#{nx.sitting_number}) is on {nx.session_date.isoformat()} "
                    f"from {_fmt_time_12(nx.start_time)} to {_fmt_time_12(nx.end_time)} "
                    f"in {rm.name if rm else 'your assigned suite'} with {th.name.replace(' (Therapist)', '') if th else 'Assigned Therapist'} "
                    f"(status: {nx.status}; {len(upcoming)} upcoming sitting(s) total)."
                )
            else:
                parts.append("You have no upcoming scheduled Panchakarma therapy sittings right now.")
        else:
            parts.append("You currently have no active Panchakarma therapy courses booked.")

    # 2. Check active today OPD Queue Token
    if any(k in q_low for k in ("queue", "token", "ahead", "opd", "counter", "waiting", "next")):
        start_today = datetime.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        active_v = db.scalars(
            select(Visit)
            .where(Visit.patient_uhid.in_(uhids), Visit.status.in_(["CHECKED_IN", "WAITING", "IN_CONSULTATION"]), Visit.check_in_time >= start_today, Visit.voided_at.is_(None))
            .order_by(Visit.check_in_time.desc())
        ).first()
        if active_v:
            parts.append(f"Your active OPD queue token today is T-{active_v.token_number:03d} (status: {active_v.status}). Check Live Queue on the home screen for updates.")
        elif not parts:
            parts.append("You do not have an active checked-in OPD queue token today.")

    # 3. Check diet / Samsarjana / follow-up
    if any(k in q_low for k in ("diet", "samsarjana", "shuddhi", "follow", "visit")):
        dp = db.scalars(select(DietPlan).where(DietPlan.patient_uhid.in_(uhids), DietPlan.voided_at.is_(None)).order_by(DietPlan.created_at.desc())).first()
        fu = db.scalars(select(FollowUpPlan).where(FollowUpPlan.patient_uhid.in_(uhids), FollowUpPlan.voided_at.is_(None)).order_by(FollowUpPlan.recommended_date.asc())).first()
        if dp:
            parts.append(f"Active diet plan: {dp.plan_type} (Shuddhi grade: {dp.shuddhi_grade or 'Recorded'}, {dp.duration_days} days, status: {dp.status}).")
        if fu:
            parts.append(f"Next recommended follow-up date: {fu.recommended_date.isoformat()} ({fu.status}).")
        if not dp and not fu and not parts:
            parts.append("No active diet plan or follow-up date is recorded yet. Check Follow-Up & Discharge Care after your visit.")

    if not parts:
        parts.append("Open Therapy Schedule, Live Queue, or Follow-Up & Discharge Care on your home screen to view your active appointments and progress.")

    ans = " ".join(parts) + " [Source 1]"
    return AssistantQueryResponse(
        answer=ans,
        citations=[_live_citation("Your Live Portal Records", " ".join(parts))],
        is_fallback=False,
        degraded_mode=False,
        outcome="ANSWERED",
        model_version="live-portal-router",
        advisory_badge=True,
    )
