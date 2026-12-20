import React, { useState, useEffect, useCallback } from "react";
import { AlertTriangle, CheckCircle2, Play, PauseCircle, RefreshCw, ShieldAlert, Bath, Wrench } from "lucide-react";
import { TherapistRosterScreen, TherapistRosterSession } from "./TherapistRosterScreen";
import { FloorTherapistScreen } from "./FloorTherapistScreen";
import { useLanguage } from "../i18n/LanguageContext";
import { formatHospitalStatus } from "../utils/statusLabels";

interface TherapistHomeScreenProps {
  userName?: string;
  userId?: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const TherapistHomeScreen: React.FC<TherapistHomeScreenProps> = ({
  userName = "Therapist",
  apiBase = "/api/v1",
  deviceHeaders = {},
}) => {
  const { tr } = useLanguage();
  const [activeTab, setActiveTab] = useState<"treatment" | "detailed_flow" | "roster">("treatment");
  const [todaySessions, setTodaySessions] = useState<TherapistRosterSession[]>([]);
  const [upcomingSessions, setUpcomingSessions] = useState<TherapistRosterSession[]>([]);
  const [selectedSession, setSelectedSession] = useState<TherapistRosterSession | null>(null);
  const [loading, setLoading] = useState(false);

  const [toast, setToast] = useState<{ text: string; type: "success" | "error" | "warning" } | null>(null);
  const notify = (text: string, type: "success" | "error" | "warning" = "success") => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 4000);
  };

  // Adverse event modal state
  const [showAdverseDialog, setShowAdverseDialog] = useState(false);
  const [adverseType, setAdverseType] = useState("Dizziness / Lightheadedness");
  const [adverseSeverity, setAdverseSeverity] = useState<"MILD" | "MODERATE" | "SEVERE">("MODERATE");
  const [holdReason, setHoldReason] = useState("Therapist hold / patient discomfort");
  const [showHoldModal, setShowHoldModal] = useState(false);

  // Extended Bath & Progress / Next Step state
  const [bathBusy, setBathBusy] = useState(false);
  const [progressRating, setProgressRating] = useState("ON_TRACK");
  const [progressNote, setProgressNote] = useState("");
  const [nextStepNote, setNextStepNote] = useState("");
  const [progressSaving, setProgressSaving] = useState(false);

  // Arrival Vitals (captured right at the therapy room when not entered by Doctor/Nurse)
  const [arrivalBpSys, setArrivalBpSys] = useState("");
  const [arrivalBpDia, setArrivalBpDia] = useState("");
  const [arrivalPulse, setArrivalPulse] = useState("");
  const [arrivalTempC, setArrivalTempC] = useState("");

  const todayIso = new Date().toISOString().split("T")[0];

  const fetchTodaySessions = useCallback(async () => {
    setLoading(true);
    try {
      const [res, upRes] = await Promise.all([
        fetch(`${apiBase}/scheduling/roster/therapist?roster_date=${todayIso}`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/roster/therapist?roster_date=${todayIso}&include_upcoming=true`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (res.ok) {
        const rows: TherapistRosterSession[] = await res.json();
        const list = Array.isArray(rows) ? rows : [];
        setTodaySessions(list);
        setSelectedSession((prev) => {
          if (prev) {
            const updated = list.find((item) => item.session_id === prev.session_id);
            if (updated) return updated;
          }
          return list.find((s) => s.status !== "COMPLETED") || list[0] || null;
        });
      }
      if (upRes.ok) {
        const upRows: TherapistRosterSession[] = await upRes.json();
        setUpcomingSessions(Array.isArray(upRows) ? upRows.filter((s) => s.session_date !== todayIso) : []);
      }
    } catch {
      // Keep current state offline
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders, todayIso]);

  useEffect(() => {
    fetchTodaySessions();
  }, [fetchTodaySessions]);

  const handleTouchTap = async (eventType: string, notes?: string) => {
    if (!selectedSession) return;
    const res = await fetch(`${apiBase}/floor/sessions/${selectedSession.session_id}/tap`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: selectedSession.session_id,
        event_type: eventType,
        notes: notes || null,
        device_time: new Date().toISOString(),
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `Unable to update session` }));
      notify(err.detail || `Action ${eventType} blocked by server state machine.`, "error");
      return;
    }
    const data = await res.json();
    notify(`Sitting #${selectedSession.sitting_number} transitioned -> ${data.status}`, "success");
    await fetchTodaySessions();
  };

  const handleQuickPrecheckAndStart = async () => {
    if (!selectedSession) return;
    if (selectedSession.status === "SCHEDULED") {
      await handleTouchTap("ARRIVED");
    }
    const preRes = await fetch(`${apiBase}/floor/sessions/${selectedSession.session_id}/precheck`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        identity_confirmed: true,
        last_meal_time: new Date(Date.now() - 3 * 3600 * 1000).toISOString(),
        last_meal_type: "LIGHT",
        arrival_bp_sys: arrivalBpSys.trim() ? Number(arrivalBpSys) : null,
        arrival_bp_dia: arrivalBpDia.trim() ? Number(arrivalBpDia) : null,
        arrival_pulse: arrivalPulse.trim() ? Number(arrivalPulse) : null,
        arrival_temp_c: arrivalTempC.trim() ? Number(arrivalTempC) : null,
        auto_confirm_consent: selectedSession.booking_source === "DIRECT_PATIENT",
        notes: "Confirmed on Touch Terminal",
      }),
    });
    if (!preRes.ok) {
      const err = await preRes.json().catch(() => ({ detail: "Precheck blocked" }));
      notify(err.detail || "Pre-procedure check failed.", "error");
      return;
    }
    const pre = await preRes.json();
    const isOk = Boolean(pre.passed ?? pre.cleared);
    if (!isOk) {
      notify(`Precheck Blocked: ${(pre.failure_reasons || pre.blocking_reasons || []).join("; ")}`, "error");
      return;
    }
    await handleTouchTap("START");
  };

  const handleConfirmAdverse = async () => {
    if (!selectedSession) return;
    const res = await fetch(`${apiBase}/floor/sessions/${selectedSession.session_id}/adverse-events`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: selectedSession.session_id,
        symptoms: [adverseType],
        severity: adverseSeverity,
        notes: "Reported via Touch Terminal",
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      notify(err.detail || "Unable to report adverse event.", "error");
      return;
    }
    setShowAdverseDialog(false);
    notify(`Adverse Alert raised (${adverseType}). Session placed on HOLD; Doctor notified.`, "warning");
    await fetchTodaySessions();
  };

  const handleExtendBath = async (extraMins: number) => {
    if (!selectedSession) return;
    setBathBusy(true);
    try {
      const res = await fetch(`${apiBase}/floor/sessions/${selectedSession.session_id}/extend-bath`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          extra_minutes: extraMins,
          reason: `Patient taking extended bath (+${extraMins}m)`,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Unable to extend bath slot" }));
        notify(err.detail || "Unable to extend bath time cleanly.", "error");
        return;
      }
      const data = await res.json();
      const movedCount = Array.isArray(data.affected_downstream) ? data.affected_downstream.length : 0;
      notify(
        `Bath extended +${extraMins}m (10m fixed cleaning preserved until ${data.new_room_occupied_until})${
          movedCount > 0 ? `. ${movedCount} upcoming sitting(s) adjusted & patients notified.` : "."
        }`
      );
      await fetchTodaySessions();
    } catch {
      notify("Network error extending bath window.", "error");
    } finally {
      setBathBusy(false);
    }
  };

  const handleSaveSittingProgress = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSession) return;
    setProgressSaving(true);
    try {
      const res = await fetch(`${apiBase}/floor/sessions/${selectedSession.session_id}/progress`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          progress_rating: progressRating,
          therapist_progress_notes: progressNote.trim() || null,
          patient_next_step: nextStepNote.trim() || null,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed" }));
        notify(err.detail || "Unable to save sitting progress.", "error");
        return;
      }
      notify("Sitting progress logged & patient 'What To Do Next' notification sent.");
      await fetchTodaySessions();
    } catch {
      notify("Network error saving progress.", "error");
    } finally {
      setProgressSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Mode Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[var(--color-border)]">
        <div>
          <h2 className="text-xl font-bold text-[var(--color-text)] flex items-center gap-2">
            <span>{tr("therapist.title", "Treatment Room Terminal")}</span>
            <span className="text-xs font-normal text-[var(--color-muted)]">
              · {selectedSession?.room_name || "Awaiting Session Selection"}
            </span>
          </h2>
          <p className="text-xs text-[var(--color-muted)]">
            {tr("therapist.assigned_therapist", "Assigned therapist:")}{" "}
            <span className="font-semibold text-[var(--color-text)]">{userName}</span> · Today&apos;s Queue:{" "}
            {todaySessions.length}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={fetchTodaySessions}
            className="p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] cursor-pointer"
            title="Refresh Sessions"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
          <div className="flex items-center gap-2 bg-[var(--color-raised)] p-1 rounded-xl border border-[var(--color-border)]">
            <button
              type="button"
              onClick={() => setActiveTab("treatment")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                activeTab === "treatment"
                  ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                  : "text-[var(--color-muted)] hover:text-[var(--color-text)]"
              }`}
            >
              {tr("therapist.tab.touch", "Touch Terminal")}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("detailed_flow")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                activeTab === "detailed_flow"
                  ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                  : "text-[var(--color-muted)] hover:text-[var(--color-text)]"
              }`}
            >
              {tr("therapist.tab.detailed", "Detailed Workflow")}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("roster")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                activeTab === "roster"
                  ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                  : "text-[var(--color-muted)] hover:text-[var(--color-text)]"
              }`}
            >
              {tr("therapist.tab.roster", "Duty Roster")}
            </button>
          </div>
        </div>
      </div>

      {toast && (
        <div
          role="status"
          className={`p-3 rounded-xl border text-xs flex items-center justify-between ${
            toast.type === "error"
              ? "bg-rose-500/10 border-rose-500/40 text-rose-400"
              : toast.type === "warning"
                ? "bg-amber-500/10 border-amber-500/40 text-amber-300"
                : "bg-[var(--color-raised)] border-[var(--color-action)] text-[var(--color-text)]"
          }`}
        >
          <span>{toast.text}</span>
          <button type="button" onClick={() => setToast(null)} className="font-bold underline cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {activeTab === "treatment" ? (
        <div className="space-y-6">
          {todaySessions.length > 1 && (
            <div className="flex flex-wrap gap-2 text-xs">
              {todaySessions.map((s) => (
                <button
                  key={s.session_id}
                  type="button"
                  onClick={() => setSelectedSession(s)}
                  className={`px-3 py-1.5 rounded-xl border font-bold cursor-pointer ${
                    selectedSession?.session_id === s.session_id
                      ? "bg-[var(--color-action)] text-[var(--color-action-text)] border-transparent"
                      : "bg-[var(--color-card)] border-[var(--color-border)] text-[var(--color-muted)]"
                  }`}
                >
                  {s.start_time} · {s.patient_first_name} ({s.procedure_name} #{s.sitting_number}) [{s.status}]
                </button>
              ))}
            </div>
          )}

          {!selectedSession ? (
            <div className="rounded-3xl p-8 bg-[var(--color-card)] border-2 border-[var(--color-border)] shadow-xl space-y-4 text-center">
              <p className="text-xs uppercase tracking-wider font-bold text-[var(--color-action)]">
                {tr("therapist.current_patient", "Current Patient In Room")}
              </p>
              <h1 className="text-xl sm:text-2xl font-extrabold text-[var(--color-text)]">
                No active therapy session assigned today
              </h1>
              <p className="text-xs text-[var(--color-muted)] max-w-md mx-auto">
                {upcomingSessions.length > 0
                  ? `You have ${upcomingSessions.length} upcoming sitting(s) scheduled over the next 7 days.`
                  : "Check the Duty Roster tab for upcoming sessions on future dates, or wait for the Panchakarma Supervisor to assign today's sittings."}
              </p>
              {upcomingSessions.length > 0 && (
                <div className="max-w-lg mx-auto text-left space-y-2 pt-2">
                  {upcomingSessions.slice(0, 4).map((u) => (
                    <div
                      key={u.session_id}
                      className="p-3 rounded-2xl bg-[var(--color-raised)]/60 border border-[var(--color-border)] flex items-center justify-between gap-2 text-xs"
                    >
                      <div>
                        <div className="font-bold text-[var(--color-text)]">
                          {u.session_date} · {u.start_time}–{u.end_time} · {u.procedure_name} (#{u.sitting_number}/{u.total_sittings})
                        </div>
                        <div className="text-[11px] text-[var(--color-muted)]">
                          {u.patient_first_name} ({u.patient_uhid}) · {u.room_name}
                        </div>
                      </div>
                      <span className="px-2 py-0.5 rounded-full bg-[var(--color-card)] border border-[var(--color-border)] text-[10px]">
                        {formatHospitalStatus(u.status)}
                      </span>
                    </div>
                  ))}
                  <div className="text-center pt-1">
                    <button
                      type="button"
                      onClick={() => setActiveTab("roster")}
                      className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold cursor-pointer"
                    >
                      Open Duty Roster
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-3xl p-6 sm:p-8 bg-[var(--color-card)] border-2 border-[var(--color-border)] shadow-xl space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-wider font-bold text-[var(--color-action)]">
                    Current Sitting · {selectedSession.room_name} · {selectedSession.start_time}–{selectedSession.end_time}
                  </p>
                  <h1 className="text-2xl sm:text-3xl font-black text-[var(--color-text)] mt-1">
                    {selectedSession.patient_token != null ? `#${selectedSession.patient_token} · ` : ""}
                    {selectedSession.patient_first_name}
                  </h1>
                  <p className="text-sm font-semibold text-[var(--color-muted)] mt-1">
                    {selectedSession.procedure_name} — Sitting {selectedSession.sitting_number} of{" "}
                    {selectedSession.total_sittings}
                  </p>
                </div>
                <span
                  className={`px-4 py-2 rounded-2xl text-xs font-black uppercase ${
                    selectedSession.status === "HOLD"
                      ? "bg-rose-600 text-white"
                      : selectedSession.status === "COMPLETED"
                        ? "bg-emerald-600 text-white"
                        : "bg-sky-600 text-white"
                  }`}
                >
                  {formatHospitalStatus(selectedSession.status)}
                </span>
              </div>

              {selectedSession.hold_reason && (
                <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-xs text-rose-300 font-semibold">
                  Session On Hold: {selectedSession.hold_reason}
                </div>
              )}

              {/* Quick Arrival Vitals (if not recorded earlier by Doctor / Nurse) */}
              {(selectedSession.status === "SCHEDULED" || selectedSession.status === "ARRIVED") && (
                <div className="p-4 rounded-2xl bg-[var(--color-raised)]/60 border border-[var(--color-border)] space-y-2.5 text-xs">
                  <div className="font-bold text-[var(--color-text)]">
                    Pre-Procedure Arrival Vitals (required if not already recorded by Doctor/Nurse)
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <label className="space-y-1">
                      <span className="text-[11px] text-[var(--color-muted)] font-semibold">BP Systolic</span>
                      <input
                        type="number"
                        placeholder="e.g. 120"
                        value={arrivalBpSys}
                        onChange={(e) => setArrivalBpSys(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-[var(--color-muted)] font-semibold">BP Diastolic</span>
                      <input
                        type="number"
                        placeholder="e.g. 80"
                        value={arrivalBpDia}
                        onChange={(e) => setArrivalBpDia(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-[var(--color-muted)] font-semibold">Pulse (bpm)</span>
                      <input
                        type="number"
                        placeholder="e.g. 76"
                        value={arrivalPulse}
                        onChange={(e) => setArrivalPulse(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-[var(--color-muted)] font-semibold">Temp (°C)</span>
                      <input
                        type="number"
                        step="0.1"
                        placeholder="e.g. 36.8"
                        value={arrivalTempC}
                        onChange={(e) => setArrivalTempC(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                      />
                    </label>
                  </div>
                </div>
              )}

              {/* Big Touch Buttons */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-sm">
                {selectedSession.status === "SCHEDULED" && (
                  <button
                    type="button"
                    onClick={() => handleTouchTap("ARRIVED")}
                    className="p-5 rounded-2xl bg-sky-600 hover:bg-sky-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <CheckCircle2 className="w-5 h-5" />
                    <span>Mark Patient Arrived</span>
                  </button>
                )}

                {(selectedSession.status === "SCHEDULED" || selectedSession.status === "ARRIVED") && (
                  <button
                    type="button"
                    onClick={handleQuickPrecheckAndStart}
                    className="p-5 rounded-2xl bg-emerald-600 hover:bg-emerald-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <Play className="w-5 h-5" />
                    <span>Verify Safety &amp; Start Procedure</span>
                  </button>
                )}

                {selectedSession.status === "IN_PROCEDURE" && (
                  <button
                    type="button"
                    onClick={() => handleTouchTap("END")}
                    className="p-5 rounded-2xl bg-amber-600 hover:bg-amber-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <CheckCircle2 className="w-5 h-5" />
                    <span>Complete Therapy Phase</span>
                  </button>
                )}

                {(selectedSession.status === "IN_PROCEDURE" || selectedSession.status === "CLEANING") && (
                  <button
                    type="button"
                    onClick={() => handleTouchTap("WASHROOM_IN")}
                    className="p-5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <Bath className="w-5 h-5" />
                    <span>Patient to Washroom</span>
                  </button>
                )}

                {selectedSession.status === "WASHROOM" && (
                  <>
                    <button
                      type="button"
                      onClick={() => handleTouchTap("WASHROOM_OUT")}
                      className="p-5 rounded-2xl bg-sky-700 hover:bg-sky-600 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                    >
                      <Bath className="w-5 h-5" />
                      <span>Washroom Exit</span>
                    </button>
                    <button
                      type="button"
                      disabled={bathBusy}
                      onClick={() => handleExtendBath(10)}
                      className="p-5 rounded-2xl bg-amber-600 hover:bg-amber-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                    >
                      <span>+10m Long Bath</span>
                    </button>
                    <button
                      type="button"
                      disabled={bathBusy}
                      onClick={() => handleExtendBath(15)}
                      className="p-5 rounded-2xl bg-orange-600 hover:bg-orange-500 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                    >
                      <span>+15m Long Bath (Shift/Move Next)</span>
                    </button>
                  </>
                )}

                {(selectedSession.status === "CLEANING" || selectedSession.status === "ROOM_READY") && (
                  <button
                    type="button"
                    onClick={async () => {
                      if (selectedSession.status === "CLEANING") await handleTouchTap("CLEANING_DONE");
                      await handleTouchTap("ROOM_READY");
                    }}
                    className="p-5 rounded-2xl bg-emerald-700 hover:bg-emerald-600 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <Wrench className="w-5 h-5" />
                    <span>Cleaning Done &amp; Room Ready (Complete Sitting)</span>
                  </button>
                )}

                {selectedSession.status !== "COMPLETED" && (
                  <button
                    type="button"
                    onClick={() =>
                      selectedSession.status === "HOLD" ? handleTouchTap("RESUME", "Cleared to resume") : setShowHoldModal(true)
                    }
                    className="p-5 rounded-2xl bg-amber-700 hover:bg-amber-600 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                  >
                    <PauseCircle className="w-5 h-5" />
                    <span>{selectedSession.status === "HOLD" ? "Resume From Hold" : "Hold Sitting"}</span>
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setShowAdverseDialog(true)}
                  className="p-5 rounded-2xl bg-rose-700 hover:bg-rose-600 text-white font-black flex items-center justify-center gap-2 cursor-pointer"
                >
                  <ShieldAlert className="w-5 h-5" />
                  <span>Report Adverse Event</span>
                </button>
              </div>

              {/* Therapist Sitting Progress & Next-Step Guidance */}
              <form
                onSubmit={handleSaveSittingProgress}
                className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold text-[var(--color-text)]">
                    Course Progress &amp; Patient Next-Step Update (Sitting {selectedSession.sitting_number} of {selectedSession.total_sittings} · Completed so far: {selectedSession.course_completed_sittings ?? 0})
                  </div>
                  <span className="font-mono text-[11px] text-[var(--color-muted)]">
                    {selectedSession.planned_duration_minutes ?? 30}m therapy + {selectedSession.planned_bath_minutes ?? 10}m bath{(selectedSession.bath_extended_minutes ?? 0) > 0 ? `+${selectedSession.bath_extended_minutes}m ext` : ""} + {selectedSession.planned_cleaning_minutes ?? 10}m fixed clean
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  <select
                    value={progressRating}
                    onChange={(e) => setProgressRating(e.target.value)}
                    className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                  >
                    <option value="ON_TRACK">Response: On Track / Good</option>
                    <option value="MILD_DISCOMFORT">Response: Mild Discomfort / Watch</option>
                    <option value="NEEDS_DOCTOR_REVIEW">Response: Needs Doctor Review</option>
                  </select>
                  <input
                    type="text"
                    value={progressNote}
                    onChange={(e) => setProgressNote(e.target.value)}
                    placeholder="Therapist progress observation (oil tolerance, comfort)..."
                    className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                  />
                  <input
                    type="text"
                    value={nextStepNote}
                    onChange={(e) => setNextStepNote(e.target.value)}
                    placeholder="Next step for patient (e.g. Drink warm water, next sitting tomorrow 10 AM)..."
                    className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                  />
                </div>
                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={progressSaving}
                    className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
                  >
                    {progressSaving ? "Saving..." : "Save Progress & Notify Patient"}
                  </button>
                </div>
              </form>
            </div>
          )}
        </div>
      ) : activeTab === "detailed_flow" ? (
        <FloorTherapistScreen
          apiBase={apiBase}
          deviceHeaders={deviceHeaders}
          activeSession={selectedSession}
          onSessionUpdated={fetchTodaySessions}
        />
      ) : (
        <TherapistRosterScreen
          apiBase={apiBase}
          deviceHeaders={deviceHeaders}
          therapistName={userName}
          onStartTherapy={(ses) => {
            setSelectedSession(ses);
            setActiveTab("treatment");
          }}
        />
      )}

      {/* Hold Reason Modal */}
      {showHoldModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <div className="w-full max-w-md rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 space-y-4 text-xs">
            <h3 className="text-base font-bold text-[var(--color-text)]">Place Therapy Sitting On Hold</h3>
            <input
              type="text"
              value={holdReason}
              onChange={(e) => setHoldReason(e.target.value)}
              className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowHoldModal(false)}
                className="px-4 py-2 rounded-xl bg-[var(--color-raised)] font-bold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={async () => {
                  await handleTouchTap("HOLD", holdReason);
                  setShowHoldModal(false);
                }}
                className="px-4 py-2 rounded-xl bg-amber-600 text-white font-bold cursor-pointer"
              >
                Confirm Hold
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Adverse Event Confirmation Dialog */}
      {showAdverseDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="w-full max-w-lg rounded-3xl bg-[var(--color-card)] border-2 border-[var(--color-danger)] p-6 sm:p-8 space-y-5 shadow-2xl">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-2xl bg-red-500/20 text-red-500 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-7 h-7" />
              </div>
              <div className="space-y-1">
                <h3 className="text-xl font-bold text-[var(--color-text)]">Report Adverse Event &amp; Stop Therapy</h3>
                <p className="text-xs text-[var(--color-muted)]">
                  Halts the current session immediately and alerts the Panchakarma Supervisor and Duty Doctor.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              {[
                "Dizziness / Lightheadedness",
                "Burn or Scald (Oil Temp)",
                "Allergic Rash / Itching",
                "Severe Nausea",
                "Hypotension / Fainting",
                "Shortness of Breath",
              ].map((symptom) => (
                <button
                  key={symptom}
                  type="button"
                  onClick={() => setAdverseType(symptom)}
                  className={`p-3 rounded-xl text-left text-xs font-bold border transition-all cursor-pointer ${
                    adverseType === symptom
                      ? "bg-red-500 text-white border-red-400"
                      : "bg-[var(--color-raised)] text-[var(--color-text)] border-[var(--color-border)]"
                  }`}
                >
                  {symptom}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-3 gap-2 text-xs">
              {(["MILD", "MODERATE", "SEVERE"] as const).map((sev) => (
                <button
                  key={sev}
                  type="button"
                  onClick={() => setAdverseSeverity(sev)}
                  className={`p-2 rounded-xl font-bold border cursor-pointer ${
                    adverseSeverity === sev ? "bg-amber-600 text-white border-amber-500" : "bg-[var(--color-raised)]"
                  }`}
                >
                  {sev}
                </button>
              ))}
            </div>

            <div className="flex items-center justify-end gap-3 pt-4 border-t border-[var(--color-border)]">
              <button
                type="button"
                onClick={() => setShowAdverseDialog(false)}
                className="px-5 py-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-sm font-bold text-[var(--color-text)] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmAdverse}
                className="px-6 py-3 rounded-xl bg-red-600 hover:bg-red-500 text-white text-sm font-bold cursor-pointer"
              >
                Halt Session &amp; Alert Team
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
