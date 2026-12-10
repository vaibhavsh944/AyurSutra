import React, { useState, useEffect } from "react";
import { Activity, Clock, RefreshCw, ArrowLeft, AlertCircle, Building, Users } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { patientApi, DashboardData } from "../services/api";

interface LiveTokenScreenProps {
  currentLang: string;
  audioMode: boolean;
  onBack: () => void;
}

export const LiveTokenScreen: React.FC<LiveTokenScreenProps> = ({
  currentLang,
  audioMode,
  onBack,
}) => {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [isUpdating, setIsUpdating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const loadData = async (silent = false) => {
    if (!silent) setLoading(true);
    setIsUpdating(true);
    try {
      const res = await patientApi.getDashboard();
      setData(res);
      setError(null);
    } catch (err: any) {
      setError(err.message || "Unable to fetch live token queue status.");
    } finally {
      setLoading(false);
      setIsUpdating(false);
    }
  };

  useEffect(() => {
    loadData();
    // Poll every 5 seconds for live status
    const interval = setInterval(() => {
      loadData(true);
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  const SYMBOL_ICONS: Record<string, string> = {
    Lotus: "🪷",
    Sun: "☀️",
    Leaf: "🌿",
    Moon: "🌙",
    Star: "⭐",
    Tree: "🌳",
    Flower: "🌺",
    Shell: "🐚",
  };

  const token = data?.active_token;
  const resolvedSymbol = token?.symbol ? (SYMBOL_ICONS[token.symbol] || token.symbol) : "🌿";

  const audioPrompt = token
    ? `Your token is ${token.token_number}. Counter is now serving ${token.now_serving}. ${token.patients_ahead} patients ahead.`
    : "No active queue token found. Check in at Reception to receive your token.";

  return (
    <div className="max-w-md mx-auto p-4 sm:p-6 space-y-6">
      {/* Audio Guidance Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border space-y-6">
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={onBack}
            className="p-2 rounded-xl text-ayur-muted hover:text-ayur-dark hover:bg-ayur-raised transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div className="text-center">
            <h2 className="text-lg font-bold text-ayur-dark">
              {t("queue.title", "Live OPD Queue")}
            </h2>
            <div className="flex items-center justify-center gap-1.5 text-[11px] text-ayur-muted mt-0.5">
              <span className={`w-2 h-2 rounded-full ${isUpdating ? "bg-amber-400 animate-ping" : "bg-emerald-500 animate-pulse"}`}></span>
              <span>{isUpdating ? "Updating..." : "Live Connection"}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => loadData(false)}
            className="p-2 rounded-xl text-ayur-muted hover:text-ayur-primary hover:bg-ayur-raised transition-colors"
            title="Refresh Queue"
          >
            <RefreshCw className={`w-4 h-4 ${isUpdating ? "animate-spin" : ""}`} />
          </button>
        </div>

        {loading && !data ? (
          <div className="py-12 text-center text-xs text-ayur-muted">
            <Activity className="w-8 h-8 text-ayur-primary animate-pulse mx-auto mb-2" />
            <span>Connecting to hospital waiting room display...</span>
          </div>
        ) : error ? (
          <div className="p-4 bg-red-50 border border-red-200 rounded-2xl text-center space-y-2">
            <AlertCircle className="w-6 h-6 text-red-600 mx-auto" />
            <p className="text-xs text-red-700 font-medium">{error}</p>
            <button
              onClick={() => loadData(false)}
              className="text-xs text-ayur-primary font-bold underline"
            >
              Retry Connection
            </button>
          </div>
        ) : !token ? (
          <div className="py-8 text-center space-y-3">
            <div className="w-14 h-14 bg-ayur-raised rounded-2xl flex items-center justify-center mx-auto text-ayur-muted">
              <Users className="w-7 h-7" />
            </div>
            <div>
              <h3 className="font-bold text-sm text-ayur-dark">No Active Consultation Token</h3>
              <p className="text-xs text-ayur-muted mt-1 leading-relaxed max-w-xs mx-auto">
                Please scan your check-in pass at the Reception desk upon arrival to mint your live OPD token.
              </p>
            </div>
            <button
              type="button"
              onClick={onBack}
              className="mt-2 py-2 px-4 bg-ayur-primary text-white text-xs font-semibold rounded-xl"
            >
              Back to Passes
            </button>
          </div>
        ) : (
          <div className="space-y-5 text-center">
            {/* Token Badge */}
            <div className="p-6 bg-ayur-raised/50 rounded-3xl border-2 border-ayur-border space-y-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-ayur-muted">
                Your Assigned Token
              </span>
              <div
                className="font-mono text-4xl sm:text-5xl font-black tracking-wider text-ayur-primary flex items-center justify-center gap-3 whitespace-nowrap"
                style={{ color: token.color || undefined }}
              >
                <span>{resolvedSymbol}</span>
                <span>{token.token_number}</span>
              </div>
              <div className="text-xs font-bold text-ayur-dark">
                {token.department_name} ({token.department_code})
              </div>
              <div className="text-xs text-ayur-muted flex items-center justify-center gap-1.5">
                <Building className="w-3.5 h-3.5 text-ayur-secondary" />
                <span>Assigned: {token.counter_name}</span>
              </div>
            </div>

            {/* Waiting metrics */}
            <div className="grid grid-cols-2 gap-3">
              <div className="p-4 bg-emerald-50 rounded-2xl border border-emerald-200">
                <div className="text-[11px] font-semibold text-emerald-800 uppercase tracking-wider">
                  Now Serving
                </div>
                <div className="font-mono text-2xl font-black text-emerald-900 mt-1">
                  {token.now_serving || "--"}
                </div>
              </div>

              <div className="p-4 bg-amber-50 rounded-2xl border border-amber-200">
                <div className="text-[11px] font-semibold text-amber-800 uppercase tracking-wider">
                  Patients Ahead
                </div>
                <div className="font-mono text-2xl font-black text-amber-900 mt-1">
                  {token.patients_ahead}
                </div>
              </div>
            </div>

            <p className="text-[11px] text-ayur-muted leading-relaxed">
              Tokens update automatically with the waiting room TV. Please proceed to {token.counter_name} when your token is called.
            </p>
          </div>
        )}
      </div>
    </div>
  );
};
