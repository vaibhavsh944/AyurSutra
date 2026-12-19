import React, { useEffect, useState } from "react";
import { BookOpen, Bot, ChevronDown, ChevronUp, Loader2, Send, ShieldAlert, X } from "lucide-react";
import { FaqResponse, patientApi } from "../../services/api";
import { MarkdownMessage } from "../../components/MarkdownMessage";

interface PatientFaqDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  currentLang: string;
}

const SAMPLE_QUESTIONS: Record<string, string[]> = {
  en: [
    "What are the OPD timings and how does the check-in pass work?",
    "How many Panchakarma rooms are there and what therapies can I book directly?",
    "Explain Vamana therapy and its benefits",
    "What is Basti treatment?",
    "What should I eat before Panchakarma?",
    "What is Samsarjana Krama?",
  ],
  hi: [
    "ओपीडी का समय क्या है और चेक-इन पास कैसे काम करता है?",
    "पंचकर्म के कितने कमरे हैं और कौन सी थेरेपी सीधे बुक कर सकते हैं?",
    "पंचकर्म चिकित्सा के लिए मुझे क्या तैयारी और कपड़े लाने चाहिए?",
    "मैं डेटा गोपनीयता या शिकायत कैसे दर्ज कर सकता हूँ?",
  ],
  kn: [
    "ಒಪಿಡಿ ಸಮಯ ಮತ್ತು ಡಿಜಿಟಲ್ ಚೆಕ್-ಇನ್ ಪಾಸ್ ಹೇಗೆ ಕೆಲಸ ಮಾಡುತ್ತದೆ?",
    "ಎಷ್ಟು ಪಂಚಕರ್ಮ ಕೊಠಡಿಗಳಿವೆ ಮತ್ತು ನೇರವಾಗಿ ಯಾವ ಚಿಕಿತ್ಸೆ ಬುಕ್ ಮಾಡಬಹುದು?",
    "ಪಂಚಕರ್ಮ ಚಿಕಿತ್ಸೆಗೆ ನಾನು ಏನು ಸಿದ್ಧತೆ ಮತ್ತು ಬಟ್ಟೆ ತರಬೇಕು?",
    "ಡೇಟಾ ಗೌಪ್ಯತೆ ಅಥವಾ ದೂರು ಸಲ್ಲಿಸುವುದು ಹೇಗೆ?",
  ],
  mr: [
    "ओपीडीच्या वेळा कोणत्या आहेत आणि चेक-इन पास कसा वापरतात?",
    "पंचकर्मचे किती कक्ष आहेत आणि थेट कोणते उपचार बुक करता येतात?",
    "पंचकर्म उपचारासाठी मी कोणती तयारी आणि कपडे आणावेत?",
    "माझ्या डेटा हक्कांसाठी किंवा तक्रारीसाठी कसा अर्ज करावा?",
  ],
};

interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  text: string;
  data?: FaqResponse;
}

