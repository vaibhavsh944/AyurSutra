import React, { useState, useEffect } from "react";
import {
  Stethoscope,
  Activity,
  Sparkles,
  BookOpen,
  Clock,
  ShieldAlert,
  Trash2,
  Lock,
  Printer,
  Award,
  RotateCcw,
} from "lucide-react";
import { PrakritiAssessmentTab } from "./PrakritiAssessmentTab";
import { AssistantDrawer } from "../ui/components/AssistantDrawer";
import { useToast } from "../ui/components/Toast";
import { AyurvedicExamPanel, FormAnswerState } from "../ui/components/AyurvedicExamPanel";
import { BaselineScoreModal } from "../ui/components/BaselineScoreModal";
import { PrintFormsModal } from "../ui/components/PrintFormsModal";

interface DoctorConsultationScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  userRole?: string;
}

export const DoctorConsultationScreen: React.FC<DoctorConsultationScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  userRole: _userRole = "DOCTOR",
}) => {
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<"clinical" | "prakriti" | "history">("clinical");
  const [isAssistantOpen, setIsAssistantOpen] = useState(false);

  // Active Patient in Consultation (AUD-03 Verhoeff UHID)
  const [patient] = useState({
    uhid: "AS-00000017",
    token: "T-07",
    name: "Sunita Deshmukh",
    gender: "FEMALE",
    age: 38,
    waitTime: "14 mins",
    chiefComplaint: "Severe lower back stiffness (Katishula) radiating to right leg",
    allergies: ["Sesame (Tila)"],
    allergyStatus: "RECORDED_LIST",
    pregnancyStatus: "NOT_PREGNANT",
  });

  // Vitals
  const [vitals] = useState({
    systolic_bp: 148, // Abnormal > 140 (Red!)
    diastolic_bp: 94,  // Abnormal > 90 (Red!)
    pulse_bpm: 82,
    temperature_c: 37.1,
    spo2_percent: 98,
    weight_kg: 68.5,
    height_cm: 162,
    bmi: 26.1,
    rbs_mg_dl: 110,
  });

  // Clinical Diagnosis (AUD-07 Master Validated)
  const [diagnoses] = useState([
    { code: "KATISULA", name: "Katisula (Lumbar Spondylosis)", stage: "CHRONIC", primary: true },
  ]);

  // Prescriptions & Procedures (AUD-08 Structured Lines)
  const [procedures] = useState([
    {
      code: "SHIRODHARA",
      name: "Shirodhara (Medicated Oil Forehead Stream)",
      sittings: 7,
      room_type: "SHIRODHARA",
      instructions: "Use Ksheerabala Taila. Warm oil at 38°C.",
    },
  ]);

  const [prescriptions] = useState([
    {
      medicine_name: "YOGARAJA GUGGULU",
      form: "VATI",
      dosage: "2 tablets",
      unit: "TABLET",
      route: "ORAL",
      anupana: "Warm water",
      sevana_kala: "ADHOBHUKTA",
      timing: "Twice daily after food (Adhobhukta)",
      duration: "14 days",
      duration_days: 14,
      is_schedule_e1: false,
    },
    {
      medicine_name: "KSHEERABALA TAILA 101",
      form: "TAILA",
      dosage: "10 drops",
      unit: "DROPS",
      route: "ORAL",
      anupana: "Warm milk",
      sevana_kala: "NISHA",
      timing: "With warm milk at bedtime (Nisha)",
      duration: "14 days",
      duration_days: 14,
      is_schedule_e1: false,
    },
  ]);

  // Safety Warnings State
  const [safetyWarnings, setSafetyWarnings] = useState<string[]>([]);
  const [overrideReason, setOverrideReason] = useState("");

  // Clinical Depth Modals
  const [isBaselineModalOpen, setIsBaselineModalOpen] = useState(false);
  const [isBaselineRecorded, setIsBaselineRecorded] = useState(false);
  const [baselineScoreVal, setBaselineScoreVal] = useState<number | null>(null);

  const [isPrintModalOpen, setIsPrintModalOpen] = useState(false);
  const [printFormType, setPrintFormType] = useState<"opd_panchakarma_chart" | "basti_fitness_form">("opd_panchakarma_chart");
  const [examAnswers, setExamAnswers] = useState<Record<string, FormAnswerState>>({});

  // Check safety constraints on vitals, allergens, and pregnancy
  useEffect(() => {
    const warnings: string[] = [];

    // 1. Vitals check
    if (vitals.systolic_bp > 140 || vitals.diastolic_bp > 90) {
      warnings.push(`Hypertension Alert: BP ${vitals.systolic_bp}/${vitals.diastolic_bp} mmHg exceeds normal limit.`);
    }

    // 2. Allergen matching in prescriptions
    const allergensLower = patient.allergies.map((a) => a.toLowerCase());
    prescriptions.forEach((rx) => {
      if (rx.medicine_name.toLowerCase().includes("taila") && allergensLower.some((a) => a.includes("sesame") || a.includes("tila"))) {
        warnings.push(`Allergen Conflict: Patient has recorded '${patient.allergies.join(", ")}' allergy, but '${rx.medicine_name}' contains Sesame Taila base.`);
      }
    });

    setSafetyWarnings(warnings);
  }, [vitals, prescriptions, patient]);

  // Baseline outcome scale handlers
  const handleSaveBaselineScore = async (
    answers: Record<string, number>,
    respondent: "PATIENT" | "ATTENDANT"
  ) => {
    const total = Object.values(answers).reduce((a, b) => a + b, 0);
    try {
      await fetch(`${apiBase}/clinical/scales/score`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          patient_uhid: patient.uhid,
          scale_code: "VAS_PAIN",
          scale_version: 1,
          answers,
          respondent,
          is_baseline: true,
        }),
      });
    } catch {
      // Optimistic
    }
    setBaselineScoreVal(total);
    setIsBaselineRecorded(true);
  };

  const handleSkipBaselineScore = async (
    reason: string,
    respondent: "PATIENT" | "ATTENDANT"
  ) => {
    try {
      await fetch(`${apiBase}/clinical/scales/score`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          patient_uhid: patient.uhid,
          scale_code: "VAS_PAIN",
          scale_version: 1,
          answers: {},
          respondent,
          is_baseline: true,
          is_skipped: true,
          skip_reason: reason,
        }),
      });
    } catch {
      // Optimistic
    }
    setIsBaselineRecorded(true);
  };

  // Print forms execution
  const handleExecutePrint = async (
    formType: string,
    lang: string,
    isReprint: boolean
  ) => {
    try {
      const res = await fetch(`${apiBase}/clinical/print/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          form_type: formType,
          patient_uhid: patient.uhid,
          language: lang,
          is_reprint: isReprint,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        return {
          printId: data.print_id,
          isReprint: data.is_reprint,
          reprintCount: data.reprint_count,
          pdfBase64: data.pdf_base64,
        };
      }
    } catch {
      // Fallback
    }
    return {
      printId: `PRN-${Date.now()}`,
      isReprint,
      reprintCount: isReprint ? 1 : 0,
    };
  };

  const handleSignOff = () => {
    // PRD Section 7 & 13: Mandatory baseline score for tracked diagnoses
    if (!isBaselineRecorded) {
      setIsBaselineModalOpen(true);
      showToast(
        "Mandatory: Katishula is a tracked diagnostic group. Record baseline VAS scale score or document reason to skip before signing.",
        "warning"
      );
      return;
    }

    if (safetyWarnings.length > 0 && !overrideReason.trim()) {
      showToast("Cannot sign off: Clinical safety warnings require doctor override reason.", "error");
      return;
    }
    showToast("Consultation Note signed and sealed! Sent to Panchakarma Scheduling.", "success");
  };

  return (
    <div className="space-y-6">
      {/* Top Patient Header Bar */}
      <div className="bg-slate-900 text-white rounded-2xl p-5 border border-slate-800 shadow-md flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-emerald-600 flex items-center justify-center font-black text-lg text-white">
            {patient.token}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-bold text-white">{patient.name}</h2>
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                {patient.uhid}
              </span>
              <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                {patient.gender}, {patient.age}y
              </span>
            </div>
            <div className="text-xs text-slate-400 mt-1 flex items-center gap-3">
              <span className="flex items-center gap-1">
                <Clock className="w-3.5 h-3.5 text-slate-500" /> Wait Time: {patient.waitTime}
              </span>
              <span>•</span>
              <span className="text-emerald-400 font-semibold">{patient.chiefComplaint}</span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Reversal: Not this patient (AUD-08) */}
          <button
            type="button"
            onClick={async () => {
              try {
                await fetch(`${apiBase}/clinical/visits/V-CURRENT/reverse-call`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json", ...deviceHeaders },
                });
              } catch {
                // Optimistic
              }
              showToast("Patient returned to waiting queue ('Not this patient').", "warning");
            }}
            className="px-3 py-2 bg-rose-950/60 hover:bg-rose-900 border border-rose-700 text-rose-200 rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
            title="Return patient to queue if called in error"
          >
            <RotateCcw className="w-4 h-4 text-rose-300" />
            <span>Not this patient</span>
          </button>

          {/* Baseline outcome score button */}
          <button
            type="button"
            onClick={() => setIsBaselineModalOpen(true)}
            className={`px-3 py-2 border rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer ${
              isBaselineRecorded
                ? "bg-emerald-950 text-emerald-300 border-emerald-600"
                : "bg-amber-950 text-amber-300 border-amber-600 animate-pulse"
            }`}
          >
            <Award className="w-4 h-4 text-emerald-400" />
            <span>
              {isBaselineRecorded
                ? `VAS Baseline: ${baselineScoreVal !== null ? `${baselineScoreVal} pts` : "Done"}`
                : "Record Baseline VAS (Required)"}
            </span>
          </button>

          {/* Printable A4 Forms */}
          <button
            type="button"
            onClick={() => {
              setPrintFormType("opd_panchakarma_chart");
              setIsPrintModalOpen(true);
            }}
            className="px-3 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
          >
            <Printer className="w-4 h-4 text-slate-300" />
            <span>Print Chart & Forms</span>
          </button>

          {/* SOP Assistant */}
          <button
            type="button"
            onClick={() => setIsAssistantOpen(true)}
            className="px-3.5 py-2 bg-emerald-900 hover:bg-emerald-800 border border-emerald-600 text-emerald-200 rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
          >
            <BookOpen className="w-4 h-4 text-emerald-400" />
            <span>KLE SOP Assistant</span>
          </button>

          {/* Sign Consultation */}
          <button
            type="button"
            onClick={handleSignOff}
            className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold shadow-sm flex items-center gap-1.5 transition-all cursor-pointer"
          >
            <Lock className="w-4 h-4" />
            <span>Sign & Seal Consultation</span>
          </button>
        </div>
      </div>

      {/* Safety Warnings Banner (PRD Section 6.1 & 6.2) */}
      {safetyWarnings.length > 0 && (
        <div className="p-4 bg-rose-50 dark:bg-rose-950/40 border-2 border-rose-300 dark:border-rose-800 rounded-2xl text-xs text-rose-900 dark:text-rose-200 space-y-2">
          <div className="font-bold flex items-center gap-2 text-sm text-rose-800 dark:text-rose-300">
            <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0" />
            <span>Clinical Safety Rule Violations Detected ({safetyWarnings.length}):</span>
          </div>
          <ul className="list-disc list-inside space-y-1 pl-1">
            {safetyWarnings.map((w, idx) => (
              <li key={idx} className="font-semibold">
                {w}
              </li>
            ))}
          </ul>
          <div className="pt-2">
            <label className="block text-[11px] font-bold text-rose-800 dark:text-rose-300 mb-1">
              Mandatory Doctor Justification Override (Required to Sign Off):
            </label>
            <input
              type="text"
              placeholder="e.g. Patient tolerates sesame historically; blood pressure monitored in room prior to therapy."
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              className="w-full p-2 rounded-lg border border-rose-300 dark:border-rose-700 bg-white dark:bg-slate-900 text-xs"
            />
          </div>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="flex border-b border-slate-200 dark:border-slate-800">
        <button
          type="button"
          onClick={() => setActiveTab("clinical")}
          className={`px-5 py-3 text-xs font-bold border-b-2 transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === "clinical"
              ? "border-emerald-700 text-emerald-800 dark:text-emerald-400 bg-emerald-50/50 dark:bg-emerald-950/20"
              : "border-transparent text-slate-600 hover:text-slate-900"
          }`}
        >
          <Stethoscope className="w-4 h-4" />
          <span>Clinical Vitals & Prescriptions</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("prakriti")}
          className={`px-5 py-3 text-xs font-bold border-b-2 transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === "prakriti"
              ? "border-emerald-700 text-emerald-800 dark:text-emerald-400 bg-emerald-50/50 dark:bg-emerald-950/20"
              : "border-transparent text-slate-600 hover:text-slate-900"
          }`}
        >
          <Sparkles className="w-4 h-4 text-emerald-600" />
          <span>Prakriti Assessment (Model 1)</span>
        </button>
      </div>

      {/* Tab 1: Clinical Assessment, Vitals & Prescriptions */}
      {activeTab === "clinical" && (
        <div className="space-y-6">
          {/* Vitals Strip (PRD Section 6.1) */}
          <div className="bg-white dark:bg-slate-800 p-4 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-700">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Activity className="w-4 h-4 text-emerald-600" /> Recorded Vital Signs
              </span>
              <span className="text-[11px] text-slate-400">Normal Limits: PRD Section 6.1</span>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3 text-center">
              {/* BP */}
              <div
                className={`p-2.5 rounded-xl border ${
                  vitals.systolic_bp > 140 || vitals.diastolic_bp > 90
                    ? "bg-rose-50 border-rose-300 text-rose-900 font-bold ring-2 ring-rose-400"
                    : "bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700"
                }`}
              >
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Blood Pressure</div>
                <div className="text-sm font-black mt-0.5">
                  {vitals.systolic_bp}/{vitals.diastolic_bp}
                </div>
                <div className="text-[10px] text-slate-500">mmHg</div>
              </div>

              {/* Pulse */}
              <div className="p-2.5 rounded-xl border bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Pulse</div>
                <div className="text-sm font-black mt-0.5">{vitals.pulse_bpm}</div>
                <div className="text-[10px] text-slate-500">bpm</div>
              </div>

              {/* Temperature */}
              <div className="p-2.5 rounded-xl border bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Temperature</div>
                <div className="text-sm font-black mt-0.5">{vitals.temperature_c}°C</div>
                <div className="text-[10px] text-slate-500">Axillary</div>
              </div>

              {/* SpO2 */}
              <div className="p-2.5 rounded-xl border bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">SpO2</div>
                <div className="text-sm font-black mt-0.5">{vitals.spo2_percent}%</div>
                <div className="text-[10px] text-slate-500">Room Air</div>
              </div>

              {/* Weight */}
              <div className="p-2.5 rounded-xl border bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Weight</div>
                <div className="text-sm font-black mt-0.5">{vitals.weight_kg} kg</div>
                <div className="text-[10px] text-slate-500">BMI: {vitals.bmi}</div>
              </div>

              {/* Allergy Status */}
              <div className="p-2.5 rounded-xl border bg-amber-50 border-amber-300 text-amber-900">
                <div className="text-[10px] font-semibold text-amber-800 uppercase">Allergy Status</div>
                <div className="text-xs font-black mt-0.5">{patient.allergyStatus}</div>
                <div className="text-[10px] font-semibold truncate">{patient.allergies.join(", ")}</div>
              </div>

              {/* Pregnancy Status */}
              <div className="p-2.5 rounded-xl border bg-slate-50 dark:bg-slate-900 border-slate-200 dark:border-slate-700">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Pregnancy</div>
                <div className="text-xs font-black mt-0.5 text-emerald-700">{patient.pregnancyStatus}</div>
                <div className="text-[10px] text-slate-500">Not Contraindicated</div>
              </div>
            </div>
          </div>

          {/* Ashtavidha Pariksha Examination Panel */}
          <AyurvedicExamPanel
            answers={examAnswers}
            onAnswerChange={(code, ans) =>
              setExamAnswers((prev) => ({ ...prev, [code]: ans }))
            }
          />

          {/* Diagnosis & Treatment Recommendation */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Diagnosis */}
            <div className="bg-white dark:bg-slate-800 p-5 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-4">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Ayurvedic Diagnoses / Roganidana
              </span>

              <div className="space-y-2">
                {diagnoses.map((d, i) => (
                  <div
                    key={i}
                    className="p-3 bg-slate-50 dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-700 flex items-center justify-between text-xs"
                  >
                    <div>
                      <div className="font-bold text-slate-900 dark:text-white">{d.name}</div>
                      <div className="text-[11px] text-slate-500">Stage: {d.stage} · Primary Diagnosis</div>
                    </div>
                    <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-bold text-[10px]">
                      CONFIRMED
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Panchakarma Procedure Orders */}
            <div className="bg-white dark:bg-slate-800 p-5 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Recommended Panchakarma Therapies
                </span>
                <span className="text-xs text-emerald-600 font-bold">+ Add Procedure</span>
              </div>

              <div className="space-y-2">
                {procedures.map((proc, i) => (
                  <div
                    key={i}
                    className="p-3.5 bg-emerald-50/50 dark:bg-emerald-950/20 rounded-xl border border-emerald-200 dark:border-emerald-800 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between font-bold text-slate-900 dark:text-white">
                      <span>{proc.name}</span>
                      <span className="px-2 py-0.5 rounded bg-emerald-700 text-white text-[10px]">
                        {proc.sittings} Sittings
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-400">
                      Room Type: <span className="font-semibold">{proc.room_type}</span> · {proc.instructions}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Formulations / Prescriptions */}
          <div className="bg-white dark:bg-slate-800 p-5 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Prescribed Ayurvedic Formulations (Aushadha)
              </span>
              <span className="text-xs text-emerald-600 font-bold">+ Add Medicine</span>
            </div>

            <div className="space-y-2">
              {prescriptions.map((rx, idx) => (
                <div
                  key={idx}
                  className="p-3 bg-slate-50 dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 text-xs"
                >
                  <div>
                    <div className="font-bold text-slate-900 dark:text-white">
                      {rx.medicine_name}{" "}
                      <span className="text-[10px] font-mono font-normal text-slate-500">({rx.form})</span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      {rx.dosage} · {rx.timing} · Duration: {rx.duration}
                    </div>
                  </div>
                  <button className="text-rose-500 hover:text-rose-700 p-1">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Prakriti Assessment Tab */}
      {activeTab === "prakriti" && (
        <PrakritiAssessmentTab
          patientUhid={patient.uhid}
          apiBase={apiBase}
          deviceHeaders={deviceHeaders}
          onVerified={(primary, secondary) => {
            showToast(`Prakriti ${primary}${secondary ? `-${secondary}` : ""} recorded!`, "success");
          }}
        />
      )}

      {/* Slide-Out KLE SOP Assistant Drawer (Model 2) */}
      <AssistantDrawer
        isOpen={isAssistantOpen}
        onClose={() => setIsAssistantOpen(false)}
        apiBase={apiBase}
        deviceHeaders={deviceHeaders}
      />

      {/* Baseline Outcome Scale Modal */}
      <BaselineScoreModal
        isOpen={isBaselineModalOpen}
        onClose={() => setIsBaselineModalOpen(false)}
        scaleCode="VAS_PAIN"
        scaleTitle="Visual Analogue Scale (Pain & Function)"
        patientUhid={patient.uhid}
        onSaveScore={handleSaveBaselineScore}
        onSkipScore={handleSkipBaselineScore}
      />

      {/* Printable A4 Forms Modal */}
      <PrintFormsModal
        isOpen={isPrintModalOpen}
        onClose={() => setIsPrintModalOpen(false)}
        formType={printFormType}
        patientUhid={patient.uhid}
        patientName={patient.name}
        onExecutePrint={handleExecutePrint}
      />
    </div>
  );
};
