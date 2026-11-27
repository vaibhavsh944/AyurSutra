import React, { useState, useEffect, useCallback } from "react";
import {
  Tv,
  Volume2,
  Clock,
  RefreshCw,
  Building2,
  CheckCircle2,
  ShieldCheck,
  Languages,
} from "lucide-react";

interface TvTokenItem {
  token_number: number;
  token_display: string;
  token_colour: string;
  token_symbol: string;
  room_number: string;
  doctor_name: string;
  wait_minutes: number;
  timer_status: "NORMAL" | "AMBER" | "RED";
}

interface OpdQueueTvResponse {
  department_code: string;
  department_name: string;
  now_serving: TvTokenItem | null;
  next_tokens: TvTokenItem[];
  voice_prompts: Record<string, string>;
  last_updated: string;
}

const DEPARTMENTS = [
  { code: "KAYACHIKITSA", name: "Kayachikitsa (General Medicine)" },
  { code: "PANCHAKARMA", name: "Panchakarma (Detox & Rejuvenation)" },
  { code: "SHALYA_TANTRA", name: "Shalya Tantra (Surgical & Kshar)" },
  { code: "SHALAKYA_TANTRA", name: "Shalakya Tantra (ENT & Eye)" },
  { code: "PRASUTI_STRI", name: "Prasuti & Stri Roga (Gynecology)" },
  { code: "KAUMARABHRITYA", name: "Kaumarabhritya (Pediatrics)" },
  { code: "SWASTHAVRITTA", name: "Swasthavritta (Preventive & Yoga)" },
];

const COLOUR_MAP: Record<string, { bg: string; text: string; border: string }> = {
  Red: { bg: "bg-red-500/20", text: "text-red-500", border: "border-red-500/40" },
  Blue: { bg: "bg-blue-500/20", text: "text-blue-500", border: "border-blue-500/40" },
  Green: { bg: "bg-emerald-500/20", text: "text-emerald-500", border: "border-emerald-500/40" },
  Yellow: { bg: "bg-amber-500/20", text: "text-amber-500", border: "border-amber-500/40" },
  Orange: { bg: "bg-orange-500/20", text: "text-orange-500", border: "border-orange-500/40" },
  Purple: { bg: "bg-purple-500/20", text: "text-purple-500", border: "border-purple-500/40" },
};

const SYMBOL_ICONS: Record<string, string> = {
  Lotus: "🪷",
  Sun: "☀️",
  Tree: "🌳",
  Lamp: "🪔",
  Leaf: "🍃",
  Moon: "🌙",
  Star: "⭐",
  Conch: "🐚",
};

