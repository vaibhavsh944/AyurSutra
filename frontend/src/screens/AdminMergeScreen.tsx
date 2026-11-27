import React, { useState, useEffect, useCallback } from "react";
import {
  Users,
  GitMerge,
  Undo2,
  Clock,
  RefreshCw,
} from "lucide-react";

interface MergeRecord {
  merge_id: string;
  survivor_uhid: string;
  retiring_uhid: string;
  reason: string;
  is_undone: boolean;
  created_at: string;
  undone_at?: string;
  moved_record_ids: Record<string, string[]>;
}

interface TemporaryPatient {
  uhid: string;
  name: string;
  gender: string;
  estimated_age_years?: number;
  village?: string;
  masked_phone?: string;
  created_at: string;
}

interface DuplicateDecision {
  id: string;
  patient_uhid: string;
  matched_uhid: string;
  score: number;
  choice: string;
  reason: string;
  user_id: string;
  created_at: string;
}

export const AdminMergeScreen: React.FC = () => {
  const [activeSection, setActiveSection] = useState<"merges" | "temp" | "duplicates">("merges");

  // Merge Form
  const [survivorUhid, setSurvivorUhid] = useState("");
  const [retiringUhid, setRetiringUhid] = useState("");
  const [reason, setReason] = useState("");
  const [merging, setMerging] = useState(false);
  const [msg, setMsg] = useState<{ text: string; isError: boolean } | null>(null);

  // Data
  const [mergesList, setMergesList] = useState<MergeRecord[]>([]);
  const [tempPatients, setTempPatients] = useState<TemporaryPatient[]>([]);
  const [duplicates, setDuplicates] = useState<DuplicateDecision[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchMerges = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/v1/admin/merges");
      if (res.ok) setMergesList(await res.json());
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchTempPatients = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/admin/temporary-patients");
      if (res.ok) setTempPatients(await res.json());
    } catch {
      // ignore
    }
  }, []);

  const fetchDuplicates = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/admin/duplicates/review");
      if (res.ok) setDuplicates(await res.json());
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    fetchMerges();
    fetchTempPatients();
    fetchDuplicates();
  }, [fetchMerges, fetchTempPatients, fetchDuplicates]);

  // Execute Merge
  const handleMerge = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!survivorUhid.trim() || !retiringUhid.trim() || !reason.trim()) {
      setMsg({ text: "All fields are required.", isError: true });
      return;
    }
    if (survivorUhid.trim() === retiringUhid.trim()) {
      setMsg({ text: "Survivor and Retiring UHID cannot be the same.", isError: true });
      return;
    }

    setMerging(true);
    setMsg(null);
    try {
      const res = await fetch("/api/v1/admin/merges", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          survivor_uhid: survivorUhid.trim(),
          retiring_uhid: retiringUhid.trim(),
          reason: reason.trim(),
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Merge failed");
      }

      setMsg({
        text: `Patients merged successfully! ${retiringUhid} is now an alias of ${survivorUhid}.`,
        isError: false,
      });
      setSurvivorUhid("");
      setRetiringUhid("");
      setReason("");
      fetchMerges();
      fetchTempPatients();
    } catch (err: unknown) {
      setMsg({
        text: err instanceof Error ? err.message : "Failed to merge records.",
        isError: true,
      });
    } finally {
      setMerging(false);
    }
  };

  // Undo Merge
  const handleUndo = async (mergeId: string) => {
    const undoReason = prompt("Please enter mandatory reason for reversing this merge:");
    if (!undoReason || !undoReason.trim()) return;

    try {
      const res = await fetch(`/api/v1/admin/merges/${mergeId}/undo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: undoReason.trim() }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Unmerge failed");
      }

      setMsg({ text: "Merge reversed successfully. All records restored.", isError: false });
      fetchMerges();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to undo merge.");
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="bg-slate-900 text-white rounded-2xl p-6 border border-slate-800 shadow-md flex items-center justify-between">
        <div>
          <span className="text-xs font-mono uppercase tracking-wider text-emerald-400 font-semibold">
            PRD Section 5.5 · Patient Merge &amp; Reversible Unmerge
          </span>
          <h2 className="text-xl font-bold mt-1">Patient Merges &amp; Duplicate Governance</h2>
          <p className="text-xs text-slate-300 mt-1 max-w-2xl">
            Atomic merge re-points visits, contacts, attendants, consents and addresses. Retiring UHID becomes alias.
            Exact unmerge reversal available within 30 days. Masked phones for non-reception admin view.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            fetchMerges();
            fetchTempPatients();
            fetchDuplicates();
          }}
          className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 rounded-lg text-xs font-semibold flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {msg && (
        <div
          className={`p-3.5 rounded-xl border text-xs flex items-center justify-between ${
            msg.isError
              ? "bg-red-50 text-red-800 border-red-200 dark:bg-red-950/40 dark:text-red-200 dark:border-red-800"
              : "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800"
          }`}
        >
          <span>{msg.text}</span>
          <button type="button" onClick={() => setMsg(null)} className="font-bold">
            &times;
          </button>
        </div>
      )}

      {/* Sub navigation */}
      <div className="flex gap-2 border-b border-slate-200 dark:border-slate-800 pb-2 text-xs font-semibold">
        <button
          type="button"
          onClick={() => setActiveSection("merges")}
          className={`px-3 py-1.5 rounded-lg transition-colors flex items-center gap-1.5 ${
            activeSection === "merges"
              ? "bg-emerald-800 text-white"
              : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
          }`}
        >
          <GitMerge className="w-3.5 h-3.5" />
          Merge Tool &amp; History ({mergesList.length})
        </button>

        <button
          type="button"
          onClick={() => setActiveSection("temp")}
          className={`px-3 py-1.5 rounded-lg transition-colors flex items-center gap-1.5 ${
            activeSection === "temp"
              ? "bg-emerald-800 text-white"
              : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          Temporary Records &gt; 24h ({tempPatients.length})
        </button>

        <button
          type="button"
          onClick={() => setActiveSection("duplicates")}
          className={`px-3 py-1.5 rounded-lg transition-colors flex items-center gap-1.5 ${
            activeSection === "duplicates"
              ? "bg-emerald-800 text-white"
              : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          Duplicate Decisions Review ({duplicates.length})
        </button>
      </div>

      {/* Section 1: Merge Tool & History */}
      {activeSection === "merges" && (
        <div className="space-y-6">
          {/* New Merge Form */}
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-5 shadow-xs space-y-4">
            <h3 className="font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
              <GitMerge className="w-4 h-4 text-emerald-600" />
              Perform New Patient Merge
            </h3>
            <form onSubmit={handleMerge} className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Surviving UHID (Retains all records) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. AS-260101-0001-0"
                  value={survivorUhid}
                  onChange={(e) => setSurvivorUhid(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-xs"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Retiring Duplicate UHID (Becomes alias) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. AS-260101-0002-0"
                  value={retiringUhid}
                  onChange={(e) => setRetiringUhid(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-xs"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Merge Reason Code / Details *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Accidental duplicate registration at Counter 2"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-xs"
                />
              </div>

              <div className="md:col-span-3 pt-1">
                <button
                  type="submit"
                  disabled={merging}
                  className="px-6 py-2 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white font-bold rounded-lg text-xs shadow-xs"
                >
                  {merging ? "Executing Atomic Merge..." : "Execute Reversible Merge"}
                </button>
              </div>
            </form>
          </div>

          {/* Merge History Table */}
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-xs overflow-hidden">
            <div className="px-4 py-3 bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300">
              Merge History &amp; 30-Day Reversal Window
            </div>
            {mergesList.length === 0 ? (
              <div className="p-6 text-center text-slate-400 text-xs">No merges recorded yet.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-900/40 text-slate-500 font-semibold border-b border-slate-100 dark:border-slate-800">
                    <tr>
                      <th className="py-2.5 px-4">Surviving UHID</th>
                      <th className="py-2.5 px-4">Retiring (Alias) UHID</th>
                      <th className="py-2.5 px-4">Reason</th>
                      <th className="py-2.5 px-4">Date</th>
                      <th className="py-2.5 px-4">Status</th>
                      <th className="py-2.5 px-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {mergesList.map((m) => (
                      <tr key={m.merge_id} className="hover:bg-slate-50/50">
                        <td className="py-2.5 px-4 font-mono font-bold text-emerald-700 dark:text-emerald-400">
                          {m.survivor_uhid}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-slate-500 line-through">
                          {m.retiring_uhid}
                        </td>
                        <td className="py-2.5 px-4 text-slate-700 dark:text-slate-300">{m.reason}</td>
                        <td className="py-2.5 px-4 text-slate-500 font-mono text-[11px]">
                          {new Date(m.created_at).toLocaleDateString()}
                        </td>
                        <td className="py-2.5 px-4">
                          {m.is_undone ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 dark:bg-slate-800 text-slate-500">
                              REVERSED
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-200">
                              ACTIVE MERGE
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {!m.is_undone && (
                            <button
                              type="button"
                              onClick={() => handleUndo(m.merge_id)}
                              className="px-2.5 py-1 text-xs text-rose-600 hover:text-rose-700 border border-rose-200 dark:border-rose-900 rounded hover:bg-rose-50"
                            >
                              <Undo2 className="w-3.5 h-3.5 inline mr-1" />
                              Undo Merge
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Section 2: Temporary Emergency Records */}
      {activeSection === "temp" && (
        <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-xs overflow-hidden">
          <div className="px-4 py-3 bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300">
            Emergency Temporary Records Older Than 24 Hours (PRD Section 4.7)
          </div>
          {tempPatients.length === 0 ? (
            <div className="p-6 text-center text-slate-400 text-xs">
              No temporary records older than 24 hours.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 dark:bg-slate-900/40 text-slate-500 font-semibold border-b border-slate-100 dark:border-slate-800">
                  <tr>
                    <th className="py-2.5 px-4">UHID</th>
                    <th className="py-2.5 px-4">Temporary Name</th>
                    <th className="py-2.5 px-4">Age / Gender</th>
                    <th className="py-2.5 px-4">Village</th>
                    <th className="py-2.5 px-4">Masked Mobile</th>
                    <th className="py-2.5 px-4">Created At</th>
                    <th className="py-2.5 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {tempPatients.map((tp) => (
                    <tr key={tp.uhid} className="hover:bg-slate-50/50">
                      <td className="py-2.5 px-4 font-mono font-bold text-amber-700 dark:text-amber-400">
                        {tp.uhid}
                      </td>
                      <td className="py-2.5 px-4 font-semibold text-slate-800 dark:text-white">
                        {tp.name}
                      </td>
                      <td className="py-2.5 px-4 text-slate-500">
                        {tp.gender} · {tp.estimated_age_years ? `${tp.estimated_age_years}y` : "Age unknown"}
                      </td>
                      <td className="py-2.5 px-4 text-slate-500">{tp.village || "Unknown"}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-500">{tp.masked_phone || "No phone"}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px] text-slate-400">
                        {new Date(tp.created_at).toLocaleString()}
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        <button
                          type="button"
                          onClick={() => {
                            setRetiringUhid(tp.uhid);
                            setActiveSection("merges");
                          }}
                          className="px-2.5 py-1 text-xs text-emerald-700 border border-emerald-300 rounded hover:bg-emerald-50"
                        >
                          Merge into Permanent
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Section 3: Duplicate Decisions Review */}
      {activeSection === "duplicates" && (
        <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-xs overflow-hidden">
          <div className="px-4 py-3 bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300">
            Duplicate Decisions Recorded by Reception (PRD Section 5.3)
          </div>
          {duplicates.length === 0 ? (
            <div className="p-6 text-center text-slate-400 text-xs">
              No duplicate decisions recorded.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 dark:bg-slate-900/40 text-slate-500 font-semibold border-b border-slate-100 dark:border-slate-800">
                  <tr>
                    <th className="py-2.5 px-4">New UHID</th>
                    <th className="py-2.5 px-4">Matched UHID</th>
                    <th className="py-2.5 px-4">Match Score</th>
                    <th className="py-2.5 px-4">Decision Choice</th>
                    <th className="py-2.5 px-4">Reason Recorded</th>
                    <th className="py-2.5 px-4">Staff User ID</th>
                    <th className="py-2.5 px-4">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {duplicates.map((d) => (
                    <tr key={d.id} className="hover:bg-slate-50/50">
                      <td className="py-2.5 px-4 font-mono font-bold text-teal-700 dark:text-teal-400">
                        {d.patient_uhid}
                      </td>
                      <td className="py-2.5 px-4 font-mono text-slate-600 dark:text-slate-300">
                        {d.matched_uhid}
                      </td>
                      <td className="py-2.5 px-4 font-bold text-amber-600">
                        {d.score} / 100
                      </td>
                      <td className="py-2.5 px-4">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200">
                          {d.choice}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-slate-600 dark:text-slate-300">{d.reason}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-400">{d.user_id}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px] text-slate-400">
                        {new Date(d.created_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
