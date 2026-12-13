import React, { useCallback, useEffect, useState } from "react";
import { BedDouble, FileText, Download, RefreshCw, AlertTriangle, CheckCircle2 } from "lucide-react";

interface DoctorIpdDischargePanelProps {
  apiBase: string;
  deviceHeaders: Record<string, string>;
  onNotify?: (msg: string) => void;
}

export const DoctorIpdDischargePanel: React.FC<DoctorIpdDischargePanelProps> = ({
  apiBase,
  deviceHeaders,
  onNotify,
}) => {
  const [wards, setWards] = useState<any[]>([]);
  const [admissions, setAdmissions] = useState<any[]>([]);
  const [selectedAdm, setSelectedAdm] = useState<any | null>(null);
  const [detail, setDetail] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  // Admit form
  const [admitUhid, setAdmitUhid] = useState("");
  const [admitBedId, setAdmitBedId] = useState("");
  const [admitReason, setAdmitReason] = useState("");

  // Discharge form
  const [diagSummary, setDiagSummary] = useState("");
  const [treatmentGiven, setTreatmentGiven] = useState("");
  const [pkSummary, setPkSummary] = useState("");
  const [dietAdvice, setDietAdvice] = useState("Follow post-Panchakarma light warm food & rest instructions.");
  const [fupDate, setFupDate] = useState("");
  const [fupNotes, setFupNotes] = useState("Review with OPD consultation and follow-up vitals.");
  const [nursingCleared, setNursingCleared] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [wRes, aRes] = await Promise.all([
        fetch(`${apiBase}/ipd/wards-beds`, { headers: deviceHeaders, credentials: "include" }),
        fetch(`${apiBase}/ipd/admissions?status=ALL`, { headers: deviceHeaders, credentials: "include" }),
      ]);
      if (wRes.ok) {
        const wData = await wRes.json();
        setWards(wData.wards || []);
      }
      if (aRes.ok) {
        setAdmissions(await aRes.json());
      }
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const notify = (text: string) => {
    setMsg(text);
    if (onNotify) onNotify(text);
  };

  const openDetail = async (admRef: string) => {
    const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(admRef)}/detail`, {
      headers: deviceHeaders,
      credentials: "include",
    });
    if (res.ok) {
      const data = await res.json();
      setDetail(data);
      setSelectedAdm(data.admission);
      if (data.discharge_summary) {
        setDiagSummary(data.discharge_summary.diagnosis_summary || "");
        setTreatmentGiven(data.discharge_summary.treatment_given || "");
        setPkSummary(data.discharge_summary.panchakarma_summary || "");
        setDietAdvice(data.discharge_summary.diet_advice || "");
        setFupDate(data.discharge_summary.followup_date || "");
        setFupNotes(data.discharge_summary.followup_instructions || "");
        setNursingCleared(Boolean(data.discharge_summary.nursing_clearance));
      } else {
        setDiagSummary(data.admission.reason || "");
        setTreatmentGiven("Ayurvedic inpatient management & monitoring.");
        setPkSummary("");
        setFupDate("");
      }
    }
  };

  const handleAdmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await fetch(`${apiBase}/ipd/admissions`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        patient_uhid: admitUhid.trim(),
        bed_id: admitBedId,
        reason: admitReason.trim(),
      }),
    });
    if (res.ok) {
      const created = await res.json();
      notify(`Admitted ${created.patient_name} to bed ${created.bed_code} (${created.admission_id}).`);
      setAdmitUhid("");
      setAdmitReason("");
      await loadAll();
    } else {
      const err = await res.json().catch(() => ({}));
      notify(err.detail || "Admission failed.");
    }
  };

  const handleDischarge = async (finalize: boolean) => {
    if (!selectedAdm) return;
    const res = await fetch(`${apiBase}/ipd/admissions/${encodeURIComponent(selectedAdm.admission_id)}/discharge`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        diagnosis_summary: diagSummary,
        treatment_given: treatmentGiven,
        panchakarma_summary: pkSummary || null,
        diet_advice: dietAdvice || null,
        followup_date: fupDate || null,
        followup_instructions: fupNotes || null,
        nursing_clearance: nursingCleared,
        finalize,
      }),
    });
    if (res.ok) {
      const out = await res.json();
      notify(
        finalize
          ? `Discharge ${out.discharge_id} FINALIZED. Bed transitioned to ${out.bed_status}.`
          : `Discharge summary draft ${out.discharge_id} saved.`
      );
      await loadAll();
      await openDetail(selectedAdm.admission_id);
    } else {
      const err = await res.json().catch(() => ({}));
      notify(err.detail || "Unable to save/finalize discharge summary.");
    }
  };

  const availableBeds = wards.flatMap((w) =>
    (w.beds || []).filter((b: any) => b.status === "AVAILABLE").map((b: any) => ({ ...b, ward_name: w.name }))
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-bold">IPD Admissions & Formal Discharge Summary</h3>
          <p className="text-xs text-[var(--color-muted)]">
            Admit patients to available ward beds, verify clinical/billing checks, finalize discharge, and export PDF.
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

      {msg && (
        <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs font-semibold text-amber-200 flex items-center justify-between">
          <span>{msg}</span>
          <button type="button" onClick={() => setMsg(null)} className="underline">Dismiss</button>
        </div>
      )}

      {/* Admit Patient Form */}
      <form onSubmit={handleAdmit} className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3 text-xs">
        <div className="font-bold text-sm flex items-center gap-2">
          <BedDouble className="w-4 h-4 text-sky-400" /> Admit Patient to IPD Bed ({availableBeds.length} available)
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
          <input
            value={admitUhid}
            onChange={(e) => setAdmitUhid(e.target.value)}
            placeholder="Patient UHID (e.g. AS-000000017)"
            className="px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
            required
          />
          <select
            value={admitBedId}
            onChange={(e) => setAdmitBedId(e.target.value)}
            className="px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
            required
          >
            <option value="">Select Available Bed...</option>
            {availableBeds.map((b) => (
              <option key={b.id} value={b.id}>
                {b.bed_code} — {b.ward_name}
              </option>
            ))}
          </select>
          <input
            value={admitReason}
            onChange={(e) => setAdmitReason(e.target.value)}
            placeholder="Admission reason / Shodhana stay..."
            className="px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]"
            required
          />
          <button type="submit" className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-bold cursor-pointer">
            Admit to Bed
          </button>
        </div>
      </form>

      {/* Admissions List + Discharge Form */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-2.5">
          <h4 className="text-sm font-bold">IPD Admissions ({admissions.length})</h4>
          {admissions.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => void openDetail(a.admission_id)}
              className={`w-full text-left p-3 rounded-xl border text-xs space-y-1 cursor-pointer ${
                selectedAdm?.admission_id === a.admission_id
                  ? "bg-amber-500/15 border-amber-400"
                  : "bg-[var(--color-raised)] border-[var(--color-border)]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-bold">{a.patient_name}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${a.status === "ADMITTED" ? "bg-sky-500/20 text-sky-300" : "bg-emerald-500/20 text-emerald-300"}`}>
                  {a.status}
                </span>
              </div>
              <div className="text-[11px] text-[var(--color-muted)]">
                {a.patient_uhid} · {a.admission_id} · Bed {a.bed_code}
              </div>
            </button>
          ))}
        </div>

        <div className="lg:col-span-7 rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 space-y-3 text-xs">
          {!detail ? (
            <p className="text-[var(--color-muted)] py-10 text-center">Select an IPD admission to view clinical checks &amp; complete discharge.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-sm font-bold flex items-center gap-2">
                    <FileText className="w-4 h-4 text-amber-400" />
                    Discharge Summary: {detail.admission.patient_name} ({detail.admission.admission_id})
                  </h4>
                  <p className="text-[11px] text-[var(--color-muted)]">
                    Bed {detail.admission.bed_code} ({detail.admission.ward_name}) · Status: {detail.admission.status}
                  </p>
                </div>
                {detail.discharge_summary && (
                  <a
                    href={`${apiBase}/ipd/admissions/${encodeURIComponent(detail.admission.admission_id)}/discharge/pdf`}
                    target="_blank"
                    rel="noreferrer"
                    className="px-3 py-1.5 rounded-lg bg-emerald-500 text-slate-950 font-bold flex items-center gap-1"
                  >
                    <Download className="w-3.5 h-3.5" /> Discharge PDF
                  </a>
                )}
              </div>

              {/* Clearance Checks */}
              <div className="p-3 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] flex flex-wrap gap-3 text-[11px]">
                <span className={detail.clearances.has_clinical_hold ? "text-rose-300 font-bold" : "text-emerald-300 font-semibold"}>
                  {detail.clearances.has_clinical_hold ? <AlertTriangle className="w-3 h-3 inline mr-1" /> : <CheckCircle2 className="w-3 h-3 inline mr-1" />}
                  Clinical Hold: {detail.clearances.has_clinical_hold ? "BLOCKED" : "Clear"}
                </span>
                <span>Pending Nursing Tasks: {detail.clearances.pending_tasks_count}</span>
                <span>Pending MAR: {detail.clearances.pending_mar_count}</span>
                <span className={detail.clearances.billing_cleared ? "text-emerald-300" : "text-amber-300 font-bold"}>
                  Billing Clearance: {detail.clearances.billing_clearance_required ? detail.clearances.billing_clearance_status : "Not Required"}
                </span>
              </div>

              <div className="space-y-2.5">
                <textarea rows={2} value={diagSummary} onChange={(e) => setDiagSummary(e.target.value)} placeholder="Final Diagnosis Summary *" className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
                <textarea rows={2} value={treatmentGiven} onChange={(e) => setTreatmentGiven(e.target.value)} placeholder="Inpatient Treatment Given *" className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
                <textarea rows={2} value={pkSummary} onChange={(e) => setPkSummary(e.target.value)} placeholder="Panchakarma Procedures & Response Summary" className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  <input value={dietAdvice} onChange={(e) => setDietAdvice(e.target.value)} placeholder="Post-Panchakarma Rest & Food Advice" className="px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
                  <input type="date" value={fupDate} onChange={(e) => setFupDate(e.target.value)} className="px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
                </div>
                <input value={fupNotes} onChange={(e) => setFupNotes(e.target.value)} placeholder="Follow-up instructions" className="w-full px-3 py-2 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]" />
              </div>

              {detail.admission.status === "ADMITTED" && (
                <div className="flex flex-wrap justify-end gap-2 pt-2">
                  <button type="button" onClick={() => void handleDischarge(false)} className="px-4 py-2 rounded-xl border border-[var(--color-border)] font-semibold cursor-pointer">
                    Save Draft
                  </button>
                  <button type="button" onClick={() => void handleDischarge(true)} className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-bold cursor-pointer">
                    Finalize Discharge &amp; Release Bed to Cleaning
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
