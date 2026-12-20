import React, { useState, useEffect, useCallback } from "react";
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  RefreshCw,
  AlertCircle,
  AlertTriangle,
  Sparkles,
  CalendarClock,
} from "lucide-react";
import { patientApi } from "../services/api";
import { UnavailableDatesPicker } from "../components/UnavailableDatesPicker";

interface TherapyScheduleScreenProps {
  currentLang: string;
  onBack: () => void;
  onBookDirectSlot?: () => void;
}

const WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

const STATUS_LABELS: Record<string, string> = {
  PROPOSED: "Awaiting Schedule",
  PARTIAL: "Partially Scheduled",
  CLARIFICATION_REQUESTED: "Doctor Review Needed",
  SCHEDULED: "Scheduled",
  CONFIRMED: "Confirmed",
  ARRIVED: "Checked In",
  PRECHECK_PENDING: "Safety Check",
  READY: "Ready",
  IN_PROGRESS: "In Progress",
  IN_PROCEDURE: "In Progress",
  COMPLETED: "Completed",
  MISSED: "Missed",
  CANCELLED: "Cancelled",
  HOLD: "On Hold",
  PENDING: "Pending Review",
  APPROVED: "Approved",
  REJECTED: "Declined",
};

const formatPatientStatus = (status?: string | null): string => {
  if (!status) return "Unknown";
  const key = status.trim().toUpperCase();
  return STATUS_LABELS[key] || status.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
};

