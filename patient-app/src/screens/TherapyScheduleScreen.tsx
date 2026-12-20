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
  ChevronDown,
  TrendingUp,
  ShieldCheck,
} from "lucide-react";
import { patientApi } from "../services/api";
import { UnavailableDatesPicker } from "../components/UnavailableDatesPicker";
import { formatFriendlyDate } from "../utils/notificationOrganizer";

interface TherapyScheduleScreenProps {
  currentLang: string;
  onBack: () => void;
  onBookDirectSlot?: () => void;
}

type ScheduleData = Awaited<ReturnType<typeof patientApi.getPanchakarmaSchedule>>;
type CourseItem = ScheduleData["courses"][number];
type CourseSession = CourseItem["sessions"][number];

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

const WINDOW_LABELS: Record<string, string> = {
  MORNING: "Morning",
  AFTERNOON: "Afternoon",
  ANY: "Flexible",
};

const formatPatientStatus = (status?: string | null): string => {
  if (!status) return "Unknown";
  const key = status.trim().toUpperCase();
  return (
    STATUS_LABELS[key] ||
    status
      .replace(/_/g, " ")
      .toLowerCase()
      .replace(/\b\w/g, (c) => c.toUpperCase())
  );
};

const isClosedSession = (status?: string | null): boolean => {
  const key = (status || "").trim().toUpperCase();
  return key === "COMPLETED" || key === "MISSED" || key === "CANCELLED";
};

const getStatusBadgeClass = (status?: string | null): string => {
  const key = (status || "").trim().toUpperCase();
  if (["COMPLETED", "CONFIRMED", "READY", "APPROVED"].includes(key)) {
    return "bg-emerald-50 text-emerald-800 border-emerald-200";
  }
  if (["MISSED", "CANCELLED", "REJECTED"].includes(key)) {
    return "bg-rose-50 text-rose-700 border-rose-200";
  }
  if (["HOLD", "CLARIFICATION_REQUESTED", "PENDING"].includes(key)) {
    return "bg-amber-50 text-amber-800 border-amber-200";
  }
  if (["SCHEDULED", "PROPOSED", "PARTIAL", "IN_PROGRESS", "IN_PROCEDURE", "ARRIVED", "PRECHECK_PENDING"].includes(key)) {
    return "bg-sky-50 text-sky-800 border-sky-200";
  }
  return "bg-white text-ayur-dark border-ayur-border";
};

