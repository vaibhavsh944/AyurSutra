import React from "react";
import { CheckCircle, ShieldCheck, Printer, RotateCcw, Activity, ClipboardCheck } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { ZeroPiiQrCode } from "../components/ZeroPiiQrCode";
import { PreregistrationResponse } from "../services/api";

interface DigitalPassScreenProps {
  currentLang: string;
  audioMode: boolean;
  passData: PreregistrationResponse;
  onGoHome: () => void;
  onViewQueue: () => void;
  onStartWellnessIntake?: () => void;
  isKioskMode?: boolean;
}

export const DigitalPassScreen: React.FC<DigitalPassScreenProps> = ({
  currentLang,
  audioMode,
  passData,
  onGoHome,
  onViewQueue,
  onStartWellnessIntake,
  isKioskMode = false,
}) => {
  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const audioPrompt = t(
    "audio.pass_ready",
    "Your check-in pass is ready. Please present this reference code or QR at the reception desk."
  );

  const handlePrint = () => {
    window.print();
  };

  return (
    <div className="max-w-md mx-auto p-4 sm:p-6 space-y-6">
      {/* Audio Guidance Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3 print:hidden">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border text-center space-y-5">
        <div className="inline-flex p-3 bg-emerald-50 text-emerald-600 rounded-2xl mx-auto mb-1">
          <CheckCircle className="w-8 h-8" />
        </div>

        <div>
          <h2 className="text-xl sm:text-2xl font-black text-ayur-dark">
            {t("pass.title", "Hospital Check-In Pass")}
          </h2>
          <p className="text-xs text-ayur-muted mt-1">
            {t("pass.instruction", "Present this digital pass at the Reception desk upon arrival")}
          </p>
        </div>

        {/* Zero-PII QR Code & 6-character Booking Reference */}
        <div className="py-2">
          <ZeroPiiQrCode payload={passData.qr_payload} size={210} />
        </div>

        {/* Visit Metadata */}
        <div className="bg-ayur-raised/40 rounded-2xl p-4 border border-ayur-border text-left space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-ayur-muted">Department:</span>
            <span className="font-bold text-ayur-dark">{passData.department_name || "General Medicine"}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-ayur-muted">Appointment Date:</span>
            <span className="font-bold text-ayur-dark">{passData.requested_date}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-ayur-muted">Pass Status:</span>
            <span className="font-semibold text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded text-[11px]">
              SUBMITTED · READY FOR CHECK-IN
            </span>
          </div>
        </div>

        {/* Reception Action Notice */}
        <div className="p-3 bg-blue-50/60 border border-blue-200/80 rounded-xl text-left flex items-start gap-2.5 text-[11px] text-blue-900 leading-relaxed">
          <ShieldCheck className="w-4 h-4 text-blue-600 flex-shrink-0 mt-0.5" />
          <span>
            <strong>Zero-PII Privacy Guarantee:</strong> This pass code contains no medical or contact data. Reception scans this pass to link your record and mint your consultation queue token.
          </span>
        </div>

        {/* Action Buttons */}
        <div className="space-y-2 pt-2 print:hidden">
          {onStartWellnessIntake && (
            <button
              type="button"
              onClick={onStartWellnessIntake}
              className="w-full py-3 px-4 bg-emerald-700 text-white rounded-xl font-bold text-xs sm:text-sm hover:bg-emerald-800 active:scale-[0.99] shadow-sm transition-all flex items-center justify-center gap-2"
            >
              <ClipboardCheck className="w-4 h-4" />
              <span>{t("pass.wellness_intake", "Complete Pre-Visit Wellness Questionnaire (21 Qs)")}</span>
            </button>
          )}

          <button
            type="button"
            onClick={onViewQueue}
            className="w-full py-3.5 px-4 bg-ayur-primary text-white rounded-xl font-bold text-sm hover:bg-ayur-dark active:scale-[0.99] shadow-sm transition-all flex items-center justify-center gap-2"
          >
            <Activity className="w-4 h-4" />
            <span>{t("pass.view_queue", "View Live Waiting Room Queue")}</span>
          </button>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={handlePrint}
              className="flex-1 py-2.5 px-3 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs hover:bg-ayur-secondary/20 transition-all flex items-center justify-center gap-1.5"
            >
              <Printer className="w-4 h-4" />
              <span>{t("pass.print", "Print Pass")}</span>
            </button>

            <button
              type="button"
              onClick={onGoHome}
              className="flex-1 py-2.5 px-3 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs hover:bg-ayur-secondary/20 transition-all flex items-center justify-center gap-1.5"
            >
              <RotateCcw className="w-4 h-4" />
              <span>{isKioskMode ? "Finish Session" : "Family Home"}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
