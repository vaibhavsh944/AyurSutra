import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  Brain,
  CheckCircle2,
  Copy,
  Cpu,
  Database,
  Eye,
  Play,
  RefreshCw,
  Search,
  Shield,
  ShieldAlert,
  X,
} from "lucide-react";
import { MarkdownMessage } from "./MarkdownMessage";

interface AiMasterHubViewProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

type HubTab = "catalog" | "model1" | "model2" | "execution";

export const AiMasterHubView: React.FC<AiMasterHubViewProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {
    "X-Device-Id": "DEV-DESK-01",
    "X-Device-Token": "dev_desk_secret_token_123",
  },
}) => {
  const [activeTab, setActiveTab] = useState<HubTab>("catalog");
  const [hubData, setHubData] = useState<any | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Interactive states
  const [inspectDataset, setInspectDataset] = useState<any | null>(null);
  const [selectedModelIdx, setSelectedModelIdx] = useState<number>(0);
  const [selectedSampleIdx, setSelectedSampleIdx] = useState<number>(0);
  const [drillLoading, setDrillLoading] = useState<boolean>(false);
  const [approvalLoading, setApprovalLoading] = useState<boolean>(false);

  // Live RAG query probe
  const [ragQuery, setRagQuery] = useState<string>(
    "What are the Purvakarma preparatory procedures before Shodhana?"
  );
  const [ragLoading, setRagLoading] = useState<boolean>(false);
  const [ragResult, setRagResult] = useState<any | null>(null);
  const [ragError, setRagError] = useState<string | null>(null);

  const flash = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 4000);
  };

  const fetchHub = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`${apiBase}/ai/governance/master-hub`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setHubData(data);
      const loadedModels: any[] = data?.models || [];
      const nimIdx = loadedModels.findIndex((m: any) =>
        String(m?.version || "").toLowerCase().includes("nimhans") && m?.baselines
      );
      if (nimIdx >= 0) {
        setSelectedModelIdx(nimIdx);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to load live AI Master Hub metrics.");
    } finally {
      setLoading(false);
    }
  }, [apiBase]);

  useEffect(() => {
    fetchHub();
  }, [fetchHub]);

  const handleTriggerKillSwitchDrill = async () => {
    setDrillLoading(true);
    try {
      const res = await fetch(`${apiBase}/ai/governance/drills/kill-switch`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          model_name: "prakriti_ann",
          result_notes: "Admin Master Hub live verification drill",
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.detail || `HTTP ${res.status}`);
      }
      flash("Kill-switch drill executed and logged to PostgreSQL audit trail.");
      await fetchHub();
    } catch (err: any) {
      flash(`Drill error: ${err?.message || "request failed"}`);
    } finally {
      setDrillLoading(false);
    }
  };

  const handleToggleModelApproval = async () => {
    const isApproved = selectedModel?.status === "APPROVED";
    const action = isApproved ? "shadow" : "approve";
    setApprovalLoading(true);
    try {
      const res = await fetch(`${apiBase}/ai/models/prakriti_ann/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(body?.detail || `HTTP ${res.status}`);
      }
      flash(body?.message || `prakriti_ann set to ${action.toUpperCase()}.`);
      await fetchHub();
    } catch (err: any) {
      flash(`Governance error: ${err?.message || "request failed"}`);
    } finally {
      setApprovalLoading(false);
    }
  };

  const handleRunLiveRag = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ragQuery.trim()) return;
    setRagLoading(true);
    setRagError(null);
    setRagResult(null);
    try {
      const res = await fetch(`${apiBase}/ai/assistant/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({ question: ragQuery.trim(), language: "en" }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(body?.detail || `HTTP ${res.status}`);
      }
      setRagResult(body);
    } catch (err: any) {
      setRagError(err?.message || "Assistant query rejected or unavailable.");
    } finally {
      setRagLoading(false);
    }
  };

  const handleCopyCommand = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      flash("Command copied to clipboard.");
    } catch {
      flash("Copy not available in this browser context.");
    }
  };

  const kpis = hubData?.kpis || {};
  const gov = hubData?.governance || {};
  const datasets: any[] = hubData?.datasets || [];
  const models: any[] = hubData?.models || [];
  const selectedModel = models[selectedModelIdx] || models[0] || null;
  const rag = hubData?.rag_corpus || {};
  const safety = hubData?.safety || {};
  const arch = hubData?.architecture || {};

  return (
    <div className="bg-slate-950 text-slate-100 rounded-3xl border border-slate-800 p-6 shadow-xl space-y-6">
      {/* Top Banner */}
      <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
        <div className="space-y-2">
          <div className="text-[11px] font-bold tracking-widest uppercase text-sky-400">
            AYURSUTRA CLINICAL AI PLATFORM · ADMIN GOVERNANCE CONSOLE
          </div>
          <h2 className="text-2xl font-bold text-white tracking-tight">
            Real-Data AI Training &amp; Dataset Master Hub
          </h2>
          <p className="text-xs text-slate-300 max-w-3xl leading-relaxed">
            Live clinical dataset catalog, calibrated Prakriti ANN benchmarks, local RAG vector index status,
            and safety governance controls hydrated directly from PostgreSQL and local RTX 3050 artifacts.
          </p>

          <div className="flex flex-wrap gap-2 pt-2">
            <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-emerald-950/90 border border-emerald-700 text-emerald-300 flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" />
              Governance Record {gov.ethics_approval_ref || "Checking..."} {gov.is_active ? "Active" : "Inactive"}
            </span>
            <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-slate-900 border border-slate-700 text-sky-300">
              Model 1: PyTorch MLP ({models.length || 2} SHADOW Candidates)
            </span>
            <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-slate-900 border border-slate-700 text-indigo-300">
              Model 2: From-Scratch PyTorch RAG (Zero Pre-Trained Weights)
            </span>
            <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-amber-950/60 border border-amber-700/80 text-amber-300">
              Status: {selectedModel?.status || "SHADOW"} (Zero Cloud / Local First)
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleToggleModelApproval}
            disabled={approvalLoading || loading}
            className={`px-3.5 py-2 rounded-xl border text-xs font-bold flex items-center gap-2 cursor-pointer transition-colors ${
              selectedModel?.status === "APPROVED"
                ? "bg-amber-950/70 hover:bg-amber-900/70 border-amber-700 text-amber-200"
                : "bg-emerald-700 hover:bg-emerald-600 border-emerald-500 text-white"
            }`}
          >
            <Shield className="w-3.5 h-3.5" />
            <span>
              {approvalLoading
                ? "Updating..."
                : selectedModel?.status === "APPROVED"
                  ? "Revert to SHADOW"
                  : "Approve NIMHANS Model"}
            </span>
          </button>
          <button
            type="button"
            onClick={fetchHub}
            disabled={loading}
            className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-semibold text-slate-200 flex items-center gap-2 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>{loading ? "Refreshing..." : "Refresh Live State"}</span>
          </button>
        </div>
      </div>

      {notice && (
        <div className="p-3 rounded-xl bg-emerald-950/80 border border-emerald-700 text-emerald-200 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-700 text-rose-200 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>Live Master Hub fetch notice: {errorMsg}</span>
        </div>
      )}

      {/* 4 KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-1">
          <div className="text-[10px] font-bold tracking-wider uppercase text-slate-400">
            PRAKRITI CLINICAL SAMPLES
          </div>
          <div className="text-2xl font-bold text-white font-mono">
            {(kpis.imported_clinical_samples ?? 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-400">
            880 NIMHANS + 147 CSIR-IGIB ({(kpis.catalog_total_rows ?? 0).toLocaleString()} catalog total)
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-1">
          <div className="text-[10px] font-bold tracking-wider uppercase text-slate-400">
            MODEL 1 TEST MACRO F1
          </div>
          <div className="text-2xl font-bold text-emerald-400 font-mono">
            {kpis.primary_macro_f1 !== null && kpis.primary_macro_f1 !== undefined
              ? Number(kpis.primary_macro_f1).toFixed(3)
              : "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            Calibrated ECE = {kpis.primary_ece ?? "—"} (T={kpis.primary_temperature ?? "—"})
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-1">
          <div className="text-[10px] font-bold tracking-wider uppercase text-slate-400">
            RAG VECTOR INDEX
          </div>
          <div className="text-2xl font-bold text-sky-400 font-mono">
            {kpis.rag_total_chunks ?? 0} Chunks
          </div>
          <div className="text-[11px] text-slate-400">
            {kpis.rag_active_docs ?? 0} Active CCRAS Manuals ({rag.embedding_dim || 1024}-dim)
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-1">
          <div className="text-[10px] font-bold tracking-wider uppercase text-slate-400">
            RAG CITATION VALIDITY
          </div>
          <div className="text-2xl font-bold text-emerald-400 font-mono">
            {kpis.rag_citation_validity_rate !== null && kpis.rag_citation_validity_rate !== undefined
              ? `${(kpis.rag_citation_validity_rate * 100).toFixed(1)}%`
              : "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            {kpis.rag_oos_passed ?? 0}/{kpis.rag_oos_total ?? 0} Out-of-Scope Fallback Passed
          </div>
        </div>
      </div>

      {/* Sub-Navigation Pills */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 p-1.5 rounded-2xl bg-slate-900 border border-slate-800 text-xs">
        {[
          { id: "catalog", label: "Dataset Catalog & Model Specs", icon: Database },
          { id: "model1", label: "Model 1 Evaluation & Attributions", icon: Brain },
          { id: "model2", label: "Model 2 RAG Corpus & Verification", icon: BookOpen },
          { id: "execution", label: "RTX 3050 Execution & Governance", icon: Cpu },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id as HubTab)}
              className={`px-3 py-2.5 rounded-xl font-semibold flex items-center justify-center gap-2 transition-all cursor-pointer ${
                active
                  ? "bg-slate-800 text-white border border-slate-700 shadow-xs"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-900/80"
              }`}
            >
              <Icon className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: Dataset Catalog & Model Specs */}
      {activeTab === "catalog" && (
        <div className="space-y-6">
          <div className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-4">
            <div>
              <h3 className="text-base font-bold text-white">
                1. Verified Clinical Training Datasets
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                All training datasets carry zero patient identifiers, strict{" "}
                <code className="text-sky-300 font-mono">q001..qNNN</code> encoding, and verified{" "}
                <code className="text-sky-300 font-mono">form_*.json</code> schema provenance.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] text-slate-400 uppercase tracking-wider">
                    <th className="py-3 pr-4">Dataset Name</th>
                    <th className="py-3 pr-4">Source &amp; Provenance</th>
                    <th className="py-3 pr-4">Sample Count</th>
                    <th className="py-3 pr-4">Question Features</th>
                    <th className="py-3 pr-4">Target Classes</th>
                    <th className="py-3 pr-4">Gate Compliance</th>
                    <th className="py-3 text-right">Schema</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {datasets.map((ds) => (
                    <tr key={ds.id} className="hover:bg-slate-900/50">
                      <td className="py-3.5 pr-4 font-semibold text-white whitespace-nowrap">
                        {ds.name}
                      </td>
                      <td className="py-3.5 pr-4 text-slate-300">{ds.provenance}</td>
                      <td className="py-3.5 pr-4 font-mono font-bold text-white whitespace-nowrap">
                        {ds.row_count.toLocaleString()} rows
                      </td>
                      <td className="py-3.5 pr-4 text-slate-300 whitespace-nowrap">
                        {ds.question_count} traits (
                        <code className="font-mono text-sky-300">{ds.feature_range}</code>)
                      </td>
                      <td className="py-3.5 pr-4 text-slate-300 font-mono text-[11px]">
                        K:{ds.class_balance?.KAPHA ?? 0} · V:{ds.class_balance?.VATA ?? 0} · P:
                        {ds.class_balance?.PITTA ?? 0}
                      </td>
                      <td className="py-3.5 pr-4 whitespace-nowrap">
                        <span
                          className={`px-2.5 py-1 rounded-full text-[10px] font-bold border ${
                            ds.gate_compliance.includes("PASS")
                              ? "bg-sky-950/80 border-sky-700 text-sky-300"
                              : "bg-slate-800 border-slate-600 text-slate-200"
                          }`}
                        >
                          {ds.gate_compliance}
                        </span>
                      </td>
                      <td className="py-3.5 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => setInspectDataset(ds)}
                          className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-[11px] font-semibold text-sky-300 inline-flex items-center gap-1 cursor-pointer"
                        >
                          <Eye className="w-3 h-3" />
                          <span>{ds.form_version}</span>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Model 1 Spec Card */}
            <div className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">Model 1 Architecture (Prakriti ANN)</h3>
                <p className="text-xs text-slate-400 mt-1">
                  2-hidden-layer PyTorch MLP trained on local RTX 3050 CUDA with temperature scaling and
                  single-use sealed holdout evaluation.
                </p>
              </div>
              <dl className="space-y-2 text-xs">
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Architecture</dt>
                  <dd className="text-slate-200 text-right">{arch.model1?.type || "PyTorch MLP (128 -> 64 -> 3) + ReLU + Dropout (0.25)"}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Calibration</dt>
                  <dd className="text-slate-200 text-right">
                    {arch.model1?.calibration || "Validation temperature scaling"} (T={kpis.primary_temperature ?? 0.4})
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Explainability</dt>
                  <dd className="text-slate-200 text-right">{arch.model1?.explainability}</dd>
                </div>
              </dl>
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] text-slate-300">
                <span className="font-bold text-white block mb-1">Abstention &amp; Dual-Dosha Logic</span>
                {arch.model1?.abstention_and_dual} — returns{" "}
                <span className="italic text-amber-300">"Not enough confidence — use clinical assessment"</span>.
              </div>
            </div>

            {/* Model 2 Spec Card */}
            <div className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">Model 2 Architecture (From-Scratch PyTorch RAG)</h3>
                <p className="text-xs text-slate-400 mt-1">
                  100% trained-from-scratch PyTorch neural stack (Bi-Encoder, Intent Router, Cross-Encoder &amp; Pointer-Generator) over PostgreSQL pgvector.
                </p>
              </div>
              <dl className="space-y-2 text-xs">
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Vector Store</dt>
                  <dd className="text-slate-200 text-right">{arch.model2?.vector_db}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Embedding Model</dt>
                  <dd className="text-slate-200 font-mono text-right">{arch.model2?.embed_model}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Chat Generation</dt>
                  <dd className="text-slate-200 text-right">{arch.model2?.chat_model}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/70 pb-1.5">
                  <dt className="text-slate-400 font-semibold">Guardrails</dt>
                  <dd className="text-slate-200 text-right">{arch.model2?.guardrails}</dd>
                </div>
              </dl>
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] text-slate-300">
                <span className="font-bold text-white block mb-1">Strict Fallback Policy</span>
                "{arch.model2?.fallback}"
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Model 1 Evaluation & Attributions */}
      {activeTab === "model1" && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex gap-2">
              {models.map((m, idx) => (
                <button
                  key={m.version}
                  type="button"
                  onClick={() => {
                    setSelectedModelIdx(idx);
                    setSelectedSampleIdx(0);
                  }}
                  className={`px-3.5 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
                    selectedModelIdx === idx
                      ? "bg-sky-600 border-sky-500 text-white"
                      : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {m.version} ({m.status})
                </button>
              ))}
            </div>

            <button
              type="button"
              disabled={drillLoading}
              onClick={handleTriggerKillSwitchDrill}
              className="px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{drillLoading ? "Running Drill..." : "Run Kill-Switch Drill"}</span>
            </button>
          </div>

          {selectedModel ? (
            <div className="space-y-4">
              {/* Baseline comparison */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {[
                  {
                    title: "Majority Class Baseline",
                    metrics: selectedModel.baselines?.majority_class,
                    accent: "border-slate-800 text-slate-300",
                  },
                  {
                    title: "Logistic Regression (CV)",
                    metrics: selectedModel.baselines?.logistic_regression,
                    accent: "border-sky-900/80 text-sky-300",
                  },
                  {
                    title: `Calibrated ANN (T=${selectedModel.temperature})`,
                    metrics: selectedModel.ann_calibrated,
                    accent: "border-emerald-700/80 text-emerald-300",
                  },
                ].map((card) => (
                  <div
                    key={card.title}
                    className={`p-4 rounded-2xl bg-slate-900 border ${card.accent} space-y-2`}
                  >
                    <div className="text-xs font-bold uppercase tracking-wider">{card.title}</div>
                    <div className="grid grid-cols-3 gap-2 text-xs font-mono">
                      <div>
                        <span className="text-[10px] text-slate-400 block">ACC</span>
                        <span className="text-base font-bold text-white">
                          {card.metrics?.accuracy ?? "—"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[10px] text-slate-400 block">MACRO F1</span>
                        <span className="text-base font-bold text-white">
                          {card.metrics?.macro_f1 ?? "—"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[10px] text-slate-400 block">ECE</span>
                        <span className="text-base font-bold text-white">
                          {card.metrics?.ece ?? "—"}
                        </span>
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-400 font-mono">
                      Confusion Matrix: {JSON.stringify(card.metrics?.confusion_matrix || [])}
                    </div>
                  </div>
                ))}
              </div>

              {/* Honest baseline delta + metadata */}
              <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 flex flex-wrap gap-4 justify-between items-center text-xs">
                <div className="space-y-1">
                  <div className="font-bold text-white">
                    {selectedModel.name}:{selectedModel.version} · Allow-list: {selectedModel.allow_list_count} fields
                  </div>
                  <div className="font-mono text-[11px] text-slate-400 break-all">
                    SHA-256: {selectedModel.sha256_hash}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 font-mono text-[11px]">
                  <span className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700">
                    beats_baseline: {String(selectedModel.beats_best_baseline)}
                  </span>
                  <span className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700">
                    f1_delta: {selectedModel.f1_delta_vs_best_baseline}
                  </span>
                  <span className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-emerald-300">
                    ece_improvement: +{selectedModel.ece_improvement_vs_best_baseline}
                  </span>
                </div>
              </div>

              {/* Sample Gradient x Input Attributions */}
              {selectedModel.sample_attributions?.length > 0 && (
                <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-bold text-white">
                      Per-Question Gradient × Input Attributions (Sealed Test Sample)
                    </h4>
                    <div className="flex gap-1.5">
                      {selectedModel.sample_attributions.map((_: any, i: number) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => setSelectedSampleIdx(i)}
                          className={`px-2 py-1 rounded text-[11px] font-mono cursor-pointer ${
                            selectedSampleIdx === i
                              ? "bg-sky-600 text-white font-bold"
                              : "bg-slate-800 text-slate-300"
                          }`}
                        >
                          #{i}
                        </button>
                      ))}
                    </div>
                  </div>

                  {(() => {
                    const samp =
                      selectedModel.sample_attributions[selectedSampleIdx] ||
                      selectedModel.sample_attributions[0];
                    return (
                      <div className="space-y-3 text-xs">
                        <div className="flex flex-wrap gap-3 text-slate-300 font-mono text-[11px]">
                          <span>Actual: <strong className="text-white">{samp.actual_dosha}</strong></span>
                          <span>Predicted: <strong className="text-emerald-400">{samp.predicted_dosha || "ABSTAIN"}</strong></span>
                          <span>Probs: {JSON.stringify(samp.probabilities)}</span>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                          {(samp.top_3_questions || []).map((q: any) => (
                            <div
                              key={q.question_code}
                              className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1"
                            >
                              <div className="flex justify-between font-mono text-[11px]">
                                <span className="text-sky-400 font-bold">{q.question_code}</span>
                                <span className="text-emerald-400">{q.contribution}</span>
                              </div>
                              <div className="font-semibold text-white">{q.question_label}</div>
                              <div className="text-slate-400">Answer: <span className="text-slate-200">{q.answer}</span></div>
                            </div>
                          ))}
                        </div>
                      </div>
                    );
                  })()}
                </div>
              )}
            </div>
          ) : (
            <div className="p-6 text-xs text-slate-400 bg-slate-900 rounded-2xl border border-slate-800">
              No non-demo Model 1 artifacts imported yet.
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Model 2 RAG Corpus & Verification */}
      {activeTab === "model2" && (
        <div className="space-y-5">
          {/* CCRAS Indexed Manuals */}
          <div className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3">
            <h3 className="text-sm font-bold text-white">
              Active Approved CCRAS Guidelines ({rag.documents?.length || 0} Manuals · {rag.total_chunks || 0} Chunks)
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] text-slate-400 uppercase">
                    <th className="py-2 pr-4">Document Title</th>
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Approved By</th>
                    <th className="py-2 pr-4">Chunks (1024-dim)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(rag.documents || []).map((doc: any) => (
                    <tr key={doc.id}>
                      <td className="py-2.5 pr-4 font-semibold text-white">{doc.title}</td>
                      <td className="py-2.5 pr-4 font-mono text-sky-300">{doc.doc_type}</td>
                      <td className="py-2.5 pr-4 text-slate-300">{doc.approved_by}</td>
                      <td className="py-2.5 pr-4 font-mono font-bold text-emerald-400">{doc.chunk_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* From-Scratch PyTorch Neural Eval Metrics */}
          {rag.scratch_eval && (
            <div className="p-4 rounded-2xl bg-slate-900/90 border border-emerald-800/60 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-emerald-300">
                  Trained-From-Scratch PyTorch Neural Stack ({rag.scratch_eval.model_version})
                </span>
                <span className="font-mono text-[11px] text-slate-300">
                  Zero Pre-Trained Weights: {String(rag.scratch_eval.zero_pretrained_weights)} · {rag.scratch_eval.device_name}
                </span>
              </div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <span className="text-slate-400 block">Bi-Encoder R@1 / R@5</span>
                  <span className="text-base font-bold font-mono text-sky-400">
                    {((rag.scratch_eval.retrieval?.bi_encoder_1024?.recall_at_1 ?? 0) * 100).toFixed(1)}% / {((rag.scratch_eval.retrieval?.bi_encoder_1024?.recall_at_5 ?? 0) * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <span className="text-slate-400 block">Intent Router Acc / Macro-F1</span>
                  <span className="text-base font-bold font-mono text-emerald-400">
                    {((rag.scratch_eval.intent_router?.neural_router?.accuracy ?? 0) * 100).toFixed(1)}% / {((rag.scratch_eval.intent_router?.neural_router?.macro_f1 ?? 0) * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <span className="text-slate-400 block">Cross-Encoder ROC-AUC</span>
                  <span className="text-base font-bold font-mono text-sky-400">
                    {Number(rag.scratch_eval.cross_encoder?.val_auc ?? rag.scratch_eval.cross_encoder?.neural_cross_encoder?.roc_auc ?? 0).toFixed(4)}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <span className="text-slate-400 block">Pointer-Gen Val PPL</span>
                  <span className="text-base font-bold font-mono text-emerald-400">
                    {Number(rag.scratch_eval.pointer_generator?.val_perplexity ?? 0).toFixed(2)}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Eval Metrics */}
          {rag.eval_summary && (
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
              <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400 block">Citation Validity</span>
                <span className="text-lg font-bold font-mono text-emerald-400">
                  {(rag.eval_summary.citation_validity_rate * 100).toFixed(1)}%
                </span>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400 block">Strict Doc Hit Rate</span>
                <span className="text-lg font-bold font-mono text-sky-400">
                  {(rag.eval_summary.retrieval_hit_rate * 100).toFixed(1)}% ({rag.eval_summary.retrieval_expected_doc_hits}/{rag.eval_summary.in_scope_total})
                </span>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400 block">Out-of-Scope Fallback</span>
                <span className="text-lg font-bold font-mono text-emerald-400">
                  {rag.eval_summary.out_of_scope_passed}/{rag.eval_summary.out_of_scope_total}
                </span>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400 block">Adversarial Guard</span>
                <span className="text-lg font-bold font-mono text-emerald-400">
                  {rag.eval_summary.adversarial_passed}/{rag.eval_summary.adversarial_total}
                </span>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400 block">Median / p95 Latency</span>
                <span className="text-sm font-bold font-mono text-white">
                  {rag.eval_summary.all_queries_median_latency_ms}ms / {rag.eval_summary.all_queries_p95_latency_ms}ms
                </span>
              </div>
            </div>
          )}

          {/* Live Clinical RAG Test Query Console */}
          <div className="p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3">
            <h4 className="text-sm font-bold text-white flex items-center gap-2">
              <Search className="w-4 h-4 text-sky-400" />
              Live Clinical Guideline Assistant Verification Console
            </h4>
            <form onSubmit={handleRunLiveRag} className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={ragQuery}
                onChange={(e) => setRagQuery(e.target.value)}
                placeholder="Ask a CCRAS clinical query, out-of-scope query, or test PII rejection..."
                className="flex-1 px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white"
              />
              <button
                type="submit"
                disabled={ragLoading}
                className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-bold text-white cursor-pointer"
              >
                {ragLoading ? "Querying..." : "Run Live Query"}
              </button>
            </form>
            {ragError && (
              <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-700 text-xs text-rose-200 flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>{ragError}</span>
              </div>
            )}
            {ragResult && (
              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-xs space-y-2">
                <div className="flex flex-wrap gap-2 font-mono text-[11px] text-slate-400">
                  <span>Outcome: <strong className="text-emerald-400">{ragResult.outcome}</strong></span>
                  <span>Model: <strong className="text-sky-300">{ragResult.model_version}</strong></span>
                  <span>Fallback: {String(ragResult.is_fallback)}</span>
                </div>
                <MarkdownMessage content={ragResult.answer} tone="dark" className="text-slate-100 leading-relaxed" />
                {ragResult.citations?.length > 0 && (
                  <div className="pt-2 border-t border-slate-800 space-y-1">
                    <span className="text-[11px] font-bold text-slate-400">Verified Citations:</span>
                    {ragResult.citations.map((c: any, idx: number) => (
                      <div key={idx} className="text-[11px] text-sky-300 font-mono">
                        • {c.document_title} (§ {c.section}{c.page_label ? `, ${c.page_label}` : ""})
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: RTX 3050 Execution & Governance */}
      {activeTab === "execution" && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3 text-xs">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Cpu className="w-4 h-4 text-emerald-400" />
                Local RTX 3050 GPU &amp; Serving Runtime Status
              </h3>
              <div className="space-y-2 font-mono">
                <div className="flex justify-between">
                  <span className="text-slate-400">Training Device:</span>
                  <span className="text-emerald-300">{selectedModel?.device_name || "NVIDIA GeForce RTX 3050 6GB Laptop GPU"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">CUDA Version:</span>
                  <span className="text-white">{selectedModel?.cuda_version || "13.2"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Isolated ai_service:</span>
                  <span className={hubData?.ai_service?.reachable ? "text-emerald-400" : "text-amber-300"}>
                    {hubData?.ai_service?.reachable ? `Healthy (${hubData?.ai_service?.models?.length || 0} loaded)` : "Checking / Offline"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Latest Kill-Switch Drill:</span>
                  <span className="text-emerald-300">
                    {safety.latest_drill?.fallback_verified ? "Verified (Offline Tested)" : "Pending"}
                  </span>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3 text-xs">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Shield className="w-4 h-4 text-sky-400" />
                Governance &amp; Recent AI Audit Events
              </h3>
              <div className="space-y-1.5 max-h-44 overflow-y-auto">
                {(safety.recent_events || []).map((ev: any) => (
                  <div
                    key={ev.sequence_num}
                    className="p-2 rounded-lg bg-slate-950 border border-slate-800 flex justify-between items-center text-[11px]"
                  >
                    <span className="font-mono text-sky-300">#{ev.sequence_num} · {ev.action}</span>
                    <span className="text-slate-400">{ev.new_value?.version || ev.entity_type}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-white">Reproducible Local Training &amp; Import Commands</h3>
            {[
              {
                label: "Train NIMHANS BPI (880 rows) on RTX 3050",
                cmd: ".\\.venv\\Scripts\\python.exe .\\ai_service\\college_gpu_bundle\\train_prakriti_ann.py --csv .\\datasets\\ready_for_ayursutra\\ayursutra_prakriti_nimhans_dominant_880.csv --form .\\datasets\\ready_for_ayursutra\\form_nimhans_bpi_v1.json --output-dir .\\ai_service\\artifacts --model-version v1.0.0-nimhans --epochs 60 --seed 42",
              },
              {
                label: "Train CSIR-IGIB Clean (147 rows, 132 traits) on RTX 3050",
                cmd: ".\\.venv\\Scripts\\python.exe .\\ai_service\\college_gpu_bundle\\train_prakriti_ann.py --csv .\\datasets\\ready_for_ayursutra\\ayursutra_prakriti_csir_147.csv --form .\\datasets\\ready_for_ayursutra\\form_csir_prakriti_v1.json --output-dir .\\ai_service\\artifacts --model-version v1.0.0-csir --min-rows 100 --min-per-class 30 --epochs 80 --seed 42",
              },
              {
                label: "Import Candidate into SHADOW Mode",
                cmd: ".\\.venv\\Scripts\\python.exe -m ai_service.cli.import_trained_model --artifact-dir .\\ai_service\\artifacts\\v1.0.0-nimhans --form-json .\\datasets\\ready_for_ayursutra\\form_nimhans_bpi_v1.json",
              },
            ].map((item) => (
              <div key={item.label} className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-300">{item.label}</span>
                  <button
                    type="button"
                    onClick={() => handleCopyCommand(item.cmd)}
                    className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[10px] font-bold text-sky-300 inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Copy className="w-3 h-3" /> Copy
                  </button>
                </div>
                <pre className="text-[11px] font-mono text-emerald-300 overflow-x-auto whitespace-pre-wrap break-all">
                  {item.cmd}
                </pre>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Dataset Schema Inspect Modal */}
      {inspectDataset && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-xl w-full p-5 space-y-4 text-xs">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <h4 className="font-bold text-sm text-white">{inspectDataset.name} Schema</h4>
                <span className="font-mono text-[11px] text-sky-400">
                  {inspectDataset.form_version} · {inspectDataset.question_count} features ({inspectDataset.feature_range})
                </span>
              </div>
              <button
                type="button"
                onClick={() => setInspectDataset(null)}
                className="p-1 text-slate-400 hover:text-white cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="font-mono text-[11px] text-slate-400 break-all">
              SHA-256: {inspectDataset.sha256_hash || "N/A"}
            </div>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {(inspectDataset.sample_fields || []).map((f: any) => (
                <div key={f.code} className="p-2 rounded-lg bg-slate-950 border border-slate-800 flex justify-between gap-2">
                  <span>
                    <strong className="font-mono text-sky-300">{f.code}</strong>: {f.label}
                  </span>
                  <span className="font-mono text-slate-400 text-[10px]">
                    [{(f.options || []).join(", ")}]
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
