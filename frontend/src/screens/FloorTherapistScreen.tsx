import React, { useState, useEffect, useCallback } from "react";
import {
  Play,
  PauseCircle,
  AlertTriangle,
  CheckCircle2,
  PhoneCall,
  UserX,
  FileCheck,
  ShieldAlert,
  Droplet,
  Activity,
} from "lucide-react";
import { useToast } from "../ui/components/Toast";
import { VegaBastiModal, VegaItem, BastiItem } from "../ui/components/VegaBastiModal";
import { PostVitalsModal } from "../ui/components/PostVitalsModal";
import { TherapistRosterSession } from "./TherapistRosterScreen";

interface FloorTherapistScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  activeSession?: TherapistRosterSession | null;
  onSessionUpdated?: () => void;
}

export const FloorTherapistScreen: React.FC<FloorTherapistScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  activeSession = null,
  onSessionUpdated,
}) => {
  const { showToast } = useToast();

  // Pre-procedure safety inputs
  const [mealTimeHoursAgo, setMealTimeHoursAgo] = useState<number>(3);
  const [mealType, setMealType] = useState<"LIGHT" | "HEAVY" | "FASTING">("LIGHT");
  const [precheckResult, setPrecheckResult] = useState<{ cleared: boolean; blocking_reasons?: string[] } | null>(null);

  // Adverse event hard-stop check
  const [clearanceStatus, setClearanceStatus] = useState<{
    is_blocked: boolean;
    event_summary?: string | null;
    clearance_decision?: string | null;
    previous_event_banner?: string | null;
    second_review_pending?: boolean;
  }>({ is_blocked: false });

  // Adverse Event modal
  const [isReportingAE, setIsReportingAE] = useState<boolean>(false);
  const [aeType, setAeType] = useState<string>("DIZZINESS");
  const [aeSeverity, setAeSeverity] = useState<"MILD" | "MODERATE" | "SEVERE">("MILD");
  const [aeNotes, setAeNotes] = useState<string>("");

  // Vega & Basti clinical logs (empty until fetched from PostgreSQL)
  const [isVegaBastiOpen, setIsVegaBastiOpen] = useState(false);
  const [vegas, setVegas] = useState<VegaItem[]>([]);
  const [bastis, setBastis] = useState<BastiItem[]>([]);

  // Post-procedure vitals state
  const [isPostVitalsOpen, setIsPostVitalsOpen] = useState(false);
  const [holdReasonInput, setHoldReasonInput] = useState("Therapist pause / patient discomfort");
  const [actionBusy, setActionBusy] = useState(false);

  // Direct walk-in arrival vitals & consent helper + Therapist Progress & Next-Step
  const [arrivalBpSys, setArrivalBpSys] = useState<string>("120");
  const [arrivalBpDia, setArrivalBpDia] = useState<string>("80");
  const [arrivalPulse, setArrivalPulse] = useState<string>("76");
  const [arrivalTempC, setArrivalTempC] = useState<string>("36.8");
  const [autoConsent, setAutoConsent] = useState<boolean>(false);
  const [progressRating, setProgressRating] = useState<string>("ON_TRACK");
  const [progressNote, setProgressNote] = useState<string>("");
  const [nextStepNote, setNextStepNote] = useState<string>("");

  const sessionId = activeSession?.session_id;

  const loadClinicalSessionData = useCallback(async () => {
    if (!sessionId) return;
    try {
      const [clrRes, vegaRes] = await Promise.all([
        fetch(`${apiBase}/adverse/sessions/${sessionId}/precheck`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/floor/vega/${sessionId}`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (clrRes.ok) {
        setClearanceStatus(await clrRes.json());
      }
      if (vegaRes.ok) {
        const vRows = await vegaRes.json();
        if (Array.isArray(vRows)) {
          setVegas(
            vRows.map((v: any) => ({
              id: v.id,
              vega_number: v.vega_number,
              quantity_ml: v.quantity_ml,
              content_chips: v.content_chips || [],
              server_time: v.server_time ? new Date(v.server_time).toLocaleTimeString() : "",
              is_voided: Boolean(v.voided_at),
            }))
          );
        }
      }
    } catch {
      // Ignore offline check error
    }
  }, [apiBase, deviceHeaders, sessionId]);

  useEffect(() => {
    setPrecheckResult(null);
    setVegas([]);
    setBastis([]);
    if (sessionId) {
      loadClinicalSessionData();
    }
  }, [sessionId, loadClinicalSessionData]);

  if (!activeSession || !sessionId) {
    return (
      <div className="p-10 rounded-3xl border border-[var(--color-border)] bg-[var(--color-card)] text-center text-xs text-[var(--color-muted)] space-y-2">
        <p className="font-bold text-sm text-[var(--color-text)]">No therapy sitting selected</p>
        <p>Select a scheduled session from the Duty Roster or Touch Terminal to open the detailed workflow.</p>
      </div>
    );
  }

  const handleRunPrecheck = async () => {
    setActionBusy(true);
    try {
      const lastMealDt = new Date(Date.now() - mealTimeHoursAgo * 3600 * 1000).toISOString();
      const res = await fetch(`${apiBase}/floor/sessions/${sessionId}/precheck`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          identity_confirmed: true,
          last_meal_time: lastMealDt,
          last_meal_type: mealType,
          arrival_bp_sys: arrivalBpSys ? Number(arrivalBpSys) : null,
          arrival_bp_dia: arrivalBpDia ? Number(arrivalBpDia) : null,
          arrival_pulse: arrivalPulse ? Number(arrivalPulse) : null,
          arrival_temp_c: arrivalTempC ? Number(arrivalTempC) : null,
          auto_confirm_consent: autoConsent,
          notes: "Verified on room terminal",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Precheck failed.", "error");
        return;
      }
      const data = await res.json();
      const isOk = Boolean(data.passed ?? data.cleared);
      const reasons = data.failure_reasons || data.blocking_reasons || [];
      setPrecheckResult({ cleared: isOk, blocking_reasons: reasons });
      if (isOk) {
        showToast("Pre-procedure safety check CLEARED.", "success");
      } else {
        showToast(`Precheck Blocked: ${reasons.join("; ")}`, "error");
      }
    } catch {
      showToast("Network error saving safety precheck.", "error");
    } finally {
      setActionBusy(false);
    }
  };

  const sendTap = async (eventType: string, notes?: string) => {
    setActionBusy(true);
    try {
      const res = await fetch(`${apiBase}/floor/sessions/${sessionId}/tap`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          session_id: sessionId,
          event_type: eventType,
          notes: notes || null,
          device_time: new Date().toISOString(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || `Action ${eventType} blocked by floor state rules.`, "error");
        return false;
      }
      const data = await res.json();
      showToast(`Session transitioned cleanly -> ${data.status}`, "success");
      if (eventType === "END") {
        setIsPostVitalsOpen(true);
      }
      if (onSessionUpdated) onSessionUpdated();
      return true;
    } catch {
      showToast("Network error updating session state.", "error");
      return false;
    } finally {
      setActionBusy(false);
    }
  };

  const handleReportAdverseEvent = async () => {
    setActionBusy(true);
    try {
      const res = await fetch(`${apiBase}/floor/sessions/${sessionId}/adverse-events`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          session_id: sessionId,
          symptoms: [aeType],
          severity: aeSeverity,
          notes: aeNotes.trim() || "Reported on treatment room terminal",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Unable to submit adverse event.", "error");
        return;
      }
      showToast(`Adverse Event (${aeType} · ${aeSeverity}) logged. Session placed on HOLD; Doctor alerted.`, "error");
      setIsReportingAE(false);
      await loadClinicalSessionData();
      if (onSessionUpdated) onSessionUpdated();
    } catch {
      showToast("Network error reporting adverse event.", "error");
    } finally {
      setActionBusy(false);
    }
  };

  const handleAddVega = async (qty: number, chips: string[]) => {
    const res = await fetch(`${apiBase}/floor/vega`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: sessionId,
        quantity_ml: qty,
        content_chips: chips,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      showToast(err.detail || "Unable to record Vega entry.", "error");
      return;
    }
    const created = await res.json();
    setVegas((prev) => [
      ...prev,
      {
        id: created.id,
        vega_number: created.vega_number,
        quantity_ml: created.quantity_ml,
        content_chips: created.content_chips || [],
        server_time: new Date(created.server_time).toLocaleTimeString(),
        is_voided: false,
      },
    ]);
    showToast(`Recorded Vega #${created.vega_number} (${qty} ml).`, "success");
  };

  const handleVoidVega = async (id: string, reason: string) => {
    const res = await fetch(`${apiBase}/floor/vega/${id}/void`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({ reason }),
    });
    if (!res.ok) {
      showToast("Unable to void Vega entry.", "error");
      return;
    }
    setVegas((prev) => prev.map((v) => (v.id === id ? { ...v, is_voided: true, void_reason: reason } : v)));
    showToast("Vega entry voided with audit reason.", "info");
  };

  const handleAddBasti = async (
    bastiType: "ANUVASANA" | "NIRUHA",
    medicine: string,
    qty: number,
    givenAt: string,
    evacAt?: string,
    chips?: string[]
  ) => {
    const res = await fetch(`${apiBase}/floor/basti`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: sessionId,
        basti_type: bastiType,
        medicine_name: medicine,
        quantity_ml: qty,
        given_at: givenAt,
        evacuation_at: evacAt || null,
        evacuation_chips: chips || [],
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      showToast(err.detail || "Unable to save Basti retention entry.", "error");
      return;
    }
    const created = await res.json();
    setBastis((prev) => [
      ...prev,
      {
        id: created.id,
        basti_type: created.basti_type,
        medicine_name: created.medicine_name,
        quantity_ml: created.quantity_ml,
        given_at: new Date(created.given_at).toLocaleTimeString(),
        evacuation_at: created.evacuation_at ? new Date(created.evacuation_at).toLocaleTimeString() : undefined,
        retention_minutes: created.retention_minutes,
        evacuation_chips: created.evacuation_chips || [],
        is_voided: false,
      },
    ]);
    showToast(`Recorded ${bastiType} Basti entry.`, "success");
  };

  const handleVoidBasti = async (id: string, reason: string) => {
    const res = await fetch(`${apiBase}/floor/basti/${id}/void`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({ reason }),
    });
    if (!res.ok) {
      showToast("Unable to void Basti entry.", "error");
      return;
    }
    setBastis((prev) => prev.map((b) => (b.id === id ? { ...b, is_voided: true, void_reason: reason } : b)));
  };

  const handleSavePostVitals = async (vitals: any) => {
    const res = await fetch(`${apiBase}/floor/post-vitals`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: sessionId,
        ...vitals,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      showToast(err.detail || "Failed to save post-procedure vitals.", "error");
      return;
    }
    const data = await res.json();
    showToast(
      data.alert_sent
        ? "Post-vitals saved — OUT-OF-RANGE ALERT sent to Doctor!"
        : "Post-procedure vitals saved.",
      data.alert_sent ? "warning" : "success"
    );
  };

  const procUpper = (activeSession.procedure_code || activeSession.procedure_name || "").toUpperCase();
  const procType: "VAMANA" | "VIRECHANA" | "BASTI" | "OTHER" = procUpper.includes("VAMANA")
    ? "VAMANA"
    : procUpper.includes("VIRECHANA")
      ? "VIRECHANA"
      : procUpper.includes("BASTI")
        ? "BASTI"
        : "OTHER";

  const handleSaveProgressAndNextStep = async () => {
    setActionBusy(true);
    try {
      const res = await fetch(`${apiBase}/floor/sessions/${sessionId}/progress`, {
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
        showToast(err.detail || "Unable to save sitting progress.", "error");
        return;
      }
      showToast("Progress saved & Patient 'What To Do Next' notification sent.", "success");
      if (onSessionUpdated) onSessionUpdated();
    } catch {
      showToast("Network error saving progress.", "error");
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6 animate-in fade-in">
      {/* Header Banner (Zero-PII) */}
      <div className="bg-slate-900 text-white rounded-3xl p-6 border-2 border-slate-700 shadow-2xl flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <span className="px-3 py-1 bg-amber-500 text-black font-black text-base rounded-xl">
              {activeSession.patient_token != null ? `Token #${activeSession.patient_token}` : activeSession.session_code}
            </span>
            <h1 className="text-xl font-extrabold tracking-tight">{activeSession.patient_first_name}</h1>
          </div>
          <p className="text-xs text-slate-300 mt-1.5 font-medium">
            {activeSession.procedure_name} · Sitting {activeSession.sitting_number} of {activeSession.total_sittings} ·{" "}
            {activeSession.room_name} ({activeSession.start_time}–{activeSession.end_time})
          </p>
        </div>

        <span
          className={`px-4 py-2 rounded-2xl text-xs font-black uppercase tracking-wider ${
            activeSession.status === "HOLD"
              ? "bg-rose-600 text-white animate-pulse"
              : activeSession.status === "COMPLETED"
                ? "bg-emerald-600 text-white"
                : activeSession.status === "IN_PROCEDURE"
                  ? "bg-sky-600 text-white"
                  : "bg-amber-600 text-white"
          }`}
        >
          Status: {activeSession.status}
        </span>
      </div>

      {/* Adverse Clearance Hard-stop Banner */}
      {clearanceStatus.is_blocked && (
        <div className="bg-rose-950 border-2 border-rose-500 rounded-3xl p-5 text-white flex items-start gap-4">
          <ShieldAlert className="w-7 h-7 text-rose-400 shrink-0" />
          <div className="text-xs space-y-1">
            <h3 className="text-sm font-black text-rose-200 uppercase">HARD-STOP: THERAPY BLOCKED PENDING DOCTOR CLEARANCE</h3>
            <p className="text-rose-100">{clearanceStatus.event_summary || clearanceStatus.previous_event_banner || "Adverse event HOLD active."}</p>
          </div>
        </div>
      )}

      {/* Pre-Procedure Safety Check Card */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl p-5 shadow-sm space-y-4 text-xs">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-sm">
            <FileCheck className="w-5 h-5 text-emerald-500" />
            <span>Pre-Procedure Safety Check (Required Before Start)</span>
          </div>
          {precheckResult && (
            <span
              className={`px-2.5 py-1 rounded-full font-bold ${
                precheckResult.cleared ? "bg-emerald-500/15 text-emerald-500" : "bg-rose-500/15 text-rose-500"
              }`}
            >
              {precheckResult.cleared ? "CLEARED" : `BLOCKED: ${(precheckResult.blocking_reasons || []).join(", ")}`}
            </span>
          )}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="space-y-1">
            <span className="font-bold">Meal Type</span>
            <select
              value={mealType}
              onChange={(e) => setMealType(e.target.value as any)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
            >
              <option value="LIGHT">Light Meal (Laghu Ahara)</option>
              <option value="FASTING">Empty Stomach / Fasting</option>
              <option value="HEAVY">Heavy Meal</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="font-bold">Hours Since Last Meal</span>
            <input
              type="number"
              min={0}
              max={24}
              value={mealTimeHoursAgo}
              onChange={(e) => setMealTimeHoursAgo(Number(e.target.value) || 0)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
            />
          </label>
          <div className="flex items-end">
            <button
              type="button"
              disabled={actionBusy}
              onClick={handleRunPrecheck}
              className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer"
            >
              Verify &amp; Log Precheck
            </button>
          </div>
        </div>

        {/* Direct-Booking / Arrival Baseline Vitals & Consent Capture */}
        <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-bold text-slate-500 dark:text-slate-400">
              Quick Arrival Vitals (Required for Direct Panchakarma Walk-Ins without OPD consult)
            </span>
            <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold cursor-pointer">
              <input
                type="checkbox"
                checked={autoConsent}
                onChange={(e) => setAutoConsent(e.target.checked)}
                className="rounded"
              />
              <span>Confirm Patient Informed Consent on Arrival</span>
            </label>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <input type="number" placeholder="Sys BP" value={arrivalBpSys} onChange={(e) => setArrivalBpSys(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" />
            <input type="number" placeholder="Dia BP" value={arrivalBpDia} onChange={(e) => setArrivalBpDia(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" />
            <input type="number" placeholder="Pulse bpm" value={arrivalPulse} onChange={(e) => setArrivalPulse(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" />
            <input type="number" step="0.1" placeholder="Temp °C" value={arrivalTempC} onChange={(e) => setArrivalTempC(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" />
          </div>
        </div>
      </div>

      {/* State Machine Transitions */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("ARRIVED")}
          className="p-4 rounded-2xl bg-sky-600 hover:bg-sky-500 text-white font-bold flex items-center justify-center gap-2 cursor-pointer"
        >
          <CheckCircle2 className="w-4 h-4" />
          <span>1. Patient Arrived</span>
        </button>

        <button
          type="button"
          disabled={actionBusy || clearanceStatus.is_blocked}
          onClick={() => sendTap("START")}
          className="p-4 rounded-2xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white font-bold flex items-center justify-center gap-2 cursor-pointer"
        >
          <Play className="w-4 h-4" />
          <span>2. Start Procedure</span>
        </button>

        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("END")}
          className="p-4 rounded-2xl bg-amber-600 hover:bg-amber-500 text-white font-bold flex items-center justify-center gap-2 cursor-pointer"
        >
          <CheckCircle2 className="w-4 h-4" />
          <span>3. End Procedure</span>
        </button>

        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("ROOM_READY")}
          className="p-4 rounded-2xl bg-emerald-700 hover:bg-emerald-600 text-white font-bold flex items-center justify-center gap-2 cursor-pointer"
        >
          <CheckCircle2 className="w-4 h-4" />
          <span>4. Room Ready (Complete)</span>
        </button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("WASHROOM_IN")}
          className="p-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-white font-bold cursor-pointer"
        >
          Washroom In
        </button>
        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("WASHROOM_OUT")}
          className="p-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-white font-bold cursor-pointer"
        >
          Washroom Out
        </button>
        <button
          type="button"
          disabled={actionBusy}
          onClick={() => sendTap("CLEANING_DONE")}
          className="p-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-white font-bold cursor-pointer"
        >
          Cleaning Done
        </button>
        <button
          type="button"
          disabled={actionBusy}
          onClick={() =>
            activeSession.status === "HOLD" ? sendTap("RESUME", "Cleared to resume") : sendTap("HOLD", holdReasonInput)
          }
          className="p-3 rounded-xl bg-amber-700 hover:bg-amber-600 text-white font-bold flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <PauseCircle className="w-4 h-4" />
          <span>{activeSession.status === "HOLD" ? "Release Hold" : "Place on Hold"}</span>
        </button>
      </div>

      {/* Hold reason & Clinical Logging Tools */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
        <div className="flex gap-2">
          <input
            type="text"
            value={holdReasonInput}
            onChange={(e) => setHoldReasonInput(e.target.value)}
            placeholder="Hold reason if pausing..."
            className="flex-1 px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)]"
          />
          <button
            type="button"
            onClick={() => setIsVegaBastiOpen(true)}
            className="px-4 py-2 rounded-xl bg-indigo-700 hover:bg-indigo-600 text-white font-bold flex items-center gap-1.5 cursor-pointer"
          >
            <Droplet className="w-4 h-4" />
            <span>Vega / Basti Log ({vegas.length + bastis.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setIsPostVitalsOpen(true)}
            className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-600 text-white font-bold flex items-center gap-1.5 cursor-pointer"
          >
            <Activity className="w-4 h-4" />
            <span>Post-Vitals</span>
          </button>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            disabled={actionBusy}
            onClick={() => sendTap("NEED_HELP", "Therapist requested floor assistance")}
            className="p-2.5 rounded-xl bg-slate-900 border border-slate-700 text-slate-200 font-bold flex items-center justify-center gap-1 cursor-pointer"
          >
            <PhoneCall className="w-3.5 h-3.5 text-sky-400" />
            <span>Need Help</span>
          </button>
          <button
            type="button"
            disabled={actionBusy}
            onClick={() => sendTap("WRONG_PATIENT", "Wrong patient verification alert")}
            className="p-2.5 rounded-xl bg-slate-900 border border-slate-700 text-amber-300 font-bold flex items-center justify-center gap-1 cursor-pointer"
          >
            <UserX className="w-3.5 h-3.5 text-amber-400" />
            <span>Wrong Patient</span>
          </button>
          <button
            type="button"
            disabled={actionBusy}
            onClick={() => setIsReportingAE(true)}
            className="p-2.5 rounded-xl bg-rose-700 hover:bg-rose-600 text-white font-bold flex items-center justify-center gap-1 cursor-pointer"
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>Adverse Event</span>
          </button>
        </div>

        {/* Therapist Progress & Next-Step Guidance */}
        <div className="pt-3 border-t border-slate-800 space-y-2 text-xs">
          <div className="font-bold text-slate-200">
            Sitting Progress &amp; Patient Next-Step Update
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            <select
              value={progressRating}
              onChange={(e) => setProgressRating(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-700 bg-slate-800 text-white"
            >
              <option value="ON_TRACK">Response: On Track / Good</option>
              <option value="MILD_DISCOMFORT">Response: Mild Discomfort</option>
              <option value="NEEDS_DOCTOR_REVIEW">Response: Needs Doctor Review</option>
            </select>
            <input
              type="text"
              value={progressNote}
              onChange={(e) => setProgressNote(e.target.value)}
              placeholder="Therapist session progress note..."
              className="px-3 py-2 rounded-xl border border-slate-700 bg-slate-800 text-white"
            />
            <input
              type="text"
              value={nextStepNote}
              onChange={(e) => setNextStepNote(e.target.value)}
              placeholder="What patient should do next..."
              className="px-3 py-2 rounded-xl border border-slate-700 bg-slate-800 text-white"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              disabled={actionBusy}
              onClick={handleSaveProgressAndNextStep}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer"
            >
              Save Progress &amp; Notify Patient
            </button>
          </div>
        </div>
      </div>

      {/* Adverse Event Modal */}
      {isReportingAE && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4 backdrop-blur-xs">
          <div className="bg-white dark:bg-slate-900 border-2 border-rose-600 rounded-3xl max-w-lg w-full p-6 space-y-4 shadow-2xl text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2 text-rose-600 font-extrabold text-sm">
                <ShieldAlert className="w-5 h-5" />
                <span>Report Adverse Event (Ayush Suraksha)</span>
              </div>
              <button type="button" onClick={() => setIsReportingAE(false)} className="font-bold cursor-pointer">
                ✕
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {["DIZZINESS", "BURN_SCALD", "ALLERGIC_RASH", "SYNCOPE", "NAUSEA", "HYPOTENSION"].map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setAeType(code)}
                  className={`p-2.5 rounded-xl font-bold border cursor-pointer ${
                    aeType === code ? "bg-rose-600 text-white border-rose-500" : "bg-slate-100 dark:bg-slate-800"
                  }`}
                >
                  {code}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-3 gap-2">
              {(["MILD", "MODERATE", "SEVERE"] as const).map((sev) => (
                <button
                  key={sev}
                  type="button"
                  onClick={() => setAeSeverity(sev)}
                  className={`p-2 rounded-xl font-bold border cursor-pointer ${
                    aeSeverity === sev ? "bg-amber-600 text-white border-amber-500" : "bg-slate-100 dark:bg-slate-800"
                  }`}
                >
                  {sev}
                </button>
              ))}
            </div>
            <textarea
              rows={2}
              value={aeNotes}
              onChange={(e) => setAeNotes(e.target.value)}
              placeholder="Clinical observations..."
              className="w-full p-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
            />
            <button
              type="button"
              disabled={actionBusy}
              onClick={handleReportAdverseEvent}
              className="w-full py-2.5 bg-rose-600 hover:bg-rose-500 text-white font-bold rounded-xl cursor-pointer"
            >
              Submit Adverse Alert &amp; Halt Session
            </button>
          </div>
        </div>
      )}

      <VegaBastiModal
        isOpen={isVegaBastiOpen}
        onClose={() => setIsVegaBastiOpen(false)}
        procedureType={procType}
        sessionId={sessionId}
        vegas={vegas}
        bastis={bastis}
        onAddVega={handleAddVega}
        onVoidVega={handleVoidVega}
        onAddBasti={handleAddBasti}
        onVoidBasti={handleVoidBasti}
      />

      <PostVitalsModal
        isOpen={isPostVitalsOpen}
        onClose={() => setIsPostVitalsOpen(false)}
        sessionId={sessionId}
        onSave={handleSavePostVitals}
      />
    </div>
  );
};
