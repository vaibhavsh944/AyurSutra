import React, { useCallback, useEffect, useState } from "react";
import {
  Utensils,
  Sparkles,
  CheckCircle2,
  ClipboardList,
  Plus,
  RefreshCw,
  Edit3,
  AlertCircle,
} from "lucide-react";

interface DieticianHomeScreenProps {
  userId?: string;
  userName?: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

interface DietCandidate {
  source: string;
  patient_uhid: string;
  patient_name: string;
  patient_age?: number | null;
  patient_gender?: string | null;
  shuddhi_assessment_id?: string | null;
  procedure_code?: string | null;
  shuddhi_grade?: string | null;
  assessed_at?: string | null;
  admission_id?: string | null;
  admission_code?: string | null;
  existing_plan_id?: string | null;
}

interface MealDay {
  day: number;
  stage: string;
  morning: string;
  evening: string;
  hydration?: string;
}

interface DietPlanItem {
  id: string;
  plan_id: string;
  patient_uhid: string;
  patient_name: string;
  admission_id?: string | null;
  shuddhi_assessment_id?: string | null;
  plan_type: string;
  shuddhi_grade?: string | null;
  duration_days: number;
  annakala_count: number;
  start_date: string;
  meals: MealDay[];
  restrictions?: string | null;
  notes?: string | null;
  prescribed_by_name?: string | null;
  status: string;
  created_at?: string | null;
}

export const DieticianHomeScreen: React.FC<DieticianHomeScreenProps> = ({
  userId = "dietician_01",
  userName = "Dr. Kavita Rao (Dietician)",
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
}) => {
  const [activeTab, setActiveTab] = useState<"candidates" | "plans">("candidates");
  const [candidates, setCandidates] = useState<DietCandidate[]>([]);
  const [plans, setPlans] = useState<DietPlanItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Builder Modal State
  const [showBuilder, setShowBuilder] = useState(false);
  const [uhidInput, setUhidInput] = useState("");
  const [patientLabel, setPatientLabel] = useState("");
  const [assessId, setAssessId] = useState<string | null>(null);
  const [admId, setAdmId] = useState<string | null>(null);
  const [planType, setPlanType] = useState("SAMSARJANA_KRAMA");
  const [shuddhiGrade, setShuddhiGrade] = useState("MADHYAMA");
  const [durationDays, setDurationDays] = useState(5);
  const [annakalaCount, setAnnakalaCount] = useState(2);
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [meals, setMeals] = useState<MealDay[]>([]);
  const [restrictions, setRestrictions] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [candRes, planRes] = await Promise.all([
        fetch(`${apiBase}/diet/candidates`, { headers: deviceHeaders, credentials: "include" }),
        fetch(`${apiBase}/diet/plans`, { headers: deviceHeaders, credentials: "include" }),
      ]);
      if (candRes.ok) setCandidates(await candRes.json());
      if (planRes.ok) setPlans(await planRes.json());
    } catch {
      setFeedback({ type: "err", text: "Unable to load dietician workspace data." });
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const loadTemplateForGrade = async (grade: string) => {
    try {
      const res = await fetch(`${apiBase}/diet/samsarjana-template?grade=${encodeURIComponent(grade)}`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        const tpl = await res.json();
        setShuddhiGrade(tpl.shuddhi_grade || grade);
        setDurationDays(tpl.duration_days || 5);
        setAnnakalaCount(tpl.annakala_count || 2);
        setMeals(tpl.meals || []);
        setRestrictions(tpl.restrictions || "");
      }
    } catch {
      // keep existing state
    }
  };

  const openBuilderForCandidate = async (cand?: DietCandidate) => {
    const grade = cand?.shuddhi_grade || "MADHYAMA";
    setUhidInput(cand?.patient_uhid || "");
    setPatientLabel(cand ? `${cand.patient_name} (${cand.patient_uhid})` : "");
    setAssessId(cand?.shuddhi_assessment_id || null);
    setAdmId(cand?.admission_id || null);
    setPlanType(cand?.shuddhi_assessment_id ? "SAMSARJANA_KRAMA" : "IPD_DIET");
    setNotes("");
    await loadTemplateForGrade(grade);
    setShowBuilder(true);
  };

  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uhidInput.trim()) {
      setFeedback({ type: "err", text: "Patient UHID is required." });
      return;
    }
    setSaving(true);
    setFeedback(null);
    try {
      const res = await fetch(`${apiBase}/diet/plans`, {
        method: "POST",
        headers: { ...deviceHeaders, "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          patient_uhid: uhidInput.trim(),
          shuddhi_assessment_id: assessId,
          admission_id: admId,
          plan_type: planType,
          shuddhi_grade: shuddhiGrade,
          duration_days: durationDays,
          annakala_count: annakalaCount,
          start_date: startDate,
          meals,
          restrictions: restrictions || null,
          notes: notes || null,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to save diet plan.");
      }
      const created = await res.json();
      setFeedback({
        type: "ok",
        text: `Diet Plan ${created.plan_id} (${created.shuddhi_grade || created.plan_type}) saved for ${created.patient_name}.`,
      });
      setShowBuilder(false);
      setActiveTab("plans");
      await loadData();
    } catch (err: unknown) {
      setFeedback({ type: "err", text: err instanceof Error ? err.message : "Error saving diet plan." });
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (planId: string, nextStatus: string) => {
    try {
      const res = await fetch(`${apiBase}/diet/plans/${encodeURIComponent(planId)}`, {
        method: "PUT",
        headers: { ...deviceHeaders, "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ status: nextStatus }),
      });
      if (res.ok) {
        setFeedback({ type: "ok", text: `Updated ${planId} status to ${nextStatus}.` });
        await loadData();
      }
    } catch {
      setFeedback({ type: "err", text: "Failed to update diet plan status." });
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center">
            <Utensils className="w-5 h-5 text-emerald-400" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[var(--color-text)]">
              Clinical Nutrition & Samsarjana Krama
            </h2>
            <p className="text-xs text-[var(--color-muted)]">
              {userName} ({userId}) · Linked to Doctor Shuddhi Grading & IPD Ward Admissions
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadData()}
            className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => void openBuilderForCandidate()}
            className="px-3.5 py-2 rounded-xl bg-amber-500 text-slate-950 text-xs font-bold flex items-center gap-1.5 cursor-pointer hover:bg-amber-400"
          >
            <Plus className="w-3.5 h-3.5" />
            New Diet / Samsarjana Plan
          </button>
        </div>
      </div>

      {feedback && (
        <div
          className={`rounded-xl px-4 py-2.5 text-xs font-semibold flex items-center justify-between border ${
            feedback.type === "ok"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              : "bg-red-500/10 border-red-500/30 text-red-300"
          }`}
        >
          <span className="flex items-center gap-2">
            {feedback.type === "ok" ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
            {feedback.text}
          </span>
          <button type="button" onClick={() => setFeedback(null)} className="underline ml-4">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setActiveTab("candidates")}
          className={`px-4 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
            activeTab === "candidates"
              ? "bg-amber-500 text-slate-950 border-amber-400"
              : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
          }`}
        >
          Shuddhi & IPD Candidates ({candidates.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("plans")}
          className={`px-4 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
            activeTab === "plans"
              ? "bg-amber-500 text-slate-950 border-amber-400"
              : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
          }`}
        >
          Prescribed Diet Plans ({plans.length})
        </button>
      </div>

      {activeTab === "candidates" && (
        <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3">
          {candidates.length === 0 ? (
            <p className="text-xs text-[var(--color-muted)] py-6 text-center">
              No Shuddhi-assessed or admitted IPD patients currently awaiting nutrition orders.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {candidates.map((c, idx) => (
                <div
                  key={`${c.patient_uhid}-${c.shuddhi_assessment_id || c.admission_id || idx}`}
                  className="rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] p-3.5 flex flex-col justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-sm text-[var(--color-text)]">{c.patient_name}</span>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[var(--color-page)] border border-[var(--color-border)]">
                        {c.patient_uhid}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">
                      {c.shuddhi_grade && (
                        <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 font-bold">
                          Shuddhi: {c.shuddhi_grade} ({c.procedure_code})
                        </span>
                      )}
                      {c.admission_code && (
                        <span className="px-2 py-0.5 rounded bg-sky-500/15 text-sky-300 font-semibold">
                          IPD: {c.admission_code}
                        </span>
                      )}
                      {c.existing_plan_id && (
                        <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 font-semibold">
                          Active: {c.existing_plan_id}
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void openBuilderForCandidate(c)}
                    className="w-full py-2 rounded-xl bg-amber-500/90 text-slate-950 text-xs font-bold hover:bg-amber-400 cursor-pointer flex items-center justify-center gap-1.5"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    {c.shuddhi_grade ? `Generate ${c.shuddhi_grade} Samsarjana Krama` : "Prescribe Diet Plan"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "plans" && (
        <div className="space-y-3">
          {plans.length === 0 ? (
            <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-8 text-center text-xs text-[var(--color-muted)]">
              No diet plans created yet.
            </div>
          ) : (
            plans.map((p) => (
              <div
                key={p.plan_id}
                className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm">{p.patient_name}</span>
                      <span className="text-[11px] font-mono text-[var(--color-muted)]">{p.patient_uhid}</span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 font-bold">
                        {p.plan_type} {p.shuddhi_grade ? `· ${p.shuddhi_grade}` : ""}
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-[var(--color-raised)] border border-[var(--color-border)] font-semibold">
                        {p.duration_days} Days · {p.annakala_count} Annakala · Start {p.start_date}
                      </span>
                    </div>
                    <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                      Plan ID: {p.plan_id} · Prescribed by {p.prescribed_by_name}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`text-[11px] font-bold px-2.5 py-1 rounded-lg ${
                        p.status === "ACTIVE"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-slate-500/15 text-slate-300"
                      }`}
                    >
                      {p.status}
                    </span>
                    {p.status === "ACTIVE" && (
                      <button
                        type="button"
                        onClick={() => void handleStatusChange(p.plan_id, "COMPLETED")}
                        className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[11px] font-semibold cursor-pointer"
                      >
                        Mark Completed
                      </button>
                    )}
                  </div>
                </div>

                {p.restrictions && (
                  <div className="text-xs bg-amber-500/10 border border-amber-500/20 rounded-xl p-2.5 text-amber-200">
                    <strong>Pathya / Apathya Restrictions:</strong> {p.restrictions}
                  </div>
                )}

                {p.meals?.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--color-border)] text-[var(--color-muted)]">
                          <th className="py-1.5 pr-3">Day</th>
                          <th className="py-1.5 pr-3">Stage</th>
                          <th className="py-1.5 pr-3">Morning Annakala</th>
                          <th className="py-1.5 pr-3">Evening Annakala</th>
                          <th className="py-1.5">Hydration</th>
                        </tr>
                      </thead>
                      <tbody>
                        {p.meals.map((m) => (
                          <tr key={m.day} className="border-b border-[var(--color-border)]/50">
                            <td className="py-1.5 pr-3 font-bold">Day {m.day}</td>
                            <td className="py-1.5 pr-3 font-semibold text-emerald-300">{m.stage}</td>
                            <td className="py-1.5 pr-3">{m.morning}</td>
                            <td className="py-1.5 pr-3">{m.evening}</td>
                            <td className="py-1.5 text-[var(--color-muted)]">{m.hydration || "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {showBuilder && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4 overflow-y-auto">
          <form
            onSubmit={handleSavePlan}
            className="w-full max-w-3xl rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-5 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold flex items-center gap-2">
                <ClipboardList className="w-4 h-4 text-amber-400" />
                Prescribe Samsarjana Krama / Therapeutic Diet
              </h3>
              <button
                type="button"
                onClick={() => setShowBuilder(false)}
                className="text-xs px-2.5 py-1 rounded-lg border border-[var(--color-border)]"
              >
                Close
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-semibold mb-1">Patient UHID *</label>
                <input
                  value={uhidInput}
                  onChange={(e) => setUhidInput(e.target.value)}
                  placeholder="AS-000000017"
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                  required
                />
                {patientLabel && <span className="text-[11px] text-emerald-300">{patientLabel}</span>}
              </div>
              <div>
                <label className="block font-semibold mb-1">Plan Type</label>
                <select
                  value={planType}
                  onChange={(e) => setPlanType(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                >
                  <option value="SAMSARJANA_KRAMA">Samsarjana Krama (Post-Shodhana)</option>
                  <option value="IPD_DIET">IPD Pathya Diet</option>
                  <option value="THERAPEUTIC">Therapeutic Disease Diet</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-1">Shuddhi Grade</label>
                <select
                  value={shuddhiGrade}
                  onChange={(e) => void loadTemplateForGrade(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                >
                  <option value="PRAVARA">PRAVARA (7 Days / 3 Annakala)</option>
                  <option value="MADHYAMA">MADHYAMA (5 Days / 2 Annakala)</option>
                  <option value="AVARA">AVARA (3 Days / 1 Annakala)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-semibold mb-1">Duration (Days)</label>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={durationDays}
                  onChange={(e) => setDurationDays(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Annakala Count</label>
                <input
                  type="number"
                  min={1}
                  max={3}
                  value={annakalaCount}
                  onChange={(e) => setAnnakalaCount(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Start Date</label>
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                />
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span>Day-by-Day Meal Progression ({meals.length} days)</span>
                <span className="text-[11px] text-[var(--color-muted)] flex items-center gap-1">
                  <Edit3 className="w-3 h-3" /> Editable per day
                </span>
              </div>
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {meals.map((m, idx) => (
                  <div
                    key={m.day}
                    className="grid grid-cols-1 md:grid-cols-12 gap-2 p-2.5 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs"
                  >
                    <div className="md:col-span-2 font-bold text-amber-300 flex items-center">
                      Day {m.day} · {m.stage}
                    </div>
                    <input
                      value={m.morning}
                      onChange={(e) => {
                        const copy = [...meals];
                        copy[idx] = { ...copy[idx], morning: e.target.value };
                        setMeals(copy);
                      }}
                      className="md:col-span-5 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                      placeholder="Morning meal"
                    />
                    <input
                      value={m.evening}
                      onChange={(e) => {
                        const copy = [...meals];
                        copy[idx] = { ...copy[idx], evening: e.target.value };
                        setMeals(copy);
                      }}
                      className="md:col-span-5 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                      placeholder="Evening meal"
                    />
                  </div>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block font-semibold mb-1">Dietary Restrictions / Apathya</label>
                <textarea
                  rows={2}
                  value={restrictions}
                  onChange={(e) => setRestrictions(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Clinical Notes</label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Patient tolerance, Agni notes..."
                  className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowBuilder(false)}
                className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-5 py-2 rounded-xl bg-amber-500 text-slate-950 text-xs font-bold hover:bg-amber-400 cursor-pointer"
              >
                {saving ? "Saving..." : "Save & Publish Diet Plan"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
