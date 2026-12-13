import React, { useState, useEffect, useCallback } from "react";
import {
  CalendarDays,
  Layers,
  Clock,
  Check,
  CheckCircle2,
  Building2,
  Users,
  AlertTriangle,
  RefreshCw,
  Wrench,
  Printer,
  MessageSquare,
  XCircle,
  Calendar,
  PhoneCall,
  Plus,
} from "lucide-react";
import { DayPlannerTimelineScreen } from "./DayPlannerTimelineScreen";
import { WallBoardScreen } from "./WallBoardScreen";
import { formatHospitalStatus } from "../utils/statusLabels";
import { PatientsToInformScreen } from "./PatientsToInformScreen";
import { EmptyView } from "../ui/components/EmptyView";
import { PrintPreviewModal, PrintedDocumentState } from "../ui/components/PrintPreviewModal";
import { useLanguage } from "../i18n/LanguageContext";

interface SupervisorHomeScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

interface NeedsSchedulingCourse {
  course_id: string;
  patient_uhid: string;
  patient_name: string;
  patient_gender: string;
  procedure_code: string;
  procedure_name: string;
  total_sittings: number;
  created_at: string;
  doctor_name?: string | null;
  priority: string;
  frequency: string;
  preferred_start_date?: string | null;
  preferred_window: string;
  supervisor_notes?: string | null;
  clarification_notes?: string | null;
  status: string;
  scheduled_sittings: number;
  patient_availability?: {
    available_days?: string[];
    preferred_start_time?: string;
    preferred_end_time?: string;
    blocked_dates?: string[];
    notes?: string | null;
  } | null;
}

interface ProposedSessionItem {
  id: string;
  sitting_number: number;
  session_date: string;
  start_time: string;
  end_time: string;
  room_id: string;
  room_name: string;
  therapist_id: string;
  therapist_name: string;
  status: string;
  version: number;
}

