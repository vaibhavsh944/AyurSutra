import React, { useState } from "react";
import { Loader2, Languages } from "lucide-react";
import { SUPPORTED_LANGUAGES } from "../i18n/translations";

interface SignInScreenProps {
  onSignIn: (staffId: string, pin: string) => Promise<void>;
  isLoading: boolean;
  errorMessage: string | null;
  selectedLang: string;
  onLanguageChange: (lang: string) => void;
  hospitalName?: string;
}

export const SignInScreen: React.FC<SignInScreenProps> = ({
  onSignIn,
  isLoading,
  errorMessage,
  selectedLang,
  onLanguageChange,
  hospitalName = "AyurSutra",
}) => {
  const [staffId, setStaffId] = useState("");
  const [pin, setPin] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!staffId.trim() || !pin.trim()) return;
    await onSignIn(staffId.trim(), pin.trim());
  };

  return (
    <div className="min-h-screen w-full flex items-center justify-center p-4 bg-[var(--color-page)] text-[var(--color-text)]">
      <div className="w-full max-w-sm rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-8 shadow-xl space-y-6">
        {/* Hospital Branding */}
        <div className="text-center space-y-2">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-center text-2xl shadow-inner">
            🌿
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--color-text)]">
              {hospitalName}
            </h1>
            <p className="text-xs text-[var(--color-muted)] mt-0.5">
              Clinical Management System
            </p>
          </div>
        </div>

        {/* Sign-in Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label
              htmlFor="staffId"
              className="block text-xs font-semibold text-[var(--color-text)]"
            >
              Staff ID
            </label>
            <input
              id="staffId"
              type="text"
              required
              autoFocus
              autoComplete="username"
              value={staffId}
              onChange={(e) => setStaffId(e.target.value)}
              placeholder="e.g. doctor_01"
              className="w-full px-3.5 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-sm text-[var(--color-text)] placeholder-[var(--color-muted)]/60 focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
            />
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="staffPin"
              className="block text-xs font-semibold text-[var(--color-text)]"
            >
              PIN or password
            </label>
            <input
              id="staffPin"
              type="password"
              required
              autoComplete="current-password"
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              placeholder="••••••••"
              className="w-full px-3.5 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-sm text-[var(--color-text)] placeholder-[var(--color-muted)]/60 focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
            />
          </div>

          {/* Language Selector */}
          <div className="space-y-1.5">
            <label
              htmlFor="signInLang"
              className="block text-xs font-semibold text-[var(--color-text)]"
            >
              Language
            </label>
            <div className="relative">
              <select
                id="signInLang"
                value={selectedLang}
                onChange={(e) => onLanguageChange(e.target.value)}
                className="w-full appearance-none px-3.5 py-2.5 pl-9 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-sm text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)] cursor-pointer"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code} className="bg-[var(--color-card)] text-[var(--color-text)]">
                    {l.nativeName} ({l.name})
                  </option>
                ))}
              </select>
              <Languages className="w-4 h-4 text-[var(--color-muted)] absolute left-3 top-3 pointer-events-none" />
            </div>
          </div>

          {/* Error Message */}
          {errorMessage && (
            <div
              role="alert"
              className="p-3 rounded-xl bg-[var(--color-danger)]/15 border border-[var(--color-danger)]/30 text-[var(--color-danger)] text-xs text-center font-medium leading-relaxed"
            >
              {errorMessage}
            </div>
          )}

          {/* Submit Button */}
          <button
            type="submit"
            disabled={isLoading || !staffId.trim() || !pin.trim()}
            className="w-full py-3 rounded-xl font-bold text-sm bg-[var(--color-action)] text-[var(--color-action-text)] hover:brightness-95 disabled:opacity-50 transition-all shadow-sm cursor-pointer flex items-center justify-center gap-2 mt-2"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Signing in...</span>
              </>
            ) : (
              <span>Sign in</span>
            )}
          </button>
        </form>
      </div>
    </div>
  );
};
