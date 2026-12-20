import React, { useState, useEffect, useCallback } from "react";
import {
  CalendarDays,
  Clock,
  AlertTriangle,
  Lock,
  RefreshCw,
  PlusCircle,
  UserX,
  Shuffle,
  ChevronRight,
  Flame,
  Building2,
  PhoneCall,
  Undo2,
  Sparkles,
  Play,
} from "lucide-react";
import { useToast } from "../ui/components/Toast";
import { formatHospitalStatus } from "../utils/statusLabels";

interface TimelineBlock {
  session_id: string;
  sitting_number: number;
  course_id: string;
  patient_uhid: string;
  patient_first_name: string;
  patient_name: string;
  procedure_code: string;
  procedure_name: string;
  therapist_id: string;
  therapist_name: string;
  room_id: string;
  start_time: string;
  end_time: string;
  status: string;
  is_changed: boolean;
  is_frozen: boolean;
  hold_reason?: string | null;
  delay_minutes?: number;
  planned_duration_minutes?: number;
  planned_bath_minutes?: number;
  planned_cleaning_minutes?: number;
  bath_extended_minutes?: number;
  booking_source?: string;
}

interface TimelineRoomRow {
  room_id: string;
  room_code: string;
  room_name: string;
  room_type?: string | null;
  floor?: string | null;
  washroom_type: string;
  blocks: TimelineBlock[];
}

interface DayPlannerResponse {
  planner_date: string;
  needs_scheduling_count: number;
  needs_decision_count: number;
  attention_needed_count: number;
  patients_to_inform_count: number;
  hospital_timings?: {
    open_time: string;
    break_start: string | null;
    break_end: string | null;
    close_time: string;
    default_duration_minutes: number;
    fixed_cleaning_minutes: number;
    default_bath_minutes: number;
  } | null;
  rooms: TimelineRoomRow[];
}

interface CascadeOption {
  option_index: number;
  cost: number;
  patients_affected: number;
  total_delay_minutes: number;
  days_moved: number;
  explanation: string;
  vip_start_time: string;
  vip_room_name: string;
  vip_therapist_name: string;
  moved_sessions: Array<{
    session_id: string;
    patient_name: string;
    procedure_name: string;
    old_start: string;
    new_start: string;
    delay_minutes: number;
    days_moved?: number;
    explanation: string;
  }>;
}

interface OverrunTile {
  session_id: string;
  sitting_number: number;
  room_code: string;
  room_name: string;
  therapist_name: string;
  patient_first_name: string;
  procedure_name: string;
  planned_end_time: string;
  overrun_minutes: number;
  suggested_delay_minutes: number;
}

interface DayPlannerTimelineScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  onNavigateToInform?: () => void;
  defaultDate?: string;
}

