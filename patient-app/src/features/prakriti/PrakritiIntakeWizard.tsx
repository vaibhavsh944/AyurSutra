import React, { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, ClipboardCheck, Loader2, ShieldCheck } from "lucide-react";
import { patientApi, PrakritiQuestionItem } from "../../services/api";

interface PrakritiIntakeWizardProps {
  currentLang: string;
  preregId?: string | null;
  patientName?: string;
  onBack: () => void;
  onCompleted: () => void;
}

const LABELS: Record<string, Record<string, string>> = {
  en: {
    title: "Pre-Visit Ayurvedic Wellness Questionnaire",
    subtitle: "21 quick observations to help your consulting doctor prepare",
    privacy: "No diagnoses or dosha scores are shown here. Your answers go privately to the consulting physician.",
    whoLabel: "Who is completing this form?",
    patientOpt: "Patient (Myself)",
    attendantOpt: "Family / Attendant",
    acuteLabel: "Do you currently have an acute fever, injury, or sudden illness today?",
    dontKnow: "Not Sure / Skip",
    prev: "Previous",
    next: "Next",
    submit: "Submit Wellness Profile",
    saving: "Saving Responses...",
    doneTitle: "Wellness Profile Shared",
    doneBody: "Thank you. Your 21-point wellness questionnaire has been safely shared with the consulting Ayurvedic physician.",
    backHome: "Return to Family Hub",
  },
  hi: {
    title: "परामर्श-पूर्व आयुर्वेदिक स्वास्थ्य प्रश्नावली",
    subtitle: "आपके वैद्य की सहायता के लिए 21 सरल प्रश्न",
    privacy: "यहाँ कोई निदान या दोष परिणाम नहीं दिखाया जाता। आपके उत्तर सीधे चिकित्सक को भेजे जाते हैं।",
    whoLabel: "यह फॉर्म कौन भर रहा है?",
    patientOpt: "स्वयं रोगी",
    attendantOpt: "परिजन / सहायक",
    acuteLabel: "क्या आपको आज तेज बुखार, चोट या कोई अचानक बीमारी है?",
    dontKnow: "पता नहीं / छोड़ें",
    prev: "पिछला",
    next: "अगला",
    submit: "प्रश्नावली जमा करें",
    saving: "सहेजा जा रहा है...",
    doneTitle: "स्वास्थ्य विवरण साझा किया गया",
    doneBody: "धन्यवाद। आपकी 21 बिंदुओं वाली प्रश्नावली आयुर्वेदिक चिकित्सक के साथ सुरक्षित रूप से साझा की गई है।",
    backHome: "मुख्य पृष्ठ पर लौटें",
  },
  kn: {
    title: "ಭೇಟಿ-ಪೂರ್ವ ಆಯುರ್ವೇದ ಆರೋಗ್ಯ ಪ್ರಶ್ನಾವಳಿ",
    subtitle: "ವೈದ್ಯರಿಗೆ ನೆರವಾಗಲು 21 ಸರಳ ಪ್ರಶ್ನೆಗಳು",
    privacy: "ಇಲ್ಲಿ ಯಾವುದೇ ರೋಗನಿರ್ಣಯ ತೋರಿಸಲಾಗುವುದಿಲ್ಲ. ನಿಮ್ಮ ಉತ್ತರಗಳನ್ನು ನೇರವಾಗಿ ವೈದ್ಯರಿಗೆ ಕಳುಹಿಸಲಾಗುತ್ತದೆ.",
    whoLabel: "ಈ ಫಾರ್ಮ್ ಅನ್ನು ಯಾರು ಭರ್ತಿ ಮಾಡುತ್ತಿದ್ದಾರೆ?",
    patientOpt: "ರೋಗಿ (ನಾನೇ)",
    attendantOpt: "ಕುಟುಂಬದವರು / ಸಹಾಯಕರು",
    acuteLabel: "ನಿಮಗೆ ಇಂದು ತೀವ್ರ ಜ್ವರ, ಗಾಯ ಅಥವಾ ಹಠಾತ್ ಅನಾರೋಗ್ಯವಿದೆಯೇ?",
    dontKnow: "ಖಚಿತವಿಲ್ಲ / ಬಿಡಿ",
    prev: "ಹಿಂದಿನ",
    next: "ಮುಂದಿನ",
    submit: "ಉತ್ತರಗಳನ್ನು ಸಲ್ಲಿಸಿ",
    saving: "ಉಳಿಸಲಾಗುತ್ತಿದೆ...",
    doneTitle: "ಆರೋಗ್ಯ ಮಾಹಿತಿ ಹಂಚಲಾಗಿದೆ",
    doneBody: "ಧನ್ಯವಾದಗಳು. ನಿಮ್ಮ 21 ಪ್ರಶ್ನೆಗಳ ಉತ್ತರಗಳನ್ನು ವೈದ್ಯರಿಗೆ ಸುರಕ್ಷಿತವಾಗಿ ಕಳುಹಿಸಲಾಗಿದೆ.",
    backHome: "ಕುಟುಂಬದ ಮುಖಪುಟಕ್ಕೆ ಹಿಂತಿರುಗಿ",
  },
  mr: {
    title: "तपासणीपूर्व आयुर्वेदिक आरोग्य प्रश्नावली",
    subtitle: "वैद्यांच्या मदतीसाठी २१ सोपे प्रश्न",
    privacy: "येथे कोणतेही निदान दाखवले जात नाही. तुमची उत्तरे थेट वैद्यांना पाठवली जातात.",
    whoLabel: "हा फॉर्म कोण भरत आहे?",
    patientOpt: "रुग्ण (मी स्वतः)",
    attendantOpt: "नातेवाईक / मदतनीस",
    acuteLabel: "तुम्हाला आज तीव्र ताप, जखम किंवा अचानक आजार आहे का?",
    dontKnow: "माहित नाही / वगळा",
    prev: "मागील",
    next: "पुढील",
    submit: "प्रश्नावली सबमिट करा",
    saving: "जतन करत आहे...",
    doneTitle: "आरोग्य माहिती वैद्यांपर्यंत पोहोचली",
    doneBody: "धन्यवाद. तुमची २१ प्रश्नांची माहिती आयुर्वेदिक वैद्यांकडे सुरक्षितपणे पाठवली आहे.",
    backHome: "कुटुंब पृष्ठावर परत जा",
  },
};

