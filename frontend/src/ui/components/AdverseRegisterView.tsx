import React, { useState } from "react";
import {
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  UserCheck,
  FileCheck,
  Stethoscope,
} from "lucide-react";
import { useToast } from "./Toast";

export interface AdverseEventItem {
  id: string;
  session_id: string;
  patient_uhid?: string;
  procedure_code?: string;
  severity: "MILD" | "MODERATE" | "SEVERE";
  event_chips: string[];
  description?: string;
  occurred_at?: string;
  reported_by: string;
  is_closed: boolean;
  time_to_review_minutes?: number;
  review?: {
    doctor_id: string;
    outcome: string;
    relation: string;
    actions_taken: string[];
    notes?: string;
  };
  second_review?: {
    faculty_doctor_id: string;
    agreement_status: string;
    notes?: string;
  };
  clearance?: {
    doctor_id: string;
    decision: string;
    reason: string;
  };
}

interface AdverseRegisterViewProps {
  userRole: string; // 'ADMIN' | 'DOCTOR' | 'SUPERVISOR'
  totalCount: number;
  countsBySeverity: Record<string, number>;
  events?: AdverseEventItem[] | null;
  onRecordReview: (eventId: string, outcome: string, relation: string, actions: string[], notes?: string) => Promise<void>;
  onRecordSecondReview: (eventId: string, agreement: string, notes?: string) => Promise<void>;
  onRecordClearance: (eventId: string, decision: "CONTINUE" | "MODIFY_PLAN" | "STOP_COURSE", reason: string) => Promise<void>;
}

