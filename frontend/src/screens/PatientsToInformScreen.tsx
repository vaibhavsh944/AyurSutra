import React, { useState, useEffect, useCallback } from "react";
import {
  PhoneCall,
  CheckCircle2,
  Flame,
  Search,
  RefreshCw,
  PhoneOff,
  AlertTriangle,
} from "lucide-react";
import { useToast } from "../ui/components/Toast";

export interface PatientInformTaskItem {
  id: string;
  patient_uhid: string;
  patient_name: string;
  phone_number: string;
  reason_type: string;
  old_time_desc: string;
  new_time_desc: string;
  explanation: string;
  primary_language: string;
  status: string;
  due_by: string;
  is_overdue_red: boolean;
  outcome_notes?: string | null;
}

interface PatientsToInformScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  userRole?: string;
}

export const PatientsToInformScreen: React.FC<PatientsToInformScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  userRole = "SUPERVISOR",
}) => {
  const { showToast } = useToast();

  const [tasks, setTasks] = useState<PatientInformTaskItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [notesByTask, setNotesByTask] = useState<Record<string, string>>({});
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const fetchTasks = useCallback(async () => {
    setLoading(true);
    setErrorBanner(null);
    try {
      const res = await fetch(`${apiBase}/scheduling/inform-tasks`, {
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setTasks(Array.isArray(data) ? data : []);
      } else {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        setErrorBanner(err.detail || "Unable to load patient inform queue.");
      }
    } catch {
      setErrorBanner("Network error reaching patient inform queue.");
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    fetchTasks();
  }, [fetchTasks, userRole]);

  const handleRecordOutcome = async (
    taskId: string,
    outcomeStatus: "CALLED" | "NOT_REACHABLE" | "INFORMED"
  ) => {
    const notes = (notesByTask[taskId] || "").trim() || `Recorded ${outcomeStatus} by ${userRole}`;
    try {
      const res = await fetch(`${apiBase}/scheduling/inform-tasks/${taskId}/record`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          status: outcomeStatus,
          outcome_notes: notes,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Failed to record call outcome.", "error");
        return;
      }
      showToast(`Inform task updated to ${outcomeStatus}`, "success");
      setNotesByTask((prev) => {
        const next = { ...prev };
        delete next[taskId];
        return next;
      });
      await fetchTasks();
    } catch {
      showToast("Network error saving call outcome.", "error");
    }
  };

  const filteredTasks = tasks.filter((t) => {
    const q = searchQuery.toLowerCase();
    return (
      (t.patient_name || "").toLowerCase().includes(q) ||
      (t.patient_uhid || "").toLowerCase().includes(q) ||
      (t.phone_number || "").includes(q) ||
      (t.explanation || "").toLowerCase().includes(q)
    );
  });

  const redAlertCount = tasks.filter((t) => t.is_overdue_red).length;

  return (
    <div className="space-y-6 animate-in fade-in">
      <div className="bg-slate-900 text-white rounded-2xl p-5 border border-slate-800 shadow-xl flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <PhoneCall className="w-6 h-6 text-sky-400" />
            <h1 className="text-xl font-bold tracking-tight">Patients to Inform Queue</h1>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Schedule-shift communication tracker (unmasked numbers restricted to Reception; masked for Supervisor).
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span className="px-3 py-1 bg-sky-950 text-sky-300 border border-sky-800 rounded-full text-xs font-bold font-mono">
            Role: {userRole}
          </span>
          <button
            type="button"
            onClick={fetchTasks}
            disabled={loading}
            className="p-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-slate-300 transition-all cursor-pointer"
            title="Refresh Tasks"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-sky-400" : ""}`} />
          </button>
        </div>
      </div>

      {errorBanner && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 text-rose-400 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorBanner}</span>
        </div>
      )}

      {redAlertCount > 0 && (
        <div className="bg-rose-950/80 border-2 border-rose-600 p-4 rounded-2xl flex items-center justify-between gap-4 text-rose-200 text-xs shadow-lg">
          <div className="flex items-center gap-3">
            <Flame className="w-6 h-6 text-rose-400 shrink-0" />
            <div>
              <strong className="text-rose-100 text-sm">
                OVERDUE CALL ALERT ({redAlertCount} Patient(s)):
              </strong>
              <p className="text-[11px] text-rose-300 mt-0.5">
                Affected patient(s) have passed their call due threshold and still need confirmation.
              </p>
            </div>
          </div>
          <span className="px-3 py-1 bg-rose-700 text-white rounded-xl text-xs font-bold uppercase tracking-wider shrink-0">
            Urgent Call
          </span>
        </div>
      )}

      <div className="flex items-center justify-between gap-4 bg-white dark:bg-slate-900 p-4 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-xs">
        <div className="flex items-center gap-2 flex-1 max-w-md bg-slate-100 dark:bg-slate-800 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700">
          <Search className="w-4 h-4 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by patient name, UHID, or phone..."
            className="w-full bg-transparent text-xs text-slate-900 dark:text-white outline-none font-medium"
          />
        </div>

        <div className="text-xs text-slate-500 font-medium">
          Pending Inform Tasks: <strong>{tasks.length}</strong>
        </div>
      </div>

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-sm overflow-hidden">
        {filteredTasks.length === 0 ? (
          <div className="text-center py-12 text-xs text-slate-400 space-y-2">
            <CheckCircle2 className="w-8 h-8 mx-auto text-emerald-500" />
            <p>All affected patients have been informed or acknowledged.</p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {filteredTasks.map((task) => (
              <div
                key={task.id}
                className={`p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 transition-all ${
                  task.is_overdue_red
                    ? "bg-rose-50/70 dark:bg-rose-950/20 border-l-4 border-rose-600"
                    : "hover:bg-slate-50 dark:hover:bg-slate-800/50"
                }`}
              >
                <div className="space-y-1.5 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-slate-900 dark:text-white text-sm">
                      {task.patient_name}
                    </span>
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300">
                      {task.patient_uhid}
                    </span>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-500">
                      {task.reason_type} · {task.status}
                    </span>
                    {task.is_overdue_red && (
                      <span className="px-2 py-0.5 text-[9px] font-bold rounded-full bg-rose-600 text-white flex items-center gap-1">
                        <Flame className="w-3 h-3" />
                        <span>Overdue</span>
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-300">
                    <span className="flex items-center gap-1 font-mono font-bold text-sky-700 dark:text-sky-300 bg-sky-50 dark:bg-sky-950 px-2 py-0.5 rounded-md">
                      <PhoneCall className="w-3.5 h-3.5" />
                      {task.phone_number}
                    </span>
                    <span>•</span>
                    <span>
                      Schedule Update:{" "}
                      <strong className="text-slate-400 line-through mr-1">{task.old_time_desc}</strong>
                      <strong className="text-emerald-600 dark:text-emerald-400 font-bold">{task.new_time_desc}</strong>
                    </span>
                  </div>

                  <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                    <strong>Details:</strong> {task.explanation}
                  </p>

                  <input
                    type="text"
                    placeholder="Call notes (who answered / confirmed time)..."
                    value={notesByTask[task.id] || ""}
                    onChange={(e) => setNotesByTask((prev) => ({ ...prev, [task.id]: e.target.value }))}
                    className="w-full max-w-md px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs text-slate-900 dark:text-white"
                  />
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleRecordOutcome(task.id, "INFORMED")}
                    className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded-xl shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Informed</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleRecordOutcome(task.id, "NOT_REACHABLE")}
                    className="px-3.5 py-2 bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold rounded-xl shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
                  >
                    <PhoneOff className="w-4 h-4" />
                    <span>Not Reachable</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleRecordOutcome(task.id, "CALLED")}
                    className="px-3.5 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 text-slate-800 dark:text-slate-200 text-xs font-bold rounded-xl transition-all cursor-pointer"
                  >
                    Called / Voicemail
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