interface CourseProposalData {
  course_id: string;
  patient_uhid: string;
  patient_name: string;
  procedure_code: string;
  procedure_name: string;
  total_sittings: number;
  sessions: ProposedSessionItem[];
  feasible: boolean;
  blocking_reason?: string | null;
  partial_scheduled: boolean;
  scheduled_count: number;
  unscheduled_sittings: Array<{ sitting_number: number; preferred_date: string; reason: string }>;
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

const WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

export const SupervisorHomeScreen: React.FC<SupervisorHomeScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
}) => {
  const { tr } = useLanguage();
  const [activeTab, setActiveTab] = useState<
    "schedule" | "needs_scheduling" | "rooms" | "therapists_reschedules" | "floor_board"
  >("needs_scheduling");

  const [toast, setToast] = useState<{ text: string; type: "success" | "error" } | null>(null);
  const notify = (text: string, type: "success" | "error" = "success") => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 4500);
  };

  // Tab 2: Needs Scheduling & Course Proposals
  const [needsScheduling, setNeedsScheduling] = useState<NeedsSchedulingCourse[]>([]);
  const [loadingOrders, setLoadingOrders] = useState(false);
  const [proposalsByCourse, setProposalsByCourse] = useState<Record<string, CourseProposalData>>({});
  const [proposalLoadingId, setProposalLoadingId] = useState<string | null>(null);
  const [agreedByMap, setAgreedByMap] = useState<Record<string, string>>({});
  const [chaperoneMap, setChaperoneMap] = useState<Record<string, string>>({});
  const [clarifyCourseId, setClarifyCourseId] = useState<string | null>(null);
  const [clarifyNotes, setClarifyNotes] = useState("");

  // Slot Editor Modal for a specific Proposed Sitting
  const [editingSession, setEditingSession] = useState<{
    courseId: string;
    session: ProposedSessionItem;
  } | null>(null);
  const [slotSearchDate, setSlotSearchDate] = useState<string>("");
  const [feasibleSlots, setFeasibleSlots] = useState<any[]>([]);
  const [slotsLoading, setSlotsLoading] = useState(false);

  // Patient Availability Drawer
  const [availPatientUhid, setAvailPatientUhid] = useState<string | null>(null);
  const [availDays, setAvailDays] = useState<string[]>(["MON", "TUE", "WED", "THU", "FRI", "SAT"]);
  const [availStart, setAvailStart] = useState("08:00");
  const [availEnd, setAvailEnd] = useState("16:30");
  const [availBlockedDates, setAvailBlockedDates] = useState("");
  const [availNotes, setAvailNotes] = useState("");

  // Tab 3: Rooms & Calendars
  const [rooms, setRooms] = useState<any[]>([]);
  const [calendarStartDate, setCalendarStartDate] = useState<string>(new Date().toISOString().split("T")[0]);
  const [roomCalendar, setRoomCalendar] = useState<any>(null);
  const [maintRoomId, setMaintRoomId] = useState<string>("");
  const [maintStartAt, setMaintStartAt] = useState<string>(`${new Date().toISOString().split("T")[0]}T13:00`);
  const [maintEndAt, setMaintEndAt] = useState<string>(`${new Date().toISOString().split("T")[0]}T15:00`);
  const [maintReason, setMaintReason] = useState<string>("Scheduled steam tank cleaning");

  // Tab 4: Therapists & Reschedule Requests
  const [therapists, setTherapists] = useState<any[]>([]);
  const [rescheduleRequests, setRescheduleRequests] = useState<any[]>([]);
  const [reviewDateMap, setReviewDateMap] = useState<Record<string, string>>({});
  const [reviewTimeMap, setReviewTimeMap] = useState<Record<string, string>>({});
  const [reviewNotesMap, setReviewNotesMap] = useState<Record<string, string>>({});

  // PDF Preview Modal
  const [printedDoc, setPrintedDoc] = useState<PrintedDocumentState | null>(null);

  // High-Level Panchakarma Procedures, Direct Course Booking & Room Configuration Modals
  const [proceduresMaster, setProceduresMaster] = useState<any[]>([]);
  const [roomTypeFilter, setRoomTypeFilter] = useState<string>("ALL");
  const [showDirectBookingModal, setShowDirectBookingModal] = useState(false);
  const [directBookingForm, setDirectBookingForm] = useState({
    patient_uhid: "",
    procedure_code: "ABHYANGA",
    total_sittings: 7,
    frequency: "DAILY",
    preferred_start_date: new Date().toISOString().split("T")[0],
    preferred_window: "MORNING",
    preferred_therapist_id: "",
    scheduling_mode: "FIXED_TIME_SAME_THERAPIST",
    depends_on_course_id: "",
    priority: "ROUTINE",
    supervisor_notes: "",
  });
  const [showAddRoomModal, setShowAddRoomModal] = useState(false);
  const [addRoomForm, setAddRoomForm] = useState({
    code: "",
    name: "",
    room_type: "PANCHAKARMA",
    floor: "Ground Floor",
    washroom_type: "ATTACHED",
    shared_washroom_id: "",
    cleaning_buffer_minutes: 15,
    open_time: "08:00",
    close_time: "17:00",
    supported_procedures: "ABHYANGA,PATRA_PINDA,KATI_BASTI,JANU_BASTI,GREEVA_BASTI,UDVARTANA",
  });

  const fetchNeedsScheduling = useCallback(async () => {
    setLoadingOrders(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/needs-scheduling`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const rows = await res.json();
        setNeedsScheduling(Array.isArray(rows) ? rows : []);
      }
    } catch {
      // Retain existing state if offline
    } finally {
      setLoadingOrders(false);
    }
  }, [apiBase, deviceHeaders]);

  const fetchRoomsAndCalendar = useCallback(async () => {
    try {
      const [rRes, cRes] = await Promise.all([
        fetch(`${apiBase}/scheduling/rooms`, { headers: { ...deviceHeaders }, credentials: "include" }),
        fetch(`${apiBase}/scheduling/rooms/calendar?start_date=${calendarStartDate}&days=7`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (rRes.ok) {
        const list = await rRes.json();
        setRooms(Array.isArray(list) ? list : []);
        if (Array.isArray(list) && list.length > 0 && !maintRoomId) {
          setMaintRoomId(list[0].id);
        }
      }
      if (cRes.ok) {
        setRoomCalendar(await cRes.json());
      }
    } catch {
      // Ignore network errors
    }
  }, [apiBase, deviceHeaders, calendarStartDate, maintRoomId]);

  const fetchTherapistsAndReschedules = useCallback(async () => {
    try {
      const [tRes, reqRes] = await Promise.all([
        fetch(`${apiBase}/scheduling/therapists`, { headers: { ...deviceHeaders }, credentials: "include" }),
        fetch(`${apiBase}/scheduling/reschedule-requests`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (tRes.ok) {
        const list = await tRes.json();
        setTherapists(Array.isArray(list) ? list : []);
      }
      if (reqRes.ok) {
        const rows = await reqRes.json();
        setRescheduleRequests(Array.isArray(rows) ? rows : []);
      }
    } catch {
      // Ignore network errors
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    fetchNeedsScheduling();
    fetchTherapistsAndReschedules();
    fetch(`${apiBase}/scheduling/procedures`, { headers: { ...deviceHeaders }, credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((rows) => {
        if (Array.isArray(rows) && rows.length > 0) setProceduresMaster(rows);
      })
      .catch(() => {});
  }, [fetchNeedsScheduling, fetchTherapistsAndReschedules, apiBase, deviceHeaders]);

  const handleCreateDirectCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!directBookingForm.patient_uhid.trim()) {
      notify("Enter Patient UHID (e.g. AS-00000001) to create Panchakarma order.", "error");
      return;
    }
    const res = await fetch(`${apiBase}/scheduling/courses/direct`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        ...directBookingForm,
        patient_uhid: directBookingForm.patient_uhid.trim(),
        preferred_therapist_id: directBookingForm.preferred_therapist_id || null,
        depends_on_course_id: directBookingForm.depends_on_course_id.trim() || null,
        supervisor_notes: directBookingForm.supervisor_notes.trim() || null,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      notify(err.detail || "Unable to create Panchakarma course.", "error");
      return;
    }
    const created = await res.json();
    setShowDirectBookingModal(false);
    await fetchNeedsScheduling();
    notify(`Panchakarma order ${created.course_id} created. Click 'Generate Slot Proposal' to allocate room & therapist.`);
  };

  const handleCreateRoom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addRoomForm.code.trim() || !addRoomForm.name.trim()) {
      notify("Room Code and Room Name are required.", "error");
      return;
    }
    const res = await fetch(`${apiBase}/scheduling/rooms`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        code: addRoomForm.code.trim().toUpperCase(),
        name: addRoomForm.name.trim(),
        room_type: addRoomForm.room_type,
        floor: addRoomForm.floor,
        washroom_type: addRoomForm.washroom_type,
        shared_washroom_id: addRoomForm.washroom_type === "SHARED" ? addRoomForm.shared_washroom_id.trim() || null : null,
        cleaning_buffer_minutes: Number(addRoomForm.cleaning_buffer_minutes) || 15,
        open_time: addRoomForm.open_time,
        close_time: addRoomForm.close_time,
        supported_procedures: addRoomForm.supported_procedures
          .split(",")
          .map((s) => s.trim().toUpperCase())
          .filter(Boolean),
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      notify(err.detail || "Failed to add Panchakarma room.", "error");
      return;
    }
    setShowAddRoomModal(false);
    setAddRoomForm((prev) => ({ ...prev, code: "", name: "" }));
    await fetchRoomsAndCalendar();
    notify("New Panchakarma therapy room added and active for scheduling.");
  };

  useEffect(() => {
    if (activeTab === "rooms") fetchRoomsAndCalendar();
    if (activeTab === "therapists_reschedules") fetchTherapistsAndReschedules();
    if (activeTab === "needs_scheduling") fetchNeedsScheduling();
  }, [activeTab, fetchRoomsAndCalendar, fetchTherapistsAndReschedules, fetchNeedsScheduling]);

  const handleGenerateProposal = async (courseId: string) => {
    setProposalLoadingId(courseId);
    try {
      const res = await fetch(`${apiBase}/scheduling/courses/${courseId}/proposal`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        notify(err.detail || "Unable to generate schedule proposal.", "error");
        return;
      }
      const data: CourseProposalData = await res.json();
      setProposalsByCourse((prev) => ({ ...prev, [courseId]: data }));
      if (data.partial_scheduled) {
        notify(
          `Partial proposal generated: ${data.scheduled_count} of ${data.total_sittings} sittings scheduled. Review unscheduled conflicts.`,
          "error"
        );
      } else {
        notify(`Proposed ${data.sessions.length} sitting(s) cleanly without conflicts.`);
      }
    } catch {
      notify("Network error generating course proposal.", "error");
    } finally {
      setProposalLoadingId(null);
    }
  };

  const handleSearchFeasibleSlots = async (sessionId: string, searchDate: string) => {
    setSlotsLoading(true);
    try {
      const res = await fetch(
        `${apiBase}/scheduling/sessions/${sessionId}/feasible-slots?search_date=${encodeURIComponent(searchDate)}`,
        {
          method: "POST",
          headers: { ...deviceHeaders },
          credentials: "include",
        }
      );
      if (res.ok) {
        const rows = await res.json();
        setFeasibleSlots(Array.isArray(rows) ? rows : []);
      }
    } finally {
      setSlotsLoading(false);
    }
  };

  const handleApplyFeasibleSlot = async (slot: any) => {
    if (!editingSession) return;
    try {
      const res = await fetch(`${apiBase}/scheduling/sessions/${editingSession.session.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          session_date: slot.session_date,
          start_time: slot.start_time,
          room_id: slot.room_id,
          therapist_id: slot.therapist_id,
          version: editingSession.session.version,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        notify(err.detail || "Unable to reassign sitting slot.", "error");
        return;
      }
      const cId = editingSession.courseId;
      setEditingSession(null);
      await handleGenerateProposal(cId);
      notify(`Updated sitting slot to ${slot.session_date} ${slot.start_time} (${slot.room_name}).`);
    } catch {
      notify("Network error updating sitting slot.", "error");
    }
  };

  const handleAcceptCourse = async (course: NeedsSchedulingCourse) => {
    const agreedBy = (agreedByMap[course.course_id] || course.patient_name || "Patient").trim();
    try {
      const res = await fetch(`${apiBase}/scheduling/courses/${course.course_id}/accept`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          patient_agreed: true,
          agreed_by_name: agreedBy,
          chaperone_name: (chaperoneMap[course.course_id] || "").trim() || null,
          notes: "Accepted & reserved from Supervisor Scheduling Workbench",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        notify(err.detail || "Unable to reserve course schedule.", "error");
        return;
      }
      const data = await res.json();
      // Record witnessed informed procedure consent when patient agrees on schedule desk
      await fetch(`${apiBase}/floor/consents`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          patient_uhid: course.patient_uhid,
          procedure_code: course.procedure_code,
          consent_text: `Informed consent for ${course.procedure_name} (${course.total_sittings} sittings) explained in patient language.`,
          signer_name: agreedBy,
          signer_relation: "SELF",
          witness_name: "Panchakarma Supervisor",
        }),
      }).catch(() => {});
      notify(`Reserved ${course.procedure_name} schedule & logged consent for ${course.patient_name} (${data.status}).`);
      await fetchNeedsScheduling();
    } catch {
      notify("Network error accepting schedule.", "error");
    }
  };

  const handleDownloadScheduleCard = async (course: NeedsSchedulingCourse) => {
    try {
      const res = await fetch(`${apiBase}/scheduling/courses/${course.course_id}/card`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
        notify(err.detail || "Schedule card not yet available (accept course first).", "error");
        return;
      }
      const buf = await res.arrayBuffer();
      setPrintedDoc({
        title: `Panchakarma Therapy Card — ${course.patient_name} (${course.course_id})`,
        documentType: "a4_pdf",
        isReprint: false,
        reprintCount: 0,
        pdfBase64: arrayBufferToBase64(buf),
      });
    } catch {
      notify("Network error downloading PDF schedule card.", "error");
    }
  };

  const handleSendClarification = async (courseId: string) => {
    if (clarifyNotes.trim().length < 3) {
      notify("Enter clarification notes (min 3 chars) for the doctor.", "error");
      return;
    }
    const res = await fetch(`${apiBase}/scheduling/courses/${courseId}/clarify`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({ clarification_notes: clarifyNotes.trim() }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      notify(err.detail || "Unable to send clarification request.", "error");
      return;
    }
    setClarifyCourseId(null);
    setClarifyNotes("");
    await fetchNeedsScheduling();
    notify("Clarification request sent back to Doctor Dashboard.");
  };

  const handleCancelCourse = async (courseId: string) => {
    const res = await fetch(
      `${apiBase}/scheduling/courses/${courseId}/cancel?reason=${encodeURIComponent("Cancelled by Panchakarma Supervisor")}`,
      {
        method: "POST",
        headers: { ...deviceHeaders },
        credentials: "include",
      }
    );
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Cancel failed" }));
      notify(err.detail || "Unable to cancel course.", "error");
      return;
    }
    await fetchNeedsScheduling();
    notify(`Cancelled course ${courseId}.`);
  };

  const handleSavePatientAvailability = async () => {
    if (!availPatientUhid) return;
    const blockedList = availBlockedDates
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const res = await fetch(`${apiBase}/scheduling/patients/${encodeURIComponent(availPatientUhid)}/availability`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        available_days: availDays,
        preferred_start_time: availStart,
        preferred_end_time: availEnd,
        blocked_dates: blockedList,
        notes: availNotes || null,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Save failed" }));
      notify(err.detail || "Unable to save patient availability.", "error");
      return;
    }
    setAvailPatientUhid(null);
    await fetchNeedsScheduling();
    notify("Saved patient availability preferences.");
  };

  const handleToggleRoomStatus = async (room: any, newStatus: string) => {
    const res = await fetch(`${apiBase}/scheduling/rooms/${room.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({ status: newStatus }),
    });
    if (!res.ok) {
      notify("Unable to update room status.", "error");
      return;
    }
    await fetchRoomsAndCalendar();
    notify(`${room.name} marked ${newStatus}.`);
  };

  const handleCreateMaintenance = async () => {
    if (!maintRoomId || maintReason.trim().length < 3) {
      notify("Select a room and enter a maintenance reason.", "error");
      return;
    }
    const res = await fetch(`${apiBase}/scheduling/rooms/${maintRoomId}/maintenance`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        start_at: `${maintStartAt}:00+05:30`,
        end_at: `${maintEndAt}:00+05:30`,
        reason: maintReason.trim(),
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed" }));
      notify(err.detail || "Failed to add maintenance block.", "error");
      return;
    }
    await fetchRoomsAndCalendar();
    notify("Room maintenance window scheduled and protected from bookings.");
  };

  const handleCancelMaintenance = async (maintId: string) => {
    const res = await fetch(`${apiBase}/scheduling/rooms/maintenance/${maintId}/cancel`, {
      method: "POST",
      headers: { ...deviceHeaders },
      credentials: "include",
    });
    if (res.ok) {
      await fetchRoomsAndCalendar();
      notify("Maintenance block cancelled.");
    }
  };

  const handleToggleTherapistLeave = async (t: any) => {
    const nextLeave = !t.is_on_leave;
    const res = await fetch(`${apiBase}/scheduling/therapists/${t.resource_id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        is_on_leave: nextLeave,
        leave_until: nextLeave ? new Date(Date.now() + 86400000).toISOString().split("T")[0] : null,
      }),
    });
    if (!res.ok) {
      notify("Unable to update therapist leave status.", "error");
      return;
    }
    await fetchTherapistsAndReschedules();
    notify(`${t.name} ${nextLeave ? "marked ON LEAVE" : "marked AVAILABLE"}.`);
  };

  const handleReviewReschedule = async (req: any, action: "APPROVE" | "REJECT") => {
    const res = await fetch(`${apiBase}/scheduling/reschedule-requests/${req.request_id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        action,
        new_date: action === "APPROVE" ? reviewDateMap[req.request_id] || req.preferred_date || req.current_date : null,
        new_start_time: action === "APPROVE" ? reviewTimeMap[req.request_id] || req.current_start_time : null,
        review_notes: reviewNotesMap[req.request_id] || (action === "APPROVE" ? "Approved by Supervisor" : "Slot unavailable"),
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `Request could not be completed` }));
      notify(err.detail || "Reschedule review failed (check constraints).", "error");
      return;
    }
    await fetchTherapistsAndReschedules();
    notify(`Reschedule request ${req.request_id} ${action === "APPROVE" ? "APPROVED & rescheduled" : "REJECTED"}.`);
  };

  const pendingRescheduleCount = rescheduleRequests.filter((r) => r.status === "PENDING").length;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-center text-[var(--color-action)]">
              <CalendarDays className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-[var(--color-text)]">
                {tr("supervisor.title", "Panchakarma Scheduling & Unit Operations")}
              </h2>
              <p className="text-xs text-[var(--color-muted)] mt-0.5">
                {tr(
                  "supervisor.subtitle",
                  "Approve doctor therapy orders, manage room & therapist availability, review reschedule requests, and publish daily rosters."
                )}
              </p>
            </div>
          </div>

          <span className="px-3 py-1 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-muted)] rounded-full text-xs font-semibold">
            {tr("supervisor.badge", "Supervisor Workstation")}
          </span>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "needs_scheduling", label: `Needs Scheduling (${needsScheduling.length})`, icon: Layers },
            { id: "schedule", label: "Schedule & Timeline", icon: CalendarDays },
            { id: "rooms", label: `Rooms & Calendars (${rooms.length})`, icon: Building2 },
            {
              id: "therapists_reschedules",
              label: `Therapists & Reschedules (${pendingRescheduleCount} pending)`,
              icon: Users,
            },
            { id: "floor_board", label: "Floor Board & Calls", icon: Clock },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-2 rounded-xl font-bold flex items-center gap-1.5 transition-all cursor-pointer ${
                  isActive
                    ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                    : "bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {toast && (
        <div
          role="status"
          className={`p-3 border text-xs rounded-xl flex items-center justify-between shadow-xs ${
            toast.type === "error"
              ? "bg-rose-500/10 border-rose-500/50 text-rose-400"
              : "bg-[var(--color-raised)] border-[var(--color-action)] text-[var(--color-text)]"
          }`}
        >
          <div className="flex items-center gap-2">
            {toast.type === "error" ? (
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            )}
            <span>{toast.text}</span>
          </div>
          <button type="button" onClick={() => setToast(null)} className="text-xs font-bold underline cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {/* Tab 1: Schedule & Day Planner Timeline */}
      {activeTab === "schedule" && (
        <DayPlannerTimelineScreen
          apiBase={apiBase}
          deviceHeaders={deviceHeaders}
          onNavigateToInform={() => setActiveTab("floor_board")}
        />
      )}

      {/* Tab 2: Needs Scheduling */}
      {activeTab === "needs_scheduling" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Doctor Treatment Orders Awaiting Scheduling ({needsScheduling.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Generate conflict-free multi-sitting proposals, inspect partial scheduling honesty, customize sittings, and accept courses.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setShowDirectBookingModal(true)}
                className="px-3.5 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold flex items-center gap-1.5 cursor-pointer shadow-xs"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>New Panchakarma Booking</span>
              </button>
              <button
                type="button"
                onClick={fetchNeedsScheduling}
                className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loadingOrders ? "animate-spin" : ""}`} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          {needsScheduling.length === 0 ? (
            <EmptyView
              title="No pending Panchakarma treatment orders"
              description="Signed consultations containing Panchakarma plans will appear here automatically."
            />
          ) : (
            <div className="space-y-4">
              {needsScheduling.map((course) => {
                const proposal = proposalsByCourse[course.course_id];
                return (
                  <div
                    key={course.course_id}
                    className="p-5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-4 text-xs"
                  >
                    <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-sm text-[var(--color-text)]">{course.patient_name}</span>
                          <span className="font-mono text-[11px] text-[var(--color-muted)]">{course.patient_uhid}</span>
                          <span className="px-2 py-0.5 rounded-full bg-[var(--color-action)]/15 text-[var(--color-action)] font-bold">
                            {course.procedure_name} ({course.total_sittings} sittings)
                          </span>
                          <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-400 font-bold text-[10px]">
                            {formatHospitalStatus(course.status)}
                          </span>
                        </div>
                        <div className="text-[11px] text-[var(--color-muted)] flex flex-wrap gap-3">
                          <span>Course ID: <strong className="font-mono">{course.course_id}</strong></span>
                          <span>Ordered by: {course.doctor_name || "Duty Physician"}</span>
                          <span>Frequency: {course.frequency}</span>
                          <span>Preferred Window: {course.preferred_window}</span>
                          {course.preferred_start_date && <span>Start: {course.preferred_start_date}</span>}
                        </div>
                        {course.supervisor_notes && (
                          <div className="text-[11px] text-sky-400">
                            <strong>Doctor Instructions:</strong> {course.supervisor_notes}
                          </div>
                        )}
                        {course.clarification_notes && (
                          <div className="text-[11px] text-amber-400">
                            <strong>Clarification Requested:</strong> {course.clarification_notes}
                          </div>
                        )}
                        {course.patient_availability && (
                          <div className="text-[11px] text-emerald-400">
                            <strong>Patient Availability:</strong>{" "}
                            {(course.patient_availability.available_days || []).join(", ")} ·{" "}
                            {course.patient_availability.preferred_start_time}–{course.patient_availability.preferred_end_time}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            setAvailPatientUhid(course.patient_uhid);
                            setAvailDays(
                              course.patient_availability?.available_days || ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
                            );
                            setAvailStart(course.patient_availability?.preferred_start_time || "08:00");
                            setAvailEnd(course.patient_availability?.preferred_end_time || "16:30");
                            setAvailBlockedDates((course.patient_availability?.blocked_dates || []).join(", "));
                            setAvailNotes(course.patient_availability?.notes || "");
                          }}
                          className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] font-bold cursor-pointer"
                        >
                          Patient Availability
                        </button>
                        <button
                          type="button"
                          disabled={proposalLoadingId === course.course_id}
                          onClick={() => handleGenerateProposal(course.course_id)}
                          className="px-3.5 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold cursor-pointer"
                        >
                          {proposalLoadingId === course.course_id ? "Generating..." : "Generate Schedule Proposal"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setClarifyCourseId(clarifyCourseId === course.course_id ? null : course.course_id);
                            setClarifyNotes("");
                          }}
                          className="px-3 py-1.5 rounded-xl border border-amber-500/40 text-amber-400 font-bold flex items-center gap-1 cursor-pointer"
                        >
                          <MessageSquare className="w-3.5 h-3.5" />
                          <span>Clarify</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCancelCourse(course.course_id)}
                          className="px-3 py-1.5 rounded-xl border border-rose-500/40 text-rose-400 font-bold flex items-center gap-1 cursor-pointer"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Cancel</span>
                        </button>
                      </div>
                    </div>

                    {clarifyCourseId === course.course_id && (
                      <div className="p-3 rounded-xl bg-[var(--color-card)] border border-amber-500/40 flex flex-col sm:flex-row gap-2">
                        <input
                          type="text"
                          value={clarifyNotes}
                          onChange={(e) => setClarifyNotes(e.target.value)}
                          placeholder="Ask doctor to clarify sittings, oil prep, or contraindications..."
                          className="flex-1 px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                        />
                        <button
                          type="button"
                          onClick={() => handleSendClarification(course.course_id)}
                          className="px-3.5 py-1.5 rounded-xl bg-amber-600 text-white font-bold cursor-pointer"
                        >
                          Send to Doctor
                        </button>
                      </div>
                    )}

                    {/* Generated Proposal & Partial Honesty Display */}
                    {proposal && (
                      <div className="p-4 rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-bold text-[var(--color-text)]">
                            Schedule Proposal: {proposal.scheduled_count} / {proposal.total_sittings} Sittings Planned
                          </div>
                          {!proposal.feasible && proposal.blocking_reason && (
                            <span className="text-amber-400 font-semibold">{proposal.blocking_reason}</span>
                          )}
                        </div>

                        {proposal.partial_scheduled && proposal.unscheduled_sittings.length > 0 && (
                          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 text-rose-300 space-y-1">
                            <div className="font-bold flex items-center gap-1.5">
                              <AlertTriangle className="w-4 h-4" />
                              <span>
                                Partial Scheduling Notice ({proposal.unscheduled_sittings.length} sitting(s) unscheduled):
                              </span>
                            </div>
                            {proposal.unscheduled_sittings.map((u: any) => (
                              <div key={u.sitting_number} className="text-[11px]">
                                • Sitting #{u.sitting_number} ({u.attempted_from || u.preferred_date || "Pending"}): {u.reason}
                              </div>
                            ))}
                          </div>
                        )}

                        <div className="space-y-2">
                          {proposal.sessions.map((ses) => (
                            <div
                              key={ses.id}
                              className="p-2.5 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)] flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono font-bold text-[var(--color-action)]">
                                  Sitting #{ses.sitting_number}
                                </span>
                                <span className="font-bold">{ses.session_date}</span>
                                <span className="font-mono">
                                  {ses.start_time}–{ses.end_time}
                                </span>
                                <span className="text-[var(--color-muted)]">
                                  {ses.room_name} · {ses.therapist_name}
                                </span>
                              </div>
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingSession({ courseId: course.course_id, session: ses });
                                  setSlotSearchDate(ses.session_date);
                                  void handleSearchFeasibleSlots(ses.id, ses.session_date);
                                }}
                                className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] font-bold cursor-pointer"
                              >
                                Change Slot
                              </button>
                            </div>
                          ))}
                        </div>

                        {proposal.sessions.length > 0 && (
                          <div className="pt-3 border-t border-[var(--color-border)] flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
                            <div className="flex flex-wrap gap-2 flex-1">
                              <input
                                type="text"
                                placeholder="Agreed By (Patient / Attendant Name)"
                                value={agreedByMap[course.course_id] ?? course.patient_name}
                                onChange={(e) =>
                                  setAgreedByMap((prev) => ({ ...prev, [course.course_id]: e.target.value }))
                                }
                                className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                              />
                              <input
                                type="text"
                                placeholder="Chaperone Name (optional)"
                                value={chaperoneMap[course.course_id] || ""}
                                onChange={(e) =>
                                  setChaperoneMap((prev) => ({ ...prev, [course.course_id]: e.target.value }))
                                }
                                className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                              />
                            </div>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => handleDownloadScheduleCard(course)}
                                className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-bold flex items-center gap-1.5 cursor-pointer"
                              >
                                <Printer className="w-3.5 h-3.5" />
                                <span>Schedule Card PDF</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => handleAcceptCourse(course)}
                                className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] font-bold rounded-xl flex items-center gap-1.5 cursor-pointer"
                              >
                                <Check className="w-3.5 h-3.5" />
                                <span>Accept &amp; Reserve</span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Rooms & Calendars */}
      {activeTab === "rooms" && (
        <div className="space-y-6">
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold text-sm text-[var(--color-text)] flex items-center gap-2">
                <Wrench className="w-4 h-4 text-amber-500" />
                <span>Block Room Maintenance Window &amp; Room Configuration</span>
              </h3>
              <div className="flex items-center gap-2 text-xs">
                <select
                  value={roomTypeFilter}
                  onChange={(e) => setRoomTypeFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-semibold"
                >
                  <option value="ALL">All Room Types</option>
                  <option value="PANCHAKARMA">Panchakarma General</option>
                  <option value="SHODHANA">Shodhana Suite</option>
                  <option value="SHIRODHARA">Shirodhara Suite</option>
                  <option value="STEAM">Swedana / Steam</option>
                </select>
                <button
                  type="button"
                  onClick={() => setShowAddRoomModal(true)}
                  className="px-3 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold flex items-center gap-1 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add Room</span>
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-2 text-xs">
              <select
                value={maintRoomId}
                onChange={(e) => setMaintRoomId(e.target.value)}
                className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              >
                {rooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.code})
                  </option>
                ))}
              </select>
              <input
                type="datetime-local"
                value={maintStartAt}
                onChange={(e) => setMaintStartAt(e.target.value)}
                className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
              <input
                type="datetime-local"
                value={maintEndAt}
                onChange={(e) => setMaintEndAt(e.target.value)}
                className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
              <input
                type="text"
                value={maintReason}
                onChange={(e) => setMaintReason(e.target.value)}
                placeholder="Maintenance reason"
                className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
              <button
                type="button"
                onClick={handleCreateMaintenance}
                className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold cursor-pointer"
              >
                Block Maintenance
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
              {rooms
                .filter((r) => roomTypeFilter === "ALL" || r.room_type === roomTypeFilter)
                .map((r) => (
                <div
                  key={r.id}
                  className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="font-bold text-sm text-[var(--color-text)]">{r.name}</div>
                      <div className="text-[11px] text-[var(--color-muted)]">
                        {r.code} · {r.room_type} · {r.washroom_type || "SHARED"} Washroom
                        {r.shared_washroom_id ? ` (${r.shared_washroom_id})` : ""} · Hours: {r.open_time}–{r.close_time} · Clean Buffer:{" "}
                        {r.cleaning_buffer_minutes}m
                      </div>
                    </div>
                    <select
                      value={r.status}
                      onChange={(e) => handleToggleRoomStatus(r, e.target.value)}
                      className="px-2.5 py-1 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] font-bold"
                    >
                      <option value="AVAILABLE">AVAILABLE</option>
                      <option value="MAINTENANCE">MAINTENANCE</option>
                      <option value="CLEANING">CLEANING</option>
                    </select>
                  </div>
                  <div className="text-[11px] text-[var(--color-muted)]">
                    Supported Procedures:{" "}
                    <span className="font-mono text-[var(--color-text)]">
                      {(r.supported_procedures || []).join(", ") || "All"}
                    </span>
                  </div>
                  {r.maintenance_windows?.length > 0 && (
                    <div className="space-y-1 pt-1">
                      {r.maintenance_windows.map((m: any) => (
                        <div
                          key={m.id}
                          className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-[11px]"
                        >
                          <span>
                            Maintenance: {m.start_at.slice(0, 16)} → {m.end_at.slice(0, 16)} ({m.reason})
                          </span>
                          <button
                            type="button"
                            onClick={() => handleCancelMaintenance(m.id)}
                            className="text-rose-400 font-bold underline cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* 7-Day Room Calendar Grid */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-[var(--color-text)] flex items-center gap-2">
                <Calendar className="w-4 h-4 text-[var(--color-action)]" />
                <span>7-Day Room Allocation Calendar</span>
              </h3>
              <input
                type="date"
                value={calendarStartDate}
                onChange={(e) => setCalendarStartDate(e.target.value)}
                className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
            </div>

            {roomCalendar?.rooms?.length ? (
              (() => {
                const startD = roomCalendar.start_date ? new Date(roomCalendar.start_date) : new Date(calendarStartDate);
                const dates = Array.from({ length: 7 }, (_, i) => {
                  const d = new Date(startD.getTime() + i * 86400000);
                  return d.toISOString().split("T")[0];
                });
                const calSessions = Array.isArray(roomCalendar.sessions) ? roomCalendar.sessions : [];
                const calMaints = Array.isArray(roomCalendar.maintenance) ? roomCalendar.maintenance : [];
                return (
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-left">
                      <thead>
                        <tr className="border-b border-[var(--color-border)] text-[11px] text-[var(--color-muted)]">
                          <th className="py-2 pr-3">Room</th>
                          {dates.map((d) => (
                            <th key={d} className="py-2 px-2 font-mono">
                              {d}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)]">
                        {roomCalendar.rooms.map((rm: any) => (
                          <tr key={rm.id}>
                            <td className="py-3 pr-3 font-bold align-top whitespace-nowrap">{rm.name}</td>
                            {dates.map((d) => {
                              const daySessions = calSessions.filter(
                                (s: any) => s.room_id === rm.id && s.session_date === d
                              );
                              const dayMaints = calMaints.filter(
                                (m: any) =>
                                  m.room_id === rm.id &&
                                  (m.start_at || "").slice(0, 10) <= d &&
                                  (m.end_at || "").slice(0, 10) >= d
                              );
                              return (
                                <td key={d} className="py-2 px-2 align-top min-w-[140px]">
                                  {daySessions.length === 0 && dayMaints.length === 0 ? (
                                    <span className="text-[10px] text-[var(--color-muted)] italic">Open</span>
                                  ) : (
                                    <div className="space-y-1">
                                      {dayMaints.map((m: any) => (
                                        <div
                                          key={m.id}
                                          className="p-1.5 rounded-lg text-[10px] border bg-amber-500/15 border-amber-500/40 text-amber-300"
                                        >
                                          <div className="font-bold">MAINTENANCE</div>
                                          <div className="truncate">{m.reason}</div>
                                        </div>
                                      ))}
                                      {daySessions.map((it: any) => (
                                        <div
                                          key={it.id}
                                          className="p-1.5 rounded-lg text-[10px] border bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                                        >
                                          <div className="font-mono font-bold">
                                            {it.start_time}–{it.end_time}
                                          </div>
                                          <div className="truncate font-semibold">{it.patient_name || it.patient_uhid}</div>
                                          <div className="truncate">{it.procedure_name} (#{it.sitting_number})</div>
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                );
              })()
            ) : (
              <div className="text-[var(--color-muted)]">Loading room calendar...</div>
            )}
          </div>
        </div>
      )}

      {/* Tab 4: Therapists & Reschedule Requests */}
      {activeTab === "therapists_reschedules" && (
        <div className="space-y-6">
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <h3 className="font-bold text-sm text-[var(--color-text)]">Therapist Availability &amp; Workload</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              {therapists.map((t) => (
                <div
                  key={t.resource_id}
                  className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-[var(--color-text)]">{t.name}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[var(--color-card)]">
                        {t.gender}
                      </span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          t.is_on_leave ? "bg-rose-500/15 text-rose-400" : "bg-emerald-500/15 text-emerald-400"
                        }`}
                      >
                        {t.is_on_leave ? "ON LEAVE" : "AVAILABLE"}
                      </span>
                    </div>
                    <div className="text-[11px] text-[var(--color-muted)]">
                      Shift: {t.shift_start}–{t.shift_end} · Daily Limit: {t.sessions_on_date}/{t.max_sessions_per_day}
                    </div>
                    <div className="text-[10px] font-mono text-[var(--color-muted)]">
                      Qualifications: {(t.qualifications || []).join(", ")}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleToggleTherapistLeave(t)}
                    className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                      t.is_on_leave ? "bg-emerald-600 text-white" : "bg-rose-600 text-white"
                    }`}
                  >
                    {t.is_on_leave ? "Return to Duty" : "Mark On Leave"}
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Patient Reschedule Requests ({rescheduleRequests.length})
            </h3>
            {rescheduleRequests.length === 0 ? (
              <EmptyView
                title="No reschedule requests submitted"
                description="Patient-initiated reschedule requests from the Patient Portal will appear here for Supervisor review."
              />
            ) : (
              <div className="space-y-3 text-xs">
                {rescheduleRequests.map((req) => (
                  <div
                    key={req.request_id}
                    className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-bold text-sm text-[var(--color-text)]">{req.patient_name}</span>{" "}
                        <span className="font-mono text-[var(--color-muted)]">({req.patient_uhid})</span> —{" "}
                        <span className="font-semibold text-[var(--color-action)]">
                          {req.procedure_name} Sitting #{req.sitting_number}
                        </span>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full font-bold text-[10px] bg-amber-500/15 text-amber-400">
                        {formatHospitalStatus(req.status)}
                      </span>
                    </div>
                    <div className="text-[11px] text-[var(--color-muted)]">
                      Current: <strong>{req.current_date} {req.current_start_time}</strong> → Requested:{" "}
                      <strong>{req.preferred_date || "Flexible"} ({req.preferred_window || "ANY"})</strong> · Reason:{" "}
                      <em>{req.reason}</em>
                    </div>
                    {req.status === "PENDING" && (
                      <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 pt-1">
                        <input
                          type="date"
                          value={reviewDateMap[req.request_id] || req.preferred_date || req.current_date}
                          onChange={(e) =>
                            setReviewDateMap((prev) => ({ ...prev, [req.request_id]: e.target.value }))
                          }
                          className="px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)]"
                        />
                        <input
                          type="time"
                          value={reviewTimeMap[req.request_id] || req.current_start_time}
                          onChange={(e) =>
                            setReviewTimeMap((prev) => ({ ...prev, [req.request_id]: e.target.value }))
                          }
                          className="px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)]"
                        />
                        <input
                          type="text"
                          placeholder="Supervisor review notes"
                          value={reviewNotesMap[req.request_id] || ""}
                          onChange={(e) =>
                            setReviewNotesMap((prev) => ({ ...prev, [req.request_id]: e.target.value }))
                          }
                          className="px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)]"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleReviewReschedule(req, "APPROVE")}
                            className="flex-1 py-1.5 rounded-xl bg-emerald-600 text-white font-bold cursor-pointer"
                          >
                            Approve &amp; Move
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReviewReschedule(req, "REJECT")}
                            className="flex-1 py-1.5 rounded-xl bg-rose-600 text-white font-bold cursor-pointer"
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 5: Live Floor Board & Patients to Inform Queue */}
      {activeTab === "floor_board" && (
        <div className="space-y-6">
          <WallBoardScreen apiBase={apiBase} deviceHeaders={deviceHeaders} />
          <div className="pt-2">
            <h3 className="font-bold text-sm text-[var(--color-text)] mb-3 flex items-center gap-2">
              <PhoneCall className="w-4 h-4 text-sky-500" />
              <span>Patients to Inform Call Queue</span>
            </h3>
            <PatientsToInformScreen apiBase={apiBase} deviceHeaders={deviceHeaders} userRole="SUPERVISOR" />
          </div>
        </div>
      )}

      {/* Modal: Feasible Slot Picker for Proposed Sitting */}
      {editingSession && (
        <div className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4">
          <div className="w-full max-w-xl rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 space-y-4 shadow-2xl max-h-[85vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-[var(--color-border)]">
              <h3 className="font-bold text-sm">
                Change Slot — Sitting #{editingSession.session.sitting_number}
              </h3>
              <button
                type="button"
                onClick={() => setEditingSession(null)}
                className="font-bold text-[var(--color-muted)] cursor-pointer"
              >
                ✕
              </button>
            </div>
            <div className="flex gap-2">
              <input
                type="date"
                value={slotSearchDate}
                onChange={(e) => setSlotSearchDate(e.target.value)}
                className="flex-1 px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
              />
              <button
                type="button"
                onClick={() => handleSearchFeasibleSlots(editingSession.session.id, slotSearchDate)}
                className="px-4 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
              >
                Find Feasible Slots
              </button>
            </div>
            {slotsLoading ? (
              <div className="py-6 text-center text-[var(--color-muted)]">Checking room, therapist &amp; gender rules...</div>
            ) : feasibleSlots.length === 0 ? (
              <div className="py-6 text-center text-[var(--color-muted)]">
                No feasible slots found on {slotSearchDate}. Try another date.
              </div>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {feasibleSlots.map((slot, idx) => (
                  <div
                    key={idx}
                    className="p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between"
                  >
                    <div>
                      <span className="font-mono font-bold">
                        {slot.start_time}–{slot.end_time}
                      </span>{" "}
                      · {slot.room_name} · Therapist: {slot.therapist_name}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleApplyFeasibleSlot(slot)}
                      className="px-3 py-1 rounded-lg bg-emerald-600 text-white font-bold cursor-pointer"
                    >
                      Select
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modal: Patient Availability Editor */}
      {availPatientUhid && (
        <div className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 space-y-4 shadow-2xl text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-[var(--color-border)]">
              <h3 className="font-bold text-sm">Patient Availability — {availPatientUhid}</h3>
              <button
                type="button"
                onClick={() => setAvailPatientUhid(null)}
                className="font-bold text-[var(--color-muted)] cursor-pointer"
              >
                ✕
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <div className="font-bold mb-1">Available Days</div>
                <div className="flex flex-wrap gap-1.5">
                  {WEEKDAYS.map((d) => {
                    const active = availDays.includes(d);
                    return (
                      <button
                        key={d}
                        type="button"
                        onClick={() =>
                          setAvailDays((prev) => (active ? prev.filter((x) => x !== d) : [...prev, d]))
                        }
                        className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                          active ? "bg-[var(--color-action)] text-[var(--color-action-text)]" : "bg-[var(--color-raised)]"
                        }`}
                      >
                        {d}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="space-y-1">
                  <span className="font-bold">Preferred From</span>
                  <input
                    type="time"
                    value={availStart}
                    onChange={(e) => setAvailStart(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-bold">Preferred To</span>
                  <input
                    type="time"
                    value={availEnd}
                    onChange={(e) => setAvailEnd(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                  />
                </label>
              </div>
              <label className="block space-y-1">
                <span className="font-bold">Blocked Dates (comma-separated YYYY-MM-DD)</span>
                <input
                  type="text"
                  value={availBlockedDates}
                  onChange={(e) => setAvailBlockedDates(e.target.value)}
                  placeholder="2026-12-10, 2026-12-11"
                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
              <label className="block space-y-1">
                <span className="font-bold">Notes</span>
                <input
                  type="text"
                  value={availNotes}
                  onChange={(e) => setAvailNotes(e.target.value)}
                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setAvailPatientUhid(null)}
                className="px-4 py-1.5 rounded-xl bg-[var(--color-raised)] font-bold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSavePatientAvailability}
                className="px-4 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
              >
                Save Availability
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Direct Panchakarma Booking Modal */}
      {showDirectBookingModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateDirectCourse}
            className="w-full max-w-lg rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 space-y-4 text-xs shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-[var(--color-border)] pb-3">
              <h4 className="font-bold text-sm text-[var(--color-text)]">Create Direct Panchakarma Room Booking</h4>
              <button type="button" onClick={() => setShowDirectBookingModal(false)} className="text-[var(--color-muted)] font-bold cursor-pointer">✕</button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Patient UHID *</span>
                <input
                  required
                  value={directBookingForm.patient_uhid}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, patient_uhid: e.target.value })}
                  placeholder="AS-00000001"
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Panchakarma Therapy *</span>
                <select
                  value={directBookingForm.procedure_code}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, procedure_code: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                >
                  {(proceduresMaster.length > 0
                    ? proceduresMaster
                    : [
                        { code: "ABHYANGA", name_en: "Abhyanga" },
                        { code: "SHIRODHARA", name_en: "Shirodhara" },
                        { code: "KATI_BASTI", name_en: "Kati Basti" },
                        { code: "VIRECHANA", name_en: "Virechana Karma" },
                        { code: "VAMANA", name_en: "Vamana Karma" },
                        { code: "BASTI", name_en: "Basti Karma" },
                      ]
                  ).map((p: any) => (
                    <option key={p.code} value={p.code}>
                      {p.name_en} ({p.standard_duration_minutes || 45}m)
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Sittings</span>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={directBookingForm.total_sittings}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, total_sittings: Number(e.target.value) || 7 })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Frequency</span>
                <select
                  value={directBookingForm.frequency}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, frequency: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                >
                  <option value="DAILY">Daily</option>
                  <option value="ALTERNATE_DAY">Alternate Day</option>
                  <option value="WEEKLY">Weekly</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Start Date</span>
                <input
                  type="date"
                  value={directBookingForm.preferred_start_date}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, preferred_start_date: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Scheduling Mode</span>
                <select
                  value={directBookingForm.scheduling_mode}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, scheduling_mode: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                >
                  <option value="FIXED_TIME_SAME_THERAPIST">Fixed Daily Time + Same Therapist</option>
                  <option value="EARLIEST_COMPATIBLE">Earliest Available Compatible Slot</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Preferred Therapist (Optional)</span>
                <select
                  value={directBookingForm.preferred_therapist_id}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, preferred_therapist_id: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                >
                  <option value="">Auto-select qualified therapist</option>
                  {therapists.map((th: any) => (
                    <option key={th.resource_id} value={th.resource_id}>
                      {th.name} ({th.gender})
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold text-[var(--color-text)]">Depends On Course ID (Optional)</span>
                <input
                  value={directBookingForm.depends_on_course_id}
                  onChange={(e) => setDirectBookingForm({ ...directBookingForm, depends_on_course_id: e.target.value })}
                  placeholder="e.g. CRS-261201-0001"
                  className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]"
                />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowDirectBookingModal(false)} className="px-4 py-2 rounded-xl bg-[var(--color-raised)] font-bold cursor-pointer">
                Cancel
              </button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer">
                Create Order &amp; Check Slots
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Add Panchakarma Room Modal */}
      {showAddRoomModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateRoom}
            className="w-full max-w-lg rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 space-y-4 text-xs shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-[var(--color-border)] pb-3">
              <h4 className="font-bold text-sm text-[var(--color-text)]">Add Configurable Panchakarma Room</h4>
              <button type="button" onClick={() => setShowAddRoomModal(false)} className="text-[var(--color-muted)] font-bold cursor-pointer">✕</button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1">
                <span className="font-bold">Room Code *</span>
                <input required value={addRoomForm.code} onChange={(e) => setAddRoomForm({ ...addRoomForm, code: e.target.value })} placeholder="ROOM-PK-03" className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]" />
              </label>
              <label className="space-y-1">
                <span className="font-bold">Room Name *</span>
                <input required value={addRoomForm.name} onChange={(e) => setAddRoomForm({ ...addRoomForm, name: e.target.value })} placeholder="Panchakarma Suite 3" className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]" />
              </label>
              <label className="space-y-1">
                <span className="font-bold">Room Type</span>
                <select value={addRoomForm.room_type} onChange={(e) => setAddRoomForm({ ...addRoomForm, room_type: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]">
                  <option value="PANCHAKARMA">PANCHAKARMA</option>
                  <option value="SHODHANA">SHODHANA</option>
                  <option value="SHIRODHARA">SHIRODHARA</option>
                  <option value="STEAM">STEAM</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold">Washroom Type</span>
                <select value={addRoomForm.washroom_type} onChange={(e) => setAddRoomForm({ ...addRoomForm, washroom_type: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]">
                  <option value="ATTACHED">ATTACHED (Private)</option>
                  <option value="SHARED">SHARED</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold">Cleaning Buffer (mins)</span>
                <input type="number" min={0} max={60} value={addRoomForm.cleaning_buffer_minutes} onChange={(e) => setAddRoomForm({ ...addRoomForm, cleaning_buffer_minutes: Number(e.target.value) || 15 })} className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]" />
              </label>
              <label className="space-y-1">
                <span className="font-bold">Shared Washroom ID</span>
                <input value={addRoomForm.shared_washroom_id} onChange={(e) => setAddRoomForm({ ...addRoomForm, shared_washroom_id: e.target.value })} placeholder="WASH-GRP-1" disabled={addRoomForm.washroom_type === "ATTACHED"} className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] disabled:opacity-50" />
              </label>
              <label className="space-y-1 col-span-2">
                <span className="font-bold">Supported Procedures (comma-separated codes)</span>
                <input value={addRoomForm.supported_procedures} onChange={(e) => setAddRoomForm({ ...addRoomForm, supported_procedures: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-mono text-[11px]" />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowAddRoomModal(false)} className="px-4 py-2 rounded-xl bg-[var(--color-raised)] font-bold cursor-pointer">Cancel</button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer">Save Room</button>
            </div>
          </form>
        </div>
      )}

      {/* Printable Schedule Card PDF Modal */}
      <PrintPreviewModal doc={printedDoc} onClose={() => setPrintedDoc(null)} />
    </div>
  );
};
