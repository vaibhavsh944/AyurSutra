import React, { useState } from "react";
import { ShieldCheck, Check, AlertTriangle, ArrowLeft, ArrowRight, UserCheck } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { FamilyMember } from "../services/api";

interface ConsentScreenProps {
  currentLang: string;
  audioMode: boolean;
  memberData: Partial<FamilyMember>;
  onBack: () => void;
  onConsentSigned: (consentSnapshot: any) => void;
}

export const ConsentScreen: React.FC<ConsentScreenProps> = ({
  currentLang,
  audioMode,
  memberData,
  onBack,
  onConsentSigned,
}) => {
  // PRD AUD-11: 4 separate un-ticked choices
  const [treatmentConsent, setTreatmentConsent] = useState(false);
  const [dataConsent, setDataConsent] = useState(false);
  const [smsConsent, setSmsConsent] = useState(false);
  const [researchConsent, setResearchConsent] = useState(false);

  // Minor Guardian flow (if patient age < 18)
  const isMinor = (memberData.age || 0) < 18;
  const [guardianName, setGuardianName] = useState(memberData.attendant_name || "");
  const [guardianRelation, setGuardianRelation] = useState(memberData.attendant_relation || "parent");
  const [guardianConfirmed, setGuardianConfirmed] = useState(false);

  const [error, setError] = useState<string | null>(null);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const audioPrompt = t(
    "audio.consent_screen",
    "Review the privacy terms and select your choices. Mandatory choices are required for treatment."
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    // Rule 1: Mandatory choices must be selected
    if (!treatmentConsent) {
      setError(
        t(
          "validation.treatment_consent_required",
          "Clinical treatment consent is mandatory to receive medical consultations and therapies."
        )
      );
      return;
    }

    if (!dataConsent) {
      setError(
        t(
          "validation.data_consent_required",
          "Health data processing consent is mandatory to create and maintain medical records under the DPDP Act."
        )
      );
      return;
    }

    // Rule 2: Minor guardian confirmation
    if (isMinor) {
      if (!guardianName.trim()) {
        setError(t("validation.guardian_name_required", "Guardian name is required for patients under 18."));
        return;
      }
      if (!guardianConfirmed) {
        setError(t("validation.guardian_confirm_required", "The parent or legal guardian must confirm this declaration."));
        return;
      }
    }

    const consentSnapshot = {
      consent_version: "DPDP_V2_2026",
      language: currentLang,
      timestamp: new Date().toISOString(),
      treatment_consent: treatmentConsent,
      data_processing_consent: dataConsent,
      communication_consent: smsConsent,
      research_ai_consent: researchConsent,
      is_minor: isMinor,
      guardian: isMinor
        ? {
            name: guardianName.trim(),
            relationship: guardianRelation,
            confirmed: guardianConfirmed,
          }
        : null,
    };

    onConsentSigned(consentSnapshot);
  };

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-6">
      {/* Audio Guidance Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border">
        <div className="flex items-center gap-3 mb-6">
          <button
            type="button"
            onClick={onBack}
            className="p-2 rounded-xl text-ayur-muted hover:text-ayur-dark hover:bg-ayur-raised transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div>
            <h2 className="text-xl font-bold text-ayur-dark flex items-center gap-2">
              <ShieldCheck className="w-6 h-6 text-ayur-primary" />
              <span>{t("consent.title", "Privacy Notice & Consent")}</span>
            </h2>
            <p className="text-xs text-ayur-muted">
              {t("consent.subtitle", "Digital Personal Data Protection Act (DPDP) 2023 Compliance")}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2 text-xs text-red-700">
            <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Itemised Choice 1: General Treatment (Mandatory) */}
          <div
            onClick={() => setTreatmentConsent(!treatmentConsent)}
            className={`p-4 rounded-2xl border cursor-pointer transition-all ${
              treatmentConsent
                ? "bg-emerald-50/40 border-emerald-500/50 shadow-xs"
                : "bg-white border-ayur-border hover:border-ayur-primary/50"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div
                  className={`w-5 h-5 rounded-md border flex items-center justify-center mt-0.5 transition-all ${
                    treatmentConsent
                      ? "bg-emerald-600 border-emerald-600 text-white"
                      : "border-ayur-border bg-white"
                  }`}
                >
                  {treatmentConsent && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ayur-dark">
                      1. General Clinical Treatment
                    </span>
                    <span className="text-[10px] font-bold text-red-600 bg-red-50 px-1.5 py-0.2 rounded">
                      Mandatory
                    </span>
                  </div>
                  <p className="text-xs text-ayur-muted mt-1 leading-relaxed">
                    {t(
                      "consent.treatment_body",
                      "I consent to clinical examination, diagnostic procedures, and prescribed Ayurvedic treatments."
                    )}
                  </p>
                </div>
              </div>
              <AudioPlayButton
                textToSpeak={t(
                  "consent.treatment_audio",
                  "I consent to Ayurvedic medical examination and prescribed therapies."
                )}
                lang={currentLang}
                compact
              />
            </div>
          </div>

          {/* Itemised Choice 2: Health Data Processing (Mandatory) */}
          <div
            onClick={() => setDataConsent(!dataConsent)}
            className={`p-4 rounded-2xl border cursor-pointer transition-all ${
              dataConsent
                ? "bg-emerald-50/40 border-emerald-500/50 shadow-xs"
                : "bg-white border-ayur-border hover:border-ayur-primary/50"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div
                  className={`w-5 h-5 rounded-md border flex items-center justify-center mt-0.5 transition-all ${
                    dataConsent
                      ? "bg-emerald-600 border-emerald-600 text-white"
                      : "border-ayur-border bg-white"
                  }`}
                >
                  {dataConsent && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ayur-dark">
                      2. Health Data Processing
                    </span>
                    <span className="text-[10px] font-bold text-red-600 bg-red-50 px-1.5 py-0.2 rounded">
                      Mandatory
                    </span>
                  </div>
                  <p className="text-xs text-ayur-muted mt-1 leading-relaxed">
                    {t(
                      "consent.data_body",
                      "I consent to secure processing and storage of my clinical and health records under the DPDP Act."
                    )}
                  </p>
                </div>
              </div>
              <AudioPlayButton
                textToSpeak={t(
                  "consent.data_audio",
                  "I consent to secure storage of my medical records under the law."
                )}
                lang={currentLang}
                compact
              />
            </div>
          </div>

          {/* Itemised Choice 3: SMS & WhatsApp Reminders (Optional) */}
          <div
            onClick={() => setSmsConsent(!smsConsent)}
            className={`p-4 rounded-2xl border cursor-pointer transition-all ${
              smsConsent
                ? "bg-blue-50/40 border-blue-500/50 shadow-xs"
                : "bg-white border-ayur-border hover:border-ayur-primary/50"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div
                  className={`w-5 h-5 rounded-md border flex items-center justify-center mt-0.5 transition-all ${
                    smsConsent
                      ? "bg-blue-600 border-blue-600 text-white"
                      : "border-ayur-border bg-white"
                  }`}
                >
                  {smsConsent && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ayur-dark">
                      3. Visit Notifications & Reminders
                    </span>
                    <span className="text-[10px] font-semibold text-ayur-muted bg-ayur-raised px-1.5 py-0.2 rounded">
                      Optional
                    </span>
                  </div>
                  <p className="text-xs text-ayur-muted mt-1 leading-relaxed">
                    {t(
                      "consent.sms_body",
                      "I consent to receive visit notifications and schedule reminders via SMS or WhatsApp."
                    )}
                  </p>
                </div>
              </div>
              <AudioPlayButton
                textToSpeak={t(
                  "consent.sms_audio",
                  "Send visit reminders via text message. Saying no does not affect care."
                )}
                lang={currentLang}
                compact
              />
            </div>
          </div>

          {/* Itemised Choice 4: Anonymised Research & AI (Optional) */}
          <div
            onClick={() => setResearchConsent(!researchConsent)}
            className={`p-4 rounded-2xl border cursor-pointer transition-all ${
              researchConsent
                ? "bg-blue-50/40 border-blue-500/50 shadow-xs"
                : "bg-white border-ayur-border hover:border-ayur-primary/50"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div
                  className={`w-5 h-5 rounded-md border flex items-center justify-center mt-0.5 transition-all ${
                    researchConsent
                      ? "bg-blue-600 border-blue-600 text-white"
                      : "border-ayur-border bg-white"
                  }`}
                >
                  {researchConsent && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-ayur-dark">
                      4. Research & Clinical Improvement
                    </span>
                    <span className="text-[10px] font-semibold text-ayur-muted bg-ayur-raised px-1.5 py-0.2 rounded">
                      Optional
                    </span>
                  </div>
                  <p className="text-xs text-ayur-muted mt-1 leading-relaxed">
                    {t(
                      "consent.research_body",
                      "I consent to the use of anonymised, de-identified clinical data for research and quality improvement. Saying No does not affect your care."
                    )}
                  </p>
                </div>
              </div>
              <AudioPlayButton
                textToSpeak={t(
                  "consent.research_audio",
                  "Use de-identified data for research. Saying no does not affect your care."
                )}
                lang={currentLang}
                compact
              />
            </div>
          </div>

          {/* Minor Guardian Flow (if age < 18) */}
          {isMinor && (
            <div className="p-4 bg-amber-50/70 border border-amber-300 rounded-2xl space-y-3">
              <div className="flex items-center gap-2">
                <UserCheck className="w-5 h-5 text-amber-700" />
                <span className="text-xs font-bold text-amber-900 uppercase tracking-wider">
                  Parent / Legal Guardian Declaration (Minor Patient under 18)
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[11px] font-medium text-amber-900 mb-0.5">
                    Guardian Full Name *
                  </label>
                  <input
                    type="text"
                    value={guardianName}
                    onChange={(e) => setGuardianName(e.target.value)}
                    placeholder="Parent or Guardian Name"
                    className="w-full px-3 py-1.5 bg-white border border-amber-200 rounded-lg text-xs font-medium text-ayur-dark outline-none focus:border-amber-500"
                    required
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-amber-900 mb-0.5">
                    Relationship to Minor *
                  </label>
                  <select
                    value={guardianRelation}
                    onChange={(e) => setGuardianRelation(e.target.value)}
                    className="w-full px-3 py-1.5 bg-white border border-amber-200 rounded-lg text-xs font-medium text-ayur-dark outline-none focus:border-amber-500"
                  >
                    <option value="mother">Mother</option>
                    <option value="father">Father</option>
                    <option value="legal_guardian">Legal Guardian</option>
                  </select>
                </div>
              </div>

              <div
                onClick={() => setGuardianConfirmed(!guardianConfirmed)}
                className="flex items-start gap-2.5 cursor-pointer pt-1"
              >
                <div
                  className={`w-4 h-4 rounded border flex items-center justify-center mt-0.5 transition-all ${
                    guardianConfirmed
                      ? "bg-amber-600 border-amber-600 text-white"
                      : "border-amber-300 bg-white"
                  }`}
                >
                  {guardianConfirmed && <Check className="w-3 h-3 stroke-[3]" />}
                </div>
                <span className="text-xs font-medium text-amber-900 leading-snug">
                  I confirm that I am the parent or legal guardian of this minor, and I authorize treatment on their behalf.
                </span>
              </div>
            </div>
          )}

          {/* Form Actions */}
          <div className="pt-2 flex gap-3">
            <button
              type="button"
              onClick={onBack}
              className="flex-1 py-3 px-4 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs sm:text-sm hover:bg-ayur-secondary/20 transition-all"
            >
              {t("common.back", "Back")}
            </button>
            <button
              type="submit"
              className="flex-2 py-3 px-5 bg-ayur-primary text-white rounded-xl font-bold text-xs sm:text-sm hover:bg-ayur-dark active:scale-[0.99] shadow-sm transition-all flex items-center justify-center gap-2"
            >
              <span>{t("common.agree_and_continue", "Confirm Consent & Book Visit")}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
