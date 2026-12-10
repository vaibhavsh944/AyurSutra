import React, { useState } from "react";
import { Smartphone, KeyRound, Shield, CheckCircle2, AlertCircle } from "lucide-react";
import { validatePhone } from "@ayursutra/shared-validation";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { patientApi } from "../services/api";
import {
  isFirebasePhoneAuthConfigured,
  sendFirebasePhoneOtp,
  confirmFirebasePhoneOtp,
} from "../services/firebaseAuth";

interface AuthScreenProps {
  currentLang: string;
  audioMode: boolean;
  onSuccess: (familyAccountId: string, members: any[]) => void;
  isKioskMode?: boolean;
}

export const AuthScreen: React.FC<AuthScreenProps> = ({
  currentLang,
  audioMode,
  onSuccess,
  isKioskMode = false,
}) => {
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demoOtpHint, setDemoOtpHint] = useState<string | null>(null);
  const [usingFirebaseOtp, setUsingFirebaseOtp] = useState(false);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const audioPrompt =
    step === "phone"
      ? t("audio.enter_phone", "Please enter your ten digit mobile phone number.")
      : t("audio.enter_otp", "Enter the six digit verification code sent to your phone.");

  const isCampusLan =
    isKioskMode ||
    (typeof window !== "undefined" &&
      (window.location.hostname === "localhost" ||
        window.location.hostname === "127.0.0.1" ||
        window.location.hostname.startsWith("192.168.") ||
        window.location.hostname.startsWith("10.")));

  const requestLanOtp = async () => {
    const res = await patientApi.requestOtp(phone);
    setUsingFirebaseOtp(false);
    setStep("otp");
    if (res.otp_demo) {
      setDemoOtpHint(res.otp_demo);
      setOtp(res.otp_demo); // Pre-fill in development/LAN mode
    }
  };

  const handleRequestOtp = async (e: React.FormEvent, forceFirebase = false) => {
    e.preventDefault();
    setError(null);
    if (!validatePhone(phone)) {
      setError(t("validation.invalid_phone", "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9."));
      return;
    }

    setLoading(true);
    try {
      // On Campus LAN / localhost, use offline-first hospital OTP directly so Google reCAPTCHA never blocks walk-in/LAN users
      if (!forceFirebase && (isCampusLan || !isFirebasePhoneAuthConfigured())) {
        await requestLanOtp();
      } else if (isFirebasePhoneAuthConfigured()) {
        try {
          await sendFirebasePhoneOtp(phone, "recaptcha-container");
          setUsingFirebaseOtp(true);
          setDemoOtpHint(null);
          setOtp("");
          setStep("otp");
        } catch (fbErr: any) {
          const code = fbErr?.code || fbErr?.message || "";
          if (
            String(code).includes("auth/billing-not-enabled") ||
            String(code).includes("auth/network-request-failed")
          ) {
            await requestLanOtp();
          } else {
            throw fbErr;
          }
        }
      } else {
        await requestLanOtp();
      }
    } catch (err: any) {
      setError(err.message || "Failed to send OTP. Please check connection.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!otp || otp.trim().length !== 6) {
      setError(t("validation.invalid_otp", "Please enter the 6-digit code."));
      return;
    }

    setLoading(true);
    try {
      const res = usingFirebaseOtp
        ? await patientApi.verifyFirebaseToken(phone, await confirmFirebasePhoneOtp(otp.trim()))
        : await patientApi.verifyOtp(phone, otp.trim());
      onSuccess(res.family_account_id, res.members || []);
    } catch (err: any) {
      setError(err.message || "Invalid OTP code. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  // Instant Kiosk Quick Check-In (uses kiosk guest session)
  const handleKioskQuickStart = async () => {
    setLoading(true);
    try {
      const kioskPhone = "9876543210";
      const res = await patientApi.requestOtp(kioskPhone);
      const verifyRes = await patientApi.verifyOtp(kioskPhone, res.otp_demo || "123456");
      onSuccess(verifyRes.family_account_id, verifyRes.members || []);
    } catch (err: any) {
      setError(err.message || "Lobby quick start failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-4 sm:p-6">
      {/* Audio Guidance Bar */}
      <div className="mb-6 bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border">
        {step === "phone" ? (
          <form onSubmit={handleRequestOtp} className="space-y-5">
            <div className="text-center space-y-1">
              <div className="w-14 h-14 bg-ayur-primary/10 rounded-2xl flex items-center justify-center mx-auto text-ayur-primary mb-3">
                <Smartphone className="w-7 h-7" />
              </div>
              <h2 className="text-xl font-bold text-ayur-dark">
                {t("auth.welcome", "Patient Check-In & Pre-Booking")}
              </h2>
              <p className="text-xs sm:text-sm text-ayur-muted">
                {t("auth.enter_mobile", "Enter your phone number to access your family's passes")}
              </p>
            </div>

            {error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2 text-xs text-red-700">
                <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <div>
              <label htmlFor="mobile-input" className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider">
                {t("form.mobile_phone", "Mobile Number")} *
              </label>
              <div className="relative">
                <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-semibold text-ayur-muted">
                  +91
                </span>
                <input
                  id="mobile-input"
                  type="tel"
                  maxLength={10}
                  inputMode="numeric"
                  placeholder="9876543210"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value.replace(/\D/g, ""))}
                  className="w-full pl-14 pr-4 py-3 bg-ayur-raised/40 border border-ayur-border rounded-xl text-base font-semibold text-ayur-dark focus:bg-white focus:border-ayur-primary focus:ring-2 focus:ring-ayur-primary/20 outline-none transition-all"
                  autoFocus
                />
              </div>
              <p className="mt-1 text-[11px] text-ayur-muted">
                {t("auth.otp_disclaimer", "We will send a 6-digit verification code")}
              </p>
            </div>

            <button
              type="submit"
              disabled={loading || phone.length < 10}
              className="w-full py-3.5 px-4 bg-ayur-primary text-white rounded-xl font-bold text-sm hover:bg-ayur-dark active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed shadow-sm transition-all"
            >
              {loading ? t("common.sending", "Sending Code...") : t("auth.send_otp", "Send Verification Code")}
            </button>

            {isCampusLan && isFirebasePhoneAuthConfigured() && (
              <button
                type="button"
                disabled={loading || phone.length < 10}
                onClick={(e) => handleRequestOtp(e as any, true)}
                className="w-full py-2 px-3 text-xs font-medium text-ayur-muted hover:text-ayur-primary transition-colors disabled:opacity-40"
              >
                {t("auth.use_sms_otp", "Or verify via external SMS (Firebase)")}
              </button>
            )}

            {isKioskMode && (
              <div className="pt-3 border-t border-ayur-border">
                <button
                  type="button"
                  onClick={handleKioskQuickStart}
                  className="w-full py-2.5 px-4 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs hover:bg-ayur-secondary/30 transition-all flex items-center justify-center gap-2"
                >
                  <Shield className="w-4 h-4 text-ayur-primary" />
                  <span>{t("kiosk.quick_touch", "Lobby Quick Start (Guest Check-In)")}</span>
                </button>
              </div>
            )}
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} className="space-y-5">
            <div className="text-center space-y-1">
              <div className="w-14 h-14 bg-emerald-50 rounded-2xl flex items-center justify-center mx-auto text-emerald-600 mb-3">
                <KeyRound className="w-7 h-7" />
              </div>
              <h2 className="text-xl font-bold text-ayur-dark">
                {t("auth.enter_code", "Enter Verification Code")}
              </h2>
              <p className="text-xs sm:text-sm text-ayur-muted">
                {t("auth.code_sent_to", "Sent to")} +91 {phone}
              </p>
            </div>

            {demoOtpHint && (
              <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-xl text-center text-xs text-amber-800 font-medium">
                Hospital LAN OTP: <span className="font-mono font-bold">{demoOtpHint}</span>
              </div>
            )}

            {error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2 text-xs text-red-700">
                <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <div>
              <label htmlFor="otp-input" className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider text-center">
                {t("auth.six_digit_code", "6-Digit Code")}
              </label>
              <input
                id="otp-input"
                type="text"
                maxLength={6}
                inputMode="numeric"
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
                placeholder="123456"
                className="w-full py-3 text-center tracking-[0.5em] font-mono text-2xl font-bold bg-ayur-raised/40 border border-ayur-border rounded-xl text-ayur-dark focus:bg-white focus:border-ayur-primary focus:ring-2 focus:ring-ayur-primary/20 outline-none transition-all"
                autoFocus
              />
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setStep("phone")}
                className="flex-1 py-3 px-3 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs hover:bg-ayur-secondary/20 transition-all"
              >
                {t("common.back", "Change Number")}
              </button>
              <button
                type="submit"
                disabled={loading || otp.length !== 6}
                className="flex-2 py-3 px-5 bg-ayur-primary text-white rounded-xl font-bold text-xs sm:text-sm hover:bg-ayur-dark active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed shadow-sm transition-all"
              >
                {loading ? t("common.verifying", "Verifying...") : t("auth.verify_and_continue", "Verify & Continue")}
              </button>
            </div>
          </form>
        )}
      </div>

      {/* DPDP Privacy Guarantee Banner */}
      <div id="recaptcha-container" />
      <div className="mt-6 flex items-center justify-center gap-2 text-xs text-ayur-muted text-center">
        <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
        <span>Protected under DPDP Act 2023 · Zero Aadhaar · Zero Caste · Zero Religion</span>
      </div>
    </div>
  );
};
