import React, { useState } from "react";
import {
  FileText,
  AlertCircle,
  ChevronDown,
  ChevronUp,
} from "lucide-react";

export interface ExamField {
  code: string;
  type: string;
  labels: Record<string, string>;
  required?: boolean;
  skippable?: boolean;
  options?: Array<{ code: string; labels: Record<string, string> }>;
}

export interface FormAnswerState {
  field_code: string;
  value_code?: string;
  value_text?: string;
  is_skipped?: boolean;
  skip_reason?: string;
}

interface AyurvedicExamPanelProps {
  language?: string; // 'en' | 'kn' | 'hi' | 'mr'
  answers: Record<string, FormAnswerState>;
  onAnswerChange: (fieldCode: string, answer: FormAnswerState) => void;
  formTitle?: string;
  version?: number;
}

const DEFAULT_ASHTAVIDHA_FIELDS: ExamField[] = [
  {
    code: "nadi",
    type: "single_choice",
    labels: {
      en: "Pulse Examination (Nadi Pariksha)",
      kn: "ನಾಡಿ ಪರೀಕ್ಷೆ",
      hi: "नाड़ी परीक्षा",
      mr: "नाडी परीक्षा",
    },
    required: true,
    options: [
      { code: "vata", labels: { en: "Vata (Serpentine / Sarpa)", kn: "ವಾತ (ಸರ್ಪ ಗತಿ)", hi: "वात (सर्प गति)", mr: "वात (सर्प गती)" } },
      { code: "pitta", labels: { en: "Pitta (Frog-like / Manduka)", kn: "ಪಿತ್ತ (ಮಂಡೂಕ ಗತಿ)", hi: "पित्त (मंडूक गति)", mr: "पित्त (मंडूक गती)" } },
      { code: "kapha", labels: { en: "Kapha (Swan-like / Hamsa)", kn: "ಕಫ (ಹಂಸ ಗತಿ)", hi: "कफ (हंस गति)", mr: "कफ (हंस गती)" } },
      { code: "dvandva", labels: { en: "Dual Dosha (Dvandvaja)", kn: "ದ್ವಂದ್ವಜ", hi: "द्वन्द्वज", mr: "द्वंद्वज" } },
      { code: "sannipata", labels: { en: "Sannipata (Tri-dosha / Kasta)", kn: "ಸನ್ನಿಪಾತ", hi: "सन्निपात", mr: "सन्निपात" } },
    ],
  },
  {
    code: "mutra",
    type: "single_choice",
    labels: {
      en: "Urine Examination (Mutra Pariksha)",
      kn: "ಮೂತ್ರ ಪರೀಕ್ಷೆ",
      hi: "मूत्र परीक्षा",
      mr: "मूत्र परीक्षा",
    },
    required: false,
    skippable: true,
    options: [
      { code: "shveta", labels: { en: "Pale / Clear (Kapha)", kn: "ಶ್ವೇತ (ಸ್ವಚ್ಛ)", hi: "श्वेत", mr: "पांढरे" } },
      { code: "pita", labels: { en: "Yellowish / High Specific Gravity (Pitta)", kn: "ಪೀತ (ಹಳದಿ)", hi: "पीत (पीला)", mr: "पिवळसर" } },
      { code: "rakta", labels: { en: "Reddish / Hematuria (Raktapitta)", kn: "ರಕ್ತ ವರ್ಣ", hi: "रक्त वर्ण", mr: "लालसर" } },
    ],
  },
  {
    code: "mala",
    type: "single_choice",
    labels: {
      en: "Stool Examination (Mala Pariksha)",
      kn: "ಮಲ ಪರೀಕ್ಷೆ",
      hi: "मल परीक्षा",
      mr: "मल परीक्षा",
    },
    required: false,
    skippable: true,
    options: [
      { code: "saama", labels: { en: "Saama (Sinks, mucous, foul odour)", kn: "ಸಾಮ ಮಲ", hi: "साम मल", mr: "साम मल" } },
      { code: "niraama", labels: { en: "Niraama (Floats, formed, non-sticky)", kn: "ನಿರಾಮ ಮಲ", hi: "निराम मल", mr: "निराम मल" } },
      { code: "baddha", labels: { en: "Baddha (Hard, constipated, Vata)", kn: "ಬದ್ಧ ಮಲ", hi: "बद्ध मल", mr: "बद्ध मल" } },
      { code: "drava", labels: { en: "Drava (Watery, loose, Pitta)", kn: "ದ್ರವ ಮಲ", hi: "द्रव मल", mr: "द्रव मल" } },
    ],
  },
  {
    code: "jihwa",
    type: "single_choice",
    labels: {
      en: "Tongue Examination (Jihwa Pariksha)",
      kn: "ಜಿಹ್ವಾ ಪರೀಕ್ಷೆ",
      hi: "जिह्वा परीक्षा",
      mr: "जिह्वा परीक्षा",
    },
    required: true,
    skippable: true,
    options: [
      { code: "saama", labels: { en: "Coated (Saama / Ama present)", kn: "ಸಾಮ (ಲೇಪಿತ)", hi: "साम (लेपित)", mr: "साम (थर असलेला)" } },
      { code: "niraama", labels: { en: "Clean / Pink (Niraama / Clear)", kn: "ನಿರಾಮ (ಸ್ವಚ್ಛ)", hi: "निराम (स्वच्छ)", mr: "निराम (स्वच्छ)" } },
      { code: "ruksha", labels: { en: "Dry / Fissured (Vata)", kn: "ರೂಕ್ಷ / ಬಿರುಕು", hi: "रूक्ष", mr: "कोरडी / भेगा" } },
      { code: "rakta", labels: { en: "Red / Inflamed papillae (Pitta)", kn: "ರಕ್ತ ವರ್ಣ", hi: "रक्त वर्ण", mr: "लालसर" } },
    ],
  },
  {
    code: "sparsha",
    type: "single_choice",
    labels: {
      en: "Skin & Touch (Sparsha Pariksha)",
      kn: "ಸ್ಪರ್ಶ ಪರೀಕ್ಷೆ",
      hi: "स्पर्श परीक्षा",
      mr: "स्पर्श परीक्षा",
    },
    required: false,
    skippable: true,
    options: [
      { code: "sheeta", labels: { en: "Cold / Clammy (Vata/Kapha)", kn: "ಶೀತ", hi: "शीत", mr: "थंड" } },
      { code: "ushna", labels: { en: "Warm / Febrile (Pitta)", kn: "ಉಷ್ಣ", hi: "उष्ण", mr: "उष्ण" } },
      { code: "snigdha", labels: { en: "Oily / Smooth (Kapha)", kn: "ಸ್ನಿಗ್ಧ", hi: "स्निग्ध", mr: "स्निग्ध" } },
      { code: "ruksha", labels: { en: "Dry / Rough (Vata)", kn: "ರೂಕ್ಷ", hi: "रूक्ष", mr: "कोरडी" } },
    ],
  },
  {
    code: "drik",
    type: "single_choice",
    labels: {
      en: "Eyes & Sclera (Drik Pariksha)",
      kn: "ದೃಕ್ ಪರೀಕ್ಷೆ",
      hi: "दृक परीक्षा",
      mr: "दृक परीक्षा",
    },
    required: false,
    skippable: true,
    options: [
      { code: "prakrita", labels: { en: "Normal / Clear Sclera", kn: "ಪ್ರಾಕೃತ", hi: "प्राकृत", mr: "सामान्य" } },
      { code: "pita", labels: { en: "Icteric / Yellowish (Pitta)", kn: "ಪೀತ ವರ್ಣ", hi: "पीत वर्ण", mr: "पिवळसर" } },
      { code: "ruksha", labels: { en: "Dry / Sunken (Vata)", kn: "ರೂಕ್ಷ", hi: "रूक्ष", mr: "कोरडे" } },
      { code: "pandu", labels: { en: "Pale / Conjunctival Pallor", kn: "ಪಾಂಡು", hi: "पांडु", mr: "फिकट" } },
    ],
  },
  {
    code: "akriti",
    type: "single_choice",
    labels: {
      en: "General Constitution & Build (Akriti)",
      kn: "ಆಕೃತಿ ಪರೀಕ್ಷೆ",
      hi: "आकृति परीक्षा",
      mr: "आकृती परीक्षा",
    },
    required: true,
    options: [
      { code: "krisha", labels: { en: "Lean / Ectomorphic (Vata)", kn: "ಕೃಶ", hi: "कृश (पतला)", mr: "कृश" } },
      { code: "madhyama", labels: { en: "Medium / Mesomorphic (Pitta)", kn: "ಮಧ್ಯಮ", hi: "मध्यम", mr: "मध्यम" } },
      { code: "sthoola", labels: { en: "Heavy / Endomorphic (Kapha)", kn: "ಸ್ಥೂಲ", hi: "स्थूल (मोटा)", mr: "स्थूल" } },
    ],
  },
];

