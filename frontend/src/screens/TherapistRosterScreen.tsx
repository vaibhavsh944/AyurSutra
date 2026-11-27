import React, { useState, useEffect } from "react";
import {
  Clock,
  Building2,
  Lock,
  RefreshCw,
  PlayCircle,
  Bath,
  Sparkles,
} from "lucide-react";

export interface TherapistRosterItem {
  session_id: string;
  sitting_number: number;
  course_id: string;
  patient_uhid: string;
  patient_gender: string;
  procedure_code: string;
  procedure_name: string;
  room_name: string;
  washroom_info: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  status: string;
  is_changed: boolean;
  notes?: string;
}

interface TherapistRosterScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  therapistId?: string;
  onStartTherapy?: (sessionId: string) => void;
}

export const TherapistRosterScreen: React.FC<TherapistRosterScreenProps> = ({
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
  therapistId: _therapistId = "ther-deepa",
  onStartTherapy,
}) => {
  const [viewDate, setViewDate] = useState<"today" | "tomorrow">("tomorrow");
  const [loading, setLoading] = useState<boolean>(false);
  const [sessions, setSessions] = useState<TherapistRosterItem[]>([]);
  const [isLocked, setIsLocked] = useState<boolean>(true);

  const fetchRoster = async () => {
    setLoading(true);
    const targetDate =
      viewDate === "today"
        ? new Date().toISOString().split("T")[0]
        : new Date(Date.now() + 86400000).toISOString().split("T")[0];

    try {
      const res = await fetch(
        `${apiBase}/scheduling/roster/therapist?roster_date=${targetDate}`,
        {
          headers: {
            "Content-Type": "application/json",
            ...deviceHeaders,
          },
        }
      );
      if (res.ok) {
        const data = await res.json();
        setSessions(data.sessions || []);
        setIsLocked(data.is_locked || false);
      } else {
        createMockRoster();
      }
    } catch {
      createMockRoster();
    } finally {
      setLoading(false);
    }
  };

  const createMockRoster = () => {
    if (viewDate === "tomorrow") {
      setSessions([
        {
          session_id: "SES-261124-0001",
          sitting_number: 1,
          course_id: "CRS-261124-0001",
          patient_uhid: "AS-261123-0042",
          patient_gender: "FEMALE",
          procedure_code: "ABHYANGA",
          procedure_name: "Abhyanga (Sarvanga Snehanam)",
          room_name: "Panchakarma Therapy Room 1",
          washroom_info: "Attached Bath Suite",
          start_time: "09:00",
          end_time: "09:45",
          duration_minutes: 45,
          status: "SCHEDULED",
          is_changed: false,
        },
        {
          session_id: "SES-261124-0002",
          sitting_number: 3,
          course_id: "CRS-261124-0002",
          patient_uhid: "AS-261123-0019",
          patient_gender: "FEMALE",
          procedure_code: "ABHYANGA",
          procedure_name: "Abhyanga",
          room_name: "Panchakarma Therapy Room 1",
          washroom_info: "Attached Bath Suite",
          start_time: "11:30",
          end_time: "12:15",
          duration_minutes: 45,
          status: "SCHEDULED",
          is_changed: true, // Marked CHANGED after 17:00 publish
          notes: "Rescheduled +60m to accommodate VIP Emergency. Verified female therapist match.",
        },
        {
          session_id: "SES-261124-0006",
          sitting_number: 2,
          course_id: "CRS-261124-0005",
          patient_uhid: "AS-261123-0088",
          patient_gender: "FEMALE",
          procedure_code: "SHIRODHARA",
          procedure_name: "Shirodhara (Tailadhara)",
          room_name: "Shirodhara Suite 1",
          washroom_info: "Shared Washroom Pool (Bath 2)",
          start_time: "14:00",
          end_time: "14:45",
          duration_minutes: 45,
          status: "SCHEDULED",
          is_changed: false,
        },
      ]);
      setIsLocked(true);
    } else {
      setSessions([
        {
          session_id: "SES-261123-0009",
          sitting_number: 4,
          course_id: "CRS-261123-0008",
          patient_uhid: "AS-261123-0011",
          patient_gender: "FEMALE",
          procedure_code: "ABHYANGA",
          procedure_name: "Abhyanga",
          room_name: "Panchakarma Therapy Room 1",
          washroom_info: "Attached Bath Suite",
          start_time: "10:00",
          end_time: "10:45",
          duration_minutes: 45,
          status: "ARRIVED",
          is_changed: false,
        },
      ]);
      setIsLocked(false);
    }
  };

  useEffect(() => {
    fetchRoster();
  }, [viewDate]);

  const changedCount = sessions.filter((s) => s.is_changed).length;

  return (
    <div className="space-y-6 animate-in fade-in">
      {/* Tablet Header Strip */}
      <div className="bg-black text-amber-400 rounded-3xl p-6 border-4 border-amber-500 shadow-2xl flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-4 h-4 rounded-full bg-emerald-400 animate-pulse" />
            <h1 className="text-2xl font-black tracking-tight text-white">
              Therapist Duty Roster
            </h1>
          </div>
          <p className="text-xs text-amber-200 mt-1 font-mono">
            Room Tablet Read-Only Roster · Deepa Hegde (Qualified: ABHYANGA, SHIRODHARA, BASTI)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-1 flex">
            <button
              type="button"
              onClick={() => setViewDate("today")}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                viewDate === "today"
                  ? "bg-amber-500 text-black shadow-md font-black"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Today's Sessions
            </button>
            <button
              type="button"
              onClick={() => setViewDate("tomorrow")}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                viewDate === "tomorrow"
                  ? "bg-amber-500 text-black shadow-md font-black"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Tomorrow (Published Roster)
            </button>
          </div>

          <button
            type="button"
            onClick={fetchRoster}
            disabled={loading}
            className="p-3 bg-slate-900 hover:bg-slate-800 border-2 border-amber-500 rounded-2xl text-amber-300 transition-all cursor-pointer"
            title="Refresh Roster"
          >
            <RefreshCw className={`w-5 h-5 ${loading ? "animate-spin text-emerald-400" : ""}`} />
          </button>
        </div>
      </div>

      {/* Snapshot Lock Banner */}
      {viewDate === "tomorrow" && (
        <div className="bg-slate-900 border border-slate-700 p-4 rounded-2xl flex flex-wrap items-center justify-between gap-3 text-xs text-slate-300 shadow-md">
          <div className="flex items-center gap-2.5">
            <Lock className="w-5 h-5 text-emerald-400 shrink-0" />
            <span>
              <strong>Roster Snapshot {isLocked ? "Published & Locked" : "Draft"}:</strong> Locked at 17:00 yesterday by Floor Supervisor. Any changes made post-publish are highlighted with a prominent{" "}
              <strong className="text-purple-300 font-bold bg-purple-950 px-2 py-0.5 rounded-md border border-purple-700">
                CHANGED
              </strong>{" "}
              badge.
            </span>
          </div>
          {changedCount > 0 && (
            <span className="px-3 py-1 bg-purple-700 text-white rounded-xl text-xs font-bold shrink-0 animate-pulse">
              {changedCount} Session(s) Modified Post-Publish
            </span>
          )}
        </div>
      )}

      {/* Session Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {sessions.map((ses) => (
          <div
            key={ses.session_id}
            className={`p-5 rounded-3xl border-2 transition-all shadow-md relative space-y-3 ${
              ses.is_changed
                ? "bg-purple-950/20 border-purple-500 dark:bg-purple-950/40"
                : "bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800"
            }`}
          >
            {/* CHANGED Badge */}
            {ses.is_changed && (
              <div className="flex items-center justify-between pb-2 border-b border-purple-400/40">
                <span className="px-2.5 py-1 text-[10px] font-black tracking-wider uppercase rounded-lg bg-purple-700 text-white flex items-center gap-1">
                  <Sparkles className="w-3 h-3" />
                  <span>CHANGED POST-ROSTER</span>
                </span>
                <span className="text-[10px] text-purple-300 font-bold">
                  Time or Room Shifted
                </span>
              </div>
            )}

            <div className="flex items-center justify-between">
              <span className="text-sm font-black text-slate-900 dark:text-white">
                {ses.procedure_name}
              </span>
              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                Sitting #{ses.sitting_number}
              </span>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <Clock className="w-4 h-4 text-emerald-500" />
              <span className="font-mono font-bold text-slate-900 dark:text-white text-sm">
                {ses.start_time} - {ses.end_time} ({ses.duration_minutes}m)
              </span>
            </div>

            <div className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
              <div className="flex items-center gap-2">
                <Building2 className="w-3.5 h-3.5 text-slate-400" />
                <span>{ses.room_name}</span>
              </div>
              <div className="flex items-center gap-2">
                <Bath className="w-3.5 h-3.5 text-sky-400" />
                <span>{ses.washroom_info}</span>
              </div>
              <div className="text-[11px] text-slate-500">
                Patient: <strong className="text-slate-700 dark:text-slate-300">{ses.patient_uhid}</strong> ({ses.patient_gender[0]})
              </div>
            </div>

            {ses.notes && (
              <p className="text-[11px] p-2 bg-purple-900/20 rounded-xl border border-purple-800/40 text-purple-200 leading-snug">
                {ses.notes}
              </p>
            )}

            {onStartTherapy && (
              <button
                type="button"
                onClick={() => onStartTherapy(ses.session_id)}
                className="w-full py-2.5 bg-amber-500 hover:bg-amber-400 text-black text-xs font-black rounded-xl transition-all flex items-center justify-center gap-1.5 cursor-pointer shadow-sm mt-2"
              >
                <PlayCircle className="w-4 h-4" />
                <span>Open in Floor Terminal</span>
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