export const PrakritiIntakeWizard: React.FC<PrakritiIntakeWizardProps> = ({
  currentLang,
  preregId,
  patientName,
  onBack,
  onCompleted,
}) => {
  const L = LABELS[currentLang] || LABELS.en;
  const [questions, setQuestions] = useState<PrakritiQuestionItem[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [whoAnswered, setWhoAnswered] = useState<"PATIENT" | "ATTENDANT">("PATIENT");
  const [acuteIllness, setAcuteIllness] = useState(false);
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      patientApi.getPrakritiQuestions(currentLang),
      preregId ? patientApi.getPrakritiIntakeStatus(preregId).catch(() => null) : Promise.resolve(null),
    ])
      .then(([qRes, stRes]) => {
        if (!active) return;
        setQuestions(qRes.questions || []);
        if (stRes?.answers) {
          setAnswers(stRes.answers);
        }
      })
      .catch((err: any) => {
        if (active) setError(err?.message || "Could not load wellness questionnaire");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [currentLang, preregId]);

  const qText = (q: PrakritiQuestionItem) =>
    currentLang === "kn" ? q.text_kn : currentLang === "hi" ? q.text_hi : currentLang === "mr" ? q.text_mr : q.text_en;

  const optText = (o: PrakritiQuestionItem["options"][number]) =>
    currentLang === "kn" ? o.text_kn : currentLang === "hi" ? o.text_hi : currentLang === "mr" ? o.text_mr : o.text_en;

  const handleSelectOption = (qid: string, code: string) => {
    setAnswers((prev) => ({ ...prev, [qid]: code }));
    if (step < questions.length - 1) {
      setTimeout(() => setStep((s) => Math.min(questions.length - 1, s + 1)), 140);
    }
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    setError("");
    try {
      const normalized: Record<string, string> = {};
      for (const q of questions) {
        normalized[q.id] = answers[q.id] || "UNKNOWN";
      }
      await patientApi.submitPrakritiIntake({
        prereg_id: preregId || null,
        answers: normalized,
        who_answered: whoAnswered,
        acute_illness: acuteIllness,
        language: currentLang,
      });
      setSubmitted(true);
    } catch (err: any) {
      setError(err?.message || "Failed to save wellness questionnaire");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-xl mx-auto p-6 flex items-center justify-center py-16 gap-2 text-ayur-muted text-sm">
        <Loader2 className="w-5 h-5 animate-spin text-ayur-primary" />
        <span>Loading 21 wellness questions...</span>
      </div>
    );
  }

  if (submitted) {
    return (
      <div className="max-w-lg mx-auto p-6">
        <div className="bg-white rounded-3xl p-8 border border-ayur-border text-center space-y-4 shadow-sm">
          <div className="w-14 h-14 bg-emerald-50 text-emerald-600 rounded-2xl flex items-center justify-center mx-auto">
            <CheckCircle2 className="w-8 h-8" />
          </div>
          <h2 className="text-xl font-black text-ayur-dark">{L.doneTitle}</h2>
          <p className="text-sm text-ayur-muted leading-relaxed">{L.doneBody}</p>
          <button
            type="button"
            onClick={onCompleted}
            className="w-full py-3 px-4 bg-ayur-primary text-white rounded-xl font-bold text-sm hover:bg-ayur-dark transition-all"
          >
            {L.backHome}
          </button>
        </div>
      </div>
    );
  }

  const currentQ = questions[step];
  const answeredCount = questions.filter((q) => answers[q.id] && answers[q.id] !== "UNKNOWN").length;
  const pct = questions.length > 0 ? Math.round(((step + 1) / questions.length) * 100) : 0;

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-4">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-ayur-muted hover:text-ayur-dark"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back</span>
        </button>
        <span className="text-xs font-semibold text-ayur-primary bg-ayur-raised px-2.5 py-1 rounded-lg">
          {answeredCount} / {questions.length} answered
        </span>
      </div>

      <div className="bg-white rounded-3xl p-5 sm:p-6 border border-ayur-border space-y-4 shadow-sm">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-2xl bg-ayur-primary/10 text-ayur-primary flex items-center justify-center flex-shrink-0">
            <ClipboardCheck className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base sm:text-lg font-extrabold text-ayur-dark">
              {L.title} {patientName ? `· ${patientName}` : ""}
            </h2>
            <p className="text-xs text-ayur-muted mt-0.5">{L.subtitle}</p>
          </div>
        </div>

        <div className="p-2.5 bg-blue-50/70 border border-blue-200 rounded-xl flex items-start gap-2 text-[11px] text-blue-900">
          <ShieldCheck className="w-4 h-4 text-blue-600 flex-shrink-0 mt-0.5" />
          <span>{L.privacy}</span>
        </div>

        {step === 0 && (
          <div className="p-3 bg-ayur-raised/50 rounded-2xl border border-ayur-border space-y-2.5 text-xs">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <span className="font-semibold text-ayur-dark">{L.whoLabel}</span>
              <div className="flex gap-1.5">
                {(["PATIENT", "ATTENDANT"] as const).map((role) => (
                  <button
                    key={role}
                    type="button"
                    onClick={() => setWhoAnswered(role)}
                    className={`px-2.5 py-1 rounded-lg font-semibold border transition-all ${
                      whoAnswered === role
                        ? "bg-ayur-primary text-white border-ayur-primary"
                        : "bg-white text-ayur-dark border-ayur-border"
                    }`}
                  >
                    {role === "PATIENT" ? L.patientOpt : L.attendantOpt}
                  </button>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2 text-ayur-dark cursor-pointer">
              <input
                type="checkbox"
                checked={acuteIllness}
                onChange={(e) => setAcuteIllness(e.target.checked)}
                className="rounded border-ayur-border text-ayur-primary"
              />
              <span>{L.acuteLabel}</span>
            </label>
          </div>
        )}

        {/* Progress Bar */}
        <div className="space-y-1">
          <div className="flex justify-between text-[11px] text-ayur-muted font-medium">
            <span>
              Question {step + 1} of {questions.length} · {currentQ?.category}
            </span>
            <span>{pct}%</span>
          </div>
          <div className="w-full h-2 bg-ayur-raised rounded-full overflow-hidden">
            <div className="h-full bg-ayur-primary transition-all duration-300" style={{ width: `${pct}%` }} />
          </div>
        </div>

        {currentQ && (
          <div className="space-y-3 pt-1">
            <h3 className="text-sm sm:text-base font-bold text-ayur-dark leading-snug">{qText(currentQ)}</h3>
            <div className="space-y-2">
              {currentQ.options.map((opt, idx) => {
                const selected = answers[currentQ.id] === opt.code;
                return (
                  <button
                    key={opt.code}
                    type="button"
                    onClick={() => handleSelectOption(currentQ.id, opt.code)}
                    className={`w-full text-left p-3.5 rounded-2xl border text-xs sm:text-sm transition-all flex items-start gap-2.5 ${
                      selected
                        ? "border-ayur-primary bg-emerald-50/70 text-ayur-dark font-semibold shadow-sm"
                        : "border-ayur-border bg-white hover:border-ayur-primary/60 text-ayur-dark"
                    }`}
                  >
                    <span
                      className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 ${
                        selected ? "bg-ayur-primary text-white" : "bg-ayur-raised text-ayur-muted"
                      }`}
                    >
                      {String.fromCharCode(65 + idx)}
                    </span>
                    <span className="leading-relaxed">{optText(opt)}</span>
                  </button>
                );
              })}

              <button
                type="button"
                onClick={() => handleSelectOption(currentQ.id, "UNKNOWN")}
                className={`w-full text-left p-2.5 rounded-xl border text-xs transition-all ${
                  answers[currentQ.id] === "UNKNOWN"
                    ? "border-amber-400 bg-amber-50 text-amber-900 font-semibold"
                    : "border-dashed border-ayur-border text-ayur-muted hover:text-ayur-dark"
                }`}
              >
                {L.dontKnow}
              </button>
            </div>
          </div>
        )}

        {error && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-2.5">{error}</div>}

        {step === questions.length - 1 && answeredCount < 15 && (
          <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
            You have answered {answeredCount} of {questions.length} questions. Answering at least 15 gives your doctor a more helpful wellness profile; otherwise the physician will assess directly during consultation.
          </div>
        )}

        {/* Navigation Footer */}
        <div className="flex items-center justify-between gap-2 pt-2">
          <button
            type="button"
            disabled={step === 0}
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            className="px-4 py-2.5 rounded-xl border border-ayur-border text-xs font-semibold text-ayur-dark disabled:opacity-40 hover:bg-ayur-raised flex items-center gap-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{L.prev}</span>
          </button>

          {step < questions.length - 1 ? (
            <button
              type="button"
              onClick={() => setStep((s) => Math.min(questions.length - 1, s + 1))}
              className="px-4 py-2.5 rounded-xl bg-ayur-primary text-white text-xs font-bold hover:bg-ayur-dark flex items-center gap-1"
            >
              <span>{L.next}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button
              type="button"
              disabled={submitting}
              onClick={handleSubmit}
              className="px-5 py-2.5 rounded-xl bg-emerald-700 text-white text-xs font-bold hover:bg-emerald-800 disabled:opacity-60 flex items-center gap-1.5 shadow-sm"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
              <span>{submitting ? L.saving : L.submit}</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
