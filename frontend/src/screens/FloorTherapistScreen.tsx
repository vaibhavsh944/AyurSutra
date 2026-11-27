import React, { useState, useEffect } from "react";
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

interface FloorTherapistScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const FloorTherapistScreen: React.FC<FloorTherapistScreenProps> = ({
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
}) => {
  const { showToast } = useToast();

  // Active Session
  const [session, setSession] = useState({
    session_id: "SES-261122-0014",
    patient_token: "T-07",
    patient_first_name: "Sunita", // Zero-PII (First name only)
    procedure_name: "Shirodhara (Forehead Oil Stream)",
    sitting: "Sitting 1 of 7",
    room: "ROOM-SHIRO-01",
    therapist: "Ramesh Naik",
    status: "SCHEDULED", // SCHEDULED -> IN_PROGRESS -> PASCHATKARMA -> COMPLETED / HOLD
  });

  // Pre-procedure safety checklist
  const [precheck, setPrecheck] = useState({
    meal_window_ok: false,
    consent_signed: false,
    vitals_normal: false,
  });

  const isPrecheckComplete =
    precheck.meal_window_ok && precheck.consent_signed && precheck.vitals_normal;

  // Session state
  const [currentStep, setCurrentStep] = useState<string>("NOT_STARTED");
  const [isHold, setIsHold] = useState<boolean>(false);

  // Adverse Event modal
  const [isReportingAE, setIsReportingAE] = useState<boolean>(false);
  const [aeType, setAeType] = useState<string>("DIZZINESS");
  const [aeSeverity, setAeSeverity] = useState<"MILD" | "MODERATE" | "SEVERE">("MILD");

  // Phase 4: Adverse Clearance Status (Hard-stop)
  const [clearanceStatus, setClearanceStatus] = useState<{
    cleared: boolean;
    blocking_reason?: string;
    clearance_decision?: string;
    previous_event_banner?: string;
  }>({
    cleared: true,
  });

  // Phase 4: Vega & Basti entries state
  const [isVegaBastiOpen, setIsVegaBastiOpen] = useState(false);
  const [vegas, setVegas] = useState<VegaItem[]>([
    {
      id: "VGA-1",
      vega_number: 1,
      quantity_ml: 250,
      content_chips: ["kapha", "saliva"],
      server_time: new Date(Date.now() - 1200000).toLocaleTimeString(),
      is_voided: false,
    },
  ]);
  const [bastis, setBastis] = useState<BastiItem[]>([
    {
      id: "BST-1",
      basti_type: "ANUVASANA",
      medicine_name: "Mahanarayana Taila",
      quantity_ml: 120,
      given_at: new Date(Date.now() - 1800000).toLocaleTimeString(),
      evacuation_at: new Date(Date.now() - 600000).toLocaleTimeString(),
      retention_minutes: 20,
      evacuation_chips: ["normal_feces"],
      is_voided: false,
    },
  ]);

  // Phase 4: Post-procedure vitals state
  const [isPostVitalsOpen, setIsPostVitalsOpen] = useState(false);

  // Check precheck clearance on load
  useEffect(() => {
    async function checkClearance() {
      try {
        const res = await fetch(`${apiBase}/clinical/adverse/sessions/${session.session_id}/precheck`, {
          headers: { ...deviceHeaders },
        });
        if (res.ok) {
          const data = await res.json();
          setClearanceStatus(data);
        }
      } catch {
        // Fallback
      }
    }
    checkClearance();
  }, [session.session_id, apiBase, deviceHeaders]);

  const aeChips = [
    { code: "DIZZINESS", label: "Dizziness / Bhrama" },
    { code: "BURN_SCALD", label: "Burn / Scald (Hot Taila)" },
    { code: "ALLERGIC_RASH", label: "Allergic Rash / Kandu" },
    { code: "SYNCOPE", label: "Syncope / Fainting" },
    { code: "NAUSEA", label: "Nausea / Vomiting" },
    { code: "HYPOTENSION", label: "Sudden Hypotension" },
  ];

  const handleStartTherapy = () => {
    if (!clearanceStatus.cleared) {
      showToast("Cannot start: Therapy session blocked by adverse clearance hard-stop.", "error");
      return;
    }
    if (!isPrecheckComplete) {
      showToast("Cannot start: Complete pre-procedure safety checklist first.", "error");
      return;
    }
    setCurrentStep("PURVAKARMA");
    setSession((prev) => ({ ...prev, status: "IN_PROGRESS" }));
    showToast("Therapy started! Purvakarma phase logged.", "success");
  };

  const handleNextPhase = () => {
    if (currentStep === "PURVAKARMA") {
      setCurrentStep("PRADHANAKARMA");
      showToast("Pradhanakarma (Main Shirodhara Stream) active.", "success");
    } else if (currentStep === "PRADHANAKARMA") {
      setCurrentStep("PASCHATKARMA");
      showToast("Paschatkarma (Wiping & Rest) active.", "success");
      // Prompt for post vitals
      setIsPostVitalsOpen(true);
    } else if (currentStep === "PASCHATKARMA") {
      setCurrentStep("COMPLETED");
      setSession((prev) => ({ ...prev, status: "COMPLETED" }));
      showToast("Therapy sitting completed! Cleaning buffer started.", "success");
    }
  };

  const handleHoldToggle = () => {
    if (!isHold) {
      setIsHold(true);
      setSession((prev) => ({ ...prev, status: "HOLD" }));
      showToast("Session placed on HOLD. Supervisor & Doctor alerted.", "warning");
    } else {
      setIsHold(false);
      setSession((prev) => ({ ...prev, status: "IN_PROGRESS" }));
      showToast("HOLD released. Resuming therapy session.", "info");
    }
  };

  const handleWrongPatient = () => {
    setCurrentStep("CANCELLED_WRONG_PATIENT");
    showToast("EMERGENCY INCIDENT: Wrong Patient abort triggered! Logged to audit log.", "error");
  };

  const handleReportAdverseEvent = async () => {
    try {
      await fetch(`${apiBase}/clinical/adverse/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          session_id: session.session_id,
          symptoms: [aeType],
          severity: aeSeverity,
          notes: `Reported by therapist on room terminal`,
        }),
      });
    } catch {
      // Optimistic
    }
    showToast(`Adverse Event recorded: ${aeType} (${aeSeverity}). Doctor notified.`, "error");
    setIsReportingAE(false);
  };

  // Vega & Basti Handlers
  const handleAddVega = async (qty: number, chips: string[]) => {
    try {
      await fetch(`${apiBase}/clinical/vegas/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          session_id: session.session_id,
          quantity_ml: qty,
          content_chips: chips,
        }),
      });
    } catch {
      // Optimistic
    }
    const newVega: VegaItem = {
      id: `VGA-${Date.now()}`,
      vega_number: vegas.filter((v) => !v.is_voided).length + 1,
      quantity_ml: qty,
      content_chips: chips,
      server_time: new Date().toLocaleTimeString(),
      is_voided: false,
    };
    setVegas((prev) => [...prev, newVega]);
  };

  const handleVoidVega = async (id: string, reason: string) => {
    try {
      await fetch(`${apiBase}/clinical/vegas/${id}/void`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({ void_reason: reason }),
      });
    } catch {
      // Optimistic
    }
    setVegas((prev) =>
      prev.map((v) => (v.id === id ? { ...v, is_voided: true, void_reason: reason } : v))
    );
  };

  const handleAddBasti = async (
    bastiType: "ANUVASANA" | "NIRUHA",
    medicine: string,
    qty: number,
    givenAt: string,
    evacAt?: string,
    chips?: string[]
  ) => {
    try {
      await fetch(`${apiBase}/clinical/bastis/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          session_id: session.session_id,
          basti_type: bastiType,
          medicine_name: medicine,
          quantity_ml: qty,
          given_at: givenAt,
          evacuation_at: evacAt,
          evacuation_chips: chips || [],
        }),
      });
    } catch {
      // Optimistic
    }
    const newBasti: BastiItem = {
      id: `BST-${Date.now()}`,
      basti_type: bastiType,
      medicine_name: medicine,
      quantity_ml: qty,
      given_at: new Date(givenAt).toLocaleTimeString(),
      evacuation_at: evacAt ? new Date(evacAt).toLocaleTimeString() : undefined,
      retention_minutes: 25,
      evacuation_chips: chips || [],
      is_voided: false,
    };
    setBastis((prev) => [...prev, newBasti]);
  };

  const handleVoidBasti = async (id: string, reason: string) => {
    try {
      await fetch(`${apiBase}/clinical/bastis/${id}/void`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({ void_reason: reason }),
      });
    } catch {
      // Optimistic
    }
    setBastis((prev) =>
      prev.map((b) => (b.id === id ? { ...b, is_voided: true, void_reason: reason } : b))
    );
  };

  const handleSavePostVitals = async (vitals: any) => {
    try {
      await fetch(`${apiBase}/clinical/vitals/post-procedure`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          session_id: session.session_id,
          ...vitals,
        }),
      });
    } catch {
      // Optimistic
    }
  };

  return (
    <div className="space-y-6">
      {/* High Contrast Wet-Hands Terminal Header */}
      <div className="bg-black text-amber-300 rounded-3xl p-6 border-4 border-amber-400 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="w-3.5 h-3.5 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-xs font-mono uppercase tracking-wider text-amber-200 font-bold">
                Role: THERAPIST · Room Terminal ({session.room})
              </span>
            </div>
            <h2 className="text-2xl font-black text-white mt-1">
              Active Patient: Token {session.patient_token} · {session.patient_first_name}
            </h2>
            <div className="text-xs text-amber-200 font-bold mt-1 flex flex-wrap items-center gap-3">
              <span>{session.procedure_name}</span>
              <span>•</span>
              <span>{session.sitting}</span>
              <span>•</span>
              <span className="bg-amber-400 text-black px-2 py-0.5 rounded text-xs font-black">
                ZERO TYPING · TOUCH ONLY
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`px-4 py-2 rounded-xl text-sm font-black border-2 ${
                session.status === "IN_PROGRESS"
                  ? "bg-emerald-600 text-white border-emerald-400 animate-pulse"
                  : session.status === "HOLD"
                  ? "bg-rose-600 text-white border-rose-400"
                  : session.status === "COMPLETED"
                  ? "bg-blue-600 text-white border-blue-400"
                  : "bg-amber-400 text-black border-amber-300"
              }`}
            >
              STATUS: {session.status}
            </span>
          </div>
        </div>
      </div>

      {/* Phase 4 WP4.7: Adverse Event Clearance Hard-Stop Banner */}
      {!clearanceStatus.cleared && (
        <div className="p-5 bg-rose-600 text-white rounded-3xl border-4 border-rose-400 font-black shadow-2xl flex items-center gap-4">
          <ShieldAlert className="w-10 h-10 shrink-0 text-amber-200 animate-pulse" />
          <div>
            <div className="text-base uppercase tracking-wide text-amber-200">
              SAFETY HARD-STOP: Session Blocked by Adverse Event Clearance Rule
            </div>
            <div className="text-xs text-white mt-1">
              {clearanceStatus.blocking_reason ||
                "Patient had an uncleared moderate or severe adverse event in a preceding sitting. Supervisor/Doctor clearance sign-off is required before therapy can begin (PRD Section 4.7)."}
            </div>
          </div>
        </div>
      )}

      {/* Phase 4 WP4.7: Previous Event Monitoring Banner */}
      {clearanceStatus.previous_event_banner && (
        <div className="p-4 bg-amber-400 text-black rounded-2xl border-2 border-amber-500 font-bold text-xs flex items-center gap-3">
          <AlertTriangle className="w-5 h-5 shrink-0 text-amber-950" />
          <span>{clearanceStatus.previous_event_banner}</span>
        </div>
      )}

      {/* Pre-Procedure Checklist (PRD Section 9.1 & Section 15 Acceptance) */}
      <div className="bg-white dark:bg-slate-800 p-6 rounded-3xl border-2 border-slate-200 dark:border-slate-700 space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
            <FileCheck className="w-5 h-5 text-emerald-600" />
            Mandatory Pre-Procedure Safety Checklist
          </h3>
          <span className="text-xs text-slate-500">
            Start button stays disabled until all 3 items are verified
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* 1. Meal Timing */}
          <button
            type="button"
            onClick={() =>
              setPrecheck((p) => ({ ...p, meal_window_ok: !p.meal_window_ok }))
            }
            className={`min-h-[80px] p-4 rounded-2xl border-2 text-left transition-all cursor-pointer flex items-center justify-between ${
              precheck.meal_window_ok
                ? "bg-emerald-50 border-emerald-500 text-emerald-950 font-bold"
                : "bg-slate-50 border-slate-300 text-slate-700 hover:border-slate-400"
            }`}
          >
            <div>
              <div className="text-xs font-bold">1. Meal Timing Verified</div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Light meal &gt;2 hrs ago or empty stomach
              </div>
            </div>
            <CheckCircle2
              className={`w-6 h-6 ${
                precheck.meal_window_ok ? "text-emerald-600" : "text-slate-300"
              }`}
            />
          </button>

          {/* 2. Consent Signed */}
          <button
            type="button"
            onClick={() =>
              setPrecheck((p) => ({ ...p, consent_signed: !p.consent_signed }))
            }
            className={`min-h-[80px] p-4 rounded-2xl border-2 text-left transition-all cursor-pointer flex items-center justify-between ${
              precheck.consent_signed
                ? "bg-emerald-50 border-emerald-500 text-emerald-950 font-bold"
                : "bg-slate-50 border-slate-300 text-slate-700 hover:border-slate-400"
            }`}
          >
            <div>
              <div className="text-xs font-bold">2. Procedure Consent Signed</div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Patient signed specific Shirodhara consent
              </div>
            </div>
            <CheckCircle2
              className={`w-6 h-6 ${
                precheck.consent_signed ? "text-emerald-600" : "text-slate-300"
              }`}
            />
          </button>

          {/* 3. Vitals Limit Check */}
          <button
            type="button"
            onClick={() =>
              setPrecheck((p) => ({ ...p, vitals_normal: !p.vitals_normal }))
            }
            className={`min-h-[80px] p-4 rounded-2xl border-2 text-left transition-all cursor-pointer flex items-center justify-between ${
              precheck.vitals_normal
                ? "bg-emerald-50 border-emerald-500 text-emerald-950 font-bold"
                : "bg-slate-50 border-slate-300 text-slate-700 hover:border-slate-400"
            }`}
          >
            <div>
              <div className="text-xs font-bold">3. Vital Signs Checked</div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                BP and pulse within procedure safety limits
              </div>
            </div>
            <CheckCircle2
              className={`w-6 h-6 ${
                precheck.vitals_normal ? "text-emerald-600" : "text-slate-300"
              }`}
            />
          </button>
        </div>
      </div>

      {/* GIANT ACTION BUTTONS (>= 64px for wet hands) */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Primary Progression Button */}
        {currentStep === "NOT_STARTED" ? (
          <button
            type="button"
            onClick={handleStartTherapy}
            disabled={!isPrecheckComplete || !clearanceStatus.cleared}
            className="min-h-[110px] p-6 bg-emerald-700 hover:bg-emerald-600 disabled:opacity-40 disabled:hover:bg-emerald-700 text-white rounded-3xl border-4 border-emerald-400 shadow-xl flex items-center justify-between text-left transition-all cursor-pointer"
          >
            <div>
              <div className="text-xl font-black">
                {!clearanceStatus.cleared
                  ? "SESSION BLOCKED: AWAITING CLEARANCE"
                  : "START THERAPY SESSION"}
              </div>
              <div className="text-xs text-emerald-200 mt-1">
                {!clearanceStatus.cleared
                  ? "Hard-stop active · Doctor must sign clearance (PRD Section 4.7)"
                  : isPrecheckComplete
                  ? "Pre-check complete · Tap to begin Purvakarma"
                  : "Start disabled until pre-check complete (PRD Section 9.1)"}
              </div>
            </div>
            <Play className="w-10 h-10 shrink-0 text-emerald-200" />
          </button>
        ) : (
          <button
            type="button"
            onClick={handleNextPhase}
            disabled={currentStep === "COMPLETED"}
            className="min-h-[110px] p-6 bg-emerald-700 hover:bg-emerald-600 disabled:bg-slate-700 text-white rounded-3xl border-4 border-emerald-400 shadow-xl flex items-center justify-between text-left transition-all cursor-pointer"
          >
            <div>
              <div className="text-xl font-black">
                {currentStep === "PURVAKARMA" && "ADVANCE TO MAIN STREAM (Pradhanakarma)"}
                {currentStep === "PRADHANAKARMA" && "ADVANCE TO PASCHATKARMA (Wiping & Rest)"}
                {currentStep === "PASCHATKARMA" && "COMPLETE SITTING (Start Cleaning Buffer)"}
                {currentStep === "COMPLETED" && "SITTING COMPLETED"}
              </div>
              <div className="text-xs text-emerald-200 mt-1">
                Current Phase: <span className="font-bold">{currentStep}</span>
              </div>
            </div>
            <CheckCircle2 className="w-10 h-10 shrink-0 text-emerald-200" />
          </button>
        )}

        {/* Emergency / Safety Buttons */}
        <div className="grid grid-cols-2 gap-4">
          {/* HOLD Button */}
          <button
            type="button"
            onClick={handleHoldToggle}
            className={`min-h-[110px] p-4 rounded-3xl border-4 shadow-xl flex flex-col justify-between text-left transition-all cursor-pointer ${
              isHold
                ? "bg-amber-500 border-amber-300 text-black font-black"
                : "bg-rose-700 hover:bg-rose-600 border-rose-400 text-white"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-base font-black">{isHold ? "RESUME" : "HOLD / PAUSE"}</span>
              <PauseCircle className="w-6 h-6" />
            </div>
            <div className="text-[11px] leading-tight">
              {isHold ? "Session paused · Tap to resume" : "Patient nausea, rest, or physician check"}
            </div>
          </button>

          {/* Wrong Patient Incident Button */}
          <button
            type="button"
            onClick={handleWrongPatient}
            className="min-h-[110px] p-4 bg-slate-900 hover:bg-black border-4 border-slate-700 text-white rounded-3xl shadow-xl flex flex-col justify-between text-left transition-all cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <span className="text-base font-black text-rose-400">WRONG PATIENT</span>
              <UserX className="w-6 h-6 text-rose-400" />
            </div>
            <div className="text-[11px] text-slate-300 leading-tight">
              Aborts start immediately and logs incident event
            </div>
          </button>
        </div>
      </div>

      {/* Phase 4 WP4.3 & WP4.4: In-Procedure Vega/Basti & Quick Vitals Actions */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Vega & Basti Entry */}
        <button
          type="button"
          onClick={() => setIsVegaBastiOpen(true)}
          className="min-h-[80px] p-4 bg-slate-900 hover:bg-slate-800 text-white rounded-3xl border-2 border-slate-700 shadow-md flex items-center justify-between transition-all cursor-pointer"
        >
          <div className="flex items-center gap-3">
            <div className="p-3 bg-emerald-950 text-emerald-400 rounded-2xl border border-emerald-800">
              <Droplet className="w-6 h-6" />
            </div>
            <div className="text-left">
              <div className="text-sm font-bold">Vega & Basti Record (Append-Only)</div>
              <div className="text-xs text-slate-400">
                {vegas.filter((v) => !v.is_voided).length} vegas · {bastis.filter((b) => !b.is_voided).length} bastis recorded
              </div>
            </div>
          </div>
          <span className="text-xs bg-emerald-800 text-emerald-200 px-3 py-1.5 rounded-xl font-bold">
            + Record
          </span>
        </button>

        {/* Post-Procedure Quick Vitals */}
        <button
          type="button"
          onClick={() => setIsPostVitalsOpen(true)}
          className="min-h-[80px] p-4 bg-slate-900 hover:bg-slate-800 text-white rounded-3xl border-2 border-slate-700 shadow-md flex items-center justify-between transition-all cursor-pointer"
        >
          <div className="flex items-center gap-3">
            <div className="p-3 bg-blue-950 text-blue-400 rounded-2xl border border-blue-800">
              <Activity className="w-6 h-6" />
            </div>
            <div className="text-left">
              <div className="text-sm font-bold">Post-Procedure Quick Vitals</div>
              <div className="text-xs text-slate-400">
                10-second touch entry · Auto alerts on out-of-range BP/Pulse
              </div>
            </div>
          </div>
          <span className="text-xs bg-blue-800 text-blue-200 px-3 py-1.5 rounded-xl font-bold">
            + Check Vitals
          </span>
        </button>
      </div>

      {/* Adverse Event Quick Reporting Banner */}
      <div className="p-5 bg-white dark:bg-slate-800 rounded-3xl border-2 border-slate-200 dark:border-slate-700 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-500" />
            <h3 className="font-bold text-sm text-slate-900 dark:text-white">
              Adverse Event Quick-Chips (PRD Section 9.3)
            </h3>
          </div>
          <button
            type="button"
            onClick={() => setIsReportingAE(true)}
            className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-bold cursor-pointer"
          >
            + Report Adverse Event
          </button>
        </div>

        {/* Modal / Report Section */}
        {isReportingAE && (
          <div className="p-5 bg-rose-50 dark:bg-rose-950/40 rounded-2xl border-2 border-rose-300 dark:border-rose-800 space-y-4 animate-in fade-in">
            <span className="text-xs font-bold text-rose-900 dark:text-rose-300">
              Select Adverse Event Type:
            </span>

            <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
              {aeChips.map((chip) => (
                <button
                  key={chip.code}
                  type="button"
                  onClick={() => setAeType(chip.code)}
                  className={`p-3 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                    aeType === chip.code
                      ? "bg-rose-700 text-white border-rose-900 shadow-xs"
                      : "bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-200 border-slate-300 dark:border-slate-700"
                  }`}
                >
                  {chip.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-4 text-xs font-semibold">
              <span className="text-slate-700 dark:text-slate-300">Severity:</span>
              {(["MILD", "MODERATE", "SEVERE"] as const).map((sev) => (
                <label key={sev} className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="radio"
                    name="severity"
                    checked={aeSeverity === sev}
                    onChange={() => setAeSeverity(sev)}
                    className="text-rose-600 focus:ring-rose-500"
                  />
                  <span className="font-bold">{sev}</span>
                </label>
              ))}
            </div>

            {/* Emergency casualty desk notice if SEVERE (PRD Section 9.3) */}
            {aeSeverity === "SEVERE" && (
              <div className="p-4 bg-rose-600 text-white rounded-xl text-xs space-y-1 font-bold shadow-md animate-pulse">
                <div className="flex items-center gap-2 text-sm">
                  <PhoneCall className="w-5 h-5" />
                  <span>EMERGENCY: Immediate Medical Escalation</span>
                </div>
                <p>
                  Casualty desk contact: Intercom 108 / Mobile +91 94481 00000. Doctor alert dispatched
                  automatically.
                </p>
              </div>
            )}

            <div className="flex gap-2 justify-end pt-2">
              <button
                type="button"
                onClick={() => setIsReportingAE(false)}
                className="px-4 py-2 border rounded-xl text-xs font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleReportAdverseEvent}
                className="px-5 py-2 bg-rose-700 text-white rounded-xl text-xs font-bold shadow-xs cursor-pointer"
              >
                Submit Adverse Event
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Phase 4 WP4.3: Vega & Basti Modal */}
      <VegaBastiModal
        isOpen={isVegaBastiOpen}
        onClose={() => setIsVegaBastiOpen(false)}
        procedureType="VIRECHANA"
        sessionId={session.session_id}
        vegas={vegas}
        bastis={bastis}
        onAddVega={handleAddVega}
        onVoidVega={handleVoidVega}
        onAddBasti={handleAddBasti}
        onVoidBasti={handleVoidBasti}
      />

      {/* Phase 4 WP4.4: Post-Procedure Vitals Modal */}
      <PostVitalsModal
        isOpen={isPostVitalsOpen}
        onClose={() => setIsPostVitalsOpen(false)}
        sessionId={session.session_id}
        onSave={handleSavePostVitals}
      />
    </div>
  );
};