export const PatientFaqDrawer: React.FC<PatientFaqDrawerProps> = ({ isOpen, onClose, currentLang }) => {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [slowNotice, setSlowNotice] = useState(false);

  useEffect(() => {
    if (!loading) {
      setSlowNotice(false);
      return;
    }
    const timer = window.setTimeout(() => setSlowNotice(true), 3500);
    return () => window.clearTimeout(timer);
  }, [loading]);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [error, setError] = useState("");
  const [selectedCitationKey, setSelectedCitationKey] = useState<string | null>(null);

  if (!isOpen) return null;

  const submitQuestion = async (qText: string) => {
    const clean = qText.trim();
    if (clean.length < 2 || loading) return;
    setError("");
    setEntries((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: clean }]);
    setQuestion("");
    setLoading(true);
    try {
      const res = await patientApi.askFaq(clean, currentLang);
      setEntries((prev) => [...prev, { id: `a-${Date.now()}`, role: "assistant", text: res.answer, data: res }]);
    } catch (err: any) {
      setError(err?.message || "Unable to reach Hospital Guide right now.");
    } finally {
      setLoading(false);
    }
  };

  const samples = SAMPLE_QUESTIONS[currentLang] || SAMPLE_QUESTIONS.en;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-[1px]">
      <div className="w-full max-w-md bg-white h-full flex flex-col shadow-2xl border-l border-ayur-border">
        {/* Header */}
        <div className="p-4 border-b border-ayur-border bg-ayur-primary text-white flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Bot className="w-5 h-5" />
            <div>
              <h3 className="font-bold text-sm">AyurSutra Patient Guide</h3>
              <p className="text-[11px] text-white/80">Hospital logistics, live slots &amp; CCRAS Panchakarma guide</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close patient FAQ chatbot"
            className="p-1.5 rounded-lg hover:bg-white/15 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Safety banner */}
        <div className="px-4 py-2 bg-amber-50 border-b border-amber-200 flex items-center gap-2 text-[11px] text-amber-900">
          <ShieldAlert className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>Hospital logistics &amp; approved Panchakarma reference guides. Never enter phone/UHID; consult your doctor for personal advice.</span>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#f7f9f6]">
          {entries.length === 0 && (
            <div className="space-y-2.5">
              <p className="text-xs font-semibold text-ayur-muted">Common questions you can ask:</p>
              <div className="space-y-1.5">
                {samples.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => submitQuestion(s)}
                    className="w-full text-left p-2.5 rounded-xl bg-white border border-ayur-border hover:border-ayur-primary text-xs text-ayur-dark transition-all"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {entries.map((m) => (
            <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm ${
                  m.role === "user"
                    ? "bg-ayur-primary text-white"
                    : m.data?.is_fallback
                    ? "bg-amber-50 border border-amber-200 text-amber-950"
                    : "bg-white border border-ayur-border text-ayur-dark"
                }`}
              >
                <MarkdownMessage content={m.text} />
                {m.data?.degraded_mode && (
                  <div className="mt-2 px-2.5 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-[10px] font-semibold text-amber-900">
                    Offline Passages Mode: showing verified hospital guide excerpts directly.
                  </div>
                )}
                {m.data && m.data.citations && m.data.citations.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-ayur-border/60 space-y-1.5">
                    <div className="flex flex-col gap-1.5">
                      {m.data.citations
                        .filter(
                          (c, idx, arr) =>
                            arr.findIndex(
                              (other) =>
                                other.document_title.trim().toLowerCase() === c.document_title.trim().toLowerCase() &&
                                (other.section || "").trim().toLowerCase() === (c.section || "").trim().toLowerCase() &&
                                (other.page_label || "").trim().toLowerCase() === (c.page_label || "").trim().toLowerCase()
                            ) === idx
                        )
                        .map((c, idx) => {
                          const citKey = `${m.id}:${c.chunk_id || idx}`;
                          const isExpanded = selectedCitationKey === citKey;
                          const cleanSection =
                            c.section && c.section.trim().toLowerCase() !== c.document_title.trim().toLowerCase()
                              ? c.section
                              : c.document_title;
                          const cleanPassage = (c.passage_text || "")
                            .replace(/^#{1,6}\s+/gm, "")
                            .replace(/\n{3,}/g, "\n\n")
                            .trim();
                          return (
                            <div key={citKey} className="space-y-1">
                              <button
                                type="button"
                                onClick={() => setSelectedCitationKey(isExpanded ? null : citKey)}
                                aria-expanded={isExpanded}
                                className={`w-full text-left inline-flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border text-[10px] font-semibold transition-all cursor-pointer ${
                                  isExpanded
                                    ? "bg-emerald-100 text-emerald-950 border-emerald-400 shadow-xs"
                                    : "bg-emerald-50 hover:bg-emerald-100/80 text-emerald-800 border-emerald-200"
                                }`}
                              >
                                <span className="inline-flex items-center gap-1.5 min-w-0">
                                  <BookOpen className="w-3.5 h-3.5 flex-shrink-0" />
                                  <span className="truncate">
                                    {c.document_title}
                                    {c.page_label ? ` (${c.page_label})` : ""}
                                  </span>
                                </span>
                                {isExpanded ? (
                                  <ChevronUp className="w-3.5 h-3.5 flex-shrink-0" />
                                ) : (
                                  <ChevronDown className="w-3.5 h-3.5 flex-shrink-0" />
                                )}
                              </button>
                              {isExpanded && (
                                <div className="p-2.5 rounded-lg bg-[#f7f9f6] border border-emerald-200 text-[11px] text-ayur-dark space-y-1.5">
                                  <div className="flex items-center justify-between gap-2 text-[10px] font-bold text-emerald-800">
                                    <span>
                                      {cleanSection}
                                      {c.page_label ? ` · ${c.page_label}` : ""}
                                    </span>
                                    {c.version && <span className="font-mono text-ayur-muted">v{c.version}</span>}
                                  </div>
                                  <p className="text-[11px] leading-relaxed text-ayur-dark/90 whitespace-pre-wrap">
                                    {cleanPassage}
                                  </p>
                                </div>
                              )}
                            </div>
                          );
                        })}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex items-center gap-2 text-xs text-ayur-muted px-2">
              <Loader2 className="w-4 h-4 animate-spin text-ayur-primary" />
              <span>{slowNotice ? "Preparing hospital guide response..." : "Checking approved hospital guides..."}</span>
            </div>
          )}

          {error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-2.5">{error}</div>
          )}
        </div>

        {/* Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(question);
          }}
          className="p-3 border-t border-ayur-border bg-white flex items-center gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about timings, Panchakarma prep, diet..."
            className="flex-1 px-3 py-2 rounded-xl border border-ayur-border text-xs focus:outline-none focus:border-ayur-primary"
          />
          <button
            type="submit"
            disabled={loading || question.trim().length < 2}
            className="p-2.5 rounded-xl bg-ayur-primary text-white hover:bg-ayur-dark disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
};
