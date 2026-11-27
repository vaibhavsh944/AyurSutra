import React, { useState, useEffect, useCallback } from "react";
import {
  BarChart3,
  Calendar,
  AlertTriangle,
  Search,
  UserCheck,
  ShieldAlert,
  Filter,
} from "lucide-react";
import { useSizeClass } from "../ui/SizeClassContext";

interface DailyReportData {
  report_date: string;
  total_visits: number;
  new_patients: number;
  returning_patients: number;
  visits_by_type: Record<string, number>;
  visits_by_service: Record<string, number>;
  visits_by_payment_category: Record<string, number>;
  visits_by_counter: Record<string, number>;
  left_without_seen_count: number;
  voided_count: number;
  back_entered_count: number;
  downtime_share_percent: number;
  generated_at: string;
}

interface AuditReportData {
  from_date: string;
  to_date: string;
  total_registrations: number;
  demographic_edits_count: number;
  merges_count: number;
  unmerges_count: number;
  duplicate_decisions_count: number;
  back_entered_count: number;
  reconciliations_count: number;
  active_temporary_patients_count: number;
  demographic_edits: Array<{
    server_time: string;
    uhid: string;
    user_id: string;
    reason_code: string;
    changed_fields: string[];
  }>;
  duplicate_decisions: Array<{
    server_time: string;
    uhid: string;
    user_id: string;
    score: number;
    decision: string;
    reason: string;
  }>;
  generated_at: string;
}

interface SearchAnomalyData {
  from_date: string;
  to_date: string;
  total_searches: number;
  total_record_views: number;
  searches_by_user: Record<string, number>;
  views_by_user: Record<string, number>;
  repeated_patient_views: Array<{
    user_id: string;
    patient_uhid: string;
    view_count: number;
    last_viewed: string;
  }>;
  high_volume_searchers: Array<{
    user_id: string;
    search_count: number;
    avg_results: number;
  }>;
  zero_result_searches_count: number;
  generated_at: string;
}