export const OpdQueueTvScreen: React.FC<{
  apiBase?: string;
  initialDept?: string;
}> = ({
  apiBase = "http://localhost:4100/api/v1",
  initialDept = "KAYACHIKITSA",
}) => {
  const [selectedDept, setSelectedDept] = useState<string>(initialDept);
  const [data, setData] = useState<OpdQueueTvResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedLang, setSelectedLang] = useState<"en" | "kn" | "hi" | "mr">("en");
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const [currentTime, setCurrentTime] = useState<string>(
    new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
  );

  // Digital clock update every second
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(
        new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
      );
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const fetchQueueData = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/display/opd-queue/${selectedDept}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json: OpdQueueTvResponse = await res.json();
      setData(json);
      setError(null);
    } catch (err: any) {
      setError(err.message || "Failed to load waiting-room display");
    } finally {
      setLoading(false);
    }
  }, [apiBase, selectedDept]);

  // Polling every 5 seconds for live TV display updates (PRD Section 9)
  useEffect(() => {
    fetchQueueData();
    const interval = setInterval(fetchQueueData, 5000);
    return () => clearInterval(interval);
  }, [fetchQueueData]);

  // Voice Announcement via Web Speech API
  const handleAnnounce = (langCode: "en" | "kn" | "hi" | "mr") => {
    if (!data?.voice_prompts || !data.voice_prompts[langCode]) return;
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(data.voice_prompts[langCode]);
      const langLocaleMap: Record<string, string> = {
        en: "en-IN",
        kn: "kn-IN",
        hi: "hi-IN",
        mr: "mr-IN",
      };
      utterance.lang = langLocaleMap[langCode] || "en-IN";
      utterance.rate = 0.9;
      utterance.onstart = () => setIsSpeaking(true);
      utterance.onend = () => setIsSpeaking(false);
      utterance.onerror = () => setIsSpeaking(false);
      window.speechSynthesis.speak(utterance);
    }
  };

  const nowServing = data?.now_serving;
  const nextTokens = data?.next_tokens || [];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans select-none">
      {/* Top TV Bar: Hospital Branding, Department, Digital Clock */}
      <header className="bg-slate-900 border-b border-slate-800 px-8 py-5 flex items-center justify-between shadow-lg">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-emerald-500/20 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
            <Tv className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs uppercase tracking-widest text-emerald-400 font-bold">
                AyurSutra Ayurvedic Hospital
              </span>
              <span className="text-slate-600">·</span>
              <span className="text-xs text-slate-400 flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                <span>Gate G6 Zero-PII Display</span>
              </span>
              {loading && <span className="text-[10px] text-amber-400 font-mono animate-pulse">Syncing...</span>}
              {error && <span className="text-[10px] text-rose-400 font-mono">Offline ({error})</span>}
            </div>
            <h1 className="text-2xl font-black text-white tracking-tight">
              {data?.department_name || "OPD Consultation Queue"}
            </h1>
          </div>
        </div>

        {/* Department Switcher & Clock */}
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            <Building2 className="w-4 h-4 text-slate-400" />
            <select
              value={selectedDept}
              onChange={(e) => setSelectedDept(e.target.value)}
              className="bg-slate-800 border border-slate-700 text-slate-200 text-xs font-bold rounded-xl px-3 py-2 outline-none focus:ring-2 focus:ring-emerald-500"
            >
              {DEPARTMENTS.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div className="text-right">
            <div className="text-2xl font-mono font-black text-emerald-400 tracking-wider">
              {currentTime}
            </div>
            <div className="text-[11px] text-slate-400 font-medium">
              Live Waiting-Room Display
            </div>
          </div>
        </div>
      </header>

      {/* Main Wall-Screen Display Grid */}
      <main className="flex-1 p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left Column (Cols 1-7): NOW SERVING IN LARGE TYPE (PRD Section 9) */}
        <section className="lg:col-span-7 bg-slate-900/90 border-2 border-slate-800 rounded-3xl p-8 shadow-2xl flex flex-col justify-between min-h-[580px]">
          <div>
            <div className="flex items-center justify-between pb-4 border-b border-slate-800/80">
              <div className="flex items-center gap-2">
                <span className="inline-block w-3 h-3 rounded-full bg-emerald-400 animate-ping" />
                <span className="text-sm font-extrabold uppercase tracking-widest text-emerald-400">
                  Now Serving / ಈಗ ಸೇವೆ ನೀಡಲಾಗುತ್ತಿದೆ
                </span>
              </div>
              {data?.last_updated && (
                <div className="text-[11px] text-slate-500 flex items-center gap-1 font-mono">
                  <RefreshCw className="w-3 h-3" />
                  <span>Synced {new Date(data.last_updated).toLocaleTimeString()}</span>
                </div>
              )}
            </div>

            {nowServing ? (
              <div className="mt-8 space-y-8 text-center">
                {/* Token Display Banner with Matching Slip Colour & Symbol */}
                <div className="space-y-4">
                  <div className="text-xs uppercase font-extrabold tracking-widest text-slate-400">
                    Token Number / ಟೋಕನ್ ಸಂಖ್ಯೆ
                  </div>
                  <div className="inline-flex flex-col items-center justify-center p-8 rounded-3xl bg-slate-950 border-4 border-emerald-500/40 shadow-inner">
                    <div className="flex items-center gap-4">
                      <span className="text-6xl" role="img" aria-label={nowServing.token_symbol}>
                        {SYMBOL_ICONS[nowServing.token_symbol] || "🪷"}
                      </span>
                      <span className="text-8xl font-black font-mono tracking-tight text-white">
                        {nowServing.token_display}
                      </span>
                    </div>

                    <div className="flex items-center gap-3 mt-4">
                      <span
                        className={`px-4 py-1.5 rounded-full text-xs font-black uppercase tracking-wider border ${
                          COLOUR_MAP[nowServing.token_colour]?.bg || "bg-emerald-500/20"
                        } ${COLOUR_MAP[nowServing.token_colour]?.text || "text-emerald-400"} ${
                          COLOUR_MAP[nowServing.token_colour]?.border || "border-emerald-500/40"
                        }`}
                      >
                        {nowServing.token_colour} Series · {nowServing.token_symbol}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Room & Doctor Callout */}
                <div className="grid grid-cols-2 gap-4 max-w-lg mx-auto pt-4">
                  <div className="p-5 rounded-2xl bg-slate-950 border border-slate-800">
                    <div className="text-xs uppercase text-slate-400 font-bold mb-1">
                      Proceed To / ಕೊಠಡಿ
                    </div>
                    <div className="text-3xl font-black text-amber-400 tracking-tight">
                      {nowServing.room_number}
                    </div>
                  </div>
                  <div className="p-5 rounded-2xl bg-slate-950 border border-slate-800">
                    <div className="text-xs uppercase text-slate-400 font-bold mb-1">
                      Consulting Doctor / ವೈದ್ಯರು
                    </div>
                    <div className="text-base font-bold text-slate-200 line-clamp-2">
                      {nowServing.doctor_name}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="py-24 text-center space-y-3">
                <div className="w-16 h-16 rounded-full bg-slate-800 flex items-center justify-center mx-auto text-slate-500">
                  <Clock className="w-8 h-8" />
                </div>
                <h3 className="text-xl font-bold text-slate-300">
                  Waiting for Next Patient Consultation
                </h3>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  Patients will be called automatically in order of check-in and priority.
                </p>
              </div>
            )}
          </div>

          {/* 4-Language Voice Announcements Bar (PRD Section 9) */}
          <div className="mt-8 pt-6 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2 text-xs font-bold text-slate-400">
              <Languages className="w-4 h-4 text-emerald-400" />
              <span>Voice Announcement / ಧ್ವನಿ ಪ್ರಕಟಣೆ:</span>
            </div>

            <div className="flex items-center gap-2">
              {(["en", "kn", "hi", "mr"] as const).map((lCode) => {
                const labelMap: Record<string, string> = {
                  en: "English",
                  kn: "ಕನ್ನಡ",
                  hi: "हिन्दी",
                  mr: "मराठी",
                };
                return (
                  <button
                    key={lCode}
                    type="button"
                    onClick={() => {
                      setSelectedLang(lCode);
                      handleAnnounce(lCode);
                    }}
                    disabled={!nowServing || isSpeaking}
                    className={`px-3 py-1.5 rounded-xl font-bold text-xs flex items-center gap-1.5 transition-all cursor-pointer disabled:opacity-40 ${
                      selectedLang === lCode
                        ? "bg-emerald-500 text-slate-950 shadow-md font-extrabold"
                        : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                    }`}
                  >
                    <Volume2 className="w-3.5 h-3.5" />
                    <span>{labelMap[lCode]}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </section>

        {/* Right Column (Cols 8-12): NEXT 5 TOKENS WITH TIMERS (PRD Section 9) */}
        <section className="lg:col-span-5 bg-slate-900/90 border-2 border-slate-800 rounded-3xl p-6 shadow-2xl flex flex-col justify-between min-h-[580px]">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
              <h2 className="text-sm font-extrabold uppercase tracking-wider text-slate-300">
                Next In Line / ಮುಂದಿನ ಸರದಿ ({nextTokens.length})
              </h2>
              <span className="text-[11px] text-slate-500 font-medium">Next 5 Tokens</span>
            </div>

            <div className="mt-4 space-y-3">
              {nextTokens.length === 0 ? (
                <div className="py-16 text-center text-slate-500 text-xs">
                  No upcoming tokens queued for this department.
                </div>
              ) : (
                nextTokens.slice(0, 5).map((tok, idx) => {
                  const timerColor =
                    tok.timer_status === "RED"
                      ? "bg-rose-500/20 text-rose-400 border-rose-500/40"
                      : tok.timer_status === "AMBER"
                      ? "bg-amber-500/20 text-amber-400 border-amber-500/40"
                      : "bg-slate-800 text-slate-300 border-slate-700";

                  return (
                    <div
                      key={tok.token_number}
                      className="p-4 rounded-2xl bg-slate-950 border border-slate-800/80 flex items-center justify-between hover:border-slate-700 transition-colors"
                    >
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-bold text-slate-500 w-4 font-mono">
                          #{idx + 1}
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="text-xl" role="img" aria-label={tok.token_symbol}>
                            {SYMBOL_ICONS[tok.token_symbol] || "🪷"}
                          </span>
                          <div>
                            <div className="text-xl font-black font-mono text-white">
                              {tok.token_display}
                            </div>
                            <div className="text-[11px] text-slate-400 font-medium">
                              {tok.token_colour} · {tok.token_symbol}
                            </div>
                          </div>
                        </div>
                      </div>

                      <div className="text-right space-y-1">
                        <div className="text-xs font-bold text-slate-300 font-mono">
                          {tok.room_number}
                        </div>
                        {/* Wait Timer (PRD Section 9: turns amber at 10m, red at 20m) */}
                        <div
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold border ${timerColor}`}
                        >
                          <Clock className="w-3 h-3" />
                          <span>{tok.wait_minutes}m wait</span>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Privacy Notice Banner: Strictly NO PII on Public TV (Gate G6) */}
          <div className="mt-6 p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] text-slate-500 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>
              DPDP Gate G6 Certified: Public waiting-room displays show tokens, symbols, and rooms only. No patient names or personal data.
            </span>
          </div>
        </section>
      </main>
    </div>
  );
};
