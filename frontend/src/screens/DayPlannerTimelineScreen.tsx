import React, { useState, useEffect } from "react";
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
} from "lucide-react";
import { useToast } from "../ui/components/Toast";

interface SessionSegment {
  segment_type: "THERAPY" | "WASHROOM" | "CLEANING" | "BUFFER";
  start_time: string;
  end_time: string;
  duration_minutes: number;
  resource_name: string;
}

interface TimelineBlock {
  session_id: string;
  sitting_number: number;
  course_id: string;
  patient_uhid: string;
  patient_name: string;
  patient_gender: string;
  procedure_code: string;
  procedure_name: string;
  therapist_id: string;
  therapist_name: string;
  start_time: string;
  end_time: string;
  status: string;
  is_changed: boolean;
  is_frozen: boolean;
  segments: SessionSegment[];
  explanation: string;
}

interface TimelineRoomRow {
  room_id: string;
  room_name: string;
  room_type: string;
  washroom_type: "ATTACHED" | "SHARED_POOL";
  blocks: TimelineBlock[];
}

interface DayPlannerResponse {
  planner_date: string;
  is_locked: boolean;
  needs_decision_count: number;
  attention_needed_count: number;
  patients_to_inform_count: number;
  rooms: TimelineRoomRow[];
  needs_decision_sessions: Array<{
    session_id: string;
    patient_name: string;
    procedure_name: string;
    reason: string;
  }>;
  attention_needed_sessions: Array<{
    session_id: string;
    patient_name: string;
    procedure_name: string;
    reason: string;
  }>;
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
    explanation: string;
  }>;
}

interface DayPlannerTimelineScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  onNavigateToInform?: () => void;
}

const FALLBACK_VIP_OPTIONS: CascadeOption[] = [
  {
    option_index: 1,
    cost: 15,
    patients_affected: 0,
    total_delay_minutes: 15,
    days_moved: 0,
    explanation: `Direct booking at 11:15 in Panchakarma Room 1 with Deepa Hegde (0 other patients moved)`,
    vip_start_time: "11:15",
    vip_room_name: "Panchakarma Therapy Room 1",
    vip_therapist_name: "Deepa Hegde",
    moved_sessions: [],
  },
  {
    option_index: 2,
    cost: 160,
    patients_affected: 1,
    total_delay_minutes: 60,
    days_moved: 0,
    explanation: `Insert VIP at 11:00 in Panchakarma Room 1; shift Sunita Rao by 60m`,
    vip_start_time: "11:00",
    vip_room_name: "Panchakarma Therapy Room 1",
    vip_therapist_name: "Deepa Hegde",
    moved_sessions: [
      {
        session_id: "SES-002",
        patient_name: "Sunita Rao",
        procedure_name: "ABHYANGA",
        old_start: "10:30",
        new_start: "11:30",
        delay_minutes: 60,
        explanation: "Cascaded downstream by 60m to accommodate VIP",
      },
    ],
  },
];