export const TherapyScheduleScreen: React.FC<TherapyScheduleScreenProps> = ({ onBack, onBookDirectSlot }) => {
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [data, setData] = useState<ScheduleData | null>(null);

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
      setNotice("Sitting confirmed! Thank you.");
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
      setErrorMsg("Preferred end time must be later than preferred start time.");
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
          `Availability saved & coordinator notified. ${bookedConflicts} already-booked sitting(s) fall outside your new timings and have been flagged for adjustment.`
        );
      } else {
        setNotice(
          "Availability preferences saved! The Panchakarma Supervisor has been notified and pending sitting proposals now match your available days & timings."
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

  const renderSession = (ses: CourseSession, opts: { isNext?: boolean; showActions?: boolean } = {}) => {
    const canAct = opts.showActions !== false && !isClosedSession(ses.status);
    const isReschedOpen = reschedSessionId === ses.id;
    const showTags =
      (ses.matches_patient_availability === false && canAct) ||
      (ses.matches_patient_availability === true && canAct) ||
      ses.is_changed;

    return (
      <details
        key={ses.id}
        open={opts.isNext || isReschedOpen || undefined}
        className={`rounded-2xl border overflow-hidden ${
          ses.is_changed
            ? "bg-purple-50 border-purple-200"
            : opts.isNext
              ? "bg-white border-emerald-300 shadow-xs"
              : "bg-[#fbfcfa] border-ayur-border"
        }`}
      >
        <summary className="px-3.5 py-3 cursor-pointer select-none">
          <span className="flex items-start justify-between gap-2">
            <span className="flex flex-wrap items-center gap-1.5">
              <span className="font-extrabold text-ayur-dark">Sitting #{ses.sitting_number}</span>
              {opts.isNext && canAct && (
                <span className="px-1.5 py-0.5 rounded-full bg-emerald-600 text-white text-[9px] font-extrabold uppercase tracking-wide">
                  Next
                </span>
              )}
              <span className="inline-flex items-center gap-1 font-semibold text-ayur-dark">
                <Calendar className="w-3.5 h-3.5 text-ayur-primary" />
                {formatFriendlyDate(ses.session_date)}
              </span>
              <span className="inline-flex items-center gap-1 font-mono text-ayur-dark">
                <Clock className="w-3.5 h-3.5 text-ayur-muted" />
                {ses.start_time}–{ses.end_time}
              </span>
            </span>
            <span className="flex items-center gap-1.5 shrink-0">
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${getStatusBadgeClass(
                  ses.status
                )}`}
              >
                {formatPatientStatus(ses.status)}
              </span>
              <ChevronDown className="details-chevron w-4 h-4 text-ayur-muted" />
            </span>
          </span>
          {showTags && (
            <span className="flex flex-wrap items-center gap-1.5 mt-1.5">
              {ses.matches_patient_availability === false && canAct && (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                  Outside saved availability
                </span>
              )}
              {ses.matches_patient_availability === true && canAct && (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Matches availability
                </span>
              )}
              {ses.is_changed && (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-purple-100 text-purple-800 border border-purple-200">
                  Rescheduled
                </span>
              )}
            </span>
          )}
        </summary>

        <div className="px-3.5 pb-3.5 pt-2.5 bg-white border-t border-ayur-border/60 space-y-2">
          <div className="text-[11px] text-ayur-muted leading-relaxed">
            <span>
              <strong className="text-ayur-dark">Room:</strong> {ses.room_name}
            </span>
            <span className="mx-1.5 text-ayur-border">·</span>
            <span>
              <strong className="text-ayur-dark">Therapist:</strong> {ses.therapist_name}
            </span>
            <span className="block mt-0.5">
              {ses.planned_duration_minutes ?? 30}m therapy + {ses.planned_bath_minutes ?? 10}m bath
              {(ses.bath_extended_minutes ?? 0) > 0 ? ` + ${ses.bath_extended_minutes}m` : ""} +{" "}
              {ses.planned_cleaning_minutes ?? 10}m cleanup
            </span>
          </div>

          {ses.therapist_progress_notes && (
            <div className="text-[11px] text-sky-900 bg-sky-50 border border-sky-200 rounded-xl px-2.5 py-1.5">
              <strong>Therapist ({formatPatientStatus(ses.progress_rating || "ON_TRACK")}):</strong>{" "}
              {ses.therapist_progress_notes}
            </div>
          )}

          {ses.patient_next_step && (
            <div className="text-[11px] text-emerald-900 bg-emerald-50 border border-emerald-200 rounded-xl px-2.5 py-1.5">
              <strong>Next Step:</strong> {ses.patient_next_step}
            </div>
          )}

          {canAct && (
            <div className="flex flex-wrap items-center gap-2 pt-0.5">
              {ses.patient_acknowledged ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold text-[11px]">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Attendance Confirmed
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
                  if (isReschedOpen) {
                    setReschedSessionId(null);
                  } else {
                    setReschedSessionId(ses.id);
                    setReschedDate(ses.session_date);
                    setReschedWindow("MORNING");
                    setReschedReason("");
                  }
                }}
                aria-expanded={isReschedOpen}
                className="px-3 py-1.5 rounded-xl border border-ayur-border bg-white text-ayur-dark font-bold text-[11px] cursor-pointer"
              >
                {isReschedOpen ? "Close Reschedule" : "Request Reschedule"}
              </button>
            </div>
          )}

          {isReschedOpen && (
            <form onSubmit={handleSubmitReschedule} className="pt-2 border-t border-ayur-border space-y-2">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <label className="space-y-0.5">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-ayur-muted">
                    Preferred new date
                  </span>
                  <input
                    type="date"
                    value={reschedDate}
                    onChange={(e) => setReschedDate(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-ayur-muted">
                    Preferred time
                  </span>
                  <select
                    value={reschedWindow}
                    onChange={(e) => setReschedWindow(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
                  >
                    <option value="MORNING">Morning</option>
                    <option value="AFTERNOON">Afternoon</option>
                    <option value="ANY">Flexible</option>
                  </select>
                </label>
              </div>
              <input
                type="text"
                required
                value={reschedReason}
                onChange={(e) => setReschedReason(e.target.value)}
                placeholder="Brief reason for reschedule request..."
                aria-label="Reason for reschedule request"
                className="w-full px-2.5 py-1.5 rounded-xl border border-ayur-border bg-white"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setReschedSessionId(null)}
                  className="px-3 py-1.5 rounded-lg bg-ayur-raised font-bold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingResched}
                  className="px-3 py-1.5 rounded-lg bg-ayur-primary text-white font-bold disabled:opacity-50 cursor-pointer"
                >
                  {submittingResched ? "Sending..." : "Submit Request"}
                </button>
              </div>
            </form>
          )}
        </div>
      </details>
    );
  };

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-5">
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-bold text-ayur-primary hover:text-ayur-dark cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Family Hub</span>
        </button>

        <button
          type="button"
          onClick={loadSchedule}
          className="p-2 rounded-xl bg-white border border-ayur-border text-ayur-dark cursor-pointer"
          title="Refresh"
          aria-label="Refresh therapy schedule"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
        </button>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3 px-1">
        <div className="min-w-0">
          <h2 className="text-lg font-extrabold text-ayur-dark flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-ayur-primary shrink-0" />
            <span>My Therapy Schedule</span>
          </h2>
          <p className="text-xs text-ayur-muted">
            Upcoming sittings, progress, and care instructions in one place.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onBookDirectSlot && (
            <button
              type="button"
              onClick={onBookDirectSlot}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-ayur-primary text-white text-xs font-bold cursor-pointer hover:bg-ayur-dark transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Book Direct Slot</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowAvailForm((v) => !v)}
            aria-expanded={showAvailForm}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-ayur-border text-xs font-bold text-ayur-primary hover:border-ayur-primary cursor-pointer"
          >
            <CalendarClock className="w-3.5 h-3.5" />
            <span>{showAvailForm ? "Close Availability" : "My Availability"}</span>
          </button>
        </div>
      </div>

      {notice && (
        <div className="p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center justify-between gap-2">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-bold underline cursor-pointer shrink-0">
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
              The Panchakarma Supervisor has been automatically notified to realign those sittings to your available days
              &amp; hours.
            </div>
          </div>
        </div>
      )}

      {!showAvailForm && data?.availability && (() => {
        const av = data.availability!;
        const days = av.available_days || [];
        const blocked = av.blocked_dates || [];
        const matching = data.matching_dates || [];
        return (
          <section className="bg-white rounded-2xl border border-ayur-border p-4 text-xs space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span className="p-2 rounded-xl bg-emerald-50 border border-emerald-200 text-ayur-primary shrink-0">
                  <CalendarClock className="w-4 h-4" />
                </span>
                <div className="min-w-0">
                  <div className="font-extrabold text-ayur-dark">My Active Availability</div>
                  <div className="text-[10px] font-semibold text-ayur-muted">{av.patient_uhid}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowAvailForm(true)}
                className="px-3 py-1.5 rounded-xl bg-ayur-raised hover:border-ayur-primary border border-ayur-border font-bold text-[11px] text-ayur-dark cursor-pointer shrink-0"
              >
                Edit Availability
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {days.map((day) => (
                <span
                  key={day}
                  className="px-2 py-0.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-bold"
                >
                  {day}
                </span>
              ))}
              <span className="px-2 py-0.5 rounded-lg bg-ayur-primary text-white text-[10px] font-bold">
                {av.preferred_start_time}–{av.preferred_end_time}
              </span>
              {blocked.length > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-bold">
                  {blocked.length} day{blocked.length > 1 ? "s" : ""} off
                </span>
              )}
            </div>

            {blocked.length > 0 && (
              <div className="text-[11px] text-ayur-muted leading-snug">
                <strong className="text-ayur-dark">Unavailable dates:</strong>{" "}
                {blocked.map((d) => formatFriendlyDate(d)).join(" · ")}
              </div>
            )}

            {matching.length > 0 && (
              <div className="rounded-xl bg-emerald-50/70 border border-emerald-100 px-3 py-2 text-[11px] text-emerald-900 leading-snug">
                <strong>Next matching dates:</strong> {matching.slice(0, 4).map((m) => m.label).join(" · ")}
              </div>
            )}

            {av.notes && (
              <div className="text-[11px] text-ayur-muted leading-snug">
                <strong className="text-ayur-dark">Coordinator note:</strong> {av.notes}
              </div>
            )}
          </section>
        );
      })()}

      {showAvailForm && (
        <form onSubmit={handleSaveAvailability} className="bg-white rounded-3xl p-5 border border-ayur-border space-y-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-bold text-sm text-ayur-dark">Preferred Days &amp; Timings</h3>
            {(data?.uhids?.length ?? 0) > 1 && (
              <select
                value={selectedAvailUhid}
                onChange={(e) => setSelectedAvailUhid(e.target.value)}
                className="px-2.5 py-1 rounded-lg border border-ayur-border bg-ayur-raised font-mono text-[11px]"
                aria-label="Select patient"
              >
                {data!.uhids.map((u) => (
                  <option key={u} value={u}>
                    Patient {u}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="space-y-1">
            <span className="font-bold text-ayur-dark">Days you can attend</span>
            <div className="flex flex-wrap gap-1.5">
              {WEEKDAYS.map((day) => {
                const on = availDays.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setAvailDays((prev) => (on ? prev.filter((d) => d !== day) : [...prev, day]))
                    }
                    className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                      on ? "bg-ayur-primary text-white" : "bg-ayur-raised text-ayur-dark"
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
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
              className="px-4 py-1.5 rounded-xl bg-ayur-primary text-white font-bold disabled:opacity-50 cursor-pointer"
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
            Once an Ayurvedic physician prescribes Panchakarma during your OPD consultation, your treatment plan and
            sitting calendar will appear here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {data.courses.map((course) => {
            const pct = Math.min(
              100,
              Math.round(((course.completed_sittings || 0) / Math.max(1, course.total_sittings)) * 100)
            );
            const orderedSessions = [...course.sessions].sort((a, b) => {
              const byDate = (a.session_date || "").localeCompare(b.session_date || "");
              if (byDate !== 0) return byDate;
              const byTime = (a.start_time || "").localeCompare(b.start_time || "");
              return byTime !== 0 ? byTime : a.sitting_number - b.sitting_number;
            });
            const upcomingSessions = orderedSessions.filter((s) => !isClosedSession(s.status));
            const closedSessions = orderedSessions.filter((s) => isClosedSession(s.status));
            const nextSessionId = upcomingSessions[0]?.id ?? null;
            const realignmentPending =
              course.availability_sync_status === "CONFLICT_WITH_AVAILABILITY" ||
              course.availability_sync_status === "NEEDS_REPROPOSAL";

            return (
              <section
                key={course.course_id}
                className="bg-white rounded-3xl p-5 border border-ayur-border shadow-xs space-y-4 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-base font-extrabold text-ayur-dark">{course.procedure_name}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full border font-bold text-[10px] ${getStatusBadgeClass(
                        course.status
                      )}`}
                    >
                      {formatPatientStatus(course.status)}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-bold text-[10px]">
                      {course.booking_source === "DIRECT_PATIENT" ? "Direct Slot" : "Doctor Ordered"}
                    </span>
                    {realignmentPending && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-bold text-[10px]">
                        Realignment Pending
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-ayur-muted">
                    {course.patient_name} · {course.completed_sittings}/{course.total_sittings} sittings completed
                  </div>
                </div>

                {/* Treatment Progress Summary */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-bold text-ayur-dark">Treatment Progress</span>
                    <span className="font-semibold text-ayur-muted">
                      <strong className="text-ayur-dark">
                        {course.completed_sittings}/{course.total_sittings}
                      </strong>{" "}
                      sittings · {pct}%
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-ayur-raised overflow-hidden">
                    <div
                      className="h-full bg-emerald-600 transition-all duration-500"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>

                {/* Primary action / next step */}
                {course.next_step_summary && (
                  <div className="p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-950 text-xs space-y-0.5">
                    <div className="font-extrabold uppercase text-[10px] text-emerald-700 tracking-wide">
                      What to do next
                    </div>
                    <div className="font-semibold">{course.next_step_summary}</div>
                  </div>
                )}

                {course.latest_progress_note && (
                  <div className="p-3 rounded-2xl bg-sky-50 border border-sky-200 text-sky-950 text-[11px]">
                    <strong>Therapist Note:</strong> {course.latest_progress_note}
                  </div>
                )}

                {/* Collapsible Progress Graph (auto-opens once >= 1 sitting is completed) */}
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
                    <details
                      open={(course.completed_sittings || 0) > 0}
                      className="rounded-2xl bg-ayur-raised/40 border border-ayur-border/80 overflow-hidden"
                    >
                      <summary className="px-3.5 py-2.5 text-[11px] font-bold text-ayur-dark flex items-center justify-between gap-2 cursor-pointer select-none">
                        <span className="flex items-center gap-1.5">
                          <TrendingUp className="w-3.5 h-3.5 text-ayur-primary" />
                          <span>Progress Graph</span>
                        </span>
                        <span className="flex items-center gap-2 text-emerald-700">
                          {pct}% completed
                          <ChevronDown className="details-chevron w-4 h-4 text-ayur-muted" />
                        </span>
                      </summary>
                      <div className="px-3.5 pb-3 pt-1 bg-white border-t border-ayur-border/60 space-y-1.5">
                        <svg
                          viewBox={`0 0 ${W} ${H}`}
                          className="w-full h-24 overflow-visible"
                          role="img"
                          aria-label="Therapy progress graph"
                        >
                          {[0, 50, 100].map((tick) => {
                            const ty = H - padY - (tick / 100) * (H - padY * 2);
                            return (
                              <g key={tick}>
                                <line
                                  x1={padX}
                                  y1={ty}
                                  x2={W - padX}
                                  y2={ty}
                                  stroke="#e2e8f0"
                                  strokeDasharray="3 3"
                                  strokeWidth="1"
                                />
                                <text x={2} y={ty + 3} fontSize="8" fill="#64748b">
                                  {tick}%
                                </text>
                              </g>
                            );
                          })}
                          {pts.length > 1 && (
                            <polyline
                              fill="none"
                              stroke="#059669"
                              strokeWidth="2.5"
                              strokeLinejoin="round"
                              strokeLinecap="round"
                              points={polyline}
                            />
                          )}
                          {pts.map((p) => (
                            <g key={p.s.session_id || p.s.id}>
                              <circle cx={p.x} cy={p.y} r="4.5" fill={p.color} stroke="#ffffff" strokeWidth="1.5" />
                              <text x={p.x} y={H - 2} textAnchor="middle" fontSize="8" fill="#475569">
                                #{p.s.sitting_number}
                              </text>
                            </g>
                          ))}
                        </svg>
                        <div className="flex flex-wrap gap-3 text-[10px] text-ayur-muted pt-0.5">
                          <span className="flex items-center gap-1">
                            <span className="w-2 h-2 rounded-full bg-emerald-600 inline-block" /> Completed
                          </span>
                          <span className="flex items-center gap-1">
                            <span className="w-2 h-2 rounded-full bg-sky-600 inline-block" /> In Progress
                          </span>
                          <span className="flex items-center gap-1">
                            <span className="w-2 h-2 rounded-full bg-amber-600 inline-block" /> Scheduled
                          </span>
                          <span className="flex items-center gap-1">
                            <span className="w-2 h-2 rounded-full bg-red-600 inline-block" /> Missed
                          </span>
                        </div>
                      </div>
                    </details>
                  );
                })()}

                {/* Collapsible Prep & Post-Care Guidelines */}
                <details className="rounded-2xl bg-ayur-raised/40 border border-ayur-border/80 overflow-hidden">
                  <summary className="px-3.5 py-2.5 text-[11px] font-bold text-ayur-dark flex items-center justify-between gap-2 cursor-pointer select-none">
                    <span className="flex items-center gap-1.5">
                      <ShieldCheck className="w-3.5 h-3.5 text-ayur-primary" />
                      <span>Preparation &amp; Post-Care Guidelines</span>
                    </span>
                    <ChevronDown className="details-chevron w-4 h-4 text-ayur-muted" />
                  </summary>
                  <div className="px-3.5 pb-3 pt-2 bg-white border-t border-ayur-border/60 space-y-1.5 text-[11px] text-ayur-muted">
                    <div>
                      <strong className="text-ayur-dark">Preparation:</strong> {course.prep_instructions}
                    </div>
                    <div>
                      <strong className="text-ayur-dark">Post-Care:</strong> {course.post_instructions}
                    </div>
                  </div>
                </details>

                {course.sessions.length === 0 ? (
                  <div className="text-[11px] text-amber-700 bg-amber-50 p-3 rounded-xl border border-amber-200">
                    Order received! The Panchakarma Supervisor is assigning your room and therapist. Use &quot;My
                    Availability&quot; above to share your preferred timings.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {upcomingSessions.length > 0 && (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between gap-2 px-1">
                          <h4 className="text-[11px] font-extrabold uppercase tracking-wide text-ayur-muted">
                            Upcoming Sittings ({upcomingSessions.length})
                          </h4>
                          <span className="text-[10px] text-ayur-muted">Tap a sitting for details</span>
                        </div>
                        {upcomingSessions.map((ses) =>
                          renderSession(ses, { isNext: ses.id === nextSessionId })
                        )}
                      </div>
                    )}

                    {closedSessions.length > 0 && (
                      <details className="rounded-2xl bg-ayur-raised/40 border border-ayur-border/80 overflow-hidden">
                        <summary className="px-3.5 py-2.5 text-[11px] font-bold text-ayur-dark flex items-center justify-between gap-2 cursor-pointer select-none">
                          <span>Past &amp; Closed Sittings ({closedSessions.length})</span>
                          <span className="flex items-center gap-2 text-ayur-muted font-semibold">
                            {course.completed_sittings} completed
                            <ChevronDown className="details-chevron w-4 h-4" />
                          </span>
                        </summary>
                        <div className="p-2.5 space-y-2 bg-white border-t border-ayur-border/60">
                          {closedSessions.map((ses) => renderSession(ses, { showActions: false }))}
                        </div>
                      </details>
                    )}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}

      {data?.reschedule_requests && data.reschedule_requests.length > 0 && (
        <section className="bg-white rounded-3xl p-5 border border-ayur-border space-y-2.5 text-xs">
          <h3 className="font-bold text-sm text-ayur-dark">My Reschedule Requests</h3>
          {data.reschedule_requests.map((r) => (
            <div
              key={r.request_id}
              className="p-3 rounded-2xl bg-ayur-raised/50 border border-ayur-border flex items-start justify-between gap-2"
            >
              <div className="space-y-0.5 min-w-0">
                <div className="font-bold text-ayur-dark">
                  {r.preferred_date ? formatFriendlyDate(r.preferred_date) : "Flexible date"} ·{" "}
                  {WINDOW_LABELS[r.preferred_window || "ANY"] || r.preferred_window}
                </div>
                <div className="text-[11px] text-ayur-muted">Reason: {r.reason}</div>
                {r.review_notes && (
                  <div className="text-[11px] text-ayur-primary">Supervisor note: {r.review_notes}</div>
                )}
              </div>
              <span
                className={`font-bold text-[10px] px-2 py-0.5 rounded-full border shrink-0 ${getStatusBadgeClass(
                  r.status
                )}`}
              >
                {formatPatientStatus(r.status)}
              </span>
            </div>
          ))}
        </section>
      )}
    </div>
  );
};
