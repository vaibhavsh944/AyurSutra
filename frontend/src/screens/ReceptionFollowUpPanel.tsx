import React, { useCallback, useEffect, useState } from "react";
import { CalendarCheck, PhoneCall, CheckCircle2, RefreshCw, BedDouble } from "lucide-react";

interface ReceptionFollowUpPanelProps {
  apiBase: string;
  deviceHeaders: Record<string, string>;
  onCheckedIn?: (msg: string) => void;
}

export const ReceptionFollowUpPanel: React.FC<ReceptionFollowUpPanelProps> = ({
  apiBase,
  deviceHeaders,
  onCheckedIn,
}) => {
  const [followups, setFollowups] = useState<any[]>([]);
  const [bedSummary, setBedSummary] = useState<any>(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [fRes, bRes] = await Promise.all([
      fetch(`${apiBase}/followups?status=${encodeURIComponent(statusFilter)}`, {
        headers: deviceHeaders,
        credentials: "include",
      }),
      fetch(`${apiBase}/ipd/wards-beds`, { headers: deviceHeaders, credentials: "include" }),
    ]);
    if (fRes.ok) setFollowups(await fRes.json());
    if (bRes.ok) {
      const b = await bRes.json();
      setBedSummary(b.summary || null);
    }
  }, [apiBase, deviceHeaders, statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleStatus = async (followupId: string, nextStatus: string) => {
    const res = await fetch(`${apiBase}/followups/${encodeURIComponent(followupId)}/status`, {
      method: "POST",
      headers: { ...deviceHeaders, "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ status: nextStatus }),
    });
    if (res.ok) {
      setMsg(`Follow-up ${followupId} marked ${nextStatus}.`);
      await load();
    }
  };

  const handleCheckIn = async (followupId: string) => {
    const res = await fetch(`${apiBase}/followups/${encodeURIComponent(followupId)}/checkin`, {
      method: "POST",
      headers: deviceHeaders,
      credentials: "include",
    });
    if (res.ok) {
      const out = await res.json();
      const text = `Follow-up ${out.followup_id} checked in! Visit ${out.visit_id} · Token #${out.token_number}.`;
      setMsg(text);
      if (onCheckedIn) onCheckedIn(text);
      await load();
    } else {
      const err = await res.json().catch(() => ({}));
      setMsg(err.detail || "Check-in failed.");
    }
  };

  return (
    <div className="space-y-4">
      {bedSummary && (
        <div className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="font-bold flex items-center gap-2">
            <BedDouble className="w-4 h-4 text-sky-400" /> IPD Bed Availability (Read-Only)
          </div>
          <div className="flex gap-3 font-semibold">
            <span className="text-emerald-300">Available: {bedSummary.available}</span>
            <span className="text-sky-300">Occupied: {bedSummary.occupied}</span>
            <span className="text-amber-300">Cleaning: {bedSummary.cleaning}</span>
          </div>
        </div>
      )}

      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-5 space-y-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-sm flex items-center gap-2">
              <CalendarCheck className="w-4 h-4 text-amber-400" />
              Follow-Up Outreach &amp; Check-In Tracker ({followups.length})
            </h3>
            <p className="text-[11px] text-[var(--color-muted)]">
              Auto-scheduled from signed OPD Consultations &amp; IPD Discharges.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)]"
            >
              <option value="ALL">All Follow-Ups</option>
              <option value="PENDING">Pending</option>
              <option value="REMINDED">Reminded</option>
              <option value="CONFIRMED">Confirmed</option>
              <option value="CHECKED_IN">Checked In</option>
              <option value="MISSED">Missed</option>
            </select>
            <button type="button" onClick={() => void load()} className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] cursor-pointer">
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {msg && (
          <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 font-semibold flex justify-between">
            <span>{msg}</span>
            <button type="button" onClick={() => setMsg(null)} className="underline">Dismiss</button>
          </div>
        )}

        {followups.length === 0 ? (
          <p className="text-center py-6 text-[var(--color-muted)]">No follow-up plans match this filter.</p>
        ) : (
          <div className="space-y-2">
            {followups.map((f) => (
              <div key={f.followup_id} className="p-3 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="font-bold">
                    {f.patient_name} ({f.patient_uhid}) · Due {f.recommended_date}
                  </div>
                  <div className="text-[11px] text-[var(--color-muted)]">
                    {f.source_type} · Dept {f.department_code} · Dr. {f.doctor_name || "-"} · Phone: {f.patient_phone || "-"}
                  </div>
                  {f.notes && <div className="text-[11px] text-amber-200 mt-0.5">{f.notes}</div>}
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="px-2 py-0.5 rounded bg-[var(--color-page)] border border-[var(--color-border)] font-bold text-[10px]">
                    {f.status}
                  </span>
                  {f.status !== "CHECKED_IN" && (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleStatus(f.followup_id, "REMINDED")}
                        className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] flex items-center gap-1 cursor-pointer"
                      >
                        <PhoneCall className="w-3 h-3" /> Reminded
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleCheckIn(f.followup_id)}
                        className="px-2.5 py-1 rounded-lg bg-amber-500 text-slate-950 font-bold flex items-center gap-1 cursor-pointer"
                      >
                        <CheckCircle2 className="w-3 h-3" /> Check In
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