export const TherapyScheduleScreen: React.FC<TherapyScheduleScreenProps> = ({ onBack, onBookDirectSlot }) => {
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [data, setData] = useState<Awaited<ReturnType<typeof patientApi.getPanchakarmaSchedule>> | null>(null);

  // Patient Availability Form State
  const [showAvailForm, setShowAvailForm] = useState(false);
  const [selectedAvailUhid, setSelectedAvailUhid] = useState<string>("");
  const [availDays, setAvailDays] = useState<string[]>(["MON", "TUE", "WED", "THU", "FRI", "SAT"]);
  const [availStart, setAvailStart] = useState("08:00");
  const [availEnd, setAvailEnd] = useState("16:30");
  const [availBlockedDates, setAvailBlockedDates] = useState<string[]>([]);
  const [availNotes, setAvailNotes] = useState("");
  const [savingAvail, setSavingAvail] = useState(false);

  // Reschedule Request State
  const [reschedSessionId, setReschedSessionId] = useState<string | null>(null);
  const [reschedDate, setReschedDate] = useState("");
  const [reschedWindow, setReschedWindow] = useState("MORNING");
  const [reschedReason, setReschedReason] = useState("");
  const [submittingResched, setSubmittingResched] = useState(false);

  const loadSchedule = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const resp = await patientApi.getPanchakarmaSchedule();
      setData(resp);
      if (resp.availability) {
        setAvailDays(resp.availability.available_days || ["MON", "TUE", "WED", "THU", "FRI", "SAT"]);
        setAvailStart(resp.availability.preferred_start_time || "08:00");
        setAvailEnd(resp.availability.preferred_end_time || "16:30");
        setAvailBlockedDates(resp.availability.blocked_dates || []);
        setAvailNotes(resp.availability.notes || "");
        setSelectedAvailUhid((prev) => prev || resp.availability?.patient_uhid || resp.uhids?.[0] || "");
      } else if (resp.uhids?.length) {
        setSelectedAvailUhid((prev) => prev || resp.uhids[0]);
      }
    } catch (e: any) {
      setErrorMsg(e?.message || "Unable to load Panchakarma therapy schedule.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSchedule();
    const timer = window.setInterval(() => {
      patientApi
        .getPanchakarmaSchedule()
        .then((resp) => setData(resp))
        .catch(() => {});
    }, 15000);
    return () => window.clearInterval(timer);
  }, [loadSchedule]);

  const handleAcknowledge = async (sessionId: string) => {
    try {
      await patientApi.acknowledgePanchakarmaSession(sessionId);
      setNotice("Sitting slot confirmed! Thank you.");
      await loadSchedule();
    } catch (e: any) {
      setErrorMsg(e?.message || "Could not confirm sitting.");
    }
  };

  const handleSaveAvailability = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (availDays.length === 0) {
      setErrorMsg("Please select at least one available day of the week.");
      return;
    }
    if (availStart >= availEnd) {
      setErrorMsg("Preferred End time must be later than Preferred Start time.");
      return;
    }
    setSavingAvail(true);
    try {
      const saveResp = await patientApi.savePanchakarmaAvailability({
        patient_uhid: selectedAvailUhid || data?.availability?.patient_uhid || data?.uhids?.[0] || undefined,
        available_days: availDays,
        preferred_start_time: availStart,
        preferred_end_time: availEnd,
        blocked_dates: availBlockedDates,
        notes: availNotes || undefined,
      });
      const bookedConflicts = Number(saveResp?.conflicting_scheduled_count || 0);
      if (bookedConflicts > 0) {
        setNotice(
          `Availability saved & coordinator notified. ${bookedConflicts} already-booked sitting(s) fall outside your new timings and have been flagged for coordinator adjustment.`
        );
      } else {
        setNotice(
          "Availability preferences saved! Panchakarma Supervisor has been notified and pending sitting proposals now match your available days & timings."
        );
      }
      setShowAvailForm(false);
      await loadSchedule();
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to save availability preferences.");
    } finally {
      setSavingAvail(false);
    }
  };

  const handleSubmitReschedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reschedSessionId || reschedReason.trim().length < 3) {
      setErrorMsg("Please enter a brief reason (at least 3 characters).");
      return;
    }
    setSubmittingResched(true);
    setErrorMsg(null);
    try {
      await patientApi.submitRescheduleRequest(reschedSessionId, {
        preferred_date: reschedDate || undefined,
        preferred_window: reschedWindow,
        reason: reschedReason.trim(),
      });
      setNotice("Reschedule request submitted for Panchakarma Supervisor review.");
      setReschedSessionId(null);
      setReschedReason("");
      await loadSchedule();
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to submit reschedule request.");
    } finally {
      setSubmittingResched(false);
    }
  };

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-5">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-bold text-ayur-primary hover:text-ayur-dark cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Family Hub</span>
        </button>

        <div className="flex items-center gap-2">
          {onBookDirectSlot && (
            <button
              type="button"
              onClick={onBookDirectSlot}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-ayur-primary text-white text-xs font-bold cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Book Direct Slot</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowAvailForm((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-ayur-border text-xs font-bold text-ayur-primary hover:border-ayur-primary cursor-pointer"
          >
            <CalendarClock className="w-3.5 h-3.5" />
            <span>My Availability</span>
          </button>
          <button
            type="button"
            onClick={loadSchedule}
            className="p-2 rounded-xl bg-white border border-ayur-border text-ayur-dark cursor-pointer"
            title="Refresh"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      <div className="bg-white rounded-3xl p-5 border border-ayur-border shadow-xs">
        <h2 className="text-lg font-bold text-ayur-dark flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-ayur-primary" />
          <span>Panchakarma Therapy Schedule</span>
        </h2>
        <p className="text-xs text-ayur-muted mt-0.5">
          View prescribed Panchakarma sittings, prep guidelines, confirm attendance, or request a reschedule.
        </p>
      </div>

      {notice && (
        <div className="p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-bold underline cursor-pointer">
            OK
          </button>
        </div>
      )}

      {errorMsg && (
        <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {(data?.availability_conflicts_count ?? 0) > 0 && (
        <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-950 text-xs flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <div className="font-bold">
              {data?.availability_conflicts_count} upcoming sitting(s) fall outside your current availability
            </div>
            <div className="text-[11px] text-amber-900 mt-0.5">
              The Panchakarma Supervisor has been automatically notified to realign those sittings to your available days &amp; hours.
            </div>
          </div>
        </div>
      )}

      {!showAvailForm && data?.availability && (
        <div className="bg-white rounded-2xl p-4 border border-ayur-border text-xs flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-1">
            <div className="font-bold text-ayur-dark flex items-center gap-1.5">
              <CalendarClock className="w-3.5 h-3.5 text-ayur-primary" />
              <span>
                My Active Availability ({data.availability.patient_uhid}):{" "}
                <span className="text-ayur-primary">
                  {(data.availability.available_days || []).join(", ")} · {data.availability.preferred_start_time}–{data.availability.preferred_end_time}
                </span>
              </span>
            </div>
            {(data.availability.blocked_dates?.length ?? 0) > 0 && (
              <div className="text-[11px] text-ayur-muted">
                Unavailable dates: {data.availability.blocked_dates.join(", ")}
              </div>
            )}
            {(data.matching_dates?.length ?? 0) > 0 && (
              <div className="text-[11px] text-emerald-800">
                Next matching dates:{" "}
                {data.matching_dates!.slice(0, 4).map((d) => d.label).join(" · ")}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setShowAvailForm(true)}
            className="px-3 py-1.5 rounded-xl bg-ayur-raised hover:border-ayur-primary border border-ayur-border font-bold text-[11px] text-ayur-dark cursor-pointer"
          >
            Edit Availability
          </button>
        </div>
      )}

      {showAvailForm && (
        <form onSubmit={handleSaveAvailability} className="bg-white rounded-3xl p-5 border border-ayur-border space-y-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-bold text-sm text-ayur-dark">Preferred Days &amp; Timings</h3>
            {(data?.uhids?.length ?? 0) > 1 && (
              <select
                value={selectedAvailUhid}
                onChange={(e) => setSelectedAvailUhid(e.target.value)}
                className="px-2.5 py-1 rounded-lg border border-ayur-border bg-ayur-raised font-mono text-[11px]"
              >
                {data!.uhids.map((u) => (
                  <option key={u} value={u}>
                    Patient {u}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {WEEKDAYS.map((day) => {
              const on = availDays.includes(day);
              return (
                <button
                  key={day}
                  type="button"
                  onClick={() => setAvailDays((prev) => (on ? prev.filter((d) => d !== day) : [...prev, day]))}
                  className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                    on ? "bg-ayur-primary text-white" : "bg-ayur-raised text-ayur-dark"
                  }`}
                >
                  {day}
                </button>
              );
            })}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="font-bold text-ayur-dark">Preferred From</span>
              <input
                type="time"
                value={availStart}
                onChange={(e) => setAvailStart(e.target.value)}
                className="w-full px-3 py-1.5 rounded-xl border border-ayur-border"
              />
            </label>
            <label className="space-y-1">
              <span className="font-bold text-ayur-dark">Preferred To</span>
              <input
                type="time"
                value={availEnd}
                onChange={(e) => setAvailEnd(e.target.value)}
                className="w-full px-3 py-1.5 rounded-xl border border-ayur-border"
              />
            </label>
          </div>
          <UnavailableDatesPicker
            blockedDates={availBlockedDates}
            onChange={setAvailBlockedDates}
            availableDays={availDays}
            bookedDates={(data?.courses || []).flatMap((c) =>
              c.sessions
                .filter((s) => s.status !== "CANCELLED" && s.status !== "COMPLETED")
                .map((s) => s.session_date)
            )}
          />
          <label className="block space-y-1">
            <span className="font-bold text-ayur-dark">Notes for Coordinator</span>
            <input
              type="text"
              value={availNotes}
              onChange={(e) => setAvailNotes(e.target.value)}
              placeholder="Prefer female therapist / morning transport"
              className="w-full px-3 py-1.5 rounded-xl border border-ayur-border"
            />
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAvailForm(false)}
              className="px-3 py-1.5 rounded-xl bg-ayur-raised font-bold cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={savingAvail}
              className="px-4 py-1.5 rounded-xl bg-ayur-primary text-white font-bold cursor-pointer"
            >
              {savingAvail ? "Saving..." : "Save Availability"}
            </button>
          </div>
        </form>
      )}

      {loading && !data ? (
        <div className="p-8 bg-white rounded-3xl border border-ayur-border text-center text-xs text-ayur-muted">
          Loading therapy courses...
        </div>
      ) : !data?.courses?.length ? (
        <div className="p-8 bg-white rounded-3xl border border-dashed border-ayur-border text-center text-xs text-ayur-muted space-y-1">
          <p className="font-bold text-sm text-ayur-dark">No Panchakarma therapy courses scheduled yet</p>
          <p>
            Once an Ayurvedic physician prescribes Panchakarma during your OPD consultation, your treatment plan and sitting calendar will appear here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {data.courses.map((course) => {
            const pct = Math.min(100, Math.round(((course.completed_sittings || 0) / Math.max(1, course.total_sittings)) * 100));
            return (
            <div key={course.course_id} className="bg-white rounded-3xl p-5 border border-ayur-border shadow-xs space-y-4 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-ayur-dark">{course.procedure_name}</span>
                    <span className="px-2 py-0.5 rounded-full bg-ayur-raised font-bold text-[10px]">
                      {formatPatientStatus(course.status)}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 font-bold text-[10px]">
                      {course.booking_source === "DIRECT_PATIENT" ? "Direct Slot Booking" : "Doctor Ordered"}
                    </span>
                    {(course.availability_sync_status === "CONFLICT_WITH_AVAILABILITY" ||
                      course.availability_sync_status === "NEEDS_REPROPOSAL") && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-bold text-[10px]">
                        Realignment Pending
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-ayur-muted mt-0.5">
                    Patient: <strong>{course.patient_name}</strong> ({course.patient_uhid}) · Progress:{" "}
                    <strong>
                      {course.completed_sittings}/{course.total_sittings}
                    </strong>{" "}
                    sittings ({pct}%)
                  </div>
                </div>
                <span className="font-mono text-[10px] text-ayur-muted">{course.course_id}</span>
              </div>

              {/* Visual Treatment Progress Bar */}
              <div className="w-full h-2.5 rounded-full bg-ayur-raised overflow-hidden">
                <div
                  className="h-full bg-emerald-600 transition-all duration-500"
                  style={{ width: `${pct}%` }}
                />
              </div>

              {/* Therapy Progress Graph (Sitting-by-Sitting) */}
              {course.sessions.length > 0 && (() => {
                const ordered = [...course.sessions].sort((a, b) => a.sitting_number - b.sitting_number);
                const total = Math.max(course.total_sittings || ordered.length, 1);
                const W = 320;
                const H = 96;
                const padX = 24;
                const padY = 16;
                let completedSoFar = 0;
                const pts = ordered.map((s, idx) => {
                  const isDone = s.status === "COMPLETED";
                  if (isDone) completedSoFar += 1;
                  const pctVal = Math.min(100, Math.round((completedSoFar / total) * 100));
                  const x = ordered.length === 1 ? W / 2 : padX + (idx / (ordered.length - 1)) * (W - padX * 2);
                  const y = H - padY - (pctVal / 100) * (H - padY * 2);
                  const color =
                    s.status === "COMPLETED"
                      ? "#059669"
                      : s.status === "IN_PROCEDURE" || s.status === "IN_PROGRESS"
                      ? "#0284c7"
                      : s.status === "MISSED" || s.status === "CANCELLED"
                      ? "#dc2626"
                      : "#d97706";
                  return { s, x, y, pctVal, color };
                });
                const polyline = pts.map((p) => `${p.x},${p.y}`).join(" ");
                return (
                  <div className="p-3 rounded-2xl bg-white border border-ayur-border/70 space-y-1.5">
                    <div className="flex items-center justify-between text-[10px] font-bold text-ayur-muted">
                      <span>THERAPY PROGRESS GRAPH</span>
                      <span>{pct}% Completed ({course.completed_sittings}/{course.total_sittings})</span>
                    </div>
                    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-24 overflow-visible" role="img" aria-label="Therapy progress graph">
                      {[0, 50, 100].map((tick) => {
                        const ty = H - padY - (tick / 100) * (H - padY * 2);
                        return (
                          <g key={tick}>
                            <line x1={padX} y1={ty} x2={W - padX} y2={ty} stroke="#e2e8f0" strokeDasharray="3 3" strokeWidth="1" />
                            <text x={2} y={ty + 3} fontSize="8" fill="#64748b">{tick}%</text>
                          </g>
                        );
                      })}
                      {pts.length > 1 && (
                        <polyline fill="none" stroke="#059669" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" points={polyline} />
                      )}
                      {pts.map((p) => (
                        <g key={p.s.session_id}>
                          <circle cx={p.x} cy={p.y} r="4.5" fill={p.color} stroke="#ffffff" strokeWidth="1.5" />
                          <text x={p.x} y={H - 2} textAnchor="middle" fontSize="8" fill="#475569">#{p.s.sitting_number}</text>
                        </g>
                      ))}
                    </svg>
                    <div className="flex flex-wrap gap-3 text-[10px] text-ayur-muted pt-0.5">
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-600 inline-block" /> Completed</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-600 inline-block" /> In Progress</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-600 inline-block" /> Scheduled</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-red-600 inline-block" /> Missed</span>
                    </div>
                  </div>
                );
              })()}

              {course.next_step_summary && (
                <div className="p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-950 text-[11px] space-y-0.5">
                  <div className="font-extrabold uppercase text-[10px] text-emerald-700">What You Should Do Next</div>
                  <div className="font-semibold">{course.next_step_summary}</div>
                </div>
              )}

              {course.latest_progress_note && (
                <div className="p-3 rounded-2xl bg-sky-50 border border-sky-200 text-sky-950 text-[11px]">
                  <strong>Latest Therapist Progress Note:</strong> {course.latest_progress_note}
                </div>
              )}

              <div className="p-3 rounded-2xl bg-ayur-raised/60 border border-ayur-border/70 space-y-1 text-[11px]">
                <div>
                  <strong>Preparation:</strong> {course.prep_instructions}
                </div>
                <div>
                  <strong>Post-Care:</strong> {course.post_instructions}
                </div>
              </div>

              {course.sessions.length === 0 ? (
                <div className="text-[11px] text-amber-700 bg-amber-50 p-3 rounded-xl border border-amber-200">
                  Order received! Panchakarma Supervisor is assigning room and therapist slots. Use &quot;My Availability&quot; above to share your preferred timings.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {course.sessions.map((ses) => (
                    <div
                      key={ses.id}
                      className={`p-3.5 rounded-2xl border space-y-2 ${
                        ses.is_changed ? "bg-purple-50 border-purple-200" : "bg-[#fbfcfa] border-ayur-border"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-ayur-primary">Sitting #{ses.sitting_number}</span>
                          <span className="inline-flex items-center gap-1 font-semibold text-ayur-dark">
                            <Calendar className="w-3.5 h-3.5 text-ayur-primary" />
                            {ses.session_date}
                            {ses.weekday ? ` (${ses.weekday})` : ""}
                          </span>
                          <span className="inline-flex items-center gap-1 font-mono text-ayur-dark">
                            <Clock className="w-3.5 h-3.5 text-ayur-muted" />
                            {ses.start_time}–{ses.end_time}
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          {ses.matches_patient_availability === false && ses.status !== "COMPLETED" && ses.status !== "CANCELLED" && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                              Outside Saved Availability
                            </span>
                          )}
                          {ses.matches_patient_availability === true && ses.status !== "COMPLETED" && ses.status !== "CANCELLED" && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                              Matches Availability
                            </span>
                          )}
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-white border border-ayur-border">
                            {formatPatientStatus(ses.status)}
                          </span>
                        </div>
                      </div>
                      <div className="text-[11px] text-ayur-muted">
                        Room: <strong>{ses.room_name}</strong> · Therapist: <strong>{ses.therapist_name}</strong> ·{" "}
                        <span className="font-mono">
                          {ses.planned_duration_minutes ?? 30}m + {ses.planned_bath_minutes ?? 10}m bath{(ses.bath_extended_minutes ?? 0) > 0 ? `+${ses.bath_extended_minutes}m` : ""} + {ses.planned_cleaning_minutes ?? 10}m clean
                        </span>
                      </div>
                      {ses.therapist_progress_notes && (
                        <div className="text-[11px] text-sky-900 bg-sky-50 border border-sky-200 rounded-xl px-2.5 py-1.5">
                          <strong>Therapist ({ses.progress_rating || "ON_TRACK"}):</strong> {ses.therapist_progress_notes}
                        </div>
                      )}
                      {ses.patient_next_step && (
                        <div className="text-[11px] text-emerald-900 bg-emerald-50 border border-emerald-200 rounded-xl px-2.5 py-1.5">
                          <strong>Next Step:</strong> {ses.patient_next_step}
                        </div>
                      )}

                      {ses.status !== "COMPLETED" && ses.status !== "CANCELLED" && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          {ses.patient_acknowledged ? (
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold text-[11px]">
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              Confirmed Attendance
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleAcknowledge(ses.id)}
                              className="px-3 py-1.5 rounded-xl bg-ayur-primary text-white font-bold text-[11px] cursor-pointer"
                            >
                              Confirm Attendance
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setReschedSessionId(reschedSessionId === ses.id ? null : ses.id);
                              setReschedDate(ses.session_date);
                              setReschedReason("");
                            }}
                            className="px-3 py-1.5 rounded-xl border border-ayur-border bg-white text-ayur-dark font-bold text-[11px] cursor-pointer"
                          >
                            Request Reschedule
                          </button>
                        </div>
                      )}

                      {reschedSessionId === ses.id && (
                        <form onSubmit={handleSubmitReschedule} className="pt-2 border-t border-ayur-border space-y-2">
                          <div className="grid grid-cols-2 gap-2">
                            <input
                              type="date"
                              value={reschedDate}
                              onChange={(e) => setReschedDate(e.target.value)}
                              className="px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
                            />
                            <select
                              value={reschedWindow}
                              onChange={(e) => setReschedWindow(e.target.value)}
                              className="px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
                            >
                              <option value="MORNING">Morning</option>
                              <option value="AFTERNOON">Afternoon</option>
                              <option value="ANY">Flexible</option>
                            </select>
                          </div>
                          <input
                            type="text"
                            required
                            value={reschedReason}
                            onChange={(e) => setReschedReason(e.target.value)}
                            placeholder="Reason for reschedule request..."
                            className="w-full px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
                          />
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setReschedSessionId(null)}
                              className="px-3 py-1 rounded-lg bg-ayur-raised font-bold cursor-pointer"
                            >
                              Cancel
                            </button>
                            <button
                              type="submit"
                              disabled={submittingResched}
                              className="px-3 py-1 rounded-lg bg-ayur-primary text-white font-bold cursor-pointer"
                            >
                              {submittingResched ? "Sending..." : "Submit Request"}
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
            );
          })}
        </div>
      )}

      {data?.reschedule_requests && data.reschedule_requests.length > 0 && (
        <div className="bg-white rounded-3xl p-5 border border-ayur-border space-y-2 text-xs">
          <h3 className="font-bold text-sm text-ayur-dark">My Reschedule Requests</h3>
          {data.reschedule_requests.map((r) => (
            <div key={r.request_id} className="p-3 rounded-xl bg-ayur-raised/50 border border-ayur-border flex items-center justify-between gap-2">
              <div>
                <div className="font-bold text-ayur-dark">
                  Requested: {r.preferred_date || "Flexible"} ({r.preferred_window || "ANY"})
                </div>
                <div className="text-[11px] text-ayur-muted">Reason: {r.reason}</div>
                {r.review_notes && <div className="text-[11px] text-ayur-primary">Supervisor Note: {r.review_notes}</div>}
              </div>
              <span className="font-bold text-[10px] px-2 py-1 rounded-full bg-white border border-ayur-border">
                {formatPatientStatus(r.status)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
