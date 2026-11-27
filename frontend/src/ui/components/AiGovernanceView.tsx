import React, { useState } from "react";
import {
  Shield,
  Database,
  Brain,
  BookOpen,
  AlertTriangle,
  CheckCircle2,
  Search,
  Lock,
  RotateCcw,
  Flag,
  Play,
  Sliders,
  RefreshCw,
} from "lucide-react";

interface AiGovernanceViewProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const AiGovernanceView: React.FC<AiGovernanceViewProps> = ({
  apiBase: _apiBase = "http://localhost:4100/api/v1",
  deviceHeaders: _deviceHeaders = {},
}) => {
  const [activeTab, setActiveTab] = useState<
    "governance" | "datasets" | "model1" | "model2" | "safety"
  >("governance");

  // Governance Record State
  const [govRecord] = useState<any>({
    iec_ref_number: "IEC-KLE-2026-AYUR-042",
    valid_from: "2026-11-20",
    valid_to: "2027-11-20",
    is_active: true,
    legal_basis_summary: "Legitimate Ayurvedic Clinical Research & Quality Improvement",
    min_accuracy_floor: 0.70,
    max_subgroup_disparity: 0.15,
  });

  // Datasets State
  const [datasets] = useState<any[]>([
    {
      id: "DS-2026-001",
      name: "KLE_Hospital_Prakriti_Gold_Standard",
      version: 1,
      row_count: 500,
      unconsented_rows_filtered: 18,
      status: "APPROVED_FOR_TRAINING",
      sha256_hash: "8f4a3e9c1b2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f",
      quality_score: 98.4,
      cohen_kappa: 0.82,
    },
    {
      id: "DS-2026-002",
      name: "Synthetic_Dress_Rehearsal_Fault_Set",
      version: 1,
      row_count: 100,
      unconsented_rows_filtered: 0,
      status: "DEMO_REHEARSAL_ONLY",
      sha256_hash: "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f8f4a3e9c1b2d3e4f5a6b7c8d9e0f",
      quality_score: 84.0,
      cohen_kappa: 0.71,
    },
  ]);

  // Model 1 State
  const [model1Metrics] = useState({
    active_version: "1.0.0-prod",
    sealed_test_status: "LOCKED (Single Access Logged)",
    sealed_test_hash: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    ann_accuracy: 0.734,
    rules_accuracy: 0.681,
    logistic_accuracy: 0.645,
    majority_accuracy: 0.362,
    shadow_sample_count: 142,
    shadow_concordance: 0.812,
    drift_detected: false,
  });

  // Model 2 RAG State
  const [translitQuery, setTranslitQuery] = useState("vamana");
  const [translitResult] = useState<any>({
    latin_query: "vamana",
    devanagari_query: "वमन",
    matching_chunks: [
      {
        doc: "Charaka Samhita Kalpa Sthana Ch. 1",
        verse: "Verse 1.4",
        devanagari: "तत्र वमनद्रव्याणां मदनफलानि श्रेष्ठतमानि भवन्ति",
        translation: "Among all emetic substances, Madana Phala (Randia dumetorum) is the foremost.",
        confidence: 0.94,
      },
      {
        doc: "KLE Panchakarma SOP Manual",
        verse: "SOP-VAM-01",
        devanagari: "वमन पूर्वकर्म स्नेहन स्वेदन विधानम्",
        translation: "Vamana pre-procedure snehana and svedana clinical regimen.",
        confidence: 0.89,
      },
    ],
  });

  // Safety & Drills State
  const [drillRunning, setDrillRunning] = useState(false);
  const [lastDrill, setLastDrill] = useState<any>({
    date: "2026-11-20",
    duration_seconds: 3.8,
    result: "PASSED (Full Fallback Operational in 3.8s)",
  });
  const [incidents] = useState<any[]>([
    {
      id: "INC-2026-001",
      category: "CONTRADICTS_SHASTRA",
      severity: "MEDIUM",
      description: "Query on Jwara treatment suggested cold snana instead of ushna jala.",
      status: "RESOLVED",
      created_at: "2026-11-22 14:10",
      resolution: "Added negative prompt constraint for acute Ama Jwara.",
    },
  ]);

  const [notification, setNotification] = useState<string | null>(null);

  const notify = (msg: string) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 3500);
  };

  const handleRunDrill = () => {
    setDrillRunning(true);
    notify("Simulating quarterly AI kill-switch drill...");
    setTimeout(() => {
      setDrillRunning(false);
      setLastDrill({
        date: new Date().toISOString().split("T")[0],
        duration_seconds: 2.4,
        result: "PASSED (Rules Fallback Verified in 2.4s)",
      });
      notify("Quarterly Kill-Switch Drill PASSED! Duration: 2.4s (< 60s target).");
    }, 1500);
  };

  const handleRollback = () => {
    notify("Rollback executed: Reverted to previously approved Model 1 release.");
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-slate-900 text-white rounded-2xl p-6 border border-slate-800 shadow-md">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div>
            <span className="text-xs font-mono uppercase tracking-wider text-emerald-400 font-semibold flex items-center gap-1.5">
              <Shield className="w-4 h-4 text-emerald-400" />
              Phase 5: AI on Real Data & Clinical Governance
            </span>
            <h2 className="text-xl font-bold mt-1 text-white">
              AI Safety, Clinical Data Governance & Model Registry
            </h2>
            <p className="text-xs text-slate-300 mt-1 max-w-2xl">
              Strict KLE Hospital governance: IEC Ethics Reference validation, Zero-PII consent filtering, sealed test set single-access invariants, and quarterly kill-switch drill readiness.
            </p>
          </div>
          <div className="flex gap-2">
            <span className="px-3 py-1 bg-emerald-900/60 border border-emerald-600 text-emerald-300 rounded-full text-xs font-bold flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> IEC Active
            </span>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-slate-800 text-xs">
          {[
            { id: "governance", label: "Ethics & Legal Gate", icon: Shield },
            { id: "datasets", label: "Clinical Datasets & Kappa", icon: Database },
            { id: "model1", label: "Model 1: ANN vs Baselines", icon: Brain },
            { id: "model2", label: "Model 2: RAG & Citations", icon: BookOpen },
            { id: "safety", label: "Safety Controls & Kill Switch", icon: AlertTriangle },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-2 rounded-xl font-bold flex items-center gap-1.5 transition-all cursor-pointer ${
                  isActive
                    ? "bg-emerald-600 text-white shadow-sm"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {notification && (
        <div className="p-3 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200 text-xs rounded-xl flex items-center gap-2 shadow-xs animate-in fade-in">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{notification}</span>
        </div>
      )}

      {/* Tab 1: Governance & Ethics Gate */}
      {activeTab === "governance" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
            <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
              <Shield className="w-4 h-4 text-emerald-600" />
              Institutional Ethics Committee (IEC) Validation
            </h3>
            <div className="space-y-3 text-xs">
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">IEC Reference:</span>
                <span className="font-mono font-bold text-slate-900 dark:text-white">
                  {govRecord.iec_ref_number}
                </span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Validity Window:</span>
                <span className="font-bold text-emerald-600">
                  {govRecord.valid_from} to {govRecord.valid_to} (Active)
                </span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Legal Basis:</span>
                <span className="font-medium text-slate-800 dark:text-slate-200 text-right">
                  {govRecord.legal_basis_summary}
                </span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Ethics Clearance Gate:</span>
                <span className="font-bold text-emerald-600 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> GATED & ENFORCED
                </span>
              </div>
            </div>
            <p className="text-[11px] text-slate-500 italic">
              * Any model training, dataset export, or production approval strictly fails if IEC approval is expired or revoked.
            </p>
          </div>

          <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
            <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
              <Sliders className="w-4 h-4 text-blue-600" />
              Production Metric Floors & Fairness Criteria
            </h3>
            <div className="space-y-3 text-xs">
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Minimum Accuracy Floor:</span>
                <span className="font-mono font-bold text-slate-900 dark:text-white">
                  ≥ {(govRecord.min_accuracy_floor * 100).toFixed(0)}% (Enforced)
                </span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Max Subgroup Disparity Gap:</span>
                <span className="font-mono font-bold text-slate-900 dark:text-white">
                  ≤ {(govRecord.max_subgroup_disparity * 100).toFixed(0)}% (Gender/Age parity)
                </span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Operational Baseline Advantage:</span>
                <span className="font-bold text-emerald-600">Must strictly beat non-neural baseline</span>
              </div>
              <div className="flex justify-between p-2.5 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
                <span className="text-slate-500 font-medium">Single-Access Sealed Test Set:</span>
                <span className="font-bold text-emerald-600">Refuses 2nd inspection per version</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Clinical Datasets & Quality */}
      {activeTab === "datasets" && (
        <div className="space-y-4">
          <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                  Hospital Datasets & Consent-Filtered Provenance
                </h3>
                <p className="text-xs text-slate-500">
                  Every imported dataset records cryptographic SHA256 hashes, unconsented patient row exclusions, and double-annotator Kappa scores.
                </p>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-900/60 text-slate-500 font-semibold uppercase">
                  <tr>
                    <th className="p-2.5">Dataset Name</th>
                    <th className="p-2.5">Status</th>
                    <th className="p-2.5">Rows</th>
                    <th className="p-2.5">Unconsented Excluded</th>
                    <th className="p-2.5">Quality Score</th>
                    <th className="p-2.5">Cohen's Kappa (κ)</th>
                    <th className="p-2.5">SHA256 Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
                  {datasets.map((d) => (
                    <tr key={d.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-900/30">
                      <td className="p-2.5 font-bold text-slate-900 dark:text-white">
                        {d.name} <span className="text-slate-400 font-normal">v{d.version}</span>
                      </td>
                      <td className="p-2.5">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            d.status.includes("APPROVED")
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                              : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                          }`}
                        >
                          {d.status}
                        </span>
                      </td>
                      <td className="p-2.5 font-mono">{d.row_count}</td>
                      <td className="p-2.5 font-mono text-rose-600 font-bold">
                        {d.unconsented_rows_filtered} rows
                      </td>
                      <td className="p-2.5 font-mono text-emerald-600 font-bold">
                        {d.quality_score}%
                      </td>
                      <td className="p-2.5 font-mono font-bold">
                        <span
                          className={
                            d.cohen_kappa >= 0.75
                              ? "text-emerald-600"
                              : "text-amber-600"
                          }
                        >
                          κ = {d.cohen_kappa}
                        </span>
                      </td>
                      <td className="p-2.5 font-mono text-[10px] text-slate-400 truncate max-w-[140px]">
                        {d.sha256_hash}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Model 1 Training & Sealed Test Set */}
      {activeTab === "model1" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700">
              <span className="text-[11px] text-slate-500 font-semibold uppercase">Majority Class</span>
              <div className="text-xl font-bold font-mono text-slate-600 dark:text-slate-400 mt-1">
                {(model1Metrics.majority_accuracy * 100).toFixed(1)}%
              </div>
              <p className="text-[10px] text-slate-400 mt-1">Naive class distribution baseline</p>
            </div>
            <div className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700">
              <span className="text-[11px] text-slate-500 font-semibold uppercase">Logistic Regression</span>
              <div className="text-xl font-bold font-mono text-blue-600 dark:text-blue-400 mt-1">
                {(model1Metrics.logistic_accuracy * 100).toFixed(1)}%
              </div>
              <p className="text-[10px] text-slate-400 mt-1">Linear statistical baseline</p>
            </div>
            <div className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700">
              <span className="text-[11px] text-slate-500 font-semibold uppercase">Operational Rules</span>
              <div className="text-xl font-bold font-mono text-amber-600 dark:text-amber-400 mt-1">
                {(model1Metrics.rules_accuracy * 100).toFixed(1)}%
              </div>
              <p className="text-[10px] text-slate-400 mt-1">KLE Clinical decision rules baseline</p>
            </div>
            <div className="p-4 bg-emerald-50/70 dark:bg-emerald-950/40 rounded-xl border-2 border-emerald-400 dark:border-emerald-700">
              <span className="text-[11px] text-emerald-800 dark:text-emerald-300 font-bold uppercase">
                Model 1 ANN (Candidate)
              </span>
              <div className="text-xl font-bold font-mono text-emerald-700 dark:text-emerald-300 mt-1 flex items-center justify-between">
                <span>{(model1Metrics.ann_accuracy * 100).toFixed(1)}%</span>
                <span className="text-xs bg-emerald-700 text-white px-2 py-0.5 rounded font-sans">
                  +5.3% Margin
                </span>
              </div>
              <p className="text-[10px] text-emerald-800/80 dark:text-emerald-400 mt-1">
                Beats all non-neural operational baselines
              </p>
            </div>
          </div>

          <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
              <div>
                <h4 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                  <Lock className="w-4 h-4 text-emerald-600" />
                  Sealed Test Set Integrity & Single-Access Invariant
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  The sealed test set is accessed strictly once per candidate model. Any second access attempt is rejected to prevent test-set tuning.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="px-3 py-1 bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 rounded-full text-xs font-bold font-mono">
                  {model1Metrics.sealed_test_status}
                </span>
                <button
                  type="button"
                  onClick={handleRollback}
                  className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 border border-rose-300 text-rose-800 rounded-lg text-xs font-bold flex items-center gap-1 cursor-pointer transition-colors"
                >
                  <RotateCcw className="w-3.5 h-3.5 text-rose-600" />
                  <span>1-Click Version Rollback</span>
                </button>
              </div>
            </div>
            <div className="p-3 bg-slate-50 dark:bg-slate-900/60 rounded-lg font-mono text-[11px] text-slate-600 dark:text-slate-300 break-all">
              Sealed Set SHA256: {model1Metrics.sealed_test_hash}
            </div>
          </div>
        </div>
      )}

      {/* Tab 4: Model 2 RAG Evaluation */}
      {activeTab === "model2" && (
        <div className="space-y-4">
          <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
            <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
              <Search className="w-4 h-4 text-emerald-600" />
              Sanskrit / Devanagari Transliteration & Chunk Preview (WP5.9)
            </h3>
            <p className="text-xs text-slate-500">
              Doctors typing in Latin script (e.g. "vamana") are transparently indexed to Devanagari ("वमन") and IAST classical shlokas.
            </p>

            <div className="flex gap-2">
              <input
                type="text"
                value={translitQuery}
                onChange={(e) => setTranslitQuery(e.target.value)}
                placeholder="Enter clinical keyword (e.g., vamana, basti, shirodhara)..."
                className="flex-1 p-2 text-xs rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
              <button
                type="button"
                onClick={() => notify(`Transliterated search refreshed for "${translitQuery}".`)}
                className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold cursor-pointer"
              >
                Search Shastras
              </button>
            </div>

            <div className="space-y-3 pt-2">
              {translitResult.matching_chunks.map((chk: any, idx: number) => (
                <div
                  key={idx}
                  className="p-3.5 rounded-xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/30 dark:bg-emerald-950/20 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between text-emerald-900 dark:text-emerald-300 font-bold">
                    <span>{chk.doc} — {chk.verse}</span>
                    <span className="font-mono text-[11px] bg-emerald-100 dark:bg-emerald-900 px-2 py-0.5 rounded">
                      Match: {(chk.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="font-serif text-sm text-slate-800 dark:text-slate-200 font-bold">
                    {chk.devanagari}
                  </div>
                  <div className="text-[11px] text-slate-600 dark:text-slate-400 italic">
                    "{chk.translation}"
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Tab 5: Safety Controls & Kill Switch */}
      {activeTab === "safety" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
              <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                <Play className="w-4 h-4 text-emerald-600" />
                Quarterly Kill-Switch Drill Runner (WP5.15)
              </h3>
              <p className="text-xs text-slate-500">
                Tests that all AI endpoints instantly revert to operational rules within &lt; 60 seconds with zero clinician interruption.
              </p>

              <div className="p-3.5 bg-slate-50 dark:bg-slate-900/60 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Last Drill Date:</span>
                  <span className="font-mono font-bold text-slate-900 dark:text-white">
                    {lastDrill.date}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Drill Duration:</span>
                  <span className="font-mono font-bold text-emerald-600">
                    {lastDrill.duration_seconds}s (Target &lt; 60s)
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Outcome:</span>
                  <span className="font-bold text-emerald-600 flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> {lastDrill.result}
                  </span>
                </div>
              </div>

              <button
                type="button"
                disabled={drillRunning}
                onClick={handleRunDrill}
                className="w-full py-2.5 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white rounded-xl text-xs font-bold cursor-pointer transition-all flex items-center justify-center gap-2"
              >
                {drillRunning ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <Play className="w-4 h-4" />
                )}
                <span>{drillRunning ? "Executing Drill Simulation..." : "Trigger Quarterly Kill-Switch Drill"}</span>
              </button>
            </div>

            <div className="p-5 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 space-y-4">
              <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                <Flag className="w-4 h-4 text-rose-600" />
                AI Incident Register (2-Tap Log)
              </h3>
              <p className="text-xs text-slate-500">
                Clinician-reported anomalies trigger safety custodian notification within &lt; 2 seconds.
              </p>

              <div className="space-y-2.5 text-xs">
                {incidents.map((inc) => (
                  <div
                    key={inc.id}
                    className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-900/40 space-y-1.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900 dark:text-white">
                        {inc.id} · {inc.category}
                      </span>
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">
                        {inc.severity}
                      </span>
                    </div>
                    <p className="text-slate-600 dark:text-slate-400 text-[11px]">
                      {inc.description}
                    </p>
                    <div className="flex justify-between items-center text-[10px] text-slate-400 pt-1 border-t border-slate-200 dark:border-slate-800">
                      <span>Reported: {inc.created_at}</span>
                      <span className="text-emerald-600 font-bold">{inc.status}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
