import React, { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Utensils, FileText, CalendarCheck, Download, BedDouble, RefreshCw } from "lucide-react";
import { patientApi } from "../services/api";

interface CareSummaryScreenProps {
  onBack: () => void;
}

export const CareSummaryScreen: React.FC<CareSummaryScreenProps> = ({ onBack }) => {
  const [data, setData] = useState<Awaited<ReturnType<typeof patientApi.getCareSummary>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await patientApi.getCareSummary());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Unable to load care summary.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleDownloadPdf = async (dischargeId: string) => {
    try {
      await patientApi.downloadDischargePdf(dischargeId);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "PDF download failed.");
    }
  };

  return (
    <div className="space-y-4 pb-8">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-ayur-primary hover:underline"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Family Hub
        </button>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-xl border border-ayur-border bg-white"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      <div className="bg-white rounded-3xl border border-ayur-border p-5 shadow-sm">
        <h2 className="text-lg font-bold text-ayur-text">Diet, Discharge &amp; Follow-Up Care</h2>
        <p className="text-xs text-ayur-muted mt-0.5">
          Prescribed Samsarjana Krama schedules, IPD discharge summaries, and upcoming follow-up visits.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-2xl bg-red-50 border border-red-200 text-xs text-red-700 font-semibold">
          {error}
        </div>
      )}

      {/* Diet & Samsarjana Krama */}
      <div className="bg-white rounded-3xl border border-ayur-border p-5 space-y-3 shadow-sm">
        <h3 className="text-sm font-bold flex items-center gap-2 text-ayur-text">
          <Utensils className="w-4 h-4 text-emerald-600" />
          My Diet &amp; Samsarjana Krama Plans ({data?.diet_plans.length ?? 0})
        </h3>
        {!data?.diet_plans.length ? (
          <p className="text-xs text-ayur-muted">No active therapeutic diet or Samsarjana Krama plan prescribed yet.</p>
        ) : (
          <div className="space-y-3">
            {data.diet_plans.map((dp) => (
              <div key={dp.plan_id} className="p-3.5 rounded-2xl bg-ayur-bg border border-ayur-border space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-bold text-ayur-text">
                    {dp.patient_name} · {dp.plan_type} {dp.shuddhi_grade ? `(${dp.shuddhi_grade})` : ""}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold text-[11px]">
                    {dp.duration_days} Days · {dp.status}
                  </span>
                </div>
                {dp.restrictions && (
                  <p className="text-[11px] text-amber-800 bg-amber-50 p-2 rounded-xl border border-amber-200">
                    <strong>Avoid (Apathya):</strong> {dp.restrictions}
                  </p>
                )}
                {dp.meals?.length > 0 && (
                  <div className="space-y-1.5 text-xs">
                    {dp.meals.map((m) => (
                      <div key={m.day} className="p-2 rounded-xl bg-white border border-ayur-border/60">
                        <div className="font-bold text-ayur-primary">Day {m.day} — {m.stage}</div>
                        <div className="text-[11px] text-ayur-text mt-0.5"><strong>Morning:</strong> {m.morning}</div>
                        <div className="text-[11px] text-ayur-text"><strong>Evening:</strong> {m.evening}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Follow-Ups */}
      <div className="bg-white rounded-3xl border border-ayur-border p-5 space-y-3 shadow-sm">
        <h3 className="text-sm font-bold flex items-center gap-2 text-ayur-text">
          <CalendarCheck className="w-4 h-4 text-amber-600" />
          Scheduled Follow-Up Visits ({data?.followups.length ?? 0})
        </h3>
        {!data?.followups.length ? (
          <p className="text-xs text-ayur-muted">No follow-up visits scheduled.</p>
        ) : (
          <div className="space-y-2">
            {data.followups.map((f) => (
              <div key={f.followup_id} className="p-3 rounded-2xl bg-ayur-bg border border-ayur-border flex items-center justify-between text-xs">
                <div>
                  <div className="font-bold text-ayur-text">
                    {f.patient_name} · Due {f.recommended_date}
                  </div>
                  <div className="text-[11px] text-ayur-muted">
                    {f.department_code} · Dr. {f.doctor_name || "-"} {f.notes ? `· ${f.notes}` : ""}
                  </div>
                </div>
                <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-[10px]">
                  {f.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* IPD Discharge Summaries */}
      <div className="bg-white rounded-3xl border border-ayur-border p-5 space-y-3 shadow-sm">
        <h3 className="text-sm font-bold flex items-center gap-2 text-ayur-text">
          <FileText className="w-4 h-4 text-sky-600" />
          IPD Discharge Summaries ({data?.discharge_summaries.length ?? 0})
        </h3>
        {!data?.discharge_summaries.length ? (
          <div className="text-xs text-ayur-muted space-y-1">
            <p>No finalized IPD discharge summaries yet.</p>
            {data?.ipd_admissions?.length ? (
              <div className="flex items-center gap-1.5 text-sky-700 font-semibold">
                <BedDouble className="w-3.5 h-3.5" />
                Active/Recent Admission: {data.ipd_admissions[0].admission_id} ({data.ipd_admissions[0].status} · Bed {data.ipd_admissions[0].bed_code})
              </div>
            ) : null}
          </div>
        ) : (
          <div className="space-y-2.5">
            {data.discharge_summaries.map((ds) => (
              <div key={ds.discharge_id} className="p-3.5 rounded-2xl bg-ayur-bg border border-ayur-border space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-bold">{ds.patient_name} · {ds.discharge_id}</div>
                    <div className="text-[11px] text-ayur-muted">Dr. {ds.doctor_name} · Follow-up: {ds.followup_date || "As advised"}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDownloadPdf(ds.discharge_id)}
                    className="px-3 py-1.5 rounded-xl bg-ayur-primary text-white font-bold flex items-center gap-1 text-[11px] cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" /> PDF
                  </button>
                </div>
                <div><strong>Diagnosis:</strong> {ds.diagnosis_summary}</div>
                <div><strong>Treatment:</strong> {ds.treatment_given}</div>
                {ds.diet_advice && <div><strong>Diet Advice:</strong> {ds.diet_advice}</div>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