export const AyurvedicExamPanel: React.FC<AyurvedicExamPanelProps> = ({
  language = "en",
  answers,
  onAnswerChange,
  formTitle = "Ashtavidha Pariksha (Eight-Fold Clinical Examination)",
  version = 1,
}) => {
  const [isExpanded, setIsExpanded] = useState(true);
  const [activeSkipDialogField, setActiveSkipDialogField] = useState<string | null>(null);
  const [skipReasonText, setSkipReasonText] = useState("");

  const getLabel = (labels: Record<string, string>) => {
    return labels[language] || labels["en"] || Object.values(labels)[0] || "";
  };

  const handleSelectOption = (fieldCode: string, optionCode: string) => {
    onAnswerChange(fieldCode, {
      field_code: fieldCode,
      value_code: optionCode,
      is_skipped: false,
      skip_reason: undefined,
    });
  };

  const handleOpenSkip = (fieldCode: string) => {
    setActiveSkipDialogField(fieldCode);
    setSkipReasonText("");
  };

  const handleConfirmSkip = () => {
    if (!activeSkipDialogField) return;
    if (!skipReasonText.trim()) return;

    onAnswerChange(activeSkipDialogField, {
      field_code: activeSkipDialogField,
      is_skipped: true,
      skip_reason: skipReasonText.trim(),
    });
    setActiveSkipDialogField(null);
    setSkipReasonText("");
  };

  const handleClearSkip = (fieldCode: string) => {
    onAnswerChange(fieldCode, {
      field_code: fieldCode,
      is_skipped: false,
      skip_reason: undefined,
    });
  };

  return (
    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden shadow-xs">
      {/* Header */}
      <div
        onClick={() => setIsExpanded(!isExpanded)}
        className="px-5 py-3.5 bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between cursor-pointer select-none"
      >
        <div className="flex items-center gap-2.5">
          <FileText className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">{formTitle}</h3>
          <span className="text-[10px] font-mono bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-300 px-2 py-0.5 rounded border border-emerald-300 dark:border-emerald-800">
            v{version} (APPROVED)
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">
            {DEFAULT_ASHTAVIDHA_FIELDS.filter((f) => answers[f.code]?.value_code || answers[f.code]?.is_skipped).length} /{" "}
            {DEFAULT_ASHTAVIDHA_FIELDS.length} filled
          </span>
          {isExpanded ? <ChevronUp className="w-4 h-4 text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-400" />}
        </div>
      </div>

      {/* Body */}
      {isExpanded && (
        <div className="p-5 space-y-4">
          <p className="text-xs text-slate-500 dark:text-slate-400 italic">
            Mandatory fields marked with <span className="text-red-500 font-bold">*</span> block consultation Sign.
            Skippable fields require clinical reason (PRD Section 4).
          </p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {DEFAULT_ASHTAVIDHA_FIELDS.map((field) => {
              const currentAns = answers[field.code];
              const isFilled = Boolean(currentAns?.value_code);
              const isSkipped = Boolean(currentAns?.is_skipped);

              return (
                <div
                  key={field.code}
                  className={`p-3.5 rounded-lg border transition-all ${
                    isSkipped
                      ? "bg-amber-50/50 dark:bg-amber-950/20 border-amber-300 dark:border-amber-800"
                      : isFilled
                      ? "bg-emerald-50/40 dark:bg-emerald-950/20 border-emerald-300 dark:border-emerald-800"
                      : field.required
                      ? "bg-slate-50 dark:bg-slate-800/40 border-slate-200 dark:border-slate-700"
                      : "bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <label className="text-xs font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1">
                      {getLabel(field.labels)}
                      {field.required && <span className="text-red-500 font-bold">*</span>}
                    </label>

                    {field.skippable && (
                      <div>
                        {isSkipped ? (
                          <button
                            type="button"
                            onClick={() => handleClearSkip(field.code)}
                            className="text-[10px] text-amber-700 dark:text-amber-400 underline font-semibold cursor-pointer"
                          >
                            Unskip
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleOpenSkip(field.code)}
                            className="text-[10px] text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded cursor-pointer border border-slate-200 dark:border-slate-700"
                          >
                            Skip with reason
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {isSkipped ? (
                    <div className="text-xs text-amber-800 dark:text-amber-300 bg-amber-100/70 dark:bg-amber-900/30 p-2 rounded border border-amber-200 dark:border-amber-800">
                      <span className="font-bold">Skipped:</span> {currentAns?.skip_reason}
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {field.options?.map((opt) => {
                        const isSelected = currentAns?.value_code === opt.code;
                        return (
                          <button
                            key={opt.code}
                            type="button"
                            onClick={() => handleSelectOption(field.code, opt.code)}
                            className={`px-2.5 py-1 text-xs rounded-md font-medium transition-colors cursor-pointer border ${
                              isSelected
                                ? "bg-emerald-700 text-white border-emerald-800 shadow-xs"
                                : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:border-emerald-500"
                            }`}
                          >
                            {getLabel(opt.labels)}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Skip Reason Modal Dialog */}
      {activeSkipDialogField && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
            <div className="flex items-center gap-2 text-amber-600">
              <AlertCircle className="w-5 h-5" />
              <h4 className="font-bold text-sm text-slate-900 dark:text-white">
                Reason Required to Skip Field
              </h4>
            </div>

            <p className="text-xs text-slate-600 dark:text-slate-400">
              Clinical guidelines require an explicit reason when skipping examination fields (e.g. bandage in place, patient refusal, emergency).
            </p>

            <textarea
              value={skipReasonText}
              onChange={(e) => setSkipReasonText(e.target.value)}
              placeholder="e.g. Patient has plaster cast covering wrist; pulse taken on alternate vessel."
              rows={3}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 focus:outline-hidden focus:ring-1 focus:ring-emerald-500"
            />

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setActiveSkipDialogField(null)}
                className="px-3 py-1.5 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!skipReasonText.trim()}
                onClick={handleConfirmSkip}
                className="px-3 py-1.5 text-xs font-bold bg-amber-600 text-white rounded-lg hover:bg-amber-700 disabled:opacity-50 cursor-pointer"
              >
                Confirm Skip
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
