import React, { useCallback, useEffect, useState } from "react";
import { ShieldAlert, RefreshCw } from "lucide-react";

interface AdminSurakshaClearancePanelProps {
  apiBase: string;
  deviceHeaders: Record<string, string>;
}

export const AdminSurakshaClearancePanel: React.FC<AdminSurakshaClearancePanelProps> = ({
  apiBase,
  deviceHeaders,
}) => {
  const [summary, setSummary] = useState<any>(null);
  const [billingRequired, setBillingRequired] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [aeRes, clrRes] = await Promise.all([
      fetch(`${apiBase}/adverse/register`, { headers: deviceHeaders, credentials: "include" }),
      fetch(`${apiBase}/ipd/settings/clearance`, { headers: deviceHeaders, credentials: "include" }),
    ]);
    if (aeRes.ok) setSummary(await aeRes.json());
    if (clrRes.ok) {
      const c = await clrRes.json();
      setBillingRequired(Boolean(c.require_billing_clearance));
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleBilling = async (enabled: boolean) => {
    const res = await fetch(`${apiBase}/ipd/settings/clearance`, {
      method: "PUT",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ enabled }),
    });
    if (res.ok) {
      setBillingRequired(enabled);
      setMsg(`IPD Discharge Billing Clearance set to ${enabled ? "REQUIRED" : "OPTIONAL"}.`);
    }
  };

  return (
    <div className="space-y-4">
      {/* Zero-PII Ayush Suraksha Counts-Only Card */}
      <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/60 space-y-3 text-xs">
        <div className="flex items-center justify-between">
          <div className="font-bold flex items-center gap-2 text-sm">
            <ShieldAlert className="w-4 h-4 text-rose-400" />
            Ayush Suraksha Safety Governance (Counts Only · Zero Clinical PII)
          </div>
          <button type="button" onClick={() => void load()} className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] flex items-center gap-1 cursor-pointer">
            <RefreshCw className="w-3 h-3" /> Refresh
          </button>
        </div>
        {summary && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div className="p-3 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
              <div className="text-[11px] text-[var(--color-muted)]">Total Events</div>
              <div className="text-lg font-black">{summary.total_count ?? 0}</div>
            </div>
            <div className="p-3 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
              <div className="text-[11px] text-[var(--color-muted)]">Moderate Events</div>
              <div className="text-lg font-black text-amber-300">{summary.counts_by_severity?.MODERATE ?? 0}</div>
            </div>
            <div className="p-3 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
              <div className="text-[11px] text-[var(--color-muted)]">Severe Events</div>
              <div className="text-lg font-black text-rose-400">{summary.counts_by_severity?.SEVERE ?? 0}</div>
            </div>
            <div className="p-3 rounded-xl bg-[var(--color-page)] border border-[var(--color-border)]">
              <div className="text-[11px] text-[var(--color-muted)]">Clinical Detail Access</div>
              <div className="text-xs font-bold text-emerald-300 mt-1">Masked (Admin Policy)</div>
            </div>
          </div>
        )}
      </div>

      {/* IPD Discharge Billing Clearance Toggle */}
      <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/60 flex items-center justify-between gap-4 text-xs">
        <div>
          <span className="font-bold text-[var(--color-text)] block">Require IPD Billing Clearance Before Discharge</span>
          <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
            When enabled, doctors cannot finalize an IPD Discharge Summary until Billing / Reception marks clearance.
          </p>
          {msg && <p className="text-[11px] text-emerald-300 mt-1 font-semibold">{msg}</p>}
        </div>
        <label className="relative inline-flex items-center cursor-pointer">
          <input
            type="checkbox"
            checked={billingRequired}
            onChange={(e) => void toggleBilling(e.target.checked)}
            className="sr-only peer"
          />
          <div className="w-11 h-6 bg-slate-400 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-[var(--color-action)]"></div>
        </label>
      </div>
    </div>
  );
};
