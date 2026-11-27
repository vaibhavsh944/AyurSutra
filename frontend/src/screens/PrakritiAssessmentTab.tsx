import React, { useState, useEffect } from "react";
import {
  Sparkles,
  CheckCircle2,
  XCircle,
  Edit3,
  AlertCircle,
  AlertTriangle,
  ShieldCheck,
  Loader2,
  Languages,
} from "lucide-react";
import { AdvisoryBadge } from "../ui/components/AdvisoryBadge";

interface PrakritiOption {
  code: string;
  text_en: string;
  text_kn: string;
  text_hi: string;
  text_mr: string;
}

interface PrakritiQuestion {
  id: string;
  category: string;
  text_en: string;
  text_kn: string;
  text_hi: string;
  text_mr: string;
  options: PrakritiOption[];
}

interface PrakritiSuggestion {
  leading_dosha: string;
  vata_prob: number;
  pitta_prob: number;
  kapha_prob: number;
  is_dual_type: boolean;
  secondary_dosha?: string | null;
  top_contributing_questions: string[];
  advisory_flag: boolean;
  is_demo_model: boolean;
}

interface PrakritiAssessmentTabProps {
  patientUhid: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  onVerified?: (primary: string, secondary?: string | null) => void;
}

export const PrakritiAssessmentTab: React.FC<PrakritiAssessmentTabProps> = ({
  patientUhid,
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
  onVerified,
}) => {
  const [questions, setQuestions] = useState<PrakritiQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [language, setLanguage] = useState<"en" | "kn" | "hi" | "mr">("en");
  const [whoAnswered, setWhoAnswered] = useState("PATIENT");
  const [acuteIllness, setAcuteIllness] = useState(false);

  const [loading, setLoading] = useState(false);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [assessmentId, setAssessmentId] = useState<string | null>(null);
  const [suggestion, setSuggestion] = useState<PrakritiSuggestion | null>(null);
  const [verificationStatus, setVerificationStatus] = useState<string>("UNASSESSED");
  const [verifiedPrimary, setVerifiedPrimary] = useState<string | null>(null);
  const [verifiedSecondary, setVerifiedSecondary] = useState<string | null>(null);

  // Edit modal / inputs
  const [isEditing, setIsEditing] = useState(false);
  const [editPrimary, setEditPrimary] = useState("VATA");
  const [editSecondary, setEditSecondary] = useState("");

  // Reject reason chip
  const [isRejecting, setIsRejecting] = useState(false);
  const [rejectionReason, setRejectionReason] = useState("");

  // Phase 5: Doctor-First Mode & Label Source Tracking (WP5.1 / WP5.2)
  const [doctorFirstMode, setDoctorFirstMode] = useState(true);
  const [doctorFirstPrimary, setDoctorFirstPrimary] = useState("VATA");
  const [doctorFirstSecondary, setDoctorFirstSecondary] = useState("");
  const [doctorFirstRecorded, setDoctorFirstRecorded] = useState(false);
  const [showAiSuggestion, setShowAiSuggestion] = useState(false);

  const rejectionChips = [
    "Acute Vikriti masked Deha Prakriti",
    "Physical frame contradicts questionnaire responses",
    "Attendant answered without patient verification",
    "Clinical pulse examination indicates opposing Dosha",
  ];

  // Fetch 15 questions
  useEffect(() => {
    async function fetchQuestions() {
      setLoading(true);
      try {
        const res = await fetch(`${apiBase}/ai/prakriti/questions?language=${language}`, {
          headers: deviceHeaders,
          credentials: "include",
        });
        if (res.ok) {
          const data: PrakritiQuestion[] = await res.json();
          setQuestions(data);
          // Initialize empty answers if not set
          if (Object.keys(answers).length === 0) {
            const initial: Record<string, string> = {};
            data.forEach((q) => {
              initial[q.id] = "V"; // default selection
            });
            setAnswers(initial);
          }
        }
      } catch (err: unknown) {
        setError("Failed to load Prakriti questionnaire.");
      } finally {
        setLoading(false);
      }
    }

    fetchQuestions();
  }, [language, apiBase]);

  const handlePredict = async () => {
    setPredicting(true);
    setError(null);
    try {
      // 1. Post to assessment endpoint to save responses and compute suggestion
      const res = await fetch(`${apiBase}/ai/prakriti/assessments`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({
          patient_uhid: patientUhid,
          answers,
          who_answered: whoAnswered,
          acute_illness: acuteIllness,
          language,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({ detail: "Prediction failed" }));
        throw new Error(errData.detail || `Error: ${res.status}`);
      }

      const data = await res.json();
      setAssessmentId(data.assessment_id);
      setSuggestion(data.ai_suggestion);
      setVerificationStatus("AI_SUGGESTED_UNVERIFIED");
      if (!doctorFirstMode || doctorFirstRecorded) {
        setShowAiSuggestion(true);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Inference failed.";
      setError(msg);
    } finally {
      setPredicting(false);
    }
  };

  const handleRecordDoctorFirst = () => {
    setDoctorFirstRecorded(true);
    setShowAiSuggestion(true);
  };

  const handleVerify = async (action: "ACCEPT" | "EDIT" | "REJECT") => {
    if (!assessmentId) return;

    try {
      const payload: Record<string, unknown> = { action };
      if (doctorFirstRecorded) {
        payload.label_source = "DOCTOR_FIRST";
        payload.doctor_first_value = {
          primary: doctorFirstPrimary,
          secondary: doctorFirstSecondary || null,
        };
      } else if (action === "ACCEPT") {
        payload.label_source = "AI_ASSISTED_ACCEPTED";
      } else if (action === "EDIT") {
        payload.label_source = "AI_ASSISTED_EDITED";
      } else if (action === "REJECT") {
        payload.label_source = "AI_ASSISTED_REJECTED";
      }

      if (action === "EDIT") {
        payload.verified_dosha_primary = editPrimary;
        payload.verified_dosha_secondary = editSecondary || null;
      } else if (action === "REJECT") {
        if (!rejectionReason) {
          setError("Rejection reason chip is required to reject AI suggestion.");
          return;
        }
        payload.rejection_reason_chip = rejectionReason;
      }

      const res = await fetch(`${apiBase}/ai/prakriti/assessments/${assessmentId}/verify`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        throw new Error("Failed to verify Prakriti assessment.");
      }

      const data = await res.json();
      setVerificationStatus(data.status);
      setVerifiedPrimary(data.verified_dosha_primary);
      setVerifiedSecondary(data.verified_dosha_secondary);
      setIsEditing(false);
      setIsRejecting(false);

      if (onVerified && data.verified_dosha_primary) {
        onVerified(data.verified_dosha_primary, data.verified_dosha_secondary);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Verification failed.";
      setError(msg);
    }
  };

  const getQuestionText = (q: PrakritiQuestion) => {
    if (language === "kn") return q.text_kn;
    if (language === "hi") return q.text_hi;
    if (language === "mr") return q.text_mr;
    return q.text_en;
  };

  const getOptionText = (opt: PrakritiOption) => {
    if (language === "kn") return opt.text_kn;
    if (language === "hi") return opt.text_hi;
    if (language === "mr") return opt.text_mr;
    return opt.text_en;
  };

  return (
    <div className="space-y-6">
      {/* Top Banner & Language Selection */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 bg-slate-50 dark:bg-slate-800/60 rounded-2xl border border-slate-200 dark:border-slate-700">
        <div>
          <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-emerald-600" />
            15-Question Ayurvedic Prakriti Deha Pariksha (Model 1)
          </h3>
          <p className="text-xs text-slate-500">
            Answers are zero-identifier allow-listed. Attending physician verification required.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Languages className="w-4 h-4 text-slate-400" />
          <div className="flex gap-1">
            {[
              { code: "en", label: "English" },
              { code: "kn", label: "ಕನ್ನಡ" },
              { code: "hi", label: "हिन्दी" },
              { code: "mr", label: "मराठी" },
            ].map((l) => (
              <button
                key={l.code}
                type="button"
                onClick={() => setLanguage(l.code as any)}
                className={`px-2.5 py-1 rounded-lg text-xs font-bold border transition-all ${
                  language === l.code
                    ? "bg-emerald-700 text-white border-emerald-900 shadow-xs"
                    : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700"
                }`}
              >
                {l.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Respondent, Acute Illness & Doctor-First Mode */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
        <div className="p-3 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 flex items-center justify-between">
          <span className="font-semibold text-slate-700 dark:text-slate-300">Who is answering?</span>
          <div className="flex gap-2">
            {["PATIENT", "ATTENDANT"].map((opt) => (
              <label key={opt} className="flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="who_answered"
                  checked={whoAnswered === opt}
                  onChange={() => setWhoAnswered(opt)}
                  className="text-emerald-600 focus:ring-emerald-500"
                />
                <span className="font-medium text-slate-800 dark:text-slate-200">{opt}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="p-3 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 flex items-center justify-between">
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Acute Illness / Jwara?
          </span>
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={acuteIllness}
              onChange={(e) => setAcuteIllness(e.target.checked)}
              className="rounded text-amber-600 focus:ring-amber-500"
            />
            <span className="font-medium text-slate-800 dark:text-slate-200">
              {acuteIllness ? "Yes (Vikriti Warning)" : "No"}
            </span>
          </label>
        </div>

        <div className="p-3 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 flex items-center justify-between">
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Doctor-First Mode (WP5.1)
          </span>
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={doctorFirstMode}
              onChange={(e) => {
                setDoctorFirstMode(e.target.checked);
                if (!e.target.checked) setShowAiSuggestion(true);
              }}
              className="rounded text-emerald-600 focus:ring-emerald-500"
            />
            <span className={`font-bold ${doctorFirstMode ? "text-emerald-600" : "text-slate-500"}`}>
              {doctorFirstMode ? "ACTIVE" : "OFF"}
            </span>
          </label>
        </div>
      </div>

      {/* Doctor-First Assessment Gate (WP5.1) */}
      {suggestion && doctorFirstMode && !doctorFirstRecorded && (
        <div className="p-4 bg-indigo-50/80 dark:bg-indigo-950/40 rounded-2xl border-2 border-indigo-300 dark:border-indigo-800 space-y-3 animate-in fade-in">
          <div className="flex items-center justify-between">
            <h4 className="font-bold text-xs text-indigo-950 dark:text-indigo-200 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-indigo-600" />
              Doctor-First Clinical Mode Active (PRD Section 6.1)
            </h4>
            <span className="text-[10px] bg-indigo-200 dark:bg-indigo-900 text-indigo-900 dark:text-indigo-200 px-2 py-0.5 rounded font-bold">
              AI Suggestion Masked
            </span>
          </div>
          <p className="text-xs text-indigo-900/80 dark:text-indigo-300">
            To prevent confirmation bias, please record your independent clinical pulse & examination impression before unmasking the AI suggestion.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Clinical Primary Dosha *
              </label>
              <select
                value={doctorFirstPrimary}
                onChange={(e) => setDoctorFirstPrimary(e.target.value)}
                className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
              >
                <option value="VATA">VATA</option>
                <option value="PITTA">PITTA</option>
                <option value="KAPHA">KAPHA</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Clinical Secondary Dosha (Optional)
              </label>
              <select
                value={doctorFirstSecondary}
                onChange={(e) => setDoctorFirstSecondary(e.target.value)}
                className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
              >
                <option value="">None (Pure Single Dosha)</option>
                <option value="VATA">VATA</option>
                <option value="PITTA">PITTA</option>
                <option value="KAPHA">KAPHA</option>
              </select>
            </div>
          </div>
          <div className="pt-2 flex justify-end">
            <button
              type="button"
              onClick={handleRecordDoctorFirst}
              className="px-4 py-2 bg-indigo-700 hover:bg-indigo-800 text-white rounded-xl text-xs font-bold shadow-xs cursor-pointer transition-all"
            >
              Record My Assessment & Reveal AI Suggestion
            </button>
          </div>
        </div>
      )}

      {/* AI Suggestion & Verification Action Panel */}
      {suggestion && showAiSuggestion && (
        <div className="p-5 bg-emerald-50/70 dark:bg-emerald-950/40 rounded-2xl border-2 border-emerald-300 dark:border-emerald-800 space-y-4 animate-in fade-in">
          {suggestion.leading_dosha.includes("Not enough confidence") ? (
            <div className="p-3 bg-amber-50 dark:bg-amber-950/50 border border-amber-300 dark:border-amber-700 rounded-xl text-amber-900 dark:text-amber-200 text-xs flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
              <div>
                <span className="font-bold">Low Confidence (Threshold 55%): </span>
                <span>The neural network cannot reliably classify this questionnaire. Clinical assessment required without AI steering.</span>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <AdvisoryBadge modelName="Prakriti ANN v0.1" />
                <span className="text-xs font-mono font-bold text-emerald-900 dark:text-emerald-300">
                  AI Suggestion: {suggestion.leading_dosha}
                </span>
                {suggestion.is_dual_type && (
                  <span className="px-2 py-0.5 bg-amber-200 text-amber-900 rounded text-[10px] font-bold">
                    DUAL-TYPE MARGIN ≤ 10%
                  </span>
                )}
              </div>

              <div className="text-xs font-bold text-slate-600 dark:text-slate-400">
                Status:{" "}
                <span
                  className={`px-2 py-0.5 rounded ${
                    verificationStatus === "DOCTOR_VERIFIED"
                      ? "bg-emerald-700 text-white"
                      : verificationStatus === "DOCTOR_REJECTED"
                      ? "bg-rose-700 text-white"
                      : "bg-amber-100 text-amber-900"
                  }`}
                >
                  {verificationStatus}
                </span>
              </div>
            </div>
          )}

          {/* Probability Bars */}
          <div className="space-y-2">
            <div className="grid grid-cols-3 gap-3 text-xs">
              <div>
                <div className="flex justify-between font-bold text-slate-700 dark:text-slate-300">
                  <span>Vata</span>
                  <span>{Math.round(suggestion.vata_prob * 100)}%</span>
                </div>
                <div className="w-full bg-slate-200 dark:bg-slate-700 rounded-full h-2 mt-1">
                  <div
                    className="bg-blue-600 h-2 rounded-full"
                    style={{ width: `${suggestion.vata_prob * 100}%` }}
                  />
                </div>
              </div>
              <div>
                <div className="flex justify-between font-bold text-slate-700 dark:text-slate-300">
                  <span>Pitta</span>
                  <span>{Math.round(suggestion.pitta_prob * 100)}%</span>
                </div>
                <div className="w-full bg-slate-200 dark:bg-slate-700 rounded-full h-2 mt-1">
                  <div
                    className="bg-rose-600 h-2 rounded-full"
                    style={{ width: `${suggestion.pitta_prob * 100}%` }}
                  />
                </div>
              </div>
              <div>
                <div className="flex justify-between font-bold text-slate-700 dark:text-slate-300">
                  <span>Kapha</span>
                  <span>{Math.round(suggestion.kapha_prob * 100)}%</span>
                </div>
                <div className="w-full bg-slate-200 dark:bg-slate-700 rounded-full h-2 mt-1">
                  <div
                    className="bg-emerald-600 h-2 rounded-full"
                    style={{ width: `${suggestion.kapha_prob * 100}%` }}
                  />
                </div>
              </div>
            </div>

            {suggestion.top_contributing_questions && (
              <div className="text-[11px] text-slate-600 dark:text-slate-400 flex items-center gap-2 pt-1">
                <span className="font-semibold">Top Contributing Features:</span>
                <div className="flex gap-1.5">
                  {suggestion.top_contributing_questions.map((qid) => (
                    <span
                      key={qid}
                      className="px-2 py-0.5 rounded bg-white dark:bg-slate-800 border text-slate-800 dark:text-slate-200 font-mono"
                    >
                      {qid}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Verification Buttons */}
          {verificationStatus === "AI_SUGGESTED_UNVERIFIED" && !isEditing && !isRejecting && (
            <div className="pt-2 border-t border-emerald-200 dark:border-emerald-800 flex flex-wrap gap-2 justify-end">
              <button
                type="button"
                onClick={() => handleVerify("ACCEPT")}
                className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
              >
                <CheckCircle2 className="w-4 h-4" />
                <span>Accept Suggestion as Verified</span>
              </button>
              <button
                type="button"
                onClick={() => setIsEditing(true)}
                className="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-black rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
              >
                <Edit3 className="w-4 h-4" />
                <span>Edit Dosha</span>
              </button>
              <button
                type="button"
                onClick={() => setIsRejecting(true)}
                className="px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all cursor-pointer"
              >
                <XCircle className="w-4 h-4" />
                <span>Reject</span>
              </button>
            </div>
          )}

          {/* Edit Form */}
          {isEditing && (
            <div className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-amber-300 space-y-3">
              <h4 className="font-bold text-xs text-slate-900 dark:text-white">
                Doctor Manual Dosha Override
              </h4>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Primary Dosha *
                  </label>
                  <select
                    value={editPrimary}
                    onChange={(e) => setEditPrimary(e.target.value)}
                    className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  >
                    <option value="VATA">VATA</option>
                    <option value="PITTA">PITTA</option>
                    <option value="KAPHA">KAPHA</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Secondary Dosha (Optional)
                  </label>
                  <select
                    value={editSecondary}
                    onChange={(e) => setEditSecondary(e.target.value)}
                    className="w-full p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  >
                    <option value="">None (Single Dosha)</option>
                    <option value="VATA">VATA</option>
                    <option value="PITTA">PITTA</option>
                    <option value="KAPHA">KAPHA</option>
                  </select>
                </div>
              </div>
              <div className="flex gap-2 justify-end">
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className="px-3 py-1.5 border rounded-lg text-xs"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => handleVerify("EDIT")}
                  className="px-3 py-1.5 bg-amber-600 text-black font-bold rounded-lg text-xs"
                >
                  Save Override
                </button>
              </div>
            </div>
          )}

          {/* Reject Form */}
          {isRejecting && (
            <div className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-rose-300 space-y-3">
              <h4 className="font-bold text-xs text-rose-900 dark:text-rose-300">
                Reject AI Suggestion - Mandatory Clinical Reason Chip
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {rejectionChips.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => setRejectionReason(chip)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                      rejectionReason === chip
                        ? "bg-rose-700 text-white border-rose-900 shadow-xs"
                        : "bg-slate-100 text-slate-700 border-slate-300 hover:bg-slate-200"
                    }`}
                  >
                    {chip}
                  </button>
                ))}
              </div>
              <div className="flex gap-2 justify-end pt-2">
                <button
                  type="button"
                  onClick={() => setIsRejecting(false)}
                  className="px-3 py-1.5 border rounded-lg text-xs"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => handleVerify("REJECT")}
                  className="px-3 py-1.5 bg-rose-700 text-white font-bold rounded-lg text-xs"
                >
                  Confirm Rejection
                </button>
              </div>
            </div>
          )}

          {verificationStatus === "DOCTOR_VERIFIED" && (
            <div className="p-3 bg-emerald-100 dark:bg-emerald-900/40 rounded-xl text-xs text-emerald-900 dark:text-emerald-200 font-bold flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-700" />
              <span>
                Verified Clinical Prakriti: {verifiedPrimary}
                {verifiedSecondary ? `-${verifiedSecondary}` : ""} (Recorded in Patient Medical Record)
              </span>
            </div>
          )}
        </div>
      )}

      {/* 15 Questions List */}
      <div className="space-y-4">
        {loading && (
          <div className="p-8 text-center text-slate-500 space-y-2">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600" />
            <p className="text-xs">Loading Prakriti questionnaire...</p>
          </div>
        )}

        {questions.map((q, idx) => (
          <div
            key={q.id}
            className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-3"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 font-bold text-xs text-slate-900 dark:text-white">
                <span className="w-6 h-6 rounded-full bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-300 flex items-center justify-center font-mono">
                  {idx + 1}
                </span>
                <span>{getQuestionText(q)}</span>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300">
                {q.category}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 pt-1">
              {q.options.map((opt) => {
                const isSelected = answers[q.id] === opt.code;
                return (
                  <button
                    key={opt.code}
                    type="button"
                    onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: opt.code }))}
                    className={`p-3 rounded-xl border text-left text-xs transition-all flex items-start gap-2.5 cursor-pointer ${
                      isSelected
                        ? "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-500 ring-2 ring-emerald-500/20 text-slate-900 dark:text-white font-semibold"
                        : "bg-slate-50/50 dark:bg-slate-800/40 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-slate-300"
                    }`}
                  >
                    <span
                      className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5 ${
                        isSelected
                          ? "bg-emerald-700 text-white"
                          : "bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-400"
                      }`}
                    >
                      {opt.code}
                    </span>
                    <span className="leading-snug">{getOptionText(opt)}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Submission CTA */}
      <div className="p-4 bg-slate-50 dark:bg-slate-800/60 rounded-2xl border border-slate-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 sticky bottom-4 shadow-lg backdrop-blur-md">
        <div className="text-xs text-slate-600 dark:text-slate-400">
          Completed {Object.keys(answers).length} of {questions.length} questions
        </div>

        <button
          type="button"
          onClick={handlePredict}
          disabled={predicting}
          className="px-6 py-3 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold shadow-md flex items-center gap-2 transition-all cursor-pointer"
        >
          {predicting ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Sparkles className="w-4 h-4" />
          )}
          <span>Run Neural Inference (Model 1)</span>
        </button>
      </div>

      {error && (
        <div className="p-3 bg-rose-50 border border-rose-300 text-rose-800 text-xs rounded-xl flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
};
