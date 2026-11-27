import React, { useState, useEffect, useCallback } from "react";
import {
  Clock,
  Printer,
  UserX,
  AlertCircle,
  RefreshCw,
  Filter,
} from "lucide-react";

interface QueueItem {
  visit_id: string;
  patient_uhid: string;
  token_number: number;
  token_series: string;
  token_colour: string;
  token_symbol: string;
  service_code: string;
  status: string;
  check_in_time: string;
  waiting_minutes: number;
  alert_level: "NORMAL" | "AMBER" | "RED";
  patient_name?: string;
  patient_gender?: string;
  patient_age?: number;
  visit_type?: string;
}

export const LiveQueueScreen: React.FC = () => {
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [serviceFilter, setServiceFilter] = useState<string>("");
  const [counterFilter, setCounterFilter] = useState<string>("");
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const fetchQueue = useCallback(async () => {
    setLoading(true);
    try {
      let url = "/api/v1/queue?";
      if (serviceFilter) url += `service_code=${encodeURIComponent(serviceFilter)}&`;
      if (counterFilter) url += `counter_code=${encodeURIComponent(counterFilter)}&`;
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        setQueue(data);
      }
    } catch {
      // Offline or network error
    } finally {
      setLoading(false);
    }
  }, [serviceFilter, counterFilter]);

  useEffect(() => {
    fetchQueue();
    const interval = setInterval(fetchQueue, 10000); // Poll every 10s
    return () => clearInterval(interval);
  }, [fetchQueue]);

  const handleMarkLeft = async (visitId: string) => {
    if (!confirm("Are you sure you want to mark this patient as Left Without Seen?")) return;
    try {
      const res = await fetch(`/api/v1/visits/${visitId}/left`, { method: "POST" });
      if (res.ok) {
        setActionMsg(`Visit ${visitId} marked as Left Without Seen.`);
        fetchQueue();
      }
    } catch {
      alert("Failed to update status.");
    }
  };

  const handleReprint = async (visitId: string) => {
    try {
      const res = await fetch(`/api/v1/visits/${visitId}/reprint`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        setActionMsg(`Slip reprinted successfully (Total reprints: ${data.reprint_count}).`);
      }
    } catch {
      alert("Failed to reprint slip.");
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="bg-teal-900 text-white rounded-xl p-5 border border-teal-700 shadow-sm flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <span className="text-xs font-mono uppercase tracking-wider text-teal-300 font-semibold">
            PRD Section 6.3 · Real-Time OPD Queue
          </span>
          <h2 className="text-xl font-bold mt-0.5">Live Reception &amp; Token Queue</h2>
          <p className="text-xs text-teal-200 mt-1">
            Strict priority sorting: Emergency &gt; VIP &gt; Priority &gt; Regular OPD. Waiting timer turns amber at 10m, red at 20m.
          </p>
        </div>
        <button
          type="button"
          onClick={fetchQueue}
          disabled={loading}
          className="px-4 py-2 bg-teal-800 hover:bg-teal-700 text-white rounded-lg text-xs font-semibold flex items-center gap-2 border border-teal-600"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Queue
        </button>
      </div>

      {actionMsg && (
        <div className="p-3 bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-800 rounded-lg text-teal-800 dark:text-teal-200 text-xs flex items-center justify-between">
          <span>{actionMsg}</span>
          <button type="button" onClick={() => setActionMsg(null)} className="text-xs font-bold">
            &times;
          </button>
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-4 shadow-xs flex flex-wrap gap-4 items-center justify-between text-xs">
        <div className="flex items-center gap-3">
          <Filter className="w-4 h-4 text-slate-400" />
          <span className="font-semibold text-slate-700 dark:text-slate-300">Filter Queue:</span>
          <select
            value={serviceFilter}
            onChange={(e) => setServiceFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded"
          >
            <option value="">All Services</option>
            <option value="OPD_GENERAL">OPD General</option>
            <option value="OPD_PANCHAKARMA">OPD Panchakarma</option>
            <option value="OPD_KAYA_CHIKITSA">OPD Kaya Chikitsa</option>
            <option value="OPD_SHALYA">OPD Shalya Tantra</option>
          </select>

          <select
            value={counterFilter}
            onChange={(e) => setCounterFilter(e.target.value)}
            className="px-2.5 py-1.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded"
          >
            <option value="">All Counters</option>
            <option value="C1">Counter 1</option>
            <option value="C2">Counter 2</option>
          </select>
        </div>

        <div className="text-slate-500 font-medium">
          Active Waiting: <strong>{queue.length}</strong> patient(s)
        </div>
      </div>

      {/* Queue Table */}
      <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-xs overflow-hidden">
        {queue.length === 0 ? (
          <div className="p-8 text-center text-slate-400 text-sm">
            No active waiting patients in queue.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-900/60 text-slate-600 dark:text-slate-400 font-semibold border-b border-slate-200 dark:border-slate-700">
                <tr>
                  <th className="py-3 px-4">Token #</th>
                  <th className="py-3 px-4">Patient &amp; UHID</th>
                  <th className="py-3 px-4">Priority / Type</th>
                  <th className="py-3 px-4">Service</th>
                  <th className="py-3 px-4">Check-in Time</th>
                  <th className="py-3 px-4">Waiting Time</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {queue.map((item) => {
                  const isRed = item.alert_level === "RED";
                  const isAmber = item.alert_level === "AMBER";
                  const badgeColor = isRed
                    ? "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200"
                    : isAmber
                    ? "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                    : "bg-teal-50 text-teal-800 dark:bg-teal-950 dark:text-teal-200";

                  return (
                    <tr
                      key={item.visit_id}
                      className={`hover:bg-slate-50/60 dark:hover:bg-slate-700/40 transition-colors ${
                        isRed ? "bg-rose-50/20" : ""
                      }`}
                    >
                      <td className="py-3.5 px-4 font-bold text-base text-slate-900 dark:text-white">
                        <div className="flex items-center gap-2">
                          <span className="text-xl">#{item.token_number}</span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300">
                            {item.token_colour} / {item.token_symbol}
                          </span>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-900 dark:text-white">
                          {item.patient_name || "Patient"}
                        </div>
                        <div className="font-mono text-[11px] text-slate-500">
                          {item.patient_uhid}
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200 uppercase">
                          {item.visit_type || "OPD"}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 text-slate-700 dark:text-slate-300">
                        {item.service_code}
                      </td>

                      <td className="py-3.5 px-4 text-slate-500 font-mono text-[11px]">
                        {new Date(item.check_in_time).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </td>

                      <td className="py-3.5 px-4">
                        <span className={`px-2 py-1 rounded-full font-bold text-[11px] flex items-center gap-1 w-fit ${badgeColor}`}>
                          <Clock className="w-3 h-3" />
                          {item.waiting_minutes}m
                          {isRed && <AlertCircle className="w-3 h-3 text-rose-600" />}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 text-right space-x-1">
                        <button
                          type="button"
                          onClick={() => handleReprint(item.visit_id)}
                          title="Reprint 80mm Slip"
                          className="px-2.5 py-1 text-slate-600 hover:text-slate-900 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded hover:bg-slate-100"
                        >
                          <Printer className="w-3.5 h-3.5 inline mr-1" />
                          Reprint
                        </button>
                        <button
                          type="button"
                          onClick={() => handleMarkLeft(item.visit_id)}
                          title="Mark Left Without Seen"
                          className="px-2.5 py-1 text-rose-600 hover:text-rose-700 border border-rose-200 dark:border-rose-900 rounded hover:bg-rose-50"
                        >
                          <UserX className="w-3.5 h-3.5 inline mr-1" />
                          Left
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
