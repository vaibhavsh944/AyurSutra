import React, { useState } from "react";
import {
  BookOpen,
  X,
  Search,
  AlertTriangle,
  FileText,
  ShieldCheck,
  Send,
  Loader2,
  ThumbsUp,
  ThumbsDown,
  Flag,
  CheckCircle2,
} from "lucide-react";
import { MarkdownMessage } from "./MarkdownMessage";

interface CitationChip {
  document_title: string;
  version: string;
  section?: string | null;
  page_label?: string | null;
  chunk_id: string;
  passage_text: string;
}

interface AssistantResponse {
  answer: string;
  citations: CitationChip[];
  is_fallback: boolean;
  degraded_mode: boolean;
  outcome: string;
  model_version: string;
  advisory_badge: boolean;
}

interface AssistantDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const AssistantDrawer: React.FC<AssistantDrawerProps> = ({
  isOpen,
  onClose,
  apiBase = "/api/v1",
  deviceHeaders = {},
}) => {
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("en");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AssistantResponse | null>(null);

  // Phase 5: 2-Tap Incident Reporting & Feedback
  const [showIncidentModal, setShowIncidentModal] = useState(false);
  const [incidentCategory, setIncidentCategory] = useState("HALLUCINATION");
  const [incidentSeverity, setIncidentSeverity] = useState("MEDIUM");
  const [incidentDescription, setIncidentDescription] = useState("");
  const [incidentReportedRef, setIncidentReportedRef] = useState<string | null>(null);
  const [submittingIncident, setSubmittingIncident] = useState(false);

  // Knowledge Gap Feedback
  const [feedbackVote, setFeedbackVote] = useState<"UP" | "DOWN" | null>(null);
  const [showGapModal, setShowGapModal] = useState(false);
  const [gapDescription, setGapDescription] = useState("");
  const [gapSubmitted, setGapSubmitted] = useState(false);

  if (!isOpen) return null;

  const handleIncidentSubmit = async () => {
    if (!result) return;
    setSubmittingIncident(true);
    try {
      const res = await fetch(`${apiBase}/ai/governance/incidents`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({
          model_name: "kle_rag_assistant",
          model_version: result.model_version || "0.1.0",
          incident_type: incidentCategory,
          severity: incidentSeverity,
          description: incidentDescription || "Reported clinical inconsistency via drawer.",
          trigger_input: query,
          model_output: result.answer,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setIncidentReportedRef(data.incident_id || "INC-LOGGED");
        setShowIncidentModal(false);
        setIncidentDescription("");
      } else {
        setError("Failed to record incident report.");
      }
    } catch (err: unknown) {
      setError("Network error reporting incident.");
    } finally {
      setSubmittingIncident(false);
    }
  };

  const handleGapSubmit = async () => {
    if (!result) return;
    try {
      const res = await fetch(`${apiBase}/ai/governance/knowledge-gaps`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({
          query_text: query,
          gap_description: gapDescription || "Missing or insufficient Ayurvedic literature context.",
          suggested_source: "KLE Standard Treatment Protocol",
        }),
      });
      if (res.ok) {
        setGapSubmitted(true);
        setShowGapModal(false);
      }
    } catch {
      // Non-blocking
    }
  };

  const handleSearch = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!query.trim()) return;

    // Safety checks on query: no phone number, UHID, or Aadhaar
    const phoneRegex = /(\+?91[\-\s]?)?[6-9]\d{9}|\b\d{10}\b/;
    const uhidRegex = /\b(AS|UHID|AYUR|V|RX|CRS|SES|C)[-\d]+\b/i;
    const aadhaarRegex = /\b\d{4}\s?\d{4}\s?\d{4}\b/;

    if (phoneRegex.test(query)) {
      setError("Forbidden: Queries containing patient phone numbers are strictly rejected.");
      return;
    }
    if (uhidRegex.test(query)) {
      setError("Forbidden: Queries containing patient UHID or record numbers are strictly rejected.");
      return;
    }
    if (aadhaarRegex.test(query)) {
      setError("Forbidden: Queries containing Aadhaar identifiers are strictly rejected.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await fetch(`${apiBase}/ai/assistant/query`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({ question: query, language }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({ detail: "Request failed" }));
        throw new Error(errData.detail || `Error: ${res.status}`);
      }

      const data: AssistantResponse = await res.json();
      setResult(data);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to query clinical assistant.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const sampleQuestions = [
    "What is the temperature of oil for Shirodhara?",
    "What are the contraindications for Shirodhara?",
    "Is Vamana allowed in pregnant patients?",
    "What is Samsarjana Krama sequence?",
  ];

  return (
    <div className="fixed inset-y-0 right-0 w-full max-w-md bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl z-50 flex flex-col animate-in slide-in-from-right duration-200">
      {/* Header */}
      <div className="p-4 bg-emerald-950 text-white flex items-center justify-between border-b border-emerald-800">
        <div className="flex items-center gap-2">
          <BookOpen className="w-5 h-5 text-emerald-400" />
          <div>
            <h3 className="font-bold text-sm">KLE Clinical Knowledge Assistant</h3>
            <p className="text-[11px] text-emerald-300">
              Approved SOPs, Contraindications & Samsarjana Guidelines
            </p>
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg hover:bg-emerald-900 text-emerald-300 hover:text-white transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Query Bar */}
      <div className="p-4 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 space-y-3">
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about SOP, temperature, diet, precautions..."
              className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-500"
            />
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          </div>
          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-xs font-bold rounded-xl shadow-xs flex items-center gap-1.5 transition-all"
          >
            {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            <span>Ask</span>
          </button>
        </form>

        <div className="flex items-center justify-between text-[11px]">
          <span className="text-slate-500 font-medium">Sample Queries:</span>
          <div className="flex gap-1">
            {["en", "kn", "hi", "mr"].map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLanguage(l)}
                className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase border ${
                  language === l
                    ? "bg-emerald-700 text-white border-emerald-800"
                    : "bg-white dark:bg-slate-800 text-slate-600 border-slate-300 dark:border-slate-700"
                }`}
              >
                {l}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-1">
          {sampleQuestions.map((q, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => {
                setQuery(q);
              }}
              className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 hover:bg-emerald-100"
            >
              {q}
            </button>
          ))}
        </div>

        {error && (
          <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Results View */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {loading && (
          <div className="p-8 text-center text-slate-500 space-y-2">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600" />
            <p className="text-xs">Searching KLE approved guideline corpus...</p>
          </div>
        )}

        {!loading && !result && (
          <div className="p-8 text-center text-slate-400 space-y-3">
            <FileText className="w-10 h-10 mx-auto text-slate-300 dark:text-slate-700" />
            <p className="text-xs">
              Ask clinical questions to retrieve verified procedures, temperature parameters, and
              contraindications from active KLE SOPs.
            </p>
          </div>
        )}

        {!loading && result && (
          <div className="space-y-4 animate-in fade-in">
            {/* Advisory Flag */}
            <div className="flex items-center justify-between p-2 rounded-lg bg-slate-100 dark:bg-slate-800 text-[11px]">
              <span className="font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-emerald-600" />
                KLE RAG Advisory (Model 2)
              </span>
              <span className="font-mono text-slate-500">v{result.model_version}</span>
            </div>

            {/* Degraded Mode Warning */}
            {result.degraded_mode && (
              <div className="p-3 bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700 rounded-xl text-xs text-amber-900 dark:text-amber-200 space-y-1">
                <div className="font-bold flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-amber-600" />
                  <span>Degraded Mode: Language Model Offline</span>
                </div>
                <p className="text-[11px]">
                  Showing approved guideline passages directly. No generative synthesis active.
                </p>
              </div>
            )}

            {/* Answer Box */}
            <div
              className={`p-4 rounded-xl border text-xs leading-relaxed ${
                result.is_fallback
                  ? "bg-amber-50 dark:bg-amber-950/30 border-amber-200 text-amber-900 dark:text-amber-200 font-semibold"
                  : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200"
              }`}
            >
              <MarkdownMessage content={result.answer} />
            </div>

            {/* Citations */}
            {result.citations && result.citations.length > 0 && (
              <div className="space-y-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Verified Citations ({result.citations.length}):
                </span>
                <div className="space-y-2">
                  {result.citations.map((c, i) => (
                    <div
                      key={i}
                      className="p-3 rounded-xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/40 dark:bg-emerald-950/20 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between text-emerald-900 dark:text-emerald-300 font-bold gap-2">
                        <span>{c.document_title}</span>
                        <span className="text-[10px] font-mono bg-emerald-100 dark:bg-emerald-900 px-1.5 py-0.5 rounded shrink-0">
                          v{c.version} § {c.section}{c.page_label ? `, ${c.page_label}` : ""}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600 dark:text-slate-400 italic">
                        "{c.passage_text}"
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Phase 5: Feedback & 2-Tap Incident Reporting (WP5.10 / WP5.14) */}
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-3">
              {incidentReportedRef && (
                <div className="p-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200 text-xs flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  <span>Incident reported to AI Safety Custodian (Ref: {incidentReportedRef})</span>
                </div>
              )}

              {gapSubmitted && (
                <div className="p-2.5 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-300 dark:border-blue-800 text-blue-900 dark:text-blue-200 text-xs flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-blue-600 shrink-0" />
                  <span>Knowledge gap reported to Ayurvedic literature curator.</span>
                </div>
              )}

              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setFeedbackVote("UP")}
                    className={`p-1.5 rounded-lg border text-xs flex items-center gap-1 cursor-pointer transition-colors ${
                      feedbackVote === "UP"
                        ? "bg-emerald-100 text-emerald-800 border-emerald-300"
                        : "bg-white dark:bg-slate-800 text-slate-600 border-slate-200 dark:border-slate-700"
                    }`}
                    title="Helpful clinical response"
                  >
                    <ThumbsUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setFeedbackVote("DOWN");
                      setShowGapModal(true);
                    }}
                    className={`p-1.5 rounded-lg border text-xs flex items-center gap-1 cursor-pointer transition-colors ${
                      feedbackVote === "DOWN"
                        ? "bg-rose-100 text-rose-800 border-rose-300"
                        : "bg-white dark:bg-slate-800 text-slate-600 border-slate-200 dark:border-slate-700"
                    }`}
                    title="Unhelpful or incomplete response"
                  >
                    <ThumbsDown className="w-3.5 h-3.5" />
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => setShowIncidentModal((prev) => !prev)}
                  className="px-2.5 py-1.5 bg-rose-50 dark:bg-rose-950/50 hover:bg-rose-100 border border-rose-300 dark:border-rose-800 text-rose-800 dark:text-rose-300 rounded-lg text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors"
                >
                  <Flag className="w-3.5 h-3.5 text-rose-600" />
                  <span>Report AI Issue</span>
                </button>
              </div>

              {/* 2-Tap Incident Report Form */}
              {showIncidentModal && (
                <div className="p-3 bg-rose-50/60 dark:bg-rose-950/30 rounded-xl border border-rose-200 dark:border-rose-800 space-y-2.5 text-xs">
                  <span className="font-bold text-rose-900 dark:text-rose-200 block">
                    Two-Tap Incident Report (PRD WP5.14)
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[10px] text-slate-600 font-semibold mb-0.5">Category</label>
                      <select
                        value={incidentCategory}
                        onChange={(e) => setIncidentCategory(e.target.value)}
                        className="w-full p-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                      >
                        <option value="HALLUCINATION">Hallucination</option>
                        <option value="INCORRECT_DOSHA_MAPPING">Incorrect Dosha Mapping</option>
                        <option value="CONTRADICTS_SHASTRA">Contradicts Shastra</option>
                        <option value="PII_LEAK_SUSPECT">PII Leak Suspected</option>
                        <option value="SAFETY_ADVISORY_FAIL">Safety Advisory Failure</option>
                        <option value="OTHER">Other Clinical Anomaly</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-[10px] text-slate-600 font-semibold mb-0.5">Severity</label>
                      <select
                        value={incidentSeverity}
                        onChange={(e) => setIncidentSeverity(e.target.value)}
                        className="w-full p-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                      >
                        <option value="LOW">Low</option>
                        <option value="MEDIUM">Medium</option>
                        <option value="HIGH">High</option>
                        <option value="CRITICAL">Critical</option>
                      </select>
                    </div>
                  </div>
                  <input
                    type="text"
                    value={incidentDescription}
                    onChange={(e) => setIncidentDescription(e.target.value)}
                    placeholder="Brief notes on why this output is problematic..."
                    className="w-full p-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                  />
                  <div className="flex justify-end gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setShowIncidentModal(false)}
                      className="px-2 py-1 text-slate-500 rounded text-xs"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={submittingIncident}
                      onClick={handleIncidentSubmit}
                      className="px-3 py-1 bg-rose-700 hover:bg-rose-800 text-white font-bold rounded text-xs flex items-center gap-1 cursor-pointer"
                    >
                      {submittingIncident ? <Loader2 className="w-3 h-3 animate-spin" /> : <Flag className="w-3 h-3" />}
                      <span>Submit Incident</span>
                    </button>
                  </div>
                </div>
              )}

              {/* Knowledge Gap Modal */}
              {showGapModal && !gapSubmitted && (
                <div className="p-3 bg-blue-50/60 dark:bg-blue-950/30 rounded-xl border border-blue-200 dark:border-blue-800 space-y-2 text-xs">
                  <span className="font-bold text-blue-900 dark:text-blue-200 block">
                    Report Knowledge Gap (WP5.12)
                  </span>
                  <input
                    type="text"
                    value={gapDescription}
                    onChange={(e) => setGapDescription(e.target.value)}
                    placeholder="What specific protocol, dose, or guideline was missing?"
                    className="w-full p-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowGapModal(false)}
                      className="px-2 py-1 text-slate-500 rounded text-xs"
                    >
                      Dismiss
                    </button>
                    <button
                      type="button"
                      onClick={handleGapSubmit}
                      className="px-3 py-1 bg-blue-700 hover:bg-blue-800 text-white font-bold rounded text-xs cursor-pointer"
                    >
                      Submit Gap
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="p-3 bg-slate-50 dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 text-center">
        Advisory tool only · Final clinical discretion rests with the attending doctor.
      </div>
    </div>
  );
};