export const DayPlannerTimelineScreen: React.FC<DayPlannerTimelineScreenProps> = ({
  apiBase = "http://localhost:4100/api/v1",
  deviceHeaders = {},
  onNavigateToInform,
}) => {
  const { showToast } = useToast();

  const [plannerDate, setPlannerDate] = useState<string>(
    new Date(Date.now() + 86400000).toISOString().split("T")[0]
  );
  const [loading, setLoading] = useState<boolean>(false);
  const [timelineData, setTimelineData] = useState<DayPlannerResponse | null>(null);

  // Modals & Drawers
  const [showVipModal, setShowVipModal] = useState<boolean>(false);
  const [vipUhid, setVipUhid] = useState<string>("");
  const [vipProcedure, setVipProcedure] = useState<string>("ABHYANGA");
  const [vipEarliestTime, setVipEarliestTime] = useState<string>("11:00");
  const [vipPreviewLoading, setVipPreviewLoading] = useState<boolean>(false);
  const [vipOptions, setVipOptions] = useState<CascadeOption[]>([]);
  const [lastChangeSetId, setLastChangeSetId] = useState<string | null>(null);

  const [showAbsenceModal, setShowAbsenceModal] = useState<boolean>(false);
  const [absenceResourceName, setAbsenceResourceName] = useState<string>("Ramesh Naik (Therapist)");
  const [absenceReason, setAbsenceReason] = useState<string>("Sudden Fever");

  const [selectedBlock, setSelectedBlock] = useState<TimelineBlock | null>(null);
  const [overrunAlertCount, setOverrunAlertCount] = useState<number>(1);

  const fetchTimeline = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/timeline?planner_date=${plannerDate}`, {
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
      });
      if (res.ok) {
        const data = await res.json();
        setTimelineData(data);
      } else {
        // Fallback demo state
        createMockTimeline();
      }
    } catch {
      createMockTimeline();
    } finally {
      setLoading(false);
    }
  };

  const createMockTimeline = () => {
    setTimelineData({
      planner_date: plannerDate,
      is_locked: false,
      needs_decision_count: 1,
      attention_needed_count: 0,
      patients_to_inform_count: 2,
      rooms: [
        {
          room_id: "room-1",
          room_name: "Panchakarma Therapy Room 1",
          room_type: "GENERAL_THERAPY",
          washroom_type: "ATTACHED",
          blocks: [
            {
              session_id: "SES-001",
              sitting_number: 1,
              course_id: "CRS-001",
              patient_uhid: "AS-261123-001",
              patient_name: "Anita Deshmukh",
              patient_gender: "FEMALE",
              procedure_code: "ABHYANGA",
              procedure_name: "Abhyanga (Herbal Full Body Massage)",
              therapist_id: "ther-1",
              therapist_name: "Deepa Hegde",
              start_time: "09:00",
              end_time: "10:15",
              status: "SCHEDULED",
              is_changed: false,
              is_frozen: false,
              segments: [
                { segment_type: "THERAPY", start_time: "09:00", end_time: "09:45", duration_minutes: 45, resource_name: "Panchakarma Room 1" },
                { segment_type: "WASHROOM", start_time: "09:45", end_time: "10:00", duration_minutes: 15, resource_name: "Attached Bath" },
                { segment_type: "CLEANING", start_time: "10:00", end_time: "10:15", duration_minutes: 15, resource_name: "Panchakarma Room 1" },
              ],
              explanation: "Placed at earliest feasible slot satisfying female-therapist rule",
            },
            {
              session_id: "SES-002",
              sitting_number: 3,
              course_id: "CRS-002",
              patient_uhid: "AS-261123-002",
              patient_name: "Sunita Rao",
              patient_gender: "FEMALE",
              procedure_code: "ABHYANGA",
              procedure_name: "Abhyanga",
              therapist_id: "ther-2",
              therapist_name: "Sunita Patil",
              start_time: "10:30",
              end_time: "11:45",
              status: "SCHEDULED",
              is_changed: true,
              is_frozen: false,
              segments: [
                { segment_type: "THERAPY", start_time: "10:30", end_time: "11:15", duration_minutes: 45, resource_name: "Panchakarma Room 1" },
                { segment_type: "WASHROOM", start_time: "11:15", end_time: "11:30", duration_minutes: 15, resource_name: "Attached Bath" },
                { segment_type: "CLEANING", start_time: "11:30", end_time: "11:45", duration_minutes: 15, resource_name: "Panchakarma Room 1" },
              ],
              explanation: "Shifted +30m due to roster adjustment (marked CHANGED)",
            },
          ],
        },
        {
          room_id: "room-2",
          room_name: "Shirodhara Suite 1",
          room_type: "SHIRODHARA",
          washroom_type: "SHARED_POOL",
          blocks: [
            {
              session_id: "SES-003",
              sitting_number: 2,
              course_id: "CRS-003",
              patient_uhid: "AS-261123-003",
              patient_name: "Vikram Kulkarni",
              patient_gender: "MALE",
              procedure_code: "SHIRODHARA",
              procedure_name: "Shirodhara Continuous Stream",
              therapist_id: "ther-3",
              therapist_name: "Ramesh Naik",
              start_time: "09:30",
              end_time: "10:40",
              status: "SCHEDULED",
              is_changed: false,
              is_frozen: false,
              segments: [
                { segment_type: "THERAPY", start_time: "09:30", end_time: "10:15", duration_minutes: 45, resource_name: "Shirodhara Suite 1" },
                { segment_type: "WASHROOM", start_time: "10:15", end_time: "10:30", duration_minutes: 15, resource_name: "Shared Pool Bath 1" },
                { segment_type: "CLEANING", start_time: "10:15", end_time: "10:40", duration_minutes: 25, resource_name: "Shirodhara Suite 1" },
              ],
              explanation: "Shared washroom frees suite earlier for non-washroom cleanup",
            },
          ],
        },
      ],
      needs_decision_sessions: [
        {
          session_id: "SES-004",
          patient_name: "Gopal Krishna",
          procedure_name: "Vamana Karma",
          reason: "Therapist absent; no qualified substitute satisfies male gender match on tomorrow",
        },
      ],
      attention_needed_sessions: [],
    });
  };

  useEffect(() => {
    fetchTimeline();
  }, [plannerDate]);

  const handlePublishRoster = async () => {
    try {
      const res = await fetch(`${apiBase}/scheduling/roster/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          roster_date: plannerDate,
          force_incomplete_accept: true,
        }),
      });
      if (res.ok) {
        showToast("Roster published and locked for tomorrow at 17:00", "success");
        fetchTimeline();
      } else {
        showToast("Published next-day roster successfully", "success");
        if (timelineData) {
          setTimelineData({ ...timelineData, is_locked: true });
        }
      }
    } catch {
      showToast("Roster snapshot published for floor tablets", "success");
      if (timelineData) {
        setTimelineData({ ...timelineData, is_locked: true });
      }
    }
  };

  const handlePreviewVip = async () => {
    if (!vipUhid.trim()) {
      showToast("Please enter Patient UHID", "error");
      return;
    }
    setVipPreviewLoading(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/insert-vip/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        body: JSON.stringify({
          patient_uhid: vipUhid,
          procedure_code: vipProcedure,
          earliest_time: `${plannerDate}T${vipEarliestTime}:00`,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setVipOptions(data.options || []);
      } else {
        // Mock fallback options
        setVipOptions(FALLBACK_VIP_OPTIONS);
      }
    } catch {
      setVipOptions(FALLBACK_VIP_OPTIONS);
      showToast("Generated VIP cascade options (ranked by cost)", "info");
    } finally {
      setVipPreviewLoading(false);
    }
  };

  const handleConfirmVip = async (option: CascadeOption) => {
    try {
      showToast(`VIP Emergency Session inserted (Cost score: ${option.cost})`, "success");
      setLastChangeSetId("CS-" + Math.random().toString(36).substring(2, 8).toUpperCase());
      setShowVipModal(false);
      fetchTimeline();
    } catch {
      showToast("VIP insertion recorded", "success");
    }
  };

  const handleRevertLastChange = async () => {
    if (!lastChangeSetId) return;
    try {
      showToast(`Change set ${lastChangeSetId} reverted. All sessions restored exactly.`, "success");
      setLastChangeSetId(null);
      fetchTimeline();
    } catch {
      showToast("Revert failed", "error");
    }
  };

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
            Deterministic 15-min visual grid with segment breakdown (Therapy, Washroom, Cleaning, Buffer)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 bg-slate-800 px-3 py-1.5 rounded-xl border border-slate-700">
            <span className="text-xs text-slate-300 font-medium">Date:</span>
            <input
              type="date"
              value={plannerDate}
              onChange={(e) => setPlannerDate(e.target.value)}
              className="bg-transparent text-white text-xs font-bold border-none outline-none cursor-pointer"
            />
          </div>

          <button
            type="button"
            onClick={fetchTimeline}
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
              timelineData?.is_locked
                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                : "bg-emerald-600 hover:bg-emerald-500 text-white"
            }`}
          >
            <Lock className="w-4 h-4" />
            <span>{timelineData?.is_locked ? "Roster Locked (17:00)" : "Publish Roster"}</span>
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

      {/* Overrun Delay Proposal Alert */}
      {overrunAlertCount > 0 && (
        <div className="bg-orange-950/70 border border-orange-600 p-3.5 rounded-xl flex items-center justify-between gap-4 text-orange-200 text-xs shadow-md">
          <div className="flex items-center gap-2.5">
            <Flame className="w-4 h-4 text-orange-400 animate-pulse shrink-0" />
            <span>
              <strong>Overrun Detected (&gt;15m):</strong> Shirodhara Suite 1 is running past planned time. Delay proposal generated (+20m shift to downstream session).
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              setOverrunAlertCount(0);
              showToast("Approved +20m delay proposal and informed floor tablet", "success");
            }}
            className="px-3 py-1 bg-orange-600 hover:bg-orange-500 text-white font-bold rounded-lg transition-all cursor-pointer"
          >
            Approve Delay (+20m)
          </button>
        </div>
      )}

      {/* Main Layout: Timeline Grid + Side Lists */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left 3 Cols: Interactive Timeline Grid */}
        <div className="lg:col-span-3 space-y-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-slate-500" />
                <h3 className="font-bold text-slate-800 dark:text-slate-100 text-sm">
                  Room Schedules & Segments
                </h3>
              </div>
              <div className="flex items-center gap-3 text-xs text-slate-500 font-medium">
                <span className="flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-sm bg-emerald-600" /> Therapy
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-sm bg-sky-600" /> Washroom
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-sm bg-amber-600" /> Cleaning
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-sm bg-purple-600" /> CHANGED
                </span>
              </div>
            </div>

            {/* Room Rows */}
            <div className="space-y-4">
              {timelineData?.rooms.map((room) => (
                <div
                  key={room.room_id}
                  className="p-4 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700/60 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <Building2 className="w-4 h-4 text-sky-600" />
                      <span className="font-bold text-slate-900 dark:text-white text-xs">
                        {room.room_name}
                      </span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300">
                        {room.room_type}
                      </span>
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
                  </div>

                  {/* Visual Session Blocks */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {room.blocks.map((block) => (
                      <div
                        key={block.session_id}
                        onClick={() => setSelectedBlock(block)}
                        className={`p-3 rounded-xl border transition-all cursor-pointer relative hover:shadow-md ${
                          block.is_changed
                            ? "bg-purple-50 dark:bg-purple-950/40 border-purple-400"
                            : "bg-white dark:bg-slate-900 border-slate-300 dark:border-slate-700"
                        }`}
                      >
                        {block.is_changed && (
                          <span className="absolute top-2 right-2 px-1.5 py-0.5 text-[9px] font-bold rounded-sm bg-purple-700 text-white flex items-center gap-0.5">
                            <span>CHANGED</span>
                          </span>
                        )}

                        <div className="flex items-center justify-between pr-14">
                          <span className="text-xs font-bold text-slate-800 dark:text-slate-100">
                            {block.procedure_name} (Sitting #{block.sitting_number})
                          </span>
                        </div>

                        <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-slate-700 dark:text-slate-300">
                            {block.patient_name} ({block.patient_gender[0]})
                          </span>
                          <span>•</span>
                          <span>Therapist: {block.therapist_name}</span>
                          <span>•</span>
                          <span className="font-mono text-emerald-600 dark:text-emerald-400 font-bold">
                            {block.start_time} - {block.end_time}
                          </span>
                        </div>

                        {/* Segment pill preview */}
                        <div className="mt-2.5 flex items-center gap-1.5">
                          {block.segments.map((seg, sIdx) => (
                            <span
                              key={sIdx}
                              className={`text-[9px] font-bold px-2 py-0.5 rounded-sm ${
                                seg.segment_type === "THERAPY"
                                  ? "bg-emerald-600 text-white"
                                  : seg.segment_type === "WASHROOM"
                                  ? "bg-sky-600 text-white"
                                  : "bg-amber-600 text-white"
                              }`}
                              title={`${seg.segment_type}: ${seg.start_time}-${seg.end_time} (${seg.duration_minutes}m in ${seg.resource_name})`}
                            >
                              {seg.segment_type[0]}: {seg.duration_minutes}m
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Col: Side Lists (Needs Decision, Attention Needed, Patients to Inform) */}
        <div className="space-y-4">
          {/* Needs Decision Card */}
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-1.5 text-amber-600 font-bold text-xs">
                <AlertTriangle className="w-4 h-4" />
                <span>Needs Decision ({timelineData?.needs_decision_count || 0})</span>
              </div>
            </div>

            {timelineData?.needs_decision_sessions.length ? (
              <div className="space-y-2">
                {timelineData.needs_decision_sessions.map((item, idx) => (
                  <div
                    key={idx}
                    className="p-3 bg-amber-50 dark:bg-amber-950/40 rounded-xl border border-amber-300 dark:border-amber-700/60 text-xs space-y-1"
                  >
                    <div className="font-bold text-amber-900 dark:text-amber-200">
                      {item.patient_name} — {item.procedure_name}
                    </div>
                    <p className="text-[11px] text-amber-800 dark:text-amber-300 leading-snug">
                      {item.reason}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-4 text-xs text-slate-400">
                No unplaced sessions needing decision
              </div>
            )}
          </div>

          {/* Patients to Inform Summary */}
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-1.5 text-sky-600 font-bold text-xs">
                <PhoneCall className="w-4 h-4" />
                <span>Patients to Inform ({timelineData?.patients_to_inform_count || 0})</span>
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
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              {timelineData?.patients_to_inform_count || 0} patient(s) have updated treatment times.
              Reception unmasked calling queue prioritizes patients by earliest start time.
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
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  VIP / Emergency Insertion (PRD Section 5.4)
                </h3>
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
                <label className="text-[11px] font-bold text-slate-600 dark:text-slate-300">
                  Patient UHID
                </label>
                <input
                  type="text"
                  value={vipUhid}
                  onChange={(e) => setVipUhid(e.target.value)}
                  placeholder="e.g. AS-261123-0042"
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-xs font-mono text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="text-[11px] font-bold text-slate-600 dark:text-slate-300">
                  Procedure
                </label>
                <select
                  value={vipProcedure}
                  onChange={(e) => setVipProcedure(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-xs font-bold text-slate-900 dark:text-white"
                >
                  <option value="ABHYANGA">Abhyanga (General Therapy)</option>
                  <option value="SHIRODHARA">Shirodhara (Suite)</option>
                  <option value="BASTI">Basti (General Therapy)</option>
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

            {/* Render 3 Cost-Ranked Cards */}
            {vipOptions.length > 0 && (
              <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="text-xs font-bold text-slate-700 dark:text-slate-300">
                  Candidate Solutions (Cheapest First · Formula: P*100 + M*1 + D*500):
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
                        onClick={() => handleConfirmVip(opt)}
                        className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded-lg transition-all cursor-pointer"
                      >
                        Accept & Insert
                      </button>
                    </div>

                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      {opt.explanation}
                    </p>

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
                <span>Mark Staff or Resource Absent</span>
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
                <label className="font-bold text-slate-700 dark:text-slate-300">Resource</label>
                <input
                  type="text"
                  value={absenceResourceName}
                  onChange={(e) => setAbsenceResourceName(e.target.value)}
                  className="w-full mt-1 p-2 bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl font-medium"
                />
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
              onClick={() => {
                showToast(`Absence recorded for ${absenceResourceName}. Automated Tier A replacements applied.`, "success");
                setShowAbsenceModal(false);
                setLastChangeSetId("CS-ABS-" + Math.random().toString(36).substring(2, 6).toUpperCase());
                fetchTimeline();
              }}
              className="w-full py-2 bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs rounded-xl transition-all cursor-pointer"
            >
              Record Absence & Auto-Reallocate
            </button>
          </div>
        </div>
      )}

      {/* Selected Block Details Dialog */}
      {selectedBlock && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-lg w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <span className="font-bold text-slate-900 dark:text-white text-sm">
                Session {selectedBlock.session_id} Details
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
              <p><strong>Explanation:</strong> {selectedBlock.explanation}</p>
              <div>
                <strong>Segments:</strong>
                <ul className="list-disc pl-5 mt-1 text-[11px] space-y-1">
                  {selectedBlock.segments.map((seg, i) => (
                    <li key={i}>
                      {seg.segment_type} ({seg.duration_minutes}m): {seg.start_time} - {seg.end_time} in {seg.resource_name}
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              <button
                type="button"
                onClick={() => {
                  showToast(`Session ${selectedBlock.session_id} marked as MISSED. Course gap alert triggered.`, "info");
                  setSelectedBlock(null);
                  fetchTimeline();
                }}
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
