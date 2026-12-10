import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BedDouble,
  CheckCircle2,
  ClipboardCheck,
  Pill,
  RefreshCw,
  AlertTriangle,
  Plus,
} from "lucide-react";

interface NurseHomeScreenProps {
  userId?: string;
  userName?: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

interface BedItem {
  id: string;
  bed_code: string;
  bed_number: string;
  ward_name: string;
  status: string;
  current_admission?: {
    id: string;
    admission_id: string;
    patient_uhid: string;
    patient_name: string;
  } | null;
}

interface WardItem {
  id: string;
  code: string;
  name: string;
  gender_restriction: string;
  floor?: string | null;
  beds: BedItem[];
}

interface AdmissionItem {
  id: string;
  admission_id: string;
  patient_uhid: string;
  patient_name: string;
  patient_gender?: string | null;
  patient_age?: number | null;
  bed_code?: string | null;
  ward_name?: string | null;
  attending_doctor_name?: string | null;
  admission_date: string;
  reason: string;
  status: string;
  pending_tasks_count: number;
  pending_mar_count: number;
  has_clinical_hold: boolean;
}

interface AdmissionDetail {
  admission: AdmissionItem;
  observations: Array<{
    id: string;
    nurse_id: string;
    recorded_at: string;
    systolic_bp?: number | null;
    diastolic_bp?: number | null;
    pulse_bpm?: number | null;
    temperature_c?: number | null;
    spo2_percent?: number | null;
    intake_ml?: number | null;
    output_ml?: number | null;
    shift_notes?: string | null;
  }>;
  mar: Array<{
    id: string;
    medicine_name: string;
    dose: string;
    route: string;
    scheduled_time?: string | null;
    status: string;
    administered_by?: string | null;
    administered_at?: string | null;
    notes?: string | null;
  }>;
  tasks: Array<{
    id: string;
    task_title: string;
    task_type: string;
    status: string;
    completed_by?: string | null;
    notes?: string | null;
  }>;
  diet_plans: Array<{
    plan_id: string;
    plan_type: string;
    shuddhi_grade?: string | null;
    status: string;
  }>;
}

export const NurseHomeScreen: React.FC<NurseHomeScreenProps> = ({
  userId = "nurse_01",
  userName = "Sister Meenakshi (Ward Nurse)",
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
}) => {
  const [activeTab, setActiveTab] = useState<"wards" | "patients" | "chart">("wards");
  const [wards, setWards] = useState<WardItem[]>([]);
  const [summary, setSummary] = useState({ total_beds: 0, available: 0, occupied: 0, cleaning: 0, maintenance: 0 });
  const [admissions, setAdmissions] = useState<AdmissionItem[]>([]);
  const [selectedAdmId, setSelectedAdmId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AdmissionDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Vitals form
  const [sysBp, setSysBp] = useState("120");
  const [diaBp, setDiaBp] = useState("80");
  const [pulse, setPulse] = useState("76");
  const [tempC, setTempC] = useState("36.8");
  const [spo2, setSpo2] = useState("98");
  const [intakeMl, setIntakeMl] = useState("500");
  const [outputMl, setOutputMl] = useState("400");
  const [shiftNotes, setShiftNotes] = useState("");

  // MAR & Task quick forms
  const [medName, setMedName] = useState("");
  const [medDose, setMedDose] = useState("");
  const [medTime, setMedTime] = useState("08:00 AM");
  const [taskTitle, setTaskTitle] = useState("");

  const loadBoard = useCallback(async () => {
    setLoading(true);
    try {
      const [wRes, aRes] = await Promise.all([
        fetch(`${apiBase}/ipd/wards-beds`, { headers: deviceHeaders, credentials: "include" }),
        fetch(`${apiBase}/ipd/admissions?status=ADMITTED`, { headers: deviceHeaders, credentials: "include" }),
      ]);
      if (wRes.ok) {
        const wData = await wRes.json();
        setWards(wData.wards || []);
        if (wData.summary) setSummary(wData.summary);
      }
      if (aRes.ok) {
        const aData = await aRes.json();
        setAdmissions(aData);
      }
    } catch {
      setFeedback({ type: "err", text: "Failed to load ward and IPD nursing board." });
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  const loadAdmissionDetail = useCallback(
    async (admRef: string) => {
      try {
        const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(admRef)}/detail`, {
          headers: deviceHeaders,
          credentials: "include",
        });
        if (res.ok) {
          setDetail(await res.json());
          setSelectedAdmId(admRef);
          setActiveTab("chart");
        }
      } catch {
        setFeedback({ type: "err", text: "Unable to load patient nursing chart." });
      }
    },
    [apiBase, deviceHeaders]
  );

  useEffect(() => {
    void loadBoard();
  }, [loadBoard]);

  const handleBedStatus = async (bedId: string, nextStatus: string) => {
    try {
      const res = await fetch(`${apiBase}/ipd/beds/${bedId}/status`, {
        method: "POST",
        headers: { ...deviceHeaders, "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Bed status update failed");
      }
      setFeedback({ type: "ok", text: `Bed transitioned to ${nextStatus}.` });
      await loadBoard();
    } catch (err: unknown) {
      setFeedback({ type: "err", text: err instanceof Error ? err.message : "Failed to update bed status" });
    }
  };

  const handleRecordObservation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAdmId) return;
    try {
      const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(selectedAdmId)}/observations`, {
        method: "POST",
        headers: { ...deviceHeaders, "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          systolic_bp: sysBp ? Number(sysBp) : null,
          diastolic_bp: diaBp ? Number(diaBp) : null,
          pulse_bpm: pulse ? Number(pulse) : null,
          temperature_c: tempC ? Number(tempC) : null,
          spo2_percent: spo2 ? Number(spo2) : null,
          intake_ml: intakeMl ? Number(intakeMl) : null,
          output_ml: outputMl ? Number(outputMl) : null,
          shift_notes: shiftNotes || null,
        }),
      });
      if (!res.ok) throw new Error("Failed to save nursing observation");
      const out = await res.json();
      setShiftNotes("");
      setFeedback({
        type: "ok",
        text:
          out.abnormal_flags?.length > 0
            ? `Vitals saved with alert: ${out.abnormal_flags.join(", ")}`
            : "Nursing vitals & shift note saved.",
      });
      await loadAdmissionDetail(selectedAdmId);
    } catch (err: unknown) {
      setFeedback({ type: "err", text: err instanceof Error ? err.message : "Error saving vitals" });
    }
  };

  const handleAddMar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAdmId || !medName.trim()) return;
    const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(selectedAdmId)}/mar`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        medicine_name: medName.trim(),
        dose: medDose.trim() || "1 dose",
        route: "ORAL",
        scheduled_time: medTime,
      }),
    });
    if (res.ok) {
      setMedName("");
      setMedDose("");
      await loadAdmissionDetail(selectedAdmId);
    }
  };

  const handleMarAction = async (marId: string, nextStatus: "GIVEN" | "HELD" | "REFUSED") => {
    const res = await fetch(`${apiBase}/ipd/mar/${marId}/administer`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ status: nextStatus }),
    });
    if (res.ok && selectedAdmId) {
      setFeedback({ type: "ok", text: `Medication marked ${nextStatus}.` });
      await loadAdmissionDetail(selectedAdmId);
      await loadBoard();
    }
  };

  const handleAddTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAdmId || !taskTitle.trim()) return;
    const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(selectedAdmId)}/tasks`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ task_title: taskTitle.trim(), task_type: "WARD_CARE" }),
    });
    if (res.ok) {
      setTaskTitle("");
      await loadAdmissionDetail(selectedAdmId);
      await loadBoard();
    }
  };

  const handleCompleteTask = async (taskId: string) => {
    const res = await fetch(`${apiBase}/ipd/tasks/${taskId}/complete`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ status: "COMPLETED" }),
    });
    if (res.ok && selectedAdmId) {
      setFeedback({ type: "ok", text: "Nursing task completed." });
      await loadAdmissionDetail(selectedAdmId);
      await loadBoard();
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-sky-500/15 border border-sky-500/30 flex items-center justify-center">
            <BedDouble className="w-5 h-5 text-sky-400" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[var(--color-text)]">IPD Nursing Station & Ward Board</h2>
            <p className="text-xs text-[var(--color-muted)]">
              {userName} ({userId}) · Vitals, MAR, Nursing Tasks & Bed Turnaround
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="px-2.5 py-1 rounded-lg bg-emerald-500/15 text-emerald-300 font-bold">
            Available: {summary.available}
          </span>
          <span className="px-2.5 py-1 rounded-lg bg-sky-500/15 text-sky-300 font-bold">
            Occupied: {summary.occupied}
          </span>
          <span className="px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-300 font-bold">
            Cleaning: {summary.cleaning}
          </span>
          <button
            type="button"
            onClick={() => void loadBoard()}
            className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-semibold flex items-center gap-1 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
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
          <span>{feedback.text}</span>
          <button type="button" onClick={() => setFeedback(null)} className="underline ml-4">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setActiveTab("wards")}
          className={`px-4 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
            activeTab === "wards"
              ? "bg-amber-500 text-slate-950 border-amber-400"
              : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
          }`}
        >
          Ward & Bed Board ({summary.total_beds})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("patients")}
          className={`px-4 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
            activeTab === "patients"
              ? "bg-amber-500 text-slate-950 border-amber-400"
              : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
          }`}
        >
          Admitted Inpatients ({admissions.length})
        </button>
        {detail && (
          <button
            type="button"
            onClick={() => setActiveTab("chart")}
            className={`px-4 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
              activeTab === "chart"
                ? "bg-amber-500 text-slate-950 border-amber-400"
                : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
            }`}
          >
            Chart: {detail.admission.patient_name} ({detail.admission.bed_code})
          </button>
        )}
      </div>

      {activeTab === "wards" && (
        <div className="space-y-4">
          {wards.map((w) => (
            <div
              key={w.id}
              className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3"
            >
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold">{w.name}</h3>
                  <p className="text-[11px] text-[var(--color-muted)]">
                    Code: {w.code} · {w.floor || "Ward"} · Gender: {w.gender_restriction}
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {w.beds.map((b) => (
                  <div
                    key={b.id}
                    className="rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] p-3 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm">{b.bed_code}</span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                          b.status === "AVAILABLE"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : b.status === "OCCUPIED"
                            ? "bg-sky-500/15 text-sky-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {b.status}
                      </span>
                    </div>
                    {b.current_admission ? (
                      <div className="text-xs space-y-1.5">
                        <div className="font-semibold text-[var(--color-text)]">
                          {b.current_admission.patient_name}
                        </div>
                        <div className="text-[11px] text-[var(--color-muted)]">
                          {b.current_admission.patient_uhid} · {b.current_admission.admission_id}
                        </div>
                        <button
                          type="button"
                          onClick={() => void loadAdmissionDetail(b.current_admission!.admission_id)}
                          className="w-full py-1.5 rounded-lg bg-amber-500 text-slate-950 font-bold text-xs cursor-pointer"
                        >
                          Open Nursing Chart
                        </button>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {b.status === "CLEANING" && (
                          <button
                            type="button"
                            onClick={() => void handleBedStatus(b.id, "AVAILABLE")}
                            className="px-2.5 py-1 rounded-lg bg-emerald-500 text-slate-950 text-[11px] font-bold cursor-pointer"
                          >
                            Mark Cleaning Complete (Available)
                          </button>
                        )}
                        {b.status === "AVAILABLE" && (
                          <button
                            type="button"
                            onClick={() => void handleBedStatus(b.id, "CLEANING")}
                            className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] text-[11px] cursor-pointer"
                          >
                            Set Cleaning
                          </button>
                        )}
                        {b.status === "MAINTENANCE" && (
                          <button
                            type="button"
                            onClick={() => void handleBedStatus(b.id, "AVAILABLE")}
                            className="px-2.5 py-1 rounded-lg bg-emerald-500 text-slate-950 text-[11px] font-bold cursor-pointer"
                          >
                            Restore Available
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {activeTab === "patients" && (
        <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4">
          {admissions.length === 0 ? (
            <p className="text-xs text-[var(--color-muted)] py-6 text-center">No active IPD admissions.</p>
          ) : (
            <div className="space-y-2.5">
              {admissions.map((a) => (
                <div
                  key={a.id}
                  className="rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] p-3.5 flex flex-wrap items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm">{a.patient_name}</span>
                      <span className="text-[11px] font-mono text-[var(--color-muted)]">{a.patient_uhid}</span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-sky-500/15 text-sky-300 font-semibold">
                        {a.bed_code} ({a.ward_name})
                      </span>
                      {a.has_clinical_hold && (
                        <span className="text-[11px] px-2 py-0.5 rounded bg-red-500/15 text-red-300 font-bold flex items-center gap-1">
                          <AlertTriangle className="w-3 h-3" /> HOLD
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[var(--color-muted)] mt-1">
                      {a.admission_id} · Pending Tasks: {a.pending_tasks_count} · Due MAR: {a.pending_mar_count} ·
                      Reason: {a.reason}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void loadAdmissionDetail(a.admission_id)}
                    className="px-3.5 py-2 rounded-xl bg-amber-500 text-slate-950 text-xs font-bold cursor-pointer"
                  >
                    Open Nursing Chart
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "chart" && detail && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Vitals & Shift Notes */}
          <form
            onSubmit={handleRecordObservation}
            className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3"
          >
            <h3 className="text-sm font-bold flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" />
              Inpatient Vitals, Intake/Output & Shift Note
            </h3>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">Sys BP</label>
                <input value={sysBp} onChange={(e) => setSysBp(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">Dia BP</label>
                <input value={diaBp} onChange={(e) => setDiaBp(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">Pulse (bpm)</label>
                <input value={pulse} onChange={(e) => setPulse(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">Temp (°C)</label>
                <input value={tempC} onChange={(e) => setTempC(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">SpO2 (%)</label>
                <input value={spo2} onChange={(e) => setSpo2(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>
              <div>
                <label className="text-[11px] text-[var(--color-muted)]">In / Out (ml)</label>
                <div className="flex gap-1">
                  <input value={intakeMl} onChange={(e) => setIntakeMl(e.target.value)} className="w-1/2 px-2 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
                  <input value={outputMl} onChange={(e) => setOutputMl(e.target.value)} className="w-1/2 px-2 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]" />
                </div>
              </div>
            </div>
            <textarea
              rows={2}
              value={shiftNotes}
              onChange={(e) => setShiftNotes(e.target.value)}
              placeholder="Ward shift handover / patient comfort notes..."
              className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)] text-xs"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-emerald-500 text-slate-950 text-xs font-bold cursor-pointer"
            >
              Record Observation
            </button>

            <div className="space-y-1.5 pt-2 max-h-48 overflow-y-auto">
              {detail.observations.map((o) => (
                <div key={o.id} className="text-[11px] p-2 rounded-lg bg-[var(--color-raised)] border border-[var(--color-border)]">
                  <div className="font-semibold">
                    BP {o.systolic_bp}/{o.diastolic_bp} · Pulse {o.pulse_bpm} · Temp {o.temperature_c}°C · SpO2 {o.spo2_percent}%
                  </div>
                  <div className="text-[var(--color-muted)]">
                    In/Out: {o.intake_ml ?? "-"}/{o.output_ml ?? "-"} ml · {new Date(o.recorded_at).toLocaleString()} ({o.nurse_id})
                  </div>
                  {o.shift_notes && <div className="mt-0.5 text-amber-200">{o.shift_notes}</div>}
                </div>
              ))}
            </div>
          </form>

          {/* MAR + Nursing Tasks */}
          <div className="space-y-4">
            <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3">
              <h3 className="text-sm font-bold flex items-center gap-2">
                <Pill className="w-4 h-4 text-amber-400" />
                Medication Administration Record (MAR)
              </h3>
              <form onSubmit={handleAddMar} className="flex flex-wrap gap-2 text-xs">
                <input
                  value={medName}
                  onChange={(e) => setMedName(e.target.value)}
                  placeholder="Medicine (e.g. Triphala Kwatha)"
                  className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                />
                <input
                  value={medDose}
                  onChange={(e) => setMedDose(e.target.value)}
                  placeholder="Dose (50ml)"
                  className="w-24 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                />
                <input
                  value={medTime}
                  onChange={(e) => setMedTime(e.target.value)}
                  placeholder="Time"
                  className="w-24 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                />
                <button type="submit" className="px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-bold cursor-pointer">
                  <Plus className="w-3.5 h-3.5 inline" /> Schedule
                </button>
              </form>
              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {detail.mar.map((m) => (
                  <div key={m.id} className="p-2 rounded-lg bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-between text-xs gap-2">
                    <div>
                      <span className="font-semibold">{m.medicine_name}</span> ({m.dose} · {m.route}) · {m.scheduled_time || "PRN"}
                      <div className="text-[11px] text-[var(--color-muted)]">
                        Status: <strong>{m.status}</strong> {m.administered_by ? `by ${m.administered_by}` : ""}
                      </div>
                    </div>
                    {m.status === "SCHEDULED" && (
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={() => void handleMarAction(m.id, "GIVEN")}
                          className="px-2 py-1 rounded bg-emerald-500 text-slate-950 font-bold text-[11px] cursor-pointer"
                        >
                          Give
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleMarAction(m.id, "HELD")}
                          className="px-2 py-1 rounded bg-amber-500/20 text-amber-300 font-bold text-[11px] cursor-pointer"
                        >
                          Hold
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3">
              <h3 className="text-sm font-bold flex items-center gap-2">
                <ClipboardCheck className="w-4 h-4 text-sky-400" />
                Ward Nursing Tasks ({detail.tasks.filter((t) => t.status === "PENDING").length} pending)
              </h3>
              <form onSubmit={handleAddTask} className="flex gap-2 text-xs">
                <input
                  value={taskTitle}
                  onChange={(e) => setTaskTitle(e.target.value)}
                  placeholder="Add ward care task (e.g. Post-Snehapana warm water check)..."
                  className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--color-page)] border border-[var(--color-border)]"
                />
                <button type="submit" className="px-3 py-1.5 rounded-lg bg-sky-500 text-slate-950 font-bold cursor-pointer">
                  Add Task
                </button>
              </form>
              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {detail.tasks.map((t) => (
                  <div key={t.id} className="p-2 rounded-lg bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-between text-xs">
                    <div>
                      <span className={t.status === "COMPLETED" ? "line-through text-[var(--color-muted)]" : "font-semibold"}>
                        {t.task_title}
                      </span>
                      <span className="ml-2 text-[10px] text-[var(--color-muted)]">({t.status})</span>
                    </div>
                    {t.status === "PENDING" && (
                      <button
                        type="button"
                        onClick={() => void handleCompleteTask(t.id)}
                        className="px-2.5 py-1 rounded bg-emerald-500 text-slate-950 text-[11px] font-bold flex items-center gap-1 cursor-pointer"
                      >
                        <CheckCircle2 className="w-3 h-3" /> Complete
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
