import React, { useState, useEffect, useCallback } from "react";
import {
  Clock,
  Building2,
  Lock,
  RefreshCw,
  PlayCircle,
  AlertTriangle,
  CheckCircle2,
  UserCheck,
} from "lucide-react";
import { formatHospitalStatus } from "../utils/statusLabels";

export interface TherapistRosterSession {
  session_id: string;
  session_code: string;
  course_id: string;
  patient_uhid: string;
  sitting_number: number;
  total_sittings: number;
  patient_token: number | null;
  patient_first_name: string;
  procedure_code: string | null;
  procedure_name: string;
  room_id: string | null;
  room_name: string;
  therapist_id: string | null;
  therapist_name: string | null;
  session_date: string | null;
  start_time: string;
  end_time: string;
  status: string;
  is_changed: boolean;
  hold_reason?: string | null;
  patient_acknowledged: boolean;
  booking_source?: string;
  planned_duration_minutes?: number;
  planned_bath_minutes?: number;
  planned_cleaning_minutes?: number;
  bath_extended_minutes?: number;
  progress_rating?: string | null;
  therapist_progress_notes?: string | null;
  patient_next_step?: string | null;
  course_completed_sittings?: number;
}

interface TherapistRosterScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  therapistName?: string;
  onStartTherapy?: (session: TherapistRosterSession) => void;
}

