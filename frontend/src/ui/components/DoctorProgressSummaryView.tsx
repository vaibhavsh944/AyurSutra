import React from "react";
import {
  FileText,
  Printer,
  ShieldCheck,
  TrendingUp,
  Award,
} from "lucide-react";

export interface ProgressSummaryData {
  patient: {
    uhid: string;
    name: string;
    gender: string;
    dob?: string;
  };
  courses: Array<{
    course_id: string;
    procedure_code: string;
    total_sittings: number;
    completed_sittings: number;
    status: string;
    sessions: Array<{
      session_id: string;
      sitting_number: number;
      session_date: string;
      status: string;
      delay_minutes: number;
      missed_reason?: string;
    }>;
  }>;
  vitals_trend: Array<{
    session_id: string;
    bp?: string;
    pulse?: number;
    spo2?: number;
    is_out_of_range: boolean;
    recorded_at: string;
  }>;
  complaint_trends: Array<{
    complaint_name: string;
    status_change: "BETTER" | "SAME" | "WORSE";
    notes?: string;
    date?: string;
  }>;
  outcome_scores: Array<{
    scale_code: string;
    scale_version: number;
    time_point: string;
    raw_score?: number;
    band?: string;
    respondent: string;
    is_skipped: boolean;
    skip_reason?: string;
    recorded_at: string;
  }>;
  adverse_events: Array<{
    id: string;
    severity: string;
    event_chips: string[];
    occurred_at?: string;
    is_closed: boolean;
  }>;
  procedure_values: {
    vega_count: number;
    total_vega_ml: number;
    basti_count: number;
    latest_retention_minutes?: number;
    shuddhi_grade?: string;
    shuddhi_notes?: string;
  };
  clinical_record_view_logged: boolean;
}

interface DoctorProgressSummaryViewProps {
  data: ProgressSummaryData;
  onPrintOpdChart: () => void;
  onPrintBastiForm: () => void;
}