export const AdverseRegisterView: React.FC<AdverseRegisterViewProps> = ({
  userRole,
  totalCount,
  countsBySeverity,
  events,
  onRecordReview,
  onRecordSecondReview,
  onRecordClearance,
}) => {
  const { showToast } = useToast();
  const [selectedEvent, setSelectedEvent] = useState<AdverseEventItem | null>(events && events[0] ? events[0] : null);

  // Review modal states
  const [isReviewOpen, setIsReviewOpen] = useState(false);
  const [outcome, setOutcome] = useState("RESOLVED_ON_FLOOR");
  const [relation, setRelation] = useState("RELATED");
  const [actions, setActions] = useState<string[]>(["bed_rest", "fluids"]);
  const [reviewNotes, setReviewNotes] = useState("");

  // Second review modal
  const [isSecondReviewOpen, setIsSecondReviewOpen] = useState(false);
  const [agreement, setAgreement] = useState("CONCUR");
  const [secondNotes, setSecondNotes] = useState("");

  // Clearance modal
  const [isClearanceOpen, setIsClearanceOpen] = useState(false);
  const [clearanceDecision, setClearanceDecision] = useState<"CONTINUE" | "MODIFY_PLAN" | "STOP_COURSE">("CONTINUE");
  const [clearanceReason, setClearanceReason] = useState("");

  const handleSaveReview = async () => {
    if (!selectedEvent) return;
    await onRecordReview(selectedEvent.id, outcome, relation, actions, reviewNotes);
    showToast("Adverse event primary review recorded.", "success");
    setIsReviewOpen(false);
  };

  const handleSaveSecondReview = async () => {
    if (!selectedEvent) return;
    await onRecordSecondReview(selectedEvent.id, agreement, secondNotes);
    showToast("Faculty second review recorded.", "success");
    setIsSecondReviewOpen(false);
  };

  const handleSaveClearance = async () => {
    if (!selectedEvent || !clearanceReason.trim()) {
      showToast("Reason is required to release clearance hard-stop.", "error");
      return;
    }
    await onRecordClearance(selectedEvent.id, clearanceDecision, clearanceReason);
    showToast(`Clearance recorded: ${clearanceDecision}. Session hard-stop released.`, "success");
    setIsClearanceOpen(false);
  };

  return (
    <div className="space-y-6">
      {/* Metrics Row */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
          <span className="text-xs text-slate-500 font-semibold uppercase">Total Floor Incidents</span>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{totalCount}</div>
        </div>
        <div className="bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 rounded-xl p-4 shadow-xs">
          <span className="text-xs text-emerald-800 dark:text-emerald-300 font-semibold uppercase">Mild Incidents</span>
          <div className="text-2xl font-bold text-emerald-700 dark:text-emerald-400 mt-1">{countsBySeverity["MILD"] || 0}</div>
        </div>
        <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 rounded-xl p-4 shadow-xs">
          <span className="text-xs text-amber-800 dark:text-amber-300 font-semibold uppercase">Moderate Incidents</span>
          <div className="text-2xl font-bold text-amber-700 dark:text-amber-400 mt-1">{countsBySeverity["MODERATE"] || 0}</div>
        </div>
        <div className="bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800 rounded-xl p-4 shadow-xs">
          <span className="text-xs text-red-800 dark:text-red-300 font-semibold uppercase">Severe Incidents</span>
          <div className="text-2xl font-bold text-red-700 dark:text-red-400 mt-1">{countsBySeverity["SEVERE"] || 0}</div>
        </div>
      </div>

      {userRole === "ADMIN" ? (
        <div className="p-8 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700 text-center space-y-2">
          <ShieldAlert className="w-8 h-8 text-slate-400 mx-auto" />
          <h4 className="font-bold text-slate-800 dark:text-slate-200 text-sm">
            Zero-PII Compliance View (ADMIN Role)
          </h4>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            PRD Section 6.3 & Section 13: Administrator view is strictly restricted to aggregated counts.
            Identifiable clinical records, symptoms, and doctor review notes are accessible exclusively to authorized clinicians.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Event list */}
          <div className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs space-y-3">
            <h4 className="text-xs font-bold text-slate-800 dark:text-slate-200 pb-2 border-b border-slate-100 dark:border-slate-800">
              Registered Incidents & Review Status
            </h4>

            <div className="space-y-2 max-h-[550px] overflow-y-auto">
              {!events || events.length === 0 ? (
                <p className="text-xs text-slate-400 italic p-4 text-center">No adverse events reported.</p>
              ) : (
                events.map((e) => {
                  const isSel = selectedEvent?.id === e.id;
                  const isModerateOrSevere = e.severity === "MODERATE" || e.severity === "SEVERE";

                  return (
                    <div
                      key={e.id}
                      onClick={() => setSelectedEvent(e)}
                      className={`p-3.5 rounded-lg border cursor-pointer transition-all ${
                        isSel
                          ? "bg-emerald-50/70 dark:bg-emerald-950/40 border-emerald-500 shadow-xs"
                          : "bg-white dark:bg-slate-800/60 border-slate-200 dark:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-slate-900 dark:text-slate-100">
                          {e.patient_uhid || "PATIENT"}
                        </span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                            e.severity === "SEVERE"
                              ? "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300"
                              : e.severity === "MODERATE"
                              ? "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                              : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                          }`}
                        >
                          {e.severity}
                        </span>
                      </div>

                      <div className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                        {e.event_chips.join(", ")}
                      </div>

                      <div className="mt-2 pt-2 border-t border-slate-100 dark:border-slate-700/60 flex items-center justify-between text-[11px]">
                        <span className="text-slate-400">By: {e.reported_by}</span>
                        {e.clearance ? (
                          <span className="text-emerald-600 font-bold flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" /> Cleared ({e.clearance.decision})
                          </span>
                        ) : isModerateOrSevere ? (
                          <span className="text-red-500 font-bold flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3" /> Clearance Needed
                          </span>
                        ) : (
                          <span className="text-slate-500 font-semibold">Mild (No stop)</span>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Event details and review actions */}
          <div className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs space-y-4">
            {selectedEvent ? (
              <>
                <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
                  <div>
                    <h4 className="text-sm font-bold text-slate-900 dark:text-white">
                      Clinical Incident Review & Clearance
                    </h4>
                    <span className="text-xs text-slate-500">
                      UHID: <strong className="text-slate-800 dark:text-slate-200">{selectedEvent.patient_uhid}</strong> · Severity: <strong>{selectedEvent.severity}</strong>
                    </span>
                  </div>
                  <div className="flex gap-2">
                    {!selectedEvent.review && (
                      <button
                        type="button"
                        onClick={() => setIsReviewOpen(true)}
                        className="px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-lg cursor-pointer"
                      >
                        Doctor Review
                      </button>
                    )}
                    {selectedEvent.review && !selectedEvent.second_review && (selectedEvent.severity === "MODERATE" || selectedEvent.severity === "SEVERE") && (
                      <button
                        type="button"
                        onClick={() => setIsSecondReviewOpen(true)}
                        className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold rounded-lg cursor-pointer"
                      >
                        Faculty 2nd Review
                      </button>
                    )}
                    {!selectedEvent.clearance && (selectedEvent.severity === "MODERATE" || selectedEvent.severity === "SEVERE") && (
                      <button
                        type="button"
                        onClick={() => setIsClearanceOpen(true)}
                        className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg cursor-pointer"
                      >
                        Release Clearance
                      </button>
                    )}
                  </div>
                </div>

                <div className="p-3 bg-slate-50 dark:bg-slate-800/40 rounded-lg text-xs space-y-1">
                  <div className="text-slate-500 font-semibold">Reported Incident Notes:</div>
                  <p className="text-slate-800 dark:text-slate-200">{selectedEvent.description || "No narrative notes."}</p>
                  <div className="text-[10px] text-slate-400">Chips: {selectedEvent.event_chips.join(", ")}</div>
                </div>

                {/* Primary review */}
                <div className="p-3.5 border border-slate-200 dark:border-slate-700 rounded-lg text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                      <Stethoscope className="w-3.5 h-3.5 text-emerald-600" />
                      Primary Clinician Review
                    </span>
                    {selectedEvent.review ? (
                      <span className="text-[10px] font-bold text-emerald-600 bg-emerald-50 dark:bg-emerald-950 px-2 py-0.5 rounded">
                        Done ({selectedEvent.review.doctor_id})
                      </span>
                    ) : (
                      <span className="text-[10px] text-slate-400">Pending</span>
                    )}
                  </div>
                  {selectedEvent.review && (
                    <div className="text-slate-600 dark:text-slate-300 text-[11px] space-y-0.5">
                      <p>• Outcome: <strong>{selectedEvent.review.outcome}</strong></p>
                      <p>• Relation to therapy: <strong>{selectedEvent.review.relation}</strong></p>
                      <p>• Actions: {selectedEvent.review.actions_taken.join(", ")}</p>
                      {selectedEvent.review.notes && <p>• Notes: {selectedEvent.review.notes}</p>}
                    </div>
                  )}
                </div>

                {/* Second faculty review */}
                {(selectedEvent.severity === "MODERATE" || selectedEvent.severity === "SEVERE") && (
                  <div className="p-3.5 border border-slate-200 dark:border-slate-700 rounded-lg text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                        <UserCheck className="w-3.5 h-3.5 text-amber-600" />
                        Faculty Second Review (Mandatory for Mod/Sev)
                      </span>
                      {selectedEvent.second_review ? (
                        <span className="text-[10px] font-bold text-emerald-600 bg-emerald-50 dark:bg-emerald-950 px-2 py-0.5 rounded">
                          {selectedEvent.second_review.agreement_status} ({selectedEvent.second_review.faculty_doctor_id})
                        </span>
                      ) : (
                        <span className="text-[10px] text-amber-600 font-bold">Pending Faculty Review</span>
                      )}
                    </div>
                    {selectedEvent.second_review?.notes && (
                      <p className="text-slate-600 dark:text-slate-300 text-[11px]">
                        • Remarks: {selectedEvent.second_review.notes}
                      </p>
                    )}
                  </div>
                )}

                {/* Clearance Status */}
                {(selectedEvent.severity === "MODERATE" || selectedEvent.severity === "SEVERE") && (
                  <div className="p-3.5 border border-slate-200 dark:border-slate-700 rounded-lg text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                        <FileCheck className="w-3.5 h-3.5 text-blue-600" />
                        Next-Session Pre-Check Clearance
                      </span>
                      {selectedEvent.clearance ? (
                        <span className="text-[10px] font-bold text-emerald-600 bg-emerald-50 dark:bg-emerald-950 px-2 py-0.5 rounded">
                          {selectedEvent.clearance.decision}
                        </span>
                      ) : (
                        <span className="text-[10px] font-bold text-red-500 bg-red-50 dark:bg-red-950 px-2 py-0.5 rounded">
                          Hard-Stop Active
                        </span>
                      )}
                    </div>
                    {selectedEvent.clearance ? (
                      <p className="text-slate-600 dark:text-slate-300 text-[11px]">
                        • Reason: {selectedEvent.clearance.reason} (By: {selectedEvent.clearance.doctor_id})
                      </p>
                    ) : (
                      <p className="text-red-600 dark:text-red-400 text-[11px]">
                        Subsequent therapy sessions are blocked on the supervisor tablet until a clearance decision is signed.
                      </p>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div className="p-12 text-center text-xs text-slate-400">
                Select an incident to view details and conduct clinical review.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Review Dialog */}
      {isReviewOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">Doctor Adverse Event Review</h4>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Clinical Outcome</label>
              <select value={outcome} onChange={(e) => setOutcome(e.target.value)} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800">
                <option value="RESOLVED_ON_FLOOR">Resolved on the floor</option>
                <option value="OBSERVATION">Kept under observation</option>
                <option value="EMERGENCY">Sent to emergency / external hospital</option>
                <option value="OTHER">Other</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Relation to Procedure</label>
              <select value={relation} onChange={(e) => setRelation(e.target.value)} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800">
                <option value="RELATED">Directly Related</option>
                <option value="POSSIBLY_RELATED">Possibly Related</option>
                <option value="UNRELATED">Unrelated</option>
                <option value="UNKNOWN">Unknown</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Actions Taken</label>
              <div className="flex flex-wrap gap-1.5">
                {["bed_rest", "fluids", "vitals_monitoring", "medication_given"].map((act) => (
                  <button
                    key={act}
                    type="button"
                    onClick={() => {
                      if (actions.includes(act)) {
                        setActions(actions.filter((a) => a !== act));
                      } else {
                        setActions([...actions, act]);
                      }
                    }}
                    className={`px-2 py-1 rounded text-[11px] font-semibold border ${
                      actions.includes(act)
                        ? "bg-emerald-600 text-white border-emerald-700"
                        : "bg-slate-100 text-slate-700 border-slate-300"
                    }`}
                  >
                    {act.replace("_", " ")}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Doctor Review Notes</label>
              <textarea value={reviewNotes} onChange={(e) => setReviewNotes(e.target.value)} rows={2} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" placeholder="Clinical notes on patient recovery..." />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setIsReviewOpen(false)} className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
              <button type="button" onClick={handleSaveReview} className="px-3 py-1.5 text-xs font-bold bg-emerald-700 text-white rounded-lg hover:bg-emerald-800">Save Review</button>
            </div>
          </div>
        </div>
      )}

      {/* Second Review Dialog */}
      {isSecondReviewOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">Faculty Second Review</h4>
            <p className="text-xs text-slate-500">PRD Section 6.1: Moderate and severe events require a second faculty review before closing.</p>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Faculty Agreement</label>
              <select value={agreement} onChange={(e) => setAgreement(e.target.value)} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800">
                <option value="CONCUR">Concur with management</option>
                <option value="MODIFY">Recommend modification</option>
                <option value="ESCALATE">Escalate to HOD</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Faculty Remarks</label>
              <textarea value={secondNotes} onChange={(e) => setSecondNotes(e.target.value)} rows={2} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" placeholder="Faculty concurrence notes..." />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setIsSecondReviewOpen(false)} className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
              <button type="button" onClick={handleSaveSecondReview} className="px-3 py-1.5 text-xs font-bold bg-amber-600 text-white rounded-lg hover:bg-amber-700">Record Concurrence</button>
            </div>
          </div>
        </div>
      )}

      {/* Clearance Dialog */}
      {isClearanceOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
            <h4 className="font-bold text-sm text-slate-900 dark:text-white">Release Pre-Check Hard-Stop</h4>
            <p className="text-xs text-slate-500">PRD Section 6.2: Clearance releases the hard stop on the supervisor tablet.</p>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Clearance Decision</label>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { id: "CONTINUE", label: "Continue" },
                  { id: "MODIFY_PLAN", label: "Modify Plan" },
                  { id: "STOP_COURSE", label: "Stop Course" },
                ].map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => setClearanceDecision(d.id as any)}
                    className={`p-2 text-xs font-bold rounded-lg border cursor-pointer ${
                      clearanceDecision === d.id
                        ? "bg-blue-600 text-white border-blue-700"
                        : "bg-slate-50 text-slate-700 border-slate-200"
                    }`}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Justification Reason *</label>
              <textarea value={clearanceReason} onChange={(e) => setClearanceReason(e.target.value)} rows={2} className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800" placeholder="e.g. Patient fully recovered; hydration protocol instituted." />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setIsClearanceOpen(false)} className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
              <button type="button" disabled={!clearanceReason.trim()} onClick={handleSaveClearance} className="px-3 py-1.5 text-xs font-bold bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50">Sign Clearance</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
