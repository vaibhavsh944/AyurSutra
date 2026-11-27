import React, { useState } from "react";
import {
  Award,
  CheckCircle2,
  Clock,
  Sparkles,
  Edit3,
} from "lucide-react";
import { useToast } from "./Toast";

export interface ToAssessItem {
  session_id: string;
  course_id: string;
  patient_uhid: string;
  procedure_code: string;
  procedure_name: string;
  completed_at: string;
  vega_count: number;
  total_quantity_ml: number;
  has_assessment: boolean;
  current_grade?: string;
  notes?: string;
}

interface ShuddhiAssessmentViewProps {
  sessions: ToAssessItem[];
  onRecordGrade: (sessionId: string, grade: "PRAVARA" | "MADHYAMA" | "AVARA", notes?: string) => Promise<void>;
  onAddAddendum: (assessmentId: string, grade: "PRAVARA" | "MADHYAMA" | "AVARA", notes: string) => Promise<void>;
}

export const ShuddhiAssessmentView: React.FC<ShuddhiAssessmentViewProps> = ({
  sessions,
  onRecordGrade,
  onAddAddendum,
}) => {
  const { showToast } = useToast();
  const [selectedSession, setSelectedSession] = useState<ToAssessItem | null>(sessions[0] || null);
  const [grade, setGrade] = useState<"PRAVARA" | "MADHYAMA" | "AVARA">("PRAVARA");
  const [notes, setNotes] = useState<string>("Samyak Shuddhi observed. Kapha expelled followed by Pittanta darshana.");
  const [isAddendumOpen, setIsAddendumOpen] = useState<boolean>(false);
  const [addendumNotes, setAddendumNotes] = useState<string>("");

  const computeAdvisory = (item: ToAssessItem | null) => {
    if (!item) return { grade: "PRAVARA", text: "Meets criteria for PRAVARA" };
    if (item.procedure_code === "VAMANA") {
      if (item.vega_count >= 8) return { grade: "PRAVARA", text: "Meets criteria for PRAVARA (≥8 vegas, Pittanta)" };
      if (item.vega_count >= 5) return { grade: "MADHYAMA", text: "Meets criteria for MADHYAMA (5–7 vegas)" };
      return { grade: "AVARA", text: "Meets criteria for AVARA (<5 vegas)" };
    }
    if (item.procedure_code === "VIRECHANA") {
      if (item.vega_count >= 25) return { grade: "PRAVARA", text: "Meets criteria for PRAVARA (≥25 vegas, Kaphanta)" };
      if (item.vega_count >= 15) return { grade: "MADHYAMA", text: "Meets criteria for MADHYAMA (15–24 vegas)" };
      return { grade: "AVARA", text: "Meets criteria for AVARA (<15 vegas)" };
    }
    return { grade: "PRAVARA", text: "Clinical evaluation advisory available" };
  };

  const advisory = computeAdvisory(selectedSession);

  const handleSubmitGrade = async () => {
    if (!selectedSession) return;
    await onRecordGrade(selectedSession.session_id, grade, notes);
    showToast(`Shuddhi assessment recorded: ${grade}. Session marked assessed.`, "success");
  };

  const handleSaveAddendum = async () => {
    if (!selectedSession || !addendumNotes.trim()) {
      showToast("Addendum notes are required.", "error");
      return;
    }
    await onAddAddendum(selectedSession.session_id, grade, addendumNotes);
    showToast("Assessment addendum saved with timestamp.", "info");
    setIsAddendumOpen(false);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Sessions to Assess Queue */}
      <div className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs space-y-3">
        <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Award className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              To Assess Queue ({sessions.length})
            </h3>
          </div>
          <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
            PRD Section 5.5
          </span>
        </div>

        <div className="space-y-2 max-h-[600px] overflow-y-auto">
          {sessions.length === 0 ? (
            <p className="text-xs text-slate-400 italic p-4 text-center">
              No completed sessions awaiting Shuddhi assessment.
            </p>
          ) : (
            sessions.map((s) => {
              const isSelected = selectedSession?.session_id === s.session_id;
              return (
                <div
                  key={s.session_id}
                  onClick={() => setSelectedSession(s)}
                  className={`p-3.5 rounded-lg border transition-all cursor-pointer ${
                    isSelected
                      ? "bg-emerald-50/70 dark:bg-emerald-950/40 border-emerald-500 shadow-xs"
                      : "bg-white dark:bg-slate-800/60 border-slate-200 dark:border-slate-700 hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-slate-800 dark:text-slate-200">
                      {s.patient_uhid}
                    </span>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-300">
                      {s.procedure_code}
                    </span>
                  </div>

                  <div className="mt-2 flex items-center justify-between text-xs text-slate-600 dark:text-slate-400">
                    <div>
                      <span>Vegas: <strong>{s.vega_count}</strong></span> · <span>Vol: <strong>{s.total_quantity_ml} ml</strong></span>
                    </div>
                    {s.has_assessment ? (
                      <span className="text-[10px] font-bold text-emerald-600 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" />
                        {s.current_grade}
                      </span>
                    ) : (
                      <span className="text-[10px] font-bold text-amber-600 flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        Needs Grade
                      </span>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Assessment Workbench */}
      <div className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-5">
        {selectedSession ? (
          <>
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Shuddhi Clinical Grading & Certification
                </h3>
                <p className="text-xs text-slate-500">
                  Patient UHID: <strong className="text-slate-800 dark:text-slate-200">{selectedSession.patient_uhid}</strong> · {selectedSession.procedure_code}
                </p>
              </div>
              {selectedSession.has_assessment && (
                <button
                  type="button"
                  onClick={() => setIsAddendumOpen(true)}
                  className="px-3 py-1.5 text-xs font-bold text-emerald-700 bg-emerald-50 dark:bg-emerald-950 border border-emerald-300 dark:border-emerald-800 rounded-lg flex items-center gap-1.5 cursor-pointer"
                >
                  <Edit3 className="w-3.5 h-3.5" />
                  Addendum
                </button>
              )}
            </div>

            {/* Criteria & Advisory Banner */}
            <div className="p-4 bg-emerald-50/50 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-800 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-emerald-800 dark:text-emerald-300 text-xs font-bold">
                <Sparkles className="w-4 h-4 text-emerald-600" />
                <span>KLE Shuddhi Criteria & Algorithmic Advisory</span>
              </div>
              <p className="text-xs text-slate-700 dark:text-slate-300">
                <strong>Advisory:</strong> <span className="text-emerald-700 dark:text-emerald-400 font-bold">{advisory.text}</span>
              </p>
              <div className="text-[11px] text-slate-500 space-y-0.5 pt-1">
                <p>• <strong>Pravara (Superior):</strong> 8+ Vegas, Antiki (Bile-ended), Complete Ama-free lightness.</p>
                <p>• <strong>Madhyama (Medium):</strong> 5-7 Vegas, moderate dosha evacuation.</p>
                <p>• <strong>Avara (Inferior):</strong> &lt;5 Vegas, incomplete evacuation, mild heaviness remains.</p>
              </div>
              <p className="text-[10px] text-slate-400 italic pt-1">
                Note: Computed advisory is informational only. Final grading decision is strictly clinician's choice (PRD Section 14).
              </p>
            </div>

            {/* Grade Selection */}
            <div>
              <label className="text-xs font-bold text-slate-800 dark:text-slate-200 block mb-2">
                Select Final Shuddhi Grade
              </label>
              <div className="grid grid-cols-3 gap-3">
                {[
                  { id: "PRAVARA", label: "Pravara Shuddhi", sub: "Superior (8+ Vegas)" },
                  { id: "MADHYAMA", label: "Madhyama Shuddhi", sub: "Medium (5-7 Vegas)" },
                  { id: "AVARA", label: "Avara Shuddhi", sub: "Inferior (<5 Vegas)" },
                ].map((g) => {
                  const isSel = grade === g.id;
                  return (
                    <button
                      key={g.id}
                      type="button"
                      onClick={() => setGrade(g.id as any)}
                      className={`p-3 rounded-lg border text-left cursor-pointer transition-all ${
                        isSel
                          ? "bg-emerald-800 text-white border-emerald-900 shadow-sm ring-2 ring-emerald-500"
                          : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:border-emerald-500"
                      }`}
                    >
                      <div className="font-bold text-xs">{g.label}</div>
                      <div className={`text-[10px] ${isSel ? "text-emerald-200" : "text-slate-500"}`}>
                        {g.sub}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Clinical Observations */}
            <div>
              <label className="text-xs font-bold text-slate-800 dark:text-slate-200 block mb-1">
                Doctor Assessment Notes
              </label>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={handleSubmitGrade}
                className="px-5 py-2.5 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-lg shadow-sm cursor-pointer"
              >
                Sign & Record Shuddhi Grade
              </button>
            </div>
          </>
        ) : (
          <div className="p-12 text-center text-xs text-slate-400">
            Select a session from the queue to review Shuddhi criteria and record clinical grade.
          </div>
        )}
      </div>

      {/* Addendum Dialog */}
      {isAddendumOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
            <h4 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
              <Edit3 className="w-4 h-4 text-emerald-600" />
              Addendum to Signed Shuddhi Assessment
            </h4>
            <p className="text-xs text-slate-500">
              PRD Section 5.5: A signed grade can be changed only by dated addendum, preserving the original audit trail.
            </p>
            <textarea
              value={addendumNotes}
              onChange={(e) => setAddendumNotes(e.target.value)}
              placeholder="e.g. Re-evaluated patient post-rest; slight ama remains, downgraded to Madhyama."
              rows={3}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsAddendumOpen(false)}
                className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!addendumNotes.trim()}
                onClick={handleSaveAddendum}
                className="px-3 py-1.5 text-xs font-bold bg-emerald-700 text-white rounded-lg hover:bg-emerald-800 disabled:opacity-50 cursor-pointer"
              >
                Save Addendum
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