export const DayPlannerTimelineScreen: React.FC<DayPlannerTimelineScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  onNavigateToInform,
  defaultDate,
}) => {
  const { showToast } = useToast();

  const todayIso = new Date().toISOString().split("T")[0];
  const tomorrowIso = new Date(Date.now() + 86400000).toISOString().split("T")[0];

  const [plannerDate, setPlannerDate] = useState<string>(defaultDate || todayIso);
  const [loading, setLoading] = useState<boolean>(false);
  const [timelineData, setTimelineData] = useState<DayPlannerResponse | null>(null);
  const [isLocked, setIsLocked] = useState<boolean>(false);
  const [overruns, setOverruns] = useState<OverrunTile[]>([]);

  // Reference lists for modals
  const [procedures, setProcedures] = useState<Array<{ code: string; name_en: string }>>([]);
  const [resourcesList, setResourcesList] = useState<Array<{ id: string; name: string; kind: string }>>([]);

  // VIP Insertion state
  const [showVipModal, setShowVipModal] = useState<boolean>(false);
  const [vipUhid, setVipUhid] = useState<string>("");
  const [vipProcedure, setVipProcedure] = useState<string>("KATI_BASTI");
  const [vipEarliestTime, setVipEarliestTime] = useState<string>("11:00");
  const [vipPreviewLoading, setVipPreviewLoading] = useState<boolean>(false);
  const [vipConfirming, setVipConfirming] = useState<boolean>(false);
  const [vipOptions, setVipOptions] = useState<CascadeOption[]>([]);
  const [lastChangeSetId, setLastChangeSetId] = useState<string | null>(null);

  // Resource Absence / Breakdown state
  const [showAbsenceModal, setShowAbsenceModal] = useState<boolean>(false);
  const [absenceResourceId, setAbsenceResourceId] = useState<string>("");
  const [absenceStartTime, setAbsenceStartTime] = useState<string>("08:00");
  const [absenceEndTime, setAbsenceEndTime] = useState<string>("17:00");
  const [absenceReason, setAbsenceReason] = useState<string>("Therapist Unavailable / Room Maintenance");
  const [absenceSubmitting, setAbsenceSubmitting] = useState<boolean>(false);

  // Selected session details + move/missed actions
  const [selectedBlock, setSelectedBlock] = useState<TimelineBlock | null>(null);
  const [missedReason, setMissedReason] = useState<string>("Patient did not arrive");
  const [moveSlots, setMoveSlots] = useState<any[]>([]);
  const [moveSlotsLoading, setMoveSlotsLoading] = useState(false);
  const [turnoverAlerts, setTurnoverAlerts] = useState<
    Array<{
      id: string;
      kind: string;
      title: string;
      message: string;
      room_id?: string | null;
      is_read: boolean;
      resolved_at?: string | null;
      action_payload?: Record<string, any>;
    }>
  >([]);
  const [queuingRoomId, setQueuingRoomId] = useState<string | null>(null);

  const setEmptyTimeline = useCallback((dateStr: string) => {
    setTimelineData({
      planner_date: dateStr,
      needs_scheduling_count: 0,
      needs_decision_count: 0,
      attention_needed_count: 0,
      patients_to_inform_count: 0,
      rooms: [],
    });
  }, []);

  const fetchTimeline = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [tlRes, ovRes, stRes, nfRes] = await Promise.all([
        fetch(`${apiBase}/scheduling/timeline?planner_date=${plannerDate}`, {
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/overruns`, {
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/roster/status?roster_date=${plannerDate}`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/notifications?role=SUPERVISOR`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (tlRes.ok) {
        const data = await tlRes.json();
        setTimelineData({
          planner_date: data?.planner_date || plannerDate,
          needs_scheduling_count: data?.needs_scheduling_count ?? 0,
          needs_decision_count: data?.needs_decision_count ?? 0,
          attention_needed_count: data?.attention_needed_count ?? 0,
          patients_to_inform_count: data?.patients_to_inform_count ?? 0,
          rooms: Array.isArray(data?.rooms) ? data.rooms : [],
        });
      } else if (!silent) {
        setEmptyTimeline(plannerDate);
      }
      if (ovRes.ok) {
        const ovData = await ovRes.json();
        setOverruns(Array.isArray(ovData) ? ovData : []);
      }
      if (stRes.ok) {
        const st = await stRes.json();
        setIsLocked(Boolean(st?.is_locked));
      } else if (!silent) {
        setIsLocked(false);
      }
      if (nfRes.ok) {
        const nfData = await nfRes.json();
        const rows = Array.isArray(nfData?.notifications) ? nfData.notifications : [];
        setTurnoverAlerts(
          rows.filter(
            (n: any) =>
              !n.resolved_at &&
              (n.kind === "CLEANING_DONE_QUEUE_NEXT" || n.kind === "TREATMENT_TIME_OVER" || n.kind === "LONG_BATH_OVERRUN")
          )
        );
      }
    } catch {
      if (!silent) setEmptyTimeline(plannerDate);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [apiBase, deviceHeaders, plannerDate, setEmptyTimeline]);

  const fetchReferenceResources = useCallback(async () => {
    try {
      const [pRes, rRes, tRes] = await Promise.all([
        fetch(`${apiBase}/clinical/reference/procedures`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/rooms`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/scheduling/therapists?target_date=${plannerDate}`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (pRes.ok) {
        const procs = await pRes.json();
        if (Array.isArray(procs) && procs.length > 0) {
          setProcedures(procs);
          setVipProcedure(procs[0].code);
        }
      }
      const combined: Array<{ id: string; name: string; kind: string }> = [];
      if (tRes.ok) {
        const therapists = await tRes.json();
        if (Array.isArray(therapists)) {
          therapists.forEach((t: any) =>
            combined.push({ id: t.resource_id, name: `${t.name} (Therapist)`, kind: "THERAPIST" })
          );
        }
      }
      if (rRes.ok) {
        const rooms = await rRes.json();
        if (Array.isArray(rooms)) {
          rooms.forEach((r: any) => combined.push({ id: r.id, name: `${r.name} (Room)`, kind: "ROOM" }));
        }
      }
      setResourcesList(combined);
      if (combined.length > 0 && !absenceResourceId) {
        setAbsenceResourceId(combined[0].id);
      }
    } catch {
      // Ignore reference fetch errors
    }
  }, [apiBase, deviceHeaders, plannerDate, absenceResourceId]);

  useEffect(() => {
    fetchTimeline();
    const timer = window.setInterval(() => {
      void fetchTimeline(true);
    }, 12000);
    return () => window.clearInterval(timer);
  }, [fetchTimeline]);

  const handleQueueNextPatient = async (roomId: string, notificationId?: string) => {
    setQueuingRoomId(roomId);
    try {
      const res = await fetch(`${apiBase}/scheduling/rooms/${roomId}/queue-next`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({}),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Unable to queue next patient" }));
        showToast(err.detail || "Unable to queue next patient.", "error");
        return;
      }
      const data = await res.json();
      if (notificationId) {
        await fetch(`${apiBase}/scheduling/notifications/${notificationId}/resolve`, {
          method: "POST",
          headers: { ...deviceHeaders },
          credentials: "include",
        }).catch(() => {});
      }
      showToast(
        data?.queued_patient
          ? `Queued ${data.queued_patient.patient_name} (${data.queued_patient.patient_uhid}) into ${data.room_name}!`
          : `${data?.room_name || "Room"} cleaning finalized & suite is now open.`,
        "success"
      );
      await fetchTimeline(true);
    } catch {
      showToast("Network error queueing next patient.", "error");
    } finally {
      setQueuingRoomId(null);
    }
  };

  useEffect(() => {
    fetchReferenceResources();
  }, [fetchReferenceResources]);

  const handlePublishRoster = async () => {
    try {
      const res = await fetch(`${apiBase}/scheduling/roster/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          roster_date: plannerDate,
          force_incomplete_accept: true,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Unable to publish roster.", "error");
        return;
      }
      const data = await res.json();
      showToast(
        `Roster published for ${data.roster_date} (${data.total_sessions_published} session(s) locked for therapists).`,
        "success"
      );
      await fetchTimeline();
    } catch {
      showToast("Network error publishing roster.", "error");
    }
  };

  const handlePreviewVip = async () => {
    if (!vipUhid.trim()) {
      showToast("Please enter Patient UHID", "error");
      return;
    }
    setVipPreviewLoading(true);
    setVipOptions([]);
    try {
      const res = await fetch(`${apiBase}/scheduling/insert-vip/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          patient_uhid: vipUhid.trim(),
          procedure_code: vipProcedure,
          earliest_time: `${plannerDate}T${vipEarliestTime}:00`,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Unable to generate VIP insertion preview.", "error");
        return;
      }
      const data = await res.json();
      const opts = Array.isArray(data?.options) ? data.options : [];
      setVipOptions(opts);
      if (opts.length === 0) {
        showToast("No feasible VIP insertion options available for this date/time.", "error");
      }
    } catch {
      showToast("Network error simulating VIP insertion.", "error");
    } finally {
      setVipPreviewLoading(false);
    }
  };

  const handleConfirmVip = async (option: CascadeOption) => {
    setVipConfirming(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/insert-vip/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          patient_uhid: vipUhid.trim(),
          procedure_code: vipProcedure,
          session_date: plannerDate,
          selected_option: {
            ...option,
            moved_sessions: (option.moved_sessions || []).map((m) => ({
              ...m,
              days_moved: m.days_moved ?? 0,
            })),
          },
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Failed to confirm VIP insertion.", "error");
        return;
      }
      const data = await res.json();
      setLastChangeSetId(data.change_set_id || null);
      setShowVipModal(false);
      setVipOptions([]);
      showToast(
        `VIP session ${data.vip_session_id || ""} inserted (Change Set: ${data.change_set_id}).`,
        "success"
      );
      await fetchTimeline();
    } catch {
      showToast("Network error confirming VIP session.", "error");
    } finally {
      setVipConfirming(false);
    }
  };

  const handleSupervisorTap = async (block: TimelineBlock, events: string[], successMsg: string) => {
    try {
      for (const ev of events) {
        const res = await fetch(`${apiBase}/floor/sessions/${block.session_id}/tap`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
          body: JSON.stringify({ event_type: ev, notes: "Updated by Supervisor from Day Planner." }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          showToast(err.detail || "Unable to update session status.", "error");
          return;
        }
      }
      showToast(successMsg, "success");
      setSelectedBlock(null);
      await fetchTimeline();
    } catch {
      showToast("Network error updating session status.", "error");
    }
  };

  const handleRevertLastChange = async () => {
    if (!lastChangeSetId) return;
    try {
      const res = await fetch(`${apiBase}/scheduling/change-sets/${lastChangeSetId}/revert`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Revert failed.", "error");
        return;
      }
      showToast(`Change set ${lastChangeSetId} reverted.`, "success");
      setLastChangeSetId(null);
      await fetchTimeline();
    } catch {
      showToast("Network error reverting change set.", "error");
    }
  };

  const handleSubmitAbsence = async () => {
    if (!absenceResourceId || !absenceReason.trim()) {
      showToast("Select a resource and enter a reason.", "error");
      return;
    }
    setAbsenceSubmitting(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/absence`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          resource_id: absenceResourceId,
          start_datetime: `${plannerDate}T${absenceStartTime}:00`,
          end_datetime: `${plannerDate}T${absenceEndTime}:00`,
          reason: absenceReason.trim(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Unable to record resource absence.", "error");
        return;
      }
      const data = await res.json();
      if (data.change_set_id) setLastChangeSetId(data.change_set_id);
      setShowAbsenceModal(false);
      showToast(
        `Absence recorded for ${data.resource_name}. ${data.affected_sessions_count} session(s) evaluated.`,
        "success"
      );
      await fetchTimeline();
    } catch {
      showToast("Network error recording absence.", "error");
    } finally {
      setAbsenceSubmitting(false);
    }
  };

  const handleApproveDelay = async (ov: OverrunTile) => {
    try {
      const res = await fetch(`${apiBase}/scheduling/overruns/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          session_id: ov.session_id,
          delay_minutes: ov.suggested_delay_minutes || 15,
          apply_downstream: true,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Failed to approve delay proposal.", "error");
        return;
      }
      const resData = await res.json();
      const movedCount = Array.isArray(resData.affected_downstream) ? resData.affected_downstream.length : 0;
      showToast(
        `Extended ${ov.room_name} (+${ov.suggested_delay_minutes}m, 10m cleaning preserved)${movedCount > 0 ? `. ${movedCount} downstream sitting(s) adjusted & patients notified.` : "."}`,
        "success"
      );
      await fetchTimeline();
    } catch {
      showToast("Network error approving delay.", "error");
    }
  };

  const handleFindMoveSlots = async (block: TimelineBlock) => {
    setMoveSlotsLoading(true);
    try {
      const res = await fetch(
        `${apiBase}/scheduling/sessions/${block.session_id}/feasible-slots?search_date=${encodeURIComponent(plannerDate)}`,
        {
          method: "POST",
          headers: { ...deviceHeaders },
          credentials: "include",
        }
      );
      if (res.ok) {
        const list = await res.json();
        setMoveSlots(Array.isArray(list) ? list : []);
      }
    } finally {
      setMoveSlotsLoading(false);
    }
  };

  const handleExecuteMove = async (block: TimelineBlock, slot: any) => {
    const res = await fetch(`${apiBase}/scheduling/sessions/move`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        session_id: block.session_id,
        new_date: slot.session_date,
        new_start_time: `${slot.start_time}:00`,
        new_room_id: slot.room_id,
        new_therapist_id: slot.therapist_id,
        reason: "Supervisor timeline reassignment",
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
      showToast(err.detail || "Unable to move/reassign session.", "error");
      return;
    }
    const data = await res.json();
    if (data.change_set_id) setLastChangeSetId(data.change_set_id);
    setSelectedBlock(null);
    setMoveSlots([]);
    showToast(`Reassigned Sitting #${block.sitting_number} to ${slot.therapist_name} at ${slot.start_time}.`, "success");
    await fetchTimeline();
  };

  const handleMarkMissed = async (block: TimelineBlock) => {
    try {
      const res = await fetch(
        `${apiBase}/scheduling/sessions/${block.session_id}/missed?reason=${encodeURIComponent(
          missedReason || "Patient did not arrive"
        )}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        showToast(err.detail || "Unable to mark session missed.", "error");
        return;
      }
      showToast(`Sitting #${block.sitting_number} marked MISSED.`, "success");
      setSelectedBlock(null);
      await fetchTimeline();
    } catch {
      showToast("Network error marking session missed.", "error");
    }
  };

  const rooms = timelineData?.rooms || [];

  return (
    <div className="space-y-6 animate-in fade-in">
      {/* Top Header & Stat Strip */}
      <div className="bg-slate-900 text-white rounded-2xl p-5 border border-slate-800 shadow-xl flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <CalendarDays className="w-6 h-6 text-emerald-400" />
            <h1 className="text-xl font-bold tracking-tight">Supervisor Day Planner Timeline</h1>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Live multi-room schedule grid with buffer protection, reassignment, VIP insertion &amp; roster publishing
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-1.5 bg-slate-800 px-3 py-1.5 rounded-xl border border-slate-700 text-xs">
            <button
              type="button"
              onClick={() => setPlannerDate(todayIso)}
              className={`px-2 py-0.5 rounded-lg font-bold cursor-pointer ${
                plannerDate === todayIso ? "bg-emerald-600 text-white" : "text-slate-300 hover:text-white"
              }`}
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => setPlannerDate(tomorrowIso)}
              className={`px-2 py-0.5 rounded-lg font-bold cursor-pointer ${
                plannerDate === tomorrowIso ? "bg-emerald-600 text-white" : "text-slate-300 hover:text-white"
              }`}
            >
              Tomorrow
            </button>
            <input
              type="date"
              value={plannerDate}
              onChange={(e) => setPlannerDate(e.target.value)}
              className="bg-transparent text-white text-xs font-bold border-none outline-none cursor-pointer ml-1"
            />
          </div>

          <button
            type="button"
            onClick={() => void fetchTimeline(false)}
            disabled={loading}
            className="p-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-slate-300 transition-all cursor-pointer"
            title="Refresh Timeline"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-emerald-400" : ""}`} />
          </button>

          <button
            type="button"
            onClick={() => setShowVipModal(true)}
            className="px-3.5 py-1.5 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-1.5 cursor-pointer"
          >
            <PlusCircle className="w-4 h-4" />
            <span>Emergency / VIP Insert</span>
          </button>

          <button
            type="button"
            onClick={() => setShowAbsenceModal(true)}
            className="px-3.5 py-1.5 bg-amber-600 hover:bg-amber-500 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-1.5 cursor-pointer"
          >
            <UserX className="w-4 h-4" />
            <span>Mark Absence</span>
          </button>

          <button
            type="button"
            onClick={handlePublishRoster}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-1.5 cursor-pointer ${
              isLocked
                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                : "bg-emerald-600 hover:bg-emerald-500 text-white"
            }`}
          >
            <Lock className="w-4 h-4" />
            <span>{isLocked ? "Roster Published & Locked" : "Publish Roster"}</span>
          </button>
        </div>
      </div>

      {/* Revert Banner if change set applied */}
      {lastChangeSetId && (
        <div className="bg-amber-950/80 border border-amber-600/70 p-3.5 rounded-xl flex items-center justify-between gap-4 text-amber-200 text-xs shadow-md">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
            <span>
              Applied Change Set <strong>{lastChangeSetId}</strong>. You may revert this change before sessions start.
            </span>
          </div>
          <button
            type="button"
            onClick={handleRevertLastChange}
            className="px-3 py-1 bg-amber-600 hover:bg-amber-500 text-white font-bold rounded-lg transition-all flex items-center gap-1 cursor-pointer"
          >
            <Undo2 className="w-3.5 h-3.5" />
            <span>One-Click Revert</span>
          </button>
        </div>
      )}

      {/* Live Automated Room Turnover Alerts (Treatment Done / Cleaning Done -> Queue Next) */}
      {turnoverAlerts.map((alert) => (
        <div
          key={alert.id}
          className={`p-3.5 rounded-xl border flex flex-wrap items-center justify-between gap-3 text-xs shadow-md ${
            alert.kind === "CLEANING_DONE_QUEUE_NEXT"
              ? "bg-emerald-950/75 border-emerald-500 text-emerald-100"
              : "bg-amber-950/75 border-amber-500 text-amber-100"
          }`}
        >
          <div className="flex items-center gap-2.5">
            <Sparkles className="w-4 h-4 text-emerald-400 shrink-0" />
            <div>
              <strong>{alert.title}:</strong> {alert.message}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {alert.kind === "CLEANING_DONE_QUEUE_NEXT" && alert.room_id && (
              <button
                type="button"
                disabled={queuingRoomId === alert.room_id}
                onClick={() => handleQueueNextPatient(alert.room_id!, alert.id)}
                className="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-lg flex items-center gap-1 cursor-pointer"
              >
                <Play className="w-3 h-3" />
                <span>{queuingRoomId === alert.room_id ? "Queueing..." : "Queue Next Patient Available"}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() =>
                fetch(`${apiBase}/scheduling/notifications/${alert.id}/resolve`, {
                  method: "POST",
                  headers: { ...deviceHeaders },
                  credentials: "include",
                }).then(() => fetchTimeline(true))
              }
              className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold rounded-lg cursor-pointer"
            >
              Resolve
            </button>
          </div>
        </div>
      ))}

      {/* Real Overrun Delay Proposal Alerts */}
      {overruns.map((ov) => (
        <div
          key={ov.session_id}
          className="bg-orange-950/70 border border-orange-600 p-3.5 rounded-xl flex items-center justify-between gap-4 text-orange-200 text-xs shadow-md"
        >
          <div className="flex items-center gap-2.5">
            <Flame className="w-4 h-4 text-orange-400 animate-pulse shrink-0" />
            <span>
              <strong>Overrun Detected (+{ov.overrun_minutes}m):</strong> {ov.room_name} ({ov.procedure_name} · Sitting #
              {ov.sitting_number}, Therapist {ov.therapist_name}) is running past {ov.planned_end_time}.
            </span>
          </div>
          <button
            type="button"
            onClick={() => handleApproveDelay(ov)}
            className="px-3 py-1 bg-orange-600 hover:bg-orange-500 text-white font-bold rounded-lg transition-all cursor-pointer shrink-0"
          >
            Approve Delay (+{ov.suggested_delay_minutes}m)
          </button>
        </div>
      ))}

      {/* Main Layout: Timeline Grid + Side Lists */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="lg:col-span-3 space-y-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-slate-500" />
                <h3 className="font-bold text-slate-800 dark:text-slate-100 text-sm">
                  Room Schedules ({plannerDate}) · {rooms.length} Rooms Active
                </h3>
              </div>
              {timelineData?.hospital_timings && (
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-300 font-bold">
                    Open {timelineData.hospital_timings.open_time}–{timelineData.hospital_timings.close_time}
                  </span>
                  {timelineData.hospital_timings.break_start && timelineData.hospital_timings.break_end && (
                    <span className="px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-300 font-bold">
                      Break Window: {timelineData.hospital_timings.break_start}–{timelineData.hospital_timings.break_end}
                    </span>
                  )}
                  <span className="px-2.5 py-0.5 rounded-full bg-sky-500/10 text-sky-600 dark:text-sky-300 font-bold">
                    Base {timelineData.hospital_timings.default_duration_minutes}m + {timelineData.hospital_timings.fixed_cleaning_minutes}m Fixed Clean
                  </span>
                </div>
              )}
            </div>

            {rooms.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-400">
                No Panchakarma rooms or scheduled sessions on {plannerDate}. Accept courses in &quot;Needs Scheduling&quot; to populate this timeline.
              </div>
            ) : (
              <div className="space-y-4">
                {rooms.map((room) => {
                  const blocks = room.blocks || [];
                  return (
                    <div
                      key={room.room_id}
                      className="p-4 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700/60 space-y-3"
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2.5">
                          <Building2 className="w-4 h-4 text-sky-600" />
                          <span className="font-bold text-slate-900 dark:text-white text-xs">{room.room_name}</span>
                          {room.room_type && (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300">
                              {room.room_type}
                            </span>
                          )}
                          <span
                            className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                              room.washroom_type === "ATTACHED"
                                ? "bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-300"
                                : "bg-blue-100 dark:bg-blue-950 text-blue-800 dark:text-blue-300"
                            }`}
                          >
                            {room.washroom_type === "ATTACHED" ? "Attached Washroom" : "Shared Washroom Pool"}
                          </span>
                        </div>
                        <span className="text-[11px] font-mono text-slate-400">{blocks.length} session(s)</span>
                      </div>

                      {blocks.length === 0 ? (
                        <div className="text-[11px] text-slate-400 italic">No sessions scheduled in this room on {plannerDate}.</div>
                      ) : (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          {blocks.map((block) => (
                            <div
                              key={block.session_id}
                              onClick={() => {
                                setSelectedBlock(block);
                                setMoveSlots([]);
                              }}
                              className={`p-3 rounded-xl border transition-all cursor-pointer relative hover:shadow-md ${
                                block.is_changed
                                  ? "bg-purple-50 dark:bg-purple-950/40 border-purple-400"
                                  : "bg-white dark:bg-slate-900 border-slate-300 dark:border-slate-700"
                              }`}
                            >
                              {block.is_changed && (
                                <span className="absolute top-2 right-2 px-1.5 py-0.5 text-[9px] font-bold rounded-sm bg-purple-700 text-white">
                                  CHANGED
                                </span>
                              )}

                              <div className="flex items-center justify-between pr-14">
                                <span className="text-xs font-bold text-slate-800 dark:text-slate-100">
                                  {block.procedure_name} (Sitting #{block.sitting_number})
                                </span>
                              </div>

                              <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-slate-700 dark:text-slate-300">
                                  {block.patient_name || block.patient_first_name} ({block.patient_uhid})
                                </span>
                                <span>•</span>
                                <span>Therapist: {block.therapist_name}</span>
                                <span>•</span>
                                <span className="font-mono text-emerald-600 dark:text-emerald-400 font-bold">
                                  {block.start_time} - {block.end_time}
                                </span>
                                <span className="text-[10px] font-mono text-slate-400">
                                  ({block.planned_duration_minutes ?? 30}m + {block.planned_bath_minutes ?? 10}m bath{(block.bath_extended_minutes ?? 0) > 0 ? `+${block.bath_extended_minutes}m` : ""} + {block.planned_cleaning_minutes ?? 10}m clean)
                                </span>
                                {block.booking_source === "DIRECT_PATIENT" && (
                                  <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-sky-600/20 text-sky-500">
                                    DIRECT SLOT
                                  </span>
                                )}
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                                  {formatHospitalStatus(block.status)}
                                </span>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right Col: Operational Counters */}
        <div className="space-y-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm space-y-3 text-xs">
            <div className="flex items-center gap-1.5 text-amber-600 font-bold pb-2 border-b border-slate-100 dark:border-slate-800">
              <AlertTriangle className="w-4 h-4" />
              <span>Daily Attention Counters</span>
            </div>
            <div className="space-y-2 text-slate-600 dark:text-slate-300">
              <div className="flex justify-between">
                <span>Courses Needs Scheduling:</span>
                <strong>{timelineData?.needs_scheduling_count ?? 0}</strong>
              </div>
              <div className="flex justify-between">
                <span>Sessions Needs Decision:</span>
                <strong>{timelineData?.needs_decision_count ?? 0}</strong>
              </div>
              <div className="flex justify-between">
                <span>Attention Needed:</span>
                <strong>{timelineData?.attention_needed_count ?? 0}</strong>
              </div>
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm space-y-3 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-1.5 text-sky-600 font-bold">
                <PhoneCall className="w-4 h-4" />
                <span>Patients to Inform ({timelineData?.patients_to_inform_count ?? 0})</span>
              </div>
              {onNavigateToInform && (
                <button
                  type="button"
                  onClick={onNavigateToInform}
                  className="text-xs text-sky-600 hover:text-sky-500 font-bold flex items-center gap-0.5 cursor-pointer"
                >
                  <span>Open Queue</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
            <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
              {timelineData?.patients_to_inform_count ?? 0} patient(s) have updated treatment times pending confirmation.
            </p>
          </div>
        </div>
      </div>

      {/* Emergency / VIP Cascade Preview Modal */}
      {showVipModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-2xl w-full p-6 space-y-5 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <PlusCircle className="w-5 h-5 text-rose-600" />
                <h3 className="text-base font-bold text-slate-900 dark:text-white">VIP / Emergency Insertion</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowVipModal(false)}
                className="text-slate-400 hover:text-slate-600 text-sm font-bold cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="text-[11px] font-bold text-slate-600 dark:text-slate-300">Patient UHID</label>
                <input
                  type="text"
                  value={vipUhid}
                  onChange={(e) => setVipUhid(e.target.value)}
                  placeholder="e.g. AS-00000001"
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-xs font-mono text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="text-[11px] font-bold text-slate-600 dark:text-slate-300">Procedure</label>
                <select
                  value={vipProcedure}
                  onChange={(e) => setVipProcedure(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-xs font-bold text-slate-900 dark:text-white"
                >
                  {procedures.map((p) => (
                    <option key={p.code} value={p.code}>
                      {p.name_en} ({p.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-[11px] font-bold text-slate-600 dark:text-slate-300">
                  Earliest Acceptable Time
                </label>
                <input
                  type="time"
                  value={vipEarliestTime}
                  onChange={(e) => setVipEarliestTime(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-xs font-bold text-slate-900 dark:text-white"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={handlePreviewVip}
              disabled={vipPreviewLoading}
              className="w-full py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-xl transition-all flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Shuffle className={`w-3.5 h-3.5 ${vipPreviewLoading ? "animate-spin" : ""}`} />
              <span>{vipPreviewLoading ? "Simulating Downstream Cascades..." : "Preview Ranked Options"}</span>
            </button>

            {vipOptions.length > 0 && (
              <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="text-xs font-bold text-slate-700 dark:text-slate-300">
                  Candidate Solutions (Ranked Lowest Disruption First):
                </span>
                {vipOptions.map((opt) => (
                  <div
                    key={opt.option_index}
                    className="p-4 bg-slate-50 dark:bg-slate-800/80 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded-md bg-emerald-600 text-white text-xs font-bold">
                          Option #{opt.option_index}
                        </span>
                        <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
                          Cost Score: {opt.cost}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={vipConfirming}
                        onClick={() => handleConfirmVip(opt)}
                        className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded-lg transition-all cursor-pointer"
                      >
                        {vipConfirming ? "Inserting..." : "Accept & Insert"}
                      </button>
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-300">{opt.explanation}</p>
                    <div className="text-[11px] text-slate-500 flex gap-3">
                      <span>Patients affected: <strong>{opt.patients_affected}</strong></span>
                      <span>Total delay: <strong>{opt.total_delay_minutes}m</strong></span>
                      <span>Days moved: <strong>{opt.days_moved}</strong></span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Absence Handling Modal */}
      {showAbsenceModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-lg w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2 text-amber-600 font-bold text-sm">
                <UserX className="w-5 h-5" />
                <span>Mark Therapist Absent or Room Breakdown</span>
              </div>
              <button
                type="button"
                onClick={() => setShowAbsenceModal(false)}
                className="text-slate-400 hover:text-slate-600 text-sm font-bold cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="font-bold text-slate-700 dark:text-slate-300">Resource (Therapist / Room)</label>
                <select
                  value={absenceResourceId}
                  onChange={(e) => setAbsenceResourceId(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl font-medium"
                >
                  {resourcesList.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="font-bold text-slate-700 dark:text-slate-300">From Time ({plannerDate})</label>
                  <input
                    type="time"
                    value={absenceStartTime}
                    onChange={(e) => setAbsenceStartTime(e.target.value)}
                    className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl"
                  />
                </div>
                <div>
                  <label className="font-bold text-slate-700 dark:text-slate-300">To Time ({plannerDate})</label>
                  <input
                    type="time"
                    value={absenceEndTime}
                    onChange={(e) => setAbsenceEndTime(e.target.value)}
                    className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl"
                  />
                </div>
              </div>
              <div>
                <label className="font-bold text-slate-700 dark:text-slate-300">Reason</label>
                <input
                  type="text"
                  value={absenceReason}
                  onChange={(e) => setAbsenceReason(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl font-medium"
                />
              </div>
            </div>

            <button
              type="button"
              disabled={absenceSubmitting}
              onClick={handleSubmitAbsence}
              className="w-full py-2 bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs rounded-xl transition-all cursor-pointer"
            >
              {absenceSubmitting ? "Blocking & Reallocating..." : "Record Absence & Auto-Reallocate"}
            </button>
          </div>
        </div>
      )}

      {/* Selected Block Details & Move/Reassign Dialog */}
      {selectedBlock && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-lg w-full p-6 space-y-4 shadow-2xl max-h-[85vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <span className="font-bold text-slate-900 dark:text-white text-sm">
                Session Details · Sitting #{selectedBlock.sitting_number}
              </span>
              <button
                type="button"
                onClick={() => setSelectedBlock(null)}
                className="text-slate-400 hover:text-slate-600 text-sm font-bold cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="text-xs space-y-2 text-slate-700 dark:text-slate-300">
              <p><strong>Patient:</strong> {selectedBlock.patient_name} ({selectedBlock.patient_uhid})</p>
              <p><strong>Procedure:</strong> {selectedBlock.procedure_name}</p>
              <p><strong>Therapist:</strong> {selectedBlock.therapist_name}</p>
              <p><strong>Window:</strong> {selectedBlock.start_time} – {selectedBlock.end_time}</p>
              <p><strong>Status:</strong> {formatHospitalStatus(selectedBlock.status)}</p>
              {selectedBlock.hold_reason && <p className="text-rose-400"><strong>Hold Reason:</strong> {selectedBlock.hold_reason}</p>}

              {(selectedBlock.status === "IN_PROCEDURE" ||
                selectedBlock.status === "WASHROOM" ||
                selectedBlock.status === "CLEANING") && (
                <div className="pt-2 flex flex-wrap gap-2">
                  {selectedBlock.status === "IN_PROCEDURE" && (
                    <button
                      type="button"
                      onClick={() =>
                        void handleSupervisorTap(
                          selectedBlock,
                          ["END"],
                          `Ended therapy for ${selectedBlock.patient_name}. Room moved to Cleaning.`
                        )
                      }
                      className="px-3 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold cursor-pointer"
                    >
                      Finish Therapy (Start Cleaning)
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      void handleSupervisorTap(
                        selectedBlock,
                        selectedBlock.status === "IN_PROCEDURE" ? ["END", "CLEANING_DONE"] : ["CLEANING_DONE"],
                        `${selectedBlock.patient_name}'s session completed — room is now ready for the next patient.`
                      )
                    }
                    className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer"
                  >
                    Mark Finished &amp; Free Room
                  </button>
                </div>
              )}

              <div className="pt-2">
                <button
                  type="button"
                  onClick={() => handleFindMoveSlots(selectedBlock)}
                  className="px-3 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold cursor-pointer"
                >
                  {moveSlotsLoading ? "Finding Free Slots..." : "Move / Reassign Therapist or Time"}
                </button>
              </div>

              {moveSlots.length > 0 && (
                <div className="space-y-1.5 max-h-44 overflow-y-auto pt-2 border-t border-slate-200 dark:border-slate-700">
                  {moveSlots.map((sl, i) => (
                    <div
                      key={i}
                      className="p-2 rounded-xl border border-slate-200 dark:border-slate-700 flex items-center justify-between gap-2"
                    >
                      <span>
                        <strong>{sl.start_time}–{sl.end_time}</strong> · {sl.room_name} · {sl.therapist_name}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleExecuteMove(selectedBlock, sl)}
                        className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-bold cursor-pointer"
                      >
                        Move Here
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <div className="pt-2">
                <label className="font-bold block mb-1">Reason if marking missed:</label>
                <input
                  type="text"
                  value={missedReason}
                  onChange={(e) => setMissedReason(e.target.value)}
                  className="w-full p-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
                />
              </div>
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              <button
                type="button"
                onClick={() => handleMarkMissed(selectedBlock)}
                className="flex-1 py-2 bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs rounded-xl transition-all cursor-pointer"
              >
                Mark Missed
              </button>
              <button
                type="button"
                onClick={() => setSelectedBlock(null)}
                className="flex-1 py-2 bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-bold text-xs rounded-xl cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