export const DoctorProgressSummaryView: React.FC<DoctorProgressSummaryViewProps> = ({
  data,
  onPrintOpdChart,
  onPrintBastiForm,
}) => {
  return (
    <div className="space-y-6">
      {/* Patient banner & Print actions */}
      <div className="bg-emerald-950 text-white p-6 rounded-2xl border border-emerald-800 shadow-md flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs bg-emerald-800 px-2.5 py-0.5 rounded text-emerald-300 font-bold">
              {data.patient.uhid}
            </span>
            <span className="text-xs text-emerald-300">
              Gender: {data.patient.gender} {data.patient.dob ? `· DOB: ${data.patient.dob}` : ""}
            </span>
          </div>
          <h2 className="text-xl font-bold mt-1 text-white">{data.patient.name}</h2>
          <div className="flex items-center gap-2 text-[11px] text-emerald-400 mt-1">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Clinical record view logged in tamper-evident event log (PRD Section 8.2).</span>
          </div>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={onPrintOpdChart}
            className="px-4 py-2 bg-emerald-800 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg border border-emerald-600 flex items-center gap-2 cursor-pointer shadow-xs"
          >
            <Printer className="w-4 h-4" />
            Print OPD Chart (A4)
          </button>
          <button
            type="button"
            onClick={onPrintBastiForm}
            className="px-4 py-2 bg-emerald-800 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg border border-emerald-600 flex items-center gap-2 cursor-pointer shadow-xs"
          >
            <Printer className="w-4 h-4" />
            Print Basti Form (A4)
          </button>
        </div>
      </div>

      {/* Grid Overview */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Procedure & Shuddhi summary */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-4">
          <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-bold text-xs">
            <Award className="w-4 h-4" />
            <h3>Procedure & Shuddhi Metrics</h3>
          </div>

          <div className="space-y-3 text-xs">
            <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 rounded-lg border border-emerald-200 dark:border-emerald-800">
              <span className="text-slate-500 font-semibold block text-[11px]">Final Shuddhi Assessment</span>
              <div className="text-lg font-bold text-emerald-800 dark:text-emerald-300 mt-0.5">
                {data.procedure_values.shuddhi_grade || "Pending Assessment"}
              </div>
              {data.procedure_values.shuddhi_notes && (
                <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 italic">
                  "{data.procedure_values.shuddhi_notes}"
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 text-center">
              <div className="p-2.5 bg-slate-50 dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="text-[10px] text-slate-500 font-semibold">Total Vegas</span>
                <div className="text-base font-bold text-slate-800 dark:text-slate-200">
                  {data.procedure_values.vega_count}
                </div>
                <span className="text-[10px] text-emerald-600 font-semibold">
                  {data.procedure_values.total_vega_ml} ml
                </span>
              </div>
              <div className="p-2.5 bg-slate-50 dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="text-[10px] text-slate-500 font-semibold">Basti Retention</span>
                <div className="text-base font-bold text-slate-800 dark:text-slate-200">
                  {data.procedure_values.latest_retention_minutes !== undefined ? `${data.procedure_values.latest_retention_minutes} min` : "N/A"}
                </div>
                <span className="text-[10px] text-slate-500 font-semibold">
                  {data.procedure_values.basti_count} sittings
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Complaint Changes / Clinical Trend */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-4">
          <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-bold text-xs">
            <TrendingUp className="w-4 h-4" />
            <h3>Course Review Complaint Trends</h3>
          </div>

          <div className="space-y-2 max-h-[220px] overflow-y-auto">
            {data.complaint_trends.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No complaint changes recorded during review visits.</p>
            ) : (
              data.complaint_trends.map((cc, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 flex items-center justify-between text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200">{cc.complaint_name}</div>
                    {cc.notes && <div className="text-[11px] text-slate-500 italic mt-0.5">{cc.notes}</div>}
                  </div>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                      cc.status_change === "BETTER"
                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                        : cc.status_change === "WORSE"
                        ? "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300"
                        : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                    }`}
                  >
                    {cc.status_change}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Outcome Scores */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-4">
          <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-bold text-xs">
            <FileText className="w-4 h-4" />
            <h3>Validated Outcome Scales</h3>
          </div>

          <div className="space-y-2 max-h-[220px] overflow-y-auto">
            {data.outcome_scores.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No baseline or follow-up outcome scores recorded.</p>
            ) : (
              data.outcome_scores.map((sc, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 flex items-center justify-between text-xs"
                >
                  <div>
                    <div className="font-bold text-slate-800 dark:text-slate-200">
                      {sc.scale_code} <span className="text-[10px] font-normal text-slate-500 font-mono">({sc.time_point})</span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Respondent: <strong>{sc.respondent}</strong>
                    </div>
                  </div>
                  {sc.is_skipped ? (
                    <span className="text-[10px] text-amber-600 bg-amber-50 dark:bg-amber-950 px-2 py-0.5 rounded font-bold">
                      Skipped ({sc.skip_reason})
                    </span>
                  ) : (
                    <div className="text-right">
                      <div className="font-bold text-emerald-700 dark:text-emerald-400">{sc.raw_score} pts</div>
                      <span className="text-[10px] font-semibold text-slate-600 dark:text-slate-400">{sc.band}</span>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Therapy Sessions Timeline & Progress Graph */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-bold text-slate-800 dark:text-slate-200 flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-emerald-600" />
            Therapy Progress Graph &amp; Sitting Timeline
          </h3>
          {(() => {
            const allS = data.courses.flatMap((c) => c.sessions);
            const done = allS.filter((s) => s.status === "COMPLETED").length;
            const total = Math.max(allS.length, 1);
            return (
              <span className="text-[11px] font-bold text-emerald-700 dark:text-emerald-400">
                {done}/{allS.length} Completed ({Math.round((done / total) * 100)}%)
              </span>
            );
          })()}
        </div>

        {(() => {
          const allS = data.courses
            .flatMap((c) => c.sessions)
            .sort((a, b) => a.sitting_number - b.sitting_number);
          if (allS.length === 0) return null;
          const W = 560;
          const H = 130;
          const padX = 36;
          const padY = 20;
          let completedSoFar = 0;
          const pts = allS.map((s, idx) => {
            if (s.status === "COMPLETED") completedSoFar += 1;
            const pctVal = Math.min(100, Math.round((completedSoFar / allS.length) * 100));
            const x = allS.length === 1 ? W / 2 : padX + (idx / (allS.length - 1)) * (W - padX * 2);
            const y = H - padY - (pctVal / 100) * (H - padY * 2);
            const color =
              s.status === "COMPLETED"
                ? "#059669"
                : s.status === "IN_PROCEDURE"
                ? "#2563eb"
                : s.status === "MISSED" || s.status === "CANCELLED"
                ? "#dc2626"
                : "#d97706";
            return { s, x, y, pctVal, color };
          });
          const polyline = pts.map((p) => `${p.x},${p.y}`).join(" ");
          return (
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700">
              <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-32 overflow-visible" role="img" aria-label="Doctor therapy progress graph">
                {[0, 25, 50, 75, 100].map((tick) => {
                  const ty = H - padY - (tick / 100) * (H - padY * 2);
                  return (
                    <g key={tick}>
                      <line x1={padX} y1={ty} x2={W - padX} y2={ty} stroke="#cbd5e1" strokeOpacity="0.45" strokeDasharray="3 3" strokeWidth="1" />
                      <text x={4} y={ty + 3} fontSize="9" fill="#64748b">{tick}%</text>
                    </g>
                  );
                })}
                {pts.length > 1 && (
                  <polyline fill="none" stroke="#059669" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" points={polyline} />
                )}
                {pts.map((p) => (
                  <g key={p.s.session_id}>
                    <circle cx={p.x} cy={p.y} r="5" fill={p.color} stroke="#ffffff" strokeWidth="1.5" />
                    <text x={p.x} y={H - 4} textAnchor="middle" fontSize="9" fill="#64748b">
                      #{p.s.sitting_number}
                    </text>
                    {p.s.delay_minutes > 0 && (
                      <text x={p.x} y={p.y - 8} textAnchor="middle" fontSize="8" fill="#d97706">
                        +{p.s.delay_minutes}m
                      </text>
                    )}
                  </g>
                ))}
              </svg>
              <div className="flex flex-wrap gap-4 text-[10px] text-slate-500 mt-1">
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-600 inline-block" /> Completed</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-blue-600 inline-block" /> In Procedure</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-600 inline-block" /> Scheduled</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-red-600 inline-block" /> Missed</span>
              </div>
            </div>
          );
        })()}

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          {data.courses.flatMap((c) =>
            c.sessions.map((s) => (
              <div
                key={s.session_id}
                className="p-3 rounded-lg border border-slate-200 dark:border-slate-700 text-xs space-y-1 bg-slate-50 dark:bg-slate-800/40"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-800 dark:text-slate-200">Sitting #{s.sitting_number}</span>
                  <span
                    className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                      s.status === "COMPLETED"
                        ? "bg-emerald-100 text-emerald-800"
                        : s.status === "IN_PROCEDURE"
                        ? "bg-blue-100 text-blue-800"
                        : "bg-slate-200 text-slate-700"
                    }`}
                  >
                    {s.status}
                  </span>
                </div>
                <div className="text-[11px] text-slate-500">{s.session_date}</div>
                {s.delay_minutes > 0 && (
                  <div className="text-[10px] text-amber-600 font-semibold">Delayed by {s.delay_minutes} min</div>
                )}
                {s.missed_reason && (
                  <div className="text-[10px] text-red-500 font-semibold">Missed: {s.missed_reason}</div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