export const TherapistRosterScreen: React.FC<TherapistRosterScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  therapistName = "Therapist",
  onStartTherapy,
}) => {
  const todayIso = new Date().toISOString().split("T")[0];
  const tomorrowIso = new Date(Date.now() + 86400000).toISOString().split("T")[0];

  const [selectedDate, setSelectedDate] = useState<string>(todayIso);
  const [loading, setLoading] = useState<boolean>(false);
  const [sessions, setSessions] = useState<TherapistRosterSession[]>([]);
  const [isLocked, setIsLocked] = useState<boolean>(false);
  const [publishedAt, setPublishedAt] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchRoster = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [rosterRes, statusRes] = await Promise.all([
        fetch(`${apiBase}/scheduling/roster/therapist?roster_date=${selectedDate}`, {
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/roster/status?roster_date=${selectedDate}`, {
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (rosterRes.ok) {
        const data = await rosterRes.json();
        setSessions(Array.isArray(data) ? data : []);
      } else {
        const err = await rosterRes.json().catch(() => ({ detail: `Unable to load duty roster` }));
        setErrorMsg(err.detail || "Unable to load duty roster.");
        setSessions([]);
      }
      if (statusRes.ok) {
        const st = await statusRes.json();
        setIsLocked(Boolean(st.is_locked));
        setPublishedAt(st.published_at || null);
      }
    } catch {
      setErrorMsg("Network error connecting to roster service.");
      setSessions([]);
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders, selectedDate]);

  useEffect(() => {
    fetchRoster();
  }, [fetchRoster]);

  const changedCount = sessions.filter((s) => s.is_changed).length;

  return (
    <div className="space-y-6 animate-in fade-in">
      <div className="bg-slate-900 text-amber-400 rounded-3xl p-6 border border-amber-500/40 shadow-xl flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-emerald-400 animate-pulse" />
            <h1 className="text-xl font-black tracking-tight text-white">Therapist Duty Roster</h1>
          </div>
          <p className="text-xs text-amber-200/90 mt-1 font-mono">
            Assigned Staff: {therapistName} · Date: {selectedDate}
            {publishedAt ? ` · Published ${new Date(publishedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="bg-slate-800 border border-slate-700 rounded-2xl p-1 flex items-center text-xs">
            <button
              type="button"
              onClick={() => setSelectedDate(todayIso)}
              className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                selectedDate === todayIso ? "bg-amber-500 text-black font-black" : "text-slate-300 hover:text-white"
              }`}
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => setSelectedDate(tomorrowIso)}
              className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                selectedDate === tomorrowIso ? "bg-amber-500 text-black font-black" : "text-slate-300 hover:text-white"
              }`}
            >
              Tomorrow
            </button>
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="bg-transparent text-white font-bold px-2 outline-none cursor-pointer"
            />
          </div>

          <button
            type="button"
            onClick={fetchRoster}
            disabled={loading}
            className="p-2.5 rounded-xl bg-slate-800 border border-slate-700 text-amber-300 hover:bg-slate-700 cursor-pointer"
            title="Refresh Roster"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {/* Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full font-bold flex items-center gap-1.5 ${
              isLocked
                ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/40"
                : "bg-slate-800 text-slate-300 border border-slate-700"
            }`}
          >
            <Lock className="w-3.5 h-3.5" />
            <span>{isLocked ? "Roster Published & Locked" : "Pre-Publish / Live Schedule"}</span>
          </span>
          {changedCount > 0 && (
            <span className="px-3 py-1 rounded-full font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
              {changedCount} Post-Publish Schedule Change(s)
            </span>
          )}
        </div>
        <span className="text-[var(--color-muted)] font-semibold">{sessions.length} session(s) on duty</span>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 text-rose-400 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {sessions.length === 0 ? (
        <div className="p-12 rounded-3xl border border-[var(--color-border)] bg-[var(--color-card)] text-center text-xs text-[var(--color-muted)] space-y-1">
          <p className="font-bold text-sm text-[var(--color-text)]">No therapy sessions scheduled on {selectedDate}</p>
          <p>Accepted Panchakarma sittings assigned to you will appear here automatically.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {sessions.map((s) => (
            <div
              key={s.session_id}
              className={`p-5 rounded-2xl border flex flex-col md:flex-row md:items-center justify-between gap-4 text-xs ${
                s.is_changed
                  ? "bg-purple-950/20 border-purple-500/60"
                  : s.status === "HOLD"
                    ? "bg-rose-950/20 border-rose-500/60"
                    : "bg-[var(--color-card)] border-[var(--color-border)]"
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-lg bg-[var(--color-action)]/15 text-[var(--color-action)] font-mono font-bold">
                    {s.start_time} – {s.end_time}
                  </span>
                  <span className="font-bold text-sm text-[var(--color-text)]">
                    {s.procedure_name} (Sitting {s.sitting_number} / {s.total_sittings})
                  </span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-sky-500/10 text-sky-400">
                    {s.planned_duration_minutes ?? 30}m + {s.planned_bath_minutes ?? 10}m bath + {s.planned_cleaning_minutes ?? 10}m clean
                  </span>
                  {s.booking_source === "DIRECT_PATIENT" && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-400">
                      Direct Slot
                    </span>
                  )}
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[var(--color-raised)]">
                    {formatHospitalStatus(s.status)}
                  </span>
                  {s.is_changed && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-600 text-white">CHANGED</span>
                  )}
                  {s.patient_acknowledged && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-400 flex items-center gap-1">
                      <CheckCircle2 className="w-3 h-3" />
                      Patient Confirmed
                    </span>
                  )}
                </div>

                <div className="text-[11px] text-[var(--color-muted)] flex flex-wrap items-center gap-3">
                  <span className="flex items-center gap-1 font-semibold text-[var(--color-text)]">
                    <UserCheck className="w-3.5 h-3.5 text-emerald-500" />
                    {s.patient_token != null ? `Token #${s.patient_token} · ` : ""}
                    {s.patient_first_name} ({s.patient_uhid})
                  </span>
                  <span className="flex items-center gap-1">
                    <Building2 className="w-3.5 h-3.5 text-sky-400" />
                    {s.room_name}
                  </span>
                  <span className="flex items-center gap-1 font-mono">
                    <Clock className="w-3.5 h-3.5" />
                    {s.session_code}
                  </span>
                </div>

                {s.hold_reason && (
                  <div className="text-[11px] text-rose-400 font-semibold">
                    Hold Reason: {s.hold_reason}
                  </div>
                )}
              </div>

              {onStartTherapy && (
                <button
                  type="button"
                  onClick={() => onStartTherapy(s)}
                  className="px-4 py-2.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold flex items-center gap-1.5 hover:brightness-95 cursor-pointer shrink-0"
                >
                  <PlayCircle className="w-4 h-4" />
                  <span>Open in Terminal</span>
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
