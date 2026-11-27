import React, { useState, useEffect } from "react";
import {
  Play,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  ShieldAlert,
  Droplet,
} from "lucide-react";
import { SampleBadge } from "../ui/components/SampleBadge";
import { FloorTherapistScreen } from "./FloorTherapistScreen";
import { TherapistRosterScreen } from "./TherapistRosterScreen";
import { useToast } from "../ui/components/Toast";

interface TherapistHomeScreenProps {
  userName?: string;
  roomName?: string;
}

export const TherapistHomeScreen: React.FC<TherapistHomeScreenProps> = ({
  userName = "Ramesh Naik",
  roomName = "Room 101 · Shirodhara Suite",
}) => {
  const { showToast } = useToast();
  const [activeTab, setActiveTab] = useState<"treatment" | "detailed_flow" | "roster">("treatment");

  // Active Session State
  const [sessionStatus, setSessionStatus] = useState<"READY" | "IN_PROGRESS" | "COMPLETED">("READY");
  const [elapsedSeconds, setElapsedSeconds] = useState(1455); // 24m 15s elapsed
  const totalSeconds = 2700; // 45m session
  const [isHelpRequested, setIsHelpRequested] = useState(false);
  const [showAdverseDialog, setShowAdverseDialog] = useState(false);
  const [adverseType, setAdverseType] = useState("Dizziness / Lightheadedness");
  const [quickObservations, setQuickObservations] = useState<string[]>(["Comfortable"]);

  // Timer simulation when in progress
  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (sessionStatus === "IN_PROGRESS") {
      interval = setInterval(() => {
        setElapsedSeconds((prev) => (prev < totalSeconds ? prev + 1 : prev));
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [sessionStatus, totalSeconds]);

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  const handleStartTherapy = () => {
    setSessionStatus("IN_PROGRESS");
    showToast("Therapy session started. Timer active.", "success");
  };

  const handleEndTherapy = () => {
    setSessionStatus("COMPLETED");
    showToast("Therapy completed successfully. Paschatkarma logged.", "success");
  };

  const handleNeedHelp = () => {
    setIsHelpRequested(true);
    showToast("Supervisor notified for Room 101 assistance.", "warning");
  };

  const handleConfirmAdverse = () => {
    setShowAdverseDialog(false);
    setSessionStatus("READY");
    showToast(`Adverse event reported (${adverseType}). Floor supervisor alerted.`, "error");
  };

  const toggleObservation = (tag: string) => {
    setQuickObservations((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]
    );
  };

  return (
    <div className="space-y-6">
      {/* Top Mode Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[var(--color-border)]">
        <div>
          <h2 className="text-xl font-bold text-[var(--color-text)] flex items-center gap-2">
            <span>Treatment Room Terminal</span>
            <span className="text-xs font-normal text-[var(--color-muted)]">· {roomName}</span>
          </h2>
          <p className="text-xs text-[var(--color-muted)]">
            Assigned therapist: <span className="font-semibold text-[var(--color-text)]">{userName}</span>
          </p>
        </div>

        {/* View Switcher */}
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
            Touch Terminal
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
            Detailed Workflow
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
            Duty Roster
          </button>
        </div>
      </div>

      {activeTab === "treatment" ? (
        <div className="space-y-6">
          {/* Patient & Procedure Hero Card (High Contrast for Treatment Room Tablet) */}
          <div className="rounded-3xl p-6 sm:p-8 bg-[var(--color-card)] border-2 border-[var(--color-border)] shadow-xl space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[var(--color-border)]">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs uppercase tracking-wider font-bold text-[var(--color-action)]">
                    Current Patient In Room
                  </span>
                  <SampleBadge />
                </div>
                <h1 className="text-3xl sm:text-4xl font-extrabold text-[var(--color-text)] tracking-tight">
                  Sunita Patil
                </h1>
                <p className="text-sm text-[var(--color-muted)]">
                  Token #T-07 · Female, 42 yrs · UHID: AYUR-2026-00412
                </p>
              </div>

              {/* Status & Timer */}
              <div className="flex flex-col items-end gap-1.5">
                <span
                  className={`px-4 py-1.5 rounded-full text-xs font-bold tracking-wide uppercase ${
                    sessionStatus === "IN_PROGRESS"
                      ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 animate-pulse"
                      : sessionStatus === "COMPLETED"
                      ? "bg-blue-500/20 text-blue-400 border border-blue-500/40"
                      : "bg-amber-500/20 text-amber-400 border border-amber-500/40"
                  }`}
                >
                  {sessionStatus === "IN_PROGRESS"
                    ? "Session In Progress"
                    : sessionStatus === "COMPLETED"
                    ? "Session Finished"
                    : "Ready to Begin"}
                </span>

                <div className="text-right">
                  <div className="text-3xl sm:text-4xl font-black font-mono tracking-tight text-[var(--color-text)]">
                    {formatTime(elapsedSeconds)}{" "}
                    <span className="text-sm font-sans font-medium text-[var(--color-muted)]">
                      / {formatTime(totalSeconds)}
                    </span>
                  </div>
                  <div className="text-xs text-[var(--color-muted)] font-medium">
                    Remaining: {formatTime(Math.max(0, totalSeconds - elapsedSeconds))}
                  </div>
                </div>
              </div>
            </div>

            {/* Prescribed Procedure & Safety Instructions */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] space-y-1.5">
                <span className="text-xs uppercase font-bold text-[var(--color-muted)] tracking-wider">
                  Prescribed Therapy
                </span>
                <p className="text-lg font-bold text-[var(--color-text)]">
                  Shirodhara (Forehead Oil Stream)
                </p>
                <p className="text-xs text-[var(--color-muted)]">
                  Sitting 1 of 7 · Duration: 45 minutes · Oil Temperature: Luke-warm (38°C)
                </p>
                <div className="pt-1 flex items-center gap-2 text-xs font-medium text-[var(--color-text)]">
                  <Droplet className="w-3.5 h-3.5 text-amber-500" />
                  <span>Mahanarayana Taila & Ksheerabala Taila (1:1 warm mix)</span>
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] space-y-1.5">
                <span className="text-xs uppercase font-bold text-[var(--color-warning)] tracking-wider flex items-center gap-1.5">
                  <ShieldAlert className="w-4 h-4" />
                  Precautions & Alerts
                </span>
                <ul className="text-xs space-y-1 text-[var(--color-text)] font-medium">
                  <li className="flex items-center gap-1.5">
                    <span className="text-emerald-500 font-bold">✓</span>
                    <span>Meal window verified (light breakfast &gt; 2 hrs ago)</span>
                  </li>
                  <li className="flex items-center gap-1.5">
                    <span className="text-emerald-500 font-bold">✓</span>
                    <span>Pre-procedure vitals: BP 120/78 mmHg, Pulse 74 bpm (Normal)</span>
                  </li>
                  <li className="flex items-center gap-1.5 text-amber-400">
                    <span className="font-bold">!</span>
                    <span>Gentle pressure on cervical/lumbar spine per Doctor</span>
                  </li>
                </ul>
              </div>
            </div>

            {/* Quick Single-Tap Observations (No Typing Required) */}
            <div className="space-y-2">
              <span className="text-xs font-bold text-[var(--color-muted)] uppercase tracking-wider">
                Quick Single-Tap Observations
              </span>
              <div className="flex flex-wrap gap-2">
                {[
                  "Comfortable",
                  "Deep Relaxation",
                  "Normal Perspiration",
                  "Skin Color Normal",
                  "Eyes Closed / Calm",
                  "Slight Restlessness",
                  "Mild Headache",
                  "Pulse Normal",
                ].map((chip) => {
                  const isSelected = quickObservations.includes(chip);
                  return (
                    <button
                      key={chip}
                      type="button"
                      onClick={() => toggleObservation(chip)}
                      className={`px-4 py-2.5 rounded-xl text-sm font-semibold border transition-all cursor-pointer ${
                        isSelected
                          ? "bg-[var(--color-action)] text-[var(--color-action-text)] border-[var(--color-action)] shadow-xs"
                          : "bg-[var(--color-raised)] text-[var(--color-text)] border-[var(--color-border)] hover:border-[var(--color-action)]"
                      }`}
                    >
                      {isSelected ? `✓ ${chip}` : chip}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* THE FOUR PRIMARY LARGE TOUCH ACTIONS (PRD WP R7: >= 72px tall, >= 22px text) */}
            <div className="pt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {/* Action 1: Start Therapy */}
              <button
                type="button"
                onClick={handleStartTherapy}
                disabled={sessionStatus === "IN_PROGRESS"}
                className={`min-h-[76px] rounded-2xl font-black text-2xl flex items-center justify-center gap-3 transition-all cursor-pointer shadow-lg active:scale-98 ${
                  sessionStatus === "IN_PROGRESS"
                    ? "bg-emerald-950/40 text-emerald-700 border-2 border-emerald-900 cursor-not-allowed"
                    : "bg-emerald-600 hover:bg-emerald-500 text-white border-2 border-emerald-400 shadow-emerald-900/30"
                }`}
              >
                <Play className="w-8 h-8 fill-current" />
                <span>Start</span>
              </button>

              {/* Action 2: End Therapy */}
              <button
                type="button"
                onClick={handleEndTherapy}
                disabled={sessionStatus === "COMPLETED"}
                className={`min-h-[76px] rounded-2xl font-black text-2xl flex items-center justify-center gap-3 transition-all cursor-pointer shadow-lg active:scale-98 ${
                  sessionStatus === "COMPLETED"
                    ? "bg-blue-950/40 text-blue-700 border-2 border-blue-900 cursor-not-allowed"
                    : "bg-blue-600 hover:bg-blue-500 text-white border-2 border-blue-400 shadow-blue-900/30"
                }`}
              >
                <CheckCircle2 className="w-8 h-8" />
                <span>End</span>
              </button>

              {/* Action 3: Need Help / Delay */}
              <button
                type="button"
                onClick={handleNeedHelp}
                className={`min-h-[76px] rounded-2xl font-black text-2xl flex items-center justify-center gap-3 transition-all cursor-pointer shadow-lg active:scale-98 ${
                  isHelpRequested
                    ? "bg-amber-500 text-black border-2 border-amber-300 ring-4 ring-amber-400/30"
                    : "bg-amber-600 hover:bg-amber-500 text-black border-2 border-amber-400"
                }`}
              >
                <HelpCircle className="w-8 h-8" />
                <span>{isHelpRequested ? "Help Sent" : "Need Help"}</span>
              </button>

              {/* Action 4: Report Adverse Event / Stop */}
              <button
                type="button"
                onClick={() => setShowAdverseDialog(true)}
                className="min-h-[76px] rounded-2xl font-black text-2xl flex items-center justify-center gap-3 bg-red-600 hover:bg-red-500 text-white border-2 border-red-400 shadow-lg shadow-red-900/30 transition-all cursor-pointer active:scale-98"
              >
                <AlertTriangle className="w-8 h-8" />
                <span>Stop / Event</span>
              </button>
            </div>
          </div>
        </div>
      ) : activeTab === "detailed_flow" ? (
        <FloorTherapistScreen />
      ) : (
        <TherapistRosterScreen onStartTherapy={() => setActiveTab("treatment")} />
      )}

      {/* Adverse Event Confirmation Dialog */}
      {showAdverseDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="w-full max-w-lg rounded-3xl bg-[var(--color-card)] border-2 border-[var(--color-danger)] p-6 sm:p-8 space-y-6 shadow-2xl">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-2xl bg-red-500/20 text-red-500 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-7 h-7" />
              </div>
              <div className="space-y-1">
                <h3 className="text-xl font-bold text-[var(--color-text)]">
                  Report Adverse Event & Stop Therapy
                </h3>
                <p className="text-xs text-[var(--color-muted)]">
                  This will halt the current session immediately and alert the Panchakarma Supervisor and Duty Doctor.
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-bold uppercase tracking-wider text-[var(--color-muted)]">
                Observed Symptom
              </label>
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
            </div>

            <div className="flex items-center justify-end gap-3 pt-4 border-t border-[var(--color-border)]">
              <button
                type="button"
                onClick={() => setShowAdverseDialog(false)}
                className="px-5 py-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-sm font-bold text-[var(--color-text)] hover:bg-[var(--color-card)] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmAdverse}
                className="px-6 py-3 rounded-xl bg-red-600 hover:bg-red-500 text-white text-sm font-bold shadow-lg shadow-red-900/30 cursor-pointer"
              >
                Halt Session & Alert Team
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
