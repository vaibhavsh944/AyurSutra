import React, { useState } from "react";
import {
  FileText,
  CheckCircle2,
  AlertTriangle,
  Send,
  RefreshCw,
} from "lucide-react";
import { useSizeClass } from "../ui/SizeClassContext";

interface RecordedVisitItem {
  visit_id: string;
  patient_uhid: string;
  paper_form_number: string | null;
  token_number: number;
  token_colour: string;
  token_symbol: string;
  original_paper_time: string;
}

interface ReconciliationResult {
  reconciliation_id: string;
  counter_code: string;
  session_date: string;
  paper_forms_counted: number;
  digital_records_count: number;
  difference: number;
  status: "MATCHED" | "DISCREPANCY";
  reason_for_difference: string | null;
  supervisor_user_id: string;
  recorded_visits: RecordedVisitItem[];
}

export const BackEntryScreen: React.FC = () => {
  const { isLargeText } = useSizeClass();
  const [activeSubTab, setActiveSubTab] = useState<"backentry" | "reconcile">("backentry");

  // Back-entry form state
  const [counterCode, setCounterCode] = useState("C1");
  const [paperUhid, setPaperUhid] = useState("AS-D01-0000001-0");
  const [paperFormNumber, setPaperFormNumber] = useState("FORM-D01-0001");
  const [originalPaperTime, setOriginalPaperTime] = useState(
    new Date().toISOString().slice(0, 16)
  );
  const [patientName, setPatientName] = useState("");
  const [gender, setGender] = useState("MALE");
  const [ageYears, setAgeYears] = useState("35");
  const [serviceCode, setServiceCode] = useState("OPD_GENERAL");
  const [paymentCategory, setPaymentCategory] = useState("SELF_PAY");

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Reconciliation state
  const [reconcileCounter, setReconcileCounter] = useState("C1");
  const [reconcileDate, setReconcileDate] = useState(
    new Date().toISOString().slice(0, 10)
  );
  const [paperFormsCounted, setPaperFormsCounted] = useState("0");
  const [reasonForDifference, setReasonForDifference] = useState("");
  const [reconciliationResult, setReconciliationResult] =
    useState<ReconciliationResult | null>(null);

  const handleBackentrySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    try {
      const res = await fetch("/api/v1/backentry/visits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          counter_code: counterCode,
          paper_uhid: paperUhid.trim(),
          paper_form_number: paperFormNumber.trim(),
          original_paper_time: new Date(originalPaperTime).toISOString(),
          patient_name: patientName.trim(),
          gender,
          estimated_age_years: parseInt(ageYears, 10) || 30,
          service_code: serviceCode,
          payment_category_code: paymentCategory,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Back-entry failed with status ${res.status}`);
      }

      const data = await res.json();
      setSuccessMsg(
        `Successfully back-entered Visit ${data.visit_id} for Patient ${data.patient_uhid}! Token #${data.token_number} (${data.token_colour} ${data.token_symbol}).`
      );
      setPatientName("");
      setPaperFormNumber("");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to back-enter visit";
      setErrorMsg(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleReconcileSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    try {
      const res = await fetch("/api/v1/backentry/reconcile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          counter_code: reconcileCounter,
          session_date: reconcileDate,
          paper_forms_counted: parseInt(paperFormsCounted, 10) || 0,
          reason_for_difference: reasonForDifference.trim() || undefined,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Reconciliation failed with status ${res.status}`);
      }

      const data: ReconciliationResult = await res.json();
      setReconciliationResult(data);
      if (data.status === "MATCHED") {
        setSuccessMsg(
          `Reconciliation SUCCESS: Exact match (${data.digital_records_count} digital records = ${data.paper_forms_counted} paper forms counted).`
        );
      } else {
        setErrorMsg(
          `Reconciliation DISCREPANCY: Difference of ${data.difference} (${data.digital_records_count} digital records vs ${data.paper_forms_counted} paper forms counted). Supervisor explanation recorded.`
        );
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to reconcile downtime session";
      setErrorMsg(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="bg-amber-950 text-white rounded-2xl p-6 border border-amber-800 shadow-md">
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-mono uppercase tracking-wider text-amber-400 font-semibold">
              Paper Downtime &amp; Back-Entry (WP1.10 · PRD Section 7)
            </span>
            <h2 className={`font-bold mt-1 ${isLargeText ? "text-2xl" : "text-xl"}`}>
              Downtime Back-Entry &amp; Supervisor Reconciliation
            </h2>
            <p className="text-xs text-amber-200 mt-1 max-w-2xl">
              During digital downtime, counters issue pre-numbered paper slips from reserved UHID ranges
              (C1: AS-D01-..., C2: AS-D02-...). Upon recovery, back-entry preserves original paper timestamps
              and the reconciliation tool audits physical form counts against digital entries.
            </p>
          </div>
          <span className="px-3 py-1 bg-amber-800 text-amber-100 border border-amber-600 rounded-full text-xs font-bold">
            WP1.10 Downtime
          </span>
        </div>
      </div>

      {/* Sub Tabs */}
      <div className="flex border-b border-slate-200 dark:border-slate-700 space-x-1">
        <button
          type="button"
          onClick={() => {
            setActiveSubTab("backentry");
            setErrorMsg(null);
            setSuccessMsg(null);
          }}
          className={`px-4 py-2.5 text-xs font-bold rounded-t-lg transition-colors flex items-center gap-2 border-b-2 ${
            activeSubTab === "backentry"
              ? "border-amber-600 text-amber-700 dark:text-amber-400 bg-amber-50/50 dark:bg-amber-950/20"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <FileText className="w-4 h-4" />
          Back-Enter Paper Forms (RECEPTION)
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveSubTab("reconcile");
            setErrorMsg(null);
            setSuccessMsg(null);
          }}
          className={`px-4 py-2.5 text-xs font-bold rounded-t-lg transition-colors flex items-center gap-2 border-b-2 ${
            activeSubTab === "reconcile"
              ? "border-amber-600 text-amber-700 dark:text-amber-400 bg-amber-50/50 dark:bg-amber-950/20"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <RefreshCw className="w-4 h-4" />
          Supervisor Reconciliation Tool (SUPERVISOR)
        </button>
      </div>

      {/* Status Notifications */}
      {successMsg && (
        <div className="bg-emerald-50 dark:bg-emerald-950/80 border border-emerald-300 dark:border-emerald-700 text-emerald-900 dark:text-emerald-100 px-4 py-3 rounded-xl text-sm flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="bg-red-50 dark:bg-red-950/80 border border-red-300 dark:border-red-700 text-red-900 dark:text-red-100 px-4 py-3 rounded-xl text-sm flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-red-600 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Tab 1: Back-Entry Form */}
      {activeSubTab === "backentry" && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm">
          <h3 className="font-bold text-slate-900 dark:text-slate-100 text-base mb-4 flex items-center gap-2">
            <FileText className="w-5 h-5 text-amber-600" />
            Enter Physical Paper Downtime Slip
          </h3>

          <form onSubmit={handleBackentrySubmit} className="space-y-4 max-w-3xl">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Issuing Counter
                </label>
                <select
                  value={counterCode}
                  onChange={(e) => {
                    setCounterCode(e.target.value);
                    if (e.target.value === "C1") setPaperUhid("AS-D01-0000001-0");
                    if (e.target.value === "C2") setPaperUhid("AS-D02-0000001-0");
                  }}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                >
                  <option value="C1">Counter 1 (Reserved Range: AS-D01-0000001-0 to 0001000-0)</option>
                  <option value="C2">Counter 2 (Reserved Range: AS-D02-0000001-0 to 0001000-0)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Pre-Printed Paper UHID *
                </label>
                <input
                  type="text"
                  required
                  value={paperUhid}
                  onChange={(e) => setPaperUhid(e.target.value)}
                  placeholder="e.g. AS-D01-0000042-0"
                  className="w-full px-3 py-2 border rounded-lg text-sm font-mono bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Paper Form Serial Number *
                </label>
                <input
                  type="text"
                  required
                  value={paperFormNumber}
                  onChange={(e) => setPaperFormNumber(e.target.value)}
                  placeholder="e.g. FORM-0042"
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Original Paper Timestamp *
                </label>
                <input
                  type="datetime-local"
                  required
                  value={originalPaperTime}
                  onChange={(e) => setOriginalPaperTime(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Patient Full Name *
                </label>
                <input
                  type="text"
                  required
                  value={patientName}
                  onChange={(e) => setPatientName(e.target.value)}
                  placeholder="Patient name written on paper slip"
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Gender
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                >
                  <option value="MALE">Male</option>
                  <option value="FEMALE">Female</option>
                  <option value="OTHER">Other</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Estimated Age (Years)
                </label>
                <input
                  type="number"
                  min="0"
                  max="120"
                  value={ageYears}
                  onChange={(e) => setAgeYears(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Clinical Service
                </label>
                <select
                  value={serviceCode}
                  onChange={(e) => setServiceCode(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                >
                  <option value="OPD_GENERAL">General OPD</option>
                  <option value="PANCHAKARMA">Panchakarma Consultation</option>
                  <option value="SHALAKYA">Shalakya (ENT / Ophthalmology)</option>
                  <option value="KAYACHIKITSA">Kayachikitsa (Internal Medicine)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Payment Category
                </label>
                <select
                  value={paymentCategory}
                  onChange={(e) => setPaymentCategory(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                >
                  <option value="SELF_PAY">Self Pay</option>
                  <option value="CAMP_FREE">Camp / Free</option>
                  <option value="STAFF">Staff</option>
                  <option value="AYUSHMAN_BHARAT">Ayushman Bharat</option>
                </select>
              </div>
            </div>

            <div className="pt-4 flex justify-end">
              <button
                type="submit"
                disabled={loading}
                className="px-6 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-lg font-bold text-sm flex items-center gap-2 shadow-sm disabled:opacity-50"
              >
                <Send className="w-4 h-4" />
                {loading ? "Recording..." : "Back-Enter Visit (source='BACK_ENTERED')"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Tab 2: Supervisor Reconciliation Tool */}
      {activeSubTab === "reconcile" && (
        <div className="space-y-6">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm">
            <h3 className="font-bold text-slate-900 dark:text-slate-100 text-base mb-4 flex items-center gap-2">
              <RefreshCw className="w-5 h-5 text-amber-600" />
              Supervisor Downtime Session Reconciliation
            </h3>

            <form onSubmit={handleReconcileSubmit} className="space-y-4 max-w-3xl">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Counter
                  </label>
                  <select
                    value={reconcileCounter}
                    onChange={(e) => setReconcileCounter(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                  >
                    <option value="C1">Counter 1 (C1)</option>
                    <option value="C2">Counter 2 (C2)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Downtime Session Date
                  </label>
                  <input
                    type="date"
                    required
                    value={reconcileDate}
                    onChange={(e) => setReconcileDate(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                    Physical Paper Forms Counted *
                  </label>
                  <input
                    type="number"
                    min="0"
                    required
                    value={paperFormsCounted}
                    onChange={(e) => setPaperFormsCounted(e.target.value)}
                    className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700 font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
                  Reason for Difference (Required if counts do not match)
                </label>
                <textarea
                  rows={2}
                  value={reasonForDifference}
                  onChange={(e) => setReasonForDifference(e.target.value)}
                  placeholder="e.g. 1 paper slip torn/voided at counter and logged in paper logbook"
                  className="w-full px-3 py-2 border rounded-lg text-sm bg-white dark:bg-slate-800 dark:border-slate-700"
                />
              </div>

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  disabled={loading}
                  className="px-6 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-lg font-bold text-sm flex items-center gap-2 shadow-sm disabled:opacity-50"
                >
                  <RefreshCw className="w-4 h-4" />
                  {loading ? "Reconciling..." : "Run Reconciliation Audit"}
                </button>
              </div>
            </form>
          </div>

          {/* Reconciliation Details Table */}
          {reconciliationResult && (
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h4 className="font-bold text-slate-900 dark:text-slate-100 text-sm">
                  Reconciliation Summary (Counter {reconciliationResult.counter_code} · {reconciliationResult.session_date})
                </h4>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-bold ${
                    reconciliationResult.status === "MATCHED"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                      : "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300"
                  }`}
                >
                  {reconciliationResult.status}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-4 mb-6">
                <div className="bg-slate-50 dark:bg-slate-800 p-4 rounded-lg">
                  <div className="text-xs text-slate-500 font-medium">Physical Paper Counted</div>
                  <div className="text-xl font-bold text-slate-900 dark:text-white mt-1">
                    {reconciliationResult.paper_forms_counted}
                  </div>
                </div>
                <div className="bg-slate-50 dark:bg-slate-800 p-4 rounded-lg">
                  <div className="text-xs text-slate-500 font-medium">Digital Records Entered</div>
                  <div className="text-xl font-bold text-slate-900 dark:text-white mt-1">
                    {reconciliationResult.digital_records_count}
                  </div>
                </div>
                <div className="bg-slate-50 dark:bg-slate-800 p-4 rounded-lg">
                  <div className="text-xs text-slate-500 font-medium">Difference</div>
                  <div
                    className={`text-xl font-bold mt-1 ${
                      reconciliationResult.difference === 0 ? "text-emerald-600" : "text-red-600"
                    }`}
                  >
                    {reconciliationResult.difference > 0 ? `+${reconciliationResult.difference}` : reconciliationResult.difference}
                  </div>
                </div>
              </div>

              <h5 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-2">
                Recorded Visits in Session ({reconciliationResult.recorded_visits.length})
              </h5>

              <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-300 uppercase font-mono">
                    <tr>
                      <th className="px-3 py-2">Visit ID</th>
                      <th className="px-3 py-2">Paper UHID</th>
                      <th className="px-3 py-2">Form #</th>
                      <th className="px-3 py-2">Token</th>
                      <th className="px-3 py-2">Paper Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {reconciliationResult.recorded_visits.map((v: RecordedVisitItem) => (
                      <tr key={v.visit_id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/50">
                        <td className="px-3 py-2 font-mono">{v.visit_id}</td>
                        <td className="px-3 py-2 font-mono font-bold">{v.patient_uhid}</td>
                        <td className="px-3 py-2">{v.paper_form_number || "—"}</td>
                        <td className="px-3 py-2">
                          #{v.token_number} ({v.token_colour} {v.token_symbol})
                        </td>
                        <td className="px-3 py-2 text-slate-500 font-mono">
                          {new Date(v.original_paper_time).toLocaleTimeString()}
                        </td>
                      </tr>
                    ))}
                    {reconciliationResult.recorded_visits.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-3 py-4 text-center text-slate-400">
                          No digital records back-entered for this counter on this date.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
