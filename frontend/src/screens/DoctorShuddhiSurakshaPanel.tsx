import React, { useCallback, useEffect, useState } from "react";
import { ShieldAlert, Sparkles, CheckCircle2, AlertTriangle, RefreshCw } from "lucide-react";

interface DoctorShuddhiSurakshaPanelProps {
  apiBase: string;
  deviceHeaders: Record<string, string>;
  onNotify?: (msg: string) => void;
}

export const DoctorShuddhiSurakshaPanel: React.FC<DoctorShuddhiSurakshaPanelProps> = ({
  apiBase,
  deviceHeaders,
  onNotify,
}) => {
  const [toAssess, setToAssess] = useState<any[]>([]);
  const [assessments, setAssessments] = useState<any[]>([]);
  const [adverseRegister, setAdverseRegister] = useState<any>({ events: [], total_count: 0 });
  const [loading, setLoading] = useState(false);
  const [localMsg, setLocalMsg] = useState<string | null>(null);

  // Shuddhi form per session_id
  const [gradeMap, setGradeMap] = useState<Record<string, string>>({});
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});

  // Adverse modal state
  const [activeEvent, setActiveEvent] = useState<any | null>(null);
  const [modalMode, setModalMode] = useState<"review" | "second_review" | "clearance" | null>(null);
  const [reviewOutcome, setReviewOutcome] = useState("RESOLVED_ON_FLOOR");
  const [reviewRelation, setReviewRelation] = useState("POSSIBLY_RELATED");
  const [reviewActions, setReviewActions] = useState("Clinical examination, Vitals stabilized");
  const [secondStatus, setSecondStatus] = useState("CONCUR");
  const [clearanceDecision, setClearanceDecision] = useState("CONTINUE");
  const [modalNotes, setModalNotes] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [taRes, asRes, aeRes] = await Promise.all([
        fetch(`${apiBase}/clinical/shuddhi/to-assess`, { headers: deviceHeaders, credentials: "include" }),
        fetch(`${apiBase}/clinical/shuddhi/assessments`, { headers: deviceHeaders, credentials: "include" }),
        fetch(`${apiBase}/adverse/register`, { headers: deviceHeaders, credentials: "include" }),
      ]);
      if (taRes.ok) setToAssess(await taRes.json());
      if (asRes.ok) setAssessments(await asRes.json());
      if (aeRes.ok) setAdverseRegister(await aeRes.json());
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const notify = (msg: string) => {
    setLocalMsg(msg);
    if (onNotify) onNotify(msg);
  };

  const handleSubmitShuddhi = async (sessionId: string) => {
    const grade = gradeMap[sessionId] || "MADHYAMA";
    const notes = noteMap[sessionId] || "";
    const res = await fetch(`${apiBase}/clinical/shuddhi/assess`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ session_id: sessionId, grade, notes: notes || null }),
    });
    if (res.ok) {
      notify(`Shuddhi grade ${grade} recorded on patient chart and Panchakarma care summary.`);
      await loadAll();
    } else {
      const err = await res.json().catch(() => ({}));
      notify(err.detail?.message || err.detail || "Unable to save Shuddhi grade.");
    }
  };

  const handleSubmitAdverseModal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeEvent || !modalMode) return;
    const evId = activeEvent.id;
    let url = `${apiBase}/adverse/events/${evId}/review`;
    let body: Record<string, unknown> = {};

    if (modalMode === "review") {
      body = {
        adverse_event_id: evId,
        actions_taken: reviewActions.split(",").map((s) => s.trim()).filter(Boolean),
        outcome: reviewOutcome,
        relation: reviewRelation,
        follow_up_needed: true,
        notes: modalNotes || null,
      };
    } else if (modalMode === "second_review") {
      url = `${apiBase}/adverse/events/${evId}/second-review`;
      body = {
        adverse_event_id: evId,
        agreement_status: secondStatus,
        notes: modalNotes || null,
      };
    } else {
      url = `${apiBase}/adverse/events/${evId}/clearance`;
      body = {
        adverse_event_id: evId,
        decision: clearanceDecision,
        reason: modalNotes.trim().length >= 5 ? modalNotes.trim() : "Clinical clearance confirmed after evaluation",
      };
    }

    const res = await fetch(url, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify(body),
    });
    if (res.ok) {
      notify(`Ayush Suraksha ${modalMode.replace("_", " ")} recorded.`);
      setModalMode(null);
      setActiveEvent(null);
      setModalNotes("");
      await loadAll();
    } else {
      const err = await res.json().catch(() => ({}));
      notify(err.detail?.message || err.detail || "Action rejected by safety policy.");
    }
  };

  const events = adverseRegister?.events || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-bold">Shuddhi Assessment & Ayush Suraksha Safety Board</h3>
          <p className="text-xs text-[var(--color-muted)]">
            Grade Vamana/Virechana/Basti Shuddhi outcomes and review/clear adverse event clinical holds.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {localMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs font-semibold text-emerald-300 flex items-center justify-between">
          <span>{localMsg}</span>
          <button type="button" onClick={() => setLocalMsg(null)} className="underline">Dismiss</button>
        </div>
      )}

      {/* 1. Shuddhi To Assess */}
      <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3">
        <h4 className="text-sm font-bold flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amber-400" />
          Pending Shuddhi Grading ({toAssess.length})
        </h4>
        {toAssess.length === 0 ? (
          <p className="text-xs text-[var(--color-muted)]">No completed Vamana/Virechana/Basti sessions waiting for Shuddhi assessment.</p>
        ) : (
          <div className="space-y-2.5">
            {toAssess.map((item) => (
              <div
                key={item.session_id}
                className="p-3 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div>
                  <div className="font-bold">
                    {item.patient_name || item.patient_uhid} · {item.procedure_code} (Sitting #{item.sitting_number || 1})
                  </div>
                  <div className="text-[11px] text-[var(--color-muted)]">
                    UHID: {item.patient_uhid} · Date: {item.scheduled_date} · Vegas: {item.vega_count} ({item.total_quantity_ml} ml)
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={gradeMap[item.session_id] || "MADHYAMA"}
                    onChange={(e) => setGradeMap({ ...gradeMap, [item.session_id]: e.target.value })}
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)] font-semibold"
                  >
                    <option value="PRAVARA">PRAVARA (Uttama Shuddhi)</option>
                    <option value="MADHYAMA">MADHYAMA (Moderate Shuddhi)</option>
                    <option value="AVARA">AVARA (Mild Shuddhi)</option>
                  </select>
                  <input
                    value={noteMap[item.session_id] || ""}
                    onChange={(e) => setNoteMap({ ...noteMap, [item.session_id]: e.target.value })}
                    placeholder="Lakshana notes..."
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                  />
                  <button
                    type="button"
                    onClick={() => void handleSubmitShuddhi(item.session_id)}
                    className="px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-bold cursor-pointer"
                  >
                    Save Shuddhi Grade
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {assessments.length > 0 && (
          <div className="pt-2 border-t border-[var(--color-border)] space-y-1.5">
            <div className="text-xs font-bold text-[var(--color-muted)]">Completed Shuddhi Assessments ({assessments.length})</div>
            {assessments.map((a) => (
              <div key={a.id} className="text-xs p-2.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)] flex flex-wrap justify-between gap-2">
                <div>
                  <span className="font-bold">{a.patient_name}</span> ({a.patient_uhid}) · {a.procedure_code} ·{" "}
                  <span className="text-emerald-300 font-bold">{a.grade}</span>
                </div>
                <span className="text-[11px] text-[var(--color-muted)]">By {a.doctor_name}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2. Ayush Suraksha Adverse Events */}
      <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-bold flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-rose-400" />
            Ayush Suraksha Register ({adverseRegister.total_count ?? events.length} total · {events.filter((e: any) => !e.clearance).length} awaiting clearance)
          </h4>
        </div>

        {events.length === 0 ? (
          <p className="text-xs text-[var(--color-muted)]">No adverse events logged.</p>
        ) : (
          <div className="space-y-2.5">
            {events.map((ev: any) => (
              <div
                key={ev.id}
                className="p-3.5 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] space-y-2 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-[11px]">{ev.patient_uhid || "-"}</span>
                    <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${ev.severity === "SEVERE" ? "bg-rose-500/20 text-rose-300" : ev.severity === "MODERATE" ? "bg-amber-500/20 text-amber-300" : "bg-sky-500/20 text-sky-300"}`}>
                      {(ev.event_chips || []).join(", ") || "EVENT"} · {ev.severity}
                    </span>
                    <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${!ev.clearance ? "bg-rose-600 text-white" : "bg-emerald-500/20 text-emerald-300"}`}>
                      {ev.clearance ? `CLEARED (${ev.clearance.decision})` : "PENDING CLEARANCE"}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {!ev.review && (
                      <button
                        type="button"
                        onClick={() => { setActiveEvent(ev); setModalMode("review"); setModalNotes(""); }}
                        className="px-2.5 py-1 rounded-lg bg-amber-500 text-slate-950 font-bold cursor-pointer"
                      >
                        1. Doctor Review
                      </button>
                    )}
                    {ev.review && !ev.second_review && (
                      <button
                        type="button"
                        onClick={() => { setActiveEvent(ev); setModalMode("second_review"); setModalNotes(""); }}
                        className="px-2.5 py-1 rounded-lg bg-sky-500 text-slate-950 font-bold cursor-pointer"
                      >
                        2. Senior Faculty 2nd Review
                      </button>
                    )}
                    {!ev.clearance && ev.review && (
                      <button
                        type="button"
                        onClick={() => { setActiveEvent(ev); setModalMode("clearance"); setModalNotes(""); }}
                        className="px-2.5 py-1 rounded-lg bg-emerald-500 text-slate-950 font-bold cursor-pointer"
                      >
                        3. Issue Clearance &amp; Release Hold
                      </button>
                    )}
                  </div>
                </div>
                <div className="text-[11px] text-[var(--color-muted)]">
                  Procedure: {ev.procedure_code || "-"} · Logged by {ev.reported_by} · Notes: {ev.description || "-"}
                </div>
                <div className="flex flex-wrap gap-3 text-[11px]">
                  <span>{ev.review ? <CheckCircle2 className="w-3 h-3 inline text-emerald-400" /> : <AlertTriangle className="w-3 h-3 inline text-amber-400" />} 1st Review: {ev.review ? `${ev.review.doctor_id} (${ev.review.outcome})` : "Pending"}</span>
                  <span>{ev.second_review ? <CheckCircle2 className="w-3 h-3 inline text-emerald-400" /> : <AlertTriangle className="w-3 h-3 inline text-amber-400" />} 2nd Faculty Review: {ev.second_review ? `${ev.second_review.faculty_doctor_id} (${ev.second_review.agreement_status})` : "Pending"}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {modalMode && activeEvent && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form onSubmit={handleSubmitAdverseModal} className="w-full max-w-md rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-5 space-y-3 text-xs">
            <h4 className="font-bold text-sm">
              {modalMode === "review" ? "Doctor 1st Clinical Review" : modalMode === "second_review" ? "Senior Faculty 2nd Review" : "Final Clearance & Hold Release"}
            </h4>
            <p className="text-[11px] text-[var(--color-muted)]">
              Patient: {activeEvent.patient_uhid} · {(activeEvent.event_chips || []).join(", ")} ({activeEvent.severity})
            </p>
            {modalMode === "review" && (
              <>
                <input value={reviewActions} onChange={(e) => setReviewActions(e.target.value)} placeholder="Actions taken (comma-separated)" className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" required />
                <div className="grid grid-cols-2 gap-2">
                  <select value={reviewOutcome} onChange={(e) => setReviewOutcome(e.target.value)} className="px-2.5 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
                    <option value="RESOLVED_ON_FLOOR">Resolved On Floor</option>
                    <option value="OBSERVATION">Observation</option>
                    <option value="EMERGENCY">Emergency Shift</option>
                    <option value="OTHER">Other</option>
                  </select>
                  <select value={reviewRelation} onChange={(e) => setReviewRelation(e.target.value)} className="px-2.5 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
                    <option value="RELATED">Related</option>
                    <option value="POSSIBLY_RELATED">Possibly Related</option>
                    <option value="UNRELATED">Unrelated</option>
                    <option value="UNKNOWN">Unknown</option>
                  </select>
                </div>
              </>
            )}
            {modalMode === "second_review" && (
              <select value={secondStatus} onChange={(e) => setSecondStatus(e.target.value)} className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
                <option value="CONCUR">CONCUR (Agree with review)</option>
                <option value="MODIFY">MODIFY Plan</option>
                <option value="ESCALATE">ESCALATE</option>
              </select>
            )}
            {modalMode === "clearance" && (
              <select value={clearanceDecision} onChange={(e) => setClearanceDecision(e.target.value)} className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
                <option value="CONTINUE">CONTINUE (Release Session HOLD)</option>
                <option value="MODIFY_PLAN">MODIFY_PLAN</option>
                <option value="STOP_COURSE">STOP_COURSE (Cancel Held Session)</option>
              </select>
            )}
            <textarea
              rows={3}
              value={modalNotes}
              onChange={(e) => setModalNotes(e.target.value)}
              placeholder="Clinical justification / notes (min 5 chars for clearance)..."
              className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
              required={modalMode === "clearance"}
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setModalMode(null)} className="px-3 py-1.5 rounded-lg border border-[var(--color-border)]">Cancel</button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-bold cursor-pointer">Submit</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