export const ReportsScreen: React.FC = () => {
  const { isLargeText } = useSizeClass();
  const [activeTab, setActiveTab] = useState<"daily" | "audit" | "search_anomalies">("daily");

  const [reportDate, setReportDate] = useState(new Date().toISOString().slice(0, 10));
  const [fromDate, setFromDate] = useState(
    new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10)
  );
  const [toDate, setToDate] = useState(new Date().toISOString().slice(0, 10));

  const [dailyData, setDailyData] = useState<DailyReportData | null>(null);
  const [auditData, setAuditData] = useState<AuditReportData | null>(null);
  const [anomalyData, setAnomalyData] = useState<SearchAnomalyData | null>(null);

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchDailyReport = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/v1/reports/reception-daily?report_date=${reportDate}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to fetch reception daily report");
      }
      const data = await res.json();
      setDailyData(data);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Error fetching report");
    } finally {
      setLoading(false);
    }
  }, [reportDate]);

  const fetchAuditReport = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch(
        `/api/v1/reports/registration-audit?from_date=${fromDate}&to_date=${toDate}`
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to fetch registration audit report");
      }
      const data = await res.json();
      setAuditData(data);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Error fetching report");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate]);

  const fetchAnomalyReport = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch(
        `/api/v1/reports/search-patterns?from_date=${fromDate}&to_date=${toDate}`
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to fetch search pattern report");
      }
      const data = await res.json();
      setAnomalyData(data);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Error fetching report");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate]);

  useEffect(() => {
    if (activeTab === "daily") {
      void fetchDailyReport();
    } else if (activeTab === "audit") {
      void fetchAuditReport();
    } else if (activeTab === "search_anomalies") {
      void fetchAnomalyReport();
    }
  }, [activeTab, fetchDailyReport, fetchAuditReport, fetchAnomalyReport]);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-slate-900 text-white rounded-2xl p-6 border border-slate-800 shadow-md">
        <div className="flex items-center justify-between">
          <div>
            <span className="text-xs font-mono uppercase tracking-wider text-teal-400 font-semibold">
              Operational Reporting &amp; Audit Logs (WP1.11 · PRD Section 3 &amp; 11)
            </span>
            <h2 className={`font-bold mt-1 ${isLargeText ? "text-2xl" : "text-xl"}`}>
              Reception Reports &amp; Governance Audits
            </h2>
            <p className="text-xs text-slate-300 mt-1 max-w-2xl">
              Real-time daily desk volumes, demographic change audit trails, duplicate resolution records,
              and weekly search pattern analysis. Invariant: search queries are never logged.
            </p>
          </div>
          <span className="px-3 py-1 bg-slate-800 text-slate-200 border border-slate-700 rounded-full text-xs font-bold">
            WP1.11 Reports
          </span>
        </div>
      </div>

      {/* Navigation Sub-Tabs */}
      <div className="flex border-b border-slate-200 dark:border-slate-700 space-x-1">
        <button
          type="button"
          onClick={() => setActiveTab("daily")}
          className={`px-4 py-2.5 text-xs font-bold rounded-t-lg transition-colors flex items-center gap-2 border-b-2 ${
            activeTab === "daily"
              ? "border-teal-600 text-teal-700 dark:text-teal-400 bg-teal-50/50 dark:bg-teal-950/20"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <BarChart3 className="w-4 h-4" />
          Reception Daily Report (RECEPTION / ADMIN)
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("audit")}
          className={`px-4 py-2.5 text-xs font-bold rounded-t-lg transition-colors flex items-center gap-2 border-b-2 ${
            activeTab === "audit"
              ? "border-teal-600 text-teal-700 dark:text-teal-400 bg-teal-50/50 dark:bg-teal-950/20"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <UserCheck className="w-4 h-4" />
          Registration &amp; Edit Audit (ADMIN)
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("search_anomalies")}
          className={`px-4 py-2.5 text-xs font-bold rounded-t-lg transition-colors flex items-center gap-2 border-b-2 ${
            activeTab === "search_anomalies"
              ? "border-teal-600 text-teal-700 dark:text-teal-400 bg-teal-50/50 dark:bg-teal-950/20"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <ShieldAlert className="w-4 h-4" />
          Search Pattern Anomalies (ADMIN)
        </button>
      </div>

      {errorMsg && (
        <div className="bg-red-50 dark:bg-red-950/80 border border-red-300 dark:border-red-700 text-red-900 dark:text-red-100 px-4 py-3 rounded-xl text-sm flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-red-600 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* TAB 1: Reception Daily Report */}
      {activeTab === "daily" && (
        <div className="space-y-6">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex items-center justify-between shadow-xs">
            <div className="flex items-center gap-3">
              <Calendar className="w-4 h-4 text-slate-500" />
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">
                Report Date:
              </label>
              <input
                type="date"
                value={reportDate}
                onChange={(e) => setReportDate(e.target.value)}
                className="px-3 py-1.5 border rounded-lg text-xs bg-white dark:bg-slate-800 dark:border-slate-700"
              />
              <button
                type="button"
                onClick={() => void fetchDailyReport()}
                disabled={loading}
                className="px-3 py-1.5 bg-teal-600 text-white rounded-lg text-xs font-bold flex items-center gap-1 hover:bg-teal-700"
              >
                <Filter className="w-3.5 h-3.5" />
                {loading ? "Loading..." : "Refresh"}
              </button>
            </div>

            {dailyData && (
              <span className="text-xs text-slate-500 font-mono">
                Generated: {new Date(dailyData.generated_at).toLocaleTimeString()}
              </span>
            )}
          </div>

          {dailyData && (
            <>
              {/* Summary Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Total Visits</div>
                  <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
                    {dailyData.total_visits}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">New Patients</div>
                  <div className="text-2xl font-bold text-teal-600 mt-1">
                    {dailyData.new_patients}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Returning Patients</div>
                  <div className="text-2xl font-bold text-blue-600 mt-1">
                    {dailyData.returning_patients}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Left W/O Seen</div>
                  <div className="text-2xl font-bold text-amber-600 mt-1">
                    {dailyData.left_without_seen_count}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Back-Entered</div>
                  <div className="text-2xl font-bold text-purple-600 mt-1">
                    {dailyData.back_entered_count}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Downtime Share</div>
                  <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
                    {dailyData.downtime_share_percent}%
                  </div>
                </div>
              </div>

              {/* Categorization Grids */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                    Visits by Type
                  </h4>
                  <div className="space-y-2">
                    {Object.entries(dailyData.visits_by_type).map(([k, v]) => (
                      <div key={k} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 dark:border-slate-800">
                        <span className="font-semibold text-slate-700 dark:text-slate-300">{k}</span>
                        <span className="font-mono font-bold bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">{v}</span>
                      </div>
                    ))}
                    {Object.keys(dailyData.visits_by_type).length === 0 && (
                      <div className="text-xs text-slate-400 py-2">No visits registered on this date.</div>
                    )}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                    Visits by Counter
                  </h4>
                  <div className="space-y-2">
                    {Object.entries(dailyData.visits_by_counter).map(([k, v]) => (
                      <div key={k} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 dark:border-slate-800">
                        <span className="font-semibold text-slate-700 dark:text-slate-300">Counter {k}</span>
                        <span className="font-mono font-bold bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">{v}</span>
                      </div>
                    ))}
                    {Object.keys(dailyData.visits_by_counter).length === 0 && (
                      <div className="text-xs text-slate-400 py-2">No visits registered on this date.</div>
                    )}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                    Visits by Service
                  </h4>
                  <div className="space-y-2">
                    {Object.entries(dailyData.visits_by_service).map(([k, v]) => (
                      <div key={k} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 dark:border-slate-800">
                        <span className="font-semibold text-slate-700 dark:text-slate-300">{k}</span>
                        <span className="font-mono font-bold bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                    Visits by Payment Category
                  </h4>
                  <div className="space-y-2">
                    {Object.entries(dailyData.visits_by_payment_category).map(([k, v]) => (
                      <div key={k} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 dark:border-slate-800">
                        <span className="font-semibold text-slate-700 dark:text-slate-300">{k}</span>
                        <span className="font-mono font-bold bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 2: Registration & Audit Report */}
      {activeTab === "audit" && (
        <div className="space-y-6">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex items-center justify-between shadow-xs">
            <div className="flex items-center gap-3">
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">From:</label>
              <input
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
                className="px-3 py-1.5 border rounded-lg text-xs bg-white dark:bg-slate-800 dark:border-slate-700"
              />
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">To:</label>
              <input
                type="date"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
                className="px-3 py-1.5 border rounded-lg text-xs bg-white dark:bg-slate-800 dark:border-slate-700"
              />
              <button
                type="button"
                onClick={() => void fetchAuditReport()}
                disabled={loading}
                className="px-3 py-1.5 bg-teal-600 text-white rounded-lg text-xs font-bold flex items-center gap-1 hover:bg-teal-700"
              >
                <Filter className="w-3.5 h-3.5" />
                {loading ? "Loading..." : "Filter Audit"}
              </button>
            </div>
          </div>

          {auditData && (
            <>
              {/* Audit Summary Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">New Registrations</div>
                  <div className="text-2xl font-bold text-teal-600 mt-1">
                    {auditData.total_registrations}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Demographic Edits</div>
                  <div className="text-2xl font-bold text-amber-600 mt-1">
                    {auditData.demographic_edits_count}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Merges / Unmerges</div>
                  <div className="text-2xl font-bold text-blue-600 mt-1">
                    {auditData.merges_count} / {auditData.unmerges_count}
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Duplicate Decisions</div>
                  <div className="text-2xl font-bold text-purple-600 mt-1">
                    {auditData.duplicate_decisions_count}
                  </div>
                </div>
              </div>

              {/* Demographic Edits Table */}
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                  Demographic Updates Audit ({auditData.demographic_edits.length})
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono uppercase">
                      <tr>
                        <th className="px-3 py-2">Timestamp</th>
                        <th className="px-3 py-2">UHID</th>
                        <th className="px-3 py-2">User</th>
                        <th className="px-3 py-2">Reason</th>
                        <th className="px-3 py-2">Changed Fields</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {auditData.demographic_edits.map((item, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/50">
                          <td className="px-3 py-2 font-mono text-slate-500">
                            {new Date(item.server_time).toLocaleString()}
                          </td>
                          <td className="px-3 py-2 font-mono font-bold">{item.uhid}</td>
                          <td className="px-3 py-2">{item.user_id}</td>
                          <td className="px-3 py-2">
                            <span className="px-2 py-0.5 bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 rounded font-bold text-[10px]">
                              {item.reason_code}
                            </span>
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-600 dark:text-slate-400">
                            {item.changed_fields.join(", ") || "demographics"}
                          </td>
                        </tr>
                      ))}
                      {auditData.demographic_edits.length === 0 && (
                        <tr>
                          <td colSpan={5} className="px-3 py-4 text-center text-slate-400">
                            No demographic updates recorded in this date range.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Duplicate Decisions Table */}
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3">
                  Duplicate Decisions Audit ({auditData.duplicate_decisions.length})
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono uppercase">
                      <tr>
                        <th className="px-3 py-2">Timestamp</th>
                        <th className="px-3 py-2">UHID</th>
                        <th className="px-3 py-2">Score</th>
                        <th className="px-3 py-2">Decision</th>
                        <th className="px-3 py-2">User</th>
                        <th className="px-3 py-2">Reason</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {auditData.duplicate_decisions.map((item, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/50">
                          <td className="px-3 py-2 font-mono text-slate-500">
                            {new Date(item.server_time).toLocaleString()}
                          </td>
                          <td className="px-3 py-2 font-mono font-bold">{item.uhid}</td>
                          <td className="px-3 py-2 font-mono font-bold text-amber-600">
                            {item.score}/100
                          </td>
                          <td className="px-3 py-2 font-bold text-slate-800 dark:text-slate-200">
                            {item.decision}
                          </td>
                          <td className="px-3 py-2">{item.user_id}</td>
                          <td className="px-3 py-2 text-slate-500">{item.reason || "—"}</td>
                        </tr>
                      ))}
                      {auditData.duplicate_decisions.length === 0 && (
                        <tr>
                          <td colSpan={6} className="px-3 py-4 text-center text-slate-400">
                            No duplicate decisions recorded in this date range.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 3: Search Pattern & Anomaly Report */}
      {activeTab === "search_anomalies" && (
        <div className="space-y-6">
          {/* Privacy Guarantee Alert */}
          <div className="bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-700/60 rounded-xl p-4 text-xs text-emerald-900 dark:text-emerald-200 flex items-start gap-2">
            <Search className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
            <div>
              <span className="font-bold">Zero-PII Search Guarantee (PRD Section 5.1 &amp; 5.2):</span>
              {" "}Search queries, patient names, and phone numbers are strictly prohibited from appearing
              in log files, URLs, or audit streams. This report tracks volume, time distribution, and repeated
              views of individual UHIDs without recording what was searched.
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex items-center justify-between shadow-xs">
            <div className="flex items-center gap-3">
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">From:</label>
              <input
                type="date"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
                className="px-3 py-1.5 border rounded-lg text-xs bg-white dark:bg-slate-800 dark:border-slate-700"
              />
              <label className="text-xs font-bold text-slate-700 dark:text-slate-300">To:</label>
              <input
                type="date"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
                className="px-3 py-1.5 border rounded-lg text-xs bg-white dark:bg-slate-800 dark:border-slate-700"
              />
              <button
                type="button"
                onClick={() => void fetchAnomalyReport()}
                disabled={loading}
                className="px-3 py-1.5 bg-teal-600 text-white rounded-lg text-xs font-bold flex items-center gap-1 hover:bg-teal-700"
              >
                <Filter className="w-3.5 h-3.5" />
                {loading ? "Loading..." : "Scan Anomalies"}
              </button>
            </div>
          </div>

          {anomalyData && (
            <>
              {/* Summary Stats */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Total Patient Searches</div>
                  <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
                    {anomalyData.total_searches}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {anomalyData.zero_result_searches_count} zero-result queries
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Record Views</div>
                  <div className="text-2xl font-bold text-teal-600 mt-1">
                    {anomalyData.total_record_views}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    Patient detail records opened
                  </div>
                </div>

                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                  <div className="text-xs font-semibold text-slate-500">Repeated Lookup Flags</div>
                  <div
                    className={`text-2xl font-bold mt-1 ${
                      anomalyData.repeated_patient_views.length > 0 ? "text-amber-600" : "text-emerald-600"
                    }`}
                  >
                    {anomalyData.repeated_patient_views.length}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    Patients opened &ge;3 times by same user
                  </div>
                </div>
              </div>

              {/* Repeated Patient Lookups Table */}
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-xs">
                <h4 className="font-bold text-xs uppercase tracking-wider text-slate-500 mb-3 flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-amber-600" />
                  Flagged Repeated Patient Lookups (&ge;3 Views in Period)
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono uppercase">
                      <tr>
                        <th className="px-3 py-2">User ID</th>
                        <th className="px-3 py-2">Target Patient UHID</th>
                        <th className="px-3 py-2">View Count</th>
                        <th className="px-3 py-2">Last Viewed</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {anomalyData.repeated_patient_views.map((item, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/50">
                          <td className="px-3 py-2 font-mono font-bold text-slate-900 dark:text-white">
                            {item.user_id}
                          </td>
                          <td className="px-3 py-2 font-mono font-bold text-teal-600">
                            {item.patient_uhid}
                          </td>
                          <td className="px-3 py-2 font-mono font-bold text-amber-600">
                            {item.view_count} times
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-500">
                            {new Date(item.last_viewed).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                      {anomalyData.repeated_patient_views.length === 0 && (
                        <tr>
                          <td colSpan={4} className="px-3 py-4 text-center text-slate-400">
                            No suspicious repeated lookups detected in this date window.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
