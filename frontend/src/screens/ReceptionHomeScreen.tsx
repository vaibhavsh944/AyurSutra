import React, { useState, useEffect, useCallback } from "react";
import {
  UserPlus,
  Ticket,
  ListOrdered,
  Search,
  Printer,
  CheckCircle2,
  Clock,
  AlertCircle,
  Smartphone,
  AlertTriangle,
  QrCode,
  X,
} from "lucide-react";
import { SampleBadge } from "../ui/components/SampleBadge";
import { EmptyView } from "../ui/components/EmptyView";

interface ReceptionHomeScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  searchQuery?: string;
}

export interface OnlineArrivalItem {
  prereg_id: string;
  booking_ref: string;
  patient_name: string;
  gender: string;
  age: number | null;
  phone_masked: string;
  source_channel: string;
  department_code: string;
  department_name: string;
  requested_date: string;
  status: string;
  created_at: string;
  is_new: boolean;
}

interface QueuePatient {
  id: string;
  token: string;
  name: string;
  uhid: string;
  phone: string;
  age: number;
  gender: string;
  doctorName: string;
  checkedInTime: string;
  status: "Waiting" | "In Consultation" | "Completed";
  isSample: boolean;
}

const DEFAULT_DEVICE_HEADERS: Record<string, string> = {
  "X-Device-Id": "DEV-DESK-01",
  "X-Device-Token": "dev_desk_secret_token_123",
};

export const ReceptionHomeScreen: React.FC<ReceptionHomeScreenProps> = ({
  apiBase: _apiBase = "http://localhost:4100/api/v1",
  deviceHeaders: _deviceHeaders = DEFAULT_DEVICE_HEADERS,
  searchQuery = "",
}) => {
  const [activeTab, setActiveTab] = useState<"queue" | "online_arrivals" | "new_patient" | "find_patient">("queue");
  const [filterText, setFilterText] = useState(searchQuery);

  // Online Arrivals & Screening State (PRD Section 8.3 & V2-WP4)
  const [onlineArrivals, setOnlineArrivals] = useState<OnlineArrivalItem[]>([]);
  const [unreadArrivalsCount, setUnreadArrivalsCount] = useState<number>(0);
  const [onlineArrivalsLoading, setOnlineArrivalsLoading] = useState<boolean>(false);
  const [selectedArrival, setSelectedArrival] = useState<OnlineArrivalItem | null>(null);
  const [isVerifyingArrival, setIsVerifyingArrival] = useState<boolean>(false);
  const [identityConfirmedVerbally, setIdentityConfirmedVerbally] = useState<boolean>(false);
  const [duplicateScreeningLoading, setDuplicateScreeningLoading] = useState<boolean>(false);
  const [duplicateResult, setDuplicateResult] = useState<{
    highest_score: number;
    is_blocking: boolean;
    has_warning: boolean;
    matches: Array<{
      matched_uhid: string;
      matched_name: string;
      matched_gender: string;
      matched_age: number | null;
      matched_village: string | null;
      score: number;
      signals: Record<string, number>;
      is_blocking: boolean;
    }>;
  } | null>(null);
  const [linkExistingUhid, setLinkExistingUhid] = useState<string | null>(null);
  const [duplicateOverrideReason, setDuplicateOverrideReason] = useState<string>("");
  const [checkInSubmitting, setCheckInSubmitting] = useState<boolean>(false);
  const [checkInSuccessPayload, setCheckInSuccessPayload] = useState<any | null>(null);

  const onlineArrivalsStoppedRef = React.useRef<boolean>(false);

  // Fetch online arrivals from Hospital API (<2s LAN / <5s relay timing per Section 8.3)
  const fetchOnlineArrivals = useCallback(async (): Promise<OnlineArrivalItem[]> => {
    if (onlineArrivalsStoppedRef.current) return [];
    try {
      setOnlineArrivalsLoading(true);
      const res = await fetch(`${_apiBase}/reception/online-arrivals`, {
        headers: { ..._deviceHeaders },
        credentials: "include",
      });
      if (res.status === 401 || res.status === 403) {
        onlineArrivalsStoppedRef.current = true;
        return [];
      }
      if (res.ok) {
        const data = await res.json();
        const items = data.items || [];
        setOnlineArrivals(items);
        setUnreadArrivalsCount(data.unread_count || 0);
        return items;
      }
    } catch (err) {
      console.error("Failed to fetch online arrivals:", err);
    } finally {
      setOnlineArrivalsLoading(false);
    }
    return [];
  }, [_apiBase, _deviceHeaders]);

  useEffect(() => {
    onlineArrivalsStoppedRef.current = false;
    fetchOnlineArrivals();
    const interval = setInterval(() => {
      if (!onlineArrivalsStoppedRef.current) {
        fetchOnlineArrivals();
      }
    }, 5000);
    return () => clearInterval(interval);
  }, [fetchOnlineArrivals]);

  // Open Verify modal and run Phase 1 duplicate screening engine (PRD Section 8.3 & Section 5.3)
  const handleOpenVerifyModal = async (arrival: OnlineArrivalItem) => {
    setSelectedArrival(arrival);
    setIsVerifyingArrival(true);
    setIdentityConfirmedVerbally(false);
    setLinkExistingUhid(null);
    setDuplicateOverrideReason("");
    setCheckInSuccessPayload(null);
    setDuplicateScreeningLoading(true);

    try {
      const res = await fetch(`${_apiBase}/reception/screen-duplicate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          name: arrival.patient_name,
          gender: arrival.gender,
          age_years: arrival.age,
        }),
      });
      if (res.ok) {
        const dupData = await res.json();
        setDuplicateResult(dupData);
      }
    } catch (err) {
      console.error("Duplicate screening error:", err);
    } finally {
      setDuplicateScreeningLoading(false);
    }
  };

  // Atomic Check-In Execution (PRD Section 8.3: Single atomic DB transaction, verbal confirmation guard)
  const handleApproveCheckIn = async () => {
    if (!selectedArrival) return;
    if (!identityConfirmedVerbally) {
      alert("Identity confirmed verbally is required to approve and check in.");
      return;
    }
    if (duplicateResult?.is_blocking && !linkExistingUhid && !duplicateOverrideReason.trim()) {
      alert("High-confidence duplicate alert requires linking to existing UHID or recording an override reason.");
      return;
    }

    setCheckInSubmitting(true);
    try {
      const res = await fetch(`${_apiBase}/reception/atomic-check-in`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          prereg_id: selectedArrival.prereg_id,
          identity_confirmed_verbally: identityConfirmedVerbally,
          department_code: selectedArrival.department_code,
          counter_code: "C1",
          payment_category_code: "SELF_PAY",
          link_existing_uhid: linkExistingUhid,
          duplicate_override_reason: duplicateOverrideReason || null,
        }),
      });

      if (!res.ok) {
        const errJson = await res.json();
        throw new Error(errJson.detail || "Atomic check-in failed");
      }

      const result = await res.json();
      setCheckInSuccessPayload(result);
      setQueueList((prev) => [
        {
          id: result.visit_id || `Q-${Date.now()}`,
          token: result.token_display,
          name: selectedArrival.patient_name,
          uhid: result.uhid,
          phone: selectedArrival.phone_masked,
          age: selectedArrival.age ?? 0,
          gender: selectedArrival.gender,
          doctorName: result.doctor_name || "Assigned on Duty",
          checkedInTime: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          status: "Waiting",
          isSample: false,
        },
        ...prev,
      ]);
      fetchOnlineArrivals();
      setToastMessage(`Patient checked in! Token: ${result.token_display} (${result.token_colour} ${result.token_symbol})`);
    } catch (err: any) {
      alert(err.message || "Failed to check in patient");
    } finally {
      setCheckInSubmitting(false);
    }
  };

  const handleScanPassSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = scanCodeInput.trim();
    if (!raw) return;
    setScanLookupError(null);

    let targetRef = raw.toUpperCase();
    let targetId = "";
    if (raw.startsWith("{")) {
      try {
        const parsed = JSON.parse(raw);
        if (parsed.booking_ref) targetRef = String(parsed.booking_ref).trim().toUpperCase();
        if (parsed.prereg_id) targetId = String(parsed.prereg_id).trim();
      } catch {
        // Treat raw string as booking reference / name query
      }
    }

    let pool = onlineArrivals;
    if (pool.length === 0) {
      pool = await fetchOnlineArrivals();
    }
    const found = pool.find(
      (a) =>
        (targetId && a.prereg_id === targetId) ||
        a.booking_ref.toUpperCase() === targetRef ||
        a.patient_name.toLowerCase().includes(raw.toLowerCase())
    );
    if (!found) {
      const refreshed = await fetchOnlineArrivals();
      const foundRetry = refreshed.find(
        (a) =>
          (targetId && a.prereg_id === targetId) ||
          a.booking_ref.toUpperCase() === targetRef ||
          a.patient_name.toLowerCase().includes(raw.toLowerCase())
      );
      if (foundRetry) {
        setScanCodeInput("");
        handleOpenVerifyModal(foundRetry);
        return;
      }
      setScanLookupError(`No pending online arrival found for "${raw}".`);
      return;
    }

    setScanCodeInput("");
    handleOpenVerifyModal(found);
  };

  // Today's Date formatted
  const todayDateString = new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  // Sample Queue Data (30-sample standard from PRD Section 7)
  const [queueList, setQueueList] = useState<QueuePatient[]>([
    {
      id: "Q-1",
      token: "T-01",
      name: "Sunita Deshmukh",
      uhid: "AS-2026-0042",
      phone: "+91 98765 43210",
      age: 38,
      gender: "Female",
      doctorName: "Dr. Anita Desai",
      checkedInTime: "09:15 AM",
      status: "Waiting",
      isSample: true,
    },
    {
      id: "Q-2",
      token: "T-02",
      name: "Mallikarjun Patil (ಮಲ್ಲಿಕಾರ್ಜುನ ಪಾಟೀಲ)",
      uhid: "AS-2026-0043",
      phone: "+91 98765 43211",
      age: 52,
      gender: "Male",
      doctorName: "Dr. Sandeep Joshi",
      checkedInTime: "09:30 AM",
      status: "Waiting",
      isSample: true,
    },
    {
      id: "Q-3",
      token: "T-03",
      name: "Ramesh Sharma (रमेश शर्मा)",
      uhid: "AS-2026-0044",
      phone: "+91 98765 43212",
      age: 44,
      gender: "Male",
      doctorName: "Dr. Anita Desai",
      checkedInTime: "08:50 AM",
      status: "Completed",
      isSample: true,
    },
  ]);

  // New Patient Form State
  const [newName, setNewName] = useState("");
  const [newLatinName, setNewLatinName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newAge, setNewAge] = useState("");
  const [newGender, setNewGender] = useState("Female");
  const [hasGeneralConsent, setHasGeneralConsent] = useState(true);
  const [duplicateWarning, setDuplicateWarning] = useState<string | null>(null);

  // Check In Modal State
  const [isCheckInOpen, setIsCheckInOpen] = useState(false);
  const [checkInUhid, setCheckInUhid] = useState("");
  const [assignedDoctor, setAssignedDoctor] = useState("Dr. Anita Desai");

  // Notification Toast
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [scanCodeInput, setScanCodeInput] = useState<string>("");
  const [scanLookupError, setScanLookupError] = useState<string | null>(null);
  const notify = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 3500);
  };

  // Sync external search query
  useEffect(() => {
    if (searchQuery) {
      setFilterText(searchQuery);
      setActiveTab("find_patient");
    }
  }, [searchQuery]);

  // Duplicate Check Handler
  const handlePhoneChange = (val: string) => {
    setNewPhone(val);
    if (val.length >= 10 && queueList.some((p) => p.phone.includes(val))) {
      setDuplicateWarning("A patient with this mobile number already exists in hospital records.");
    } else {
      setDuplicateWarning(null);
    }
  };

  const handleRegisterPatient = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newPhone.trim() || !newAge.trim()) return;

    const newUh = `AS-2026-${String(Math.floor(Math.random() * 9000) + 1000)}`;
    const nextToken = `T-0${queueList.length + 1}`;

    const newPatient: QueuePatient = {
      id: `Q-${Date.now()}`,
      token: nextToken,
      name: newName,
      uhid: newUh,
      phone: newPhone,
      age: parseInt(newAge) || 30,
      gender: newGender,
      doctorName: assignedDoctor,
      checkedInTime: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      status: "Waiting",
      isSample: true,
    };

    setQueueList((prev) => [newPatient, ...prev]);
    notify(`Registered ${newName}. Assigned token ${nextToken} with UHID ${newUh}.`);
    setNewName("");
    setNewLatinName("");
    setNewPhone("");
    setNewAge("");
    setActiveTab("queue");
  };

  const handleCheckInExisting = (e: React.FormEvent) => {
    e.preventDefault();
    if (!checkInUhid.trim()) return;
    const target = queueList.find(
      (p) =>
        p.uhid.toLowerCase() === checkInUhid.trim().toLowerCase() ||
        p.phone.includes(checkInUhid.trim())
    );

    if (target) {
      const nextToken = `T-0${queueList.length + 1}`;
      setQueueList((prev) => [
        {
          ...target,
          token: nextToken,
          doctorName: assignedDoctor,
          checkedInTime: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          status: "Waiting",
        },
        ...prev.filter((p) => p.uhid !== target.uhid),
      ]);
      notify(`Checked in ${target.name}. Token: ${nextToken}.`);
      setIsCheckInOpen(false);
      setCheckInUhid("");
    } else {
      notify("No patient found matching this UHID or phone. Please register as new patient.");
    }
  };

  const [printedSlipPatient, setPrintedSlipPatient] = useState<QueuePatient | null>(null);

  const handlePrintSlip = (patient: QueuePatient) => {
    setPrintedSlipPatient(patient);
    notify(
      `Printed 80mm check-in slip for ${patient.name} (${patient.token}) with *** SAMPLE *** watermark.`
    );
  };

  const filteredQueue = queueList.filter(
    (p) =>
      p.name.toLowerCase().includes(filterText.toLowerCase()) ||
      p.phone.includes(filterText) ||
      p.uhid.toLowerCase().includes(filterText.toLowerCase())
  );

  const waitingCount = queueList.filter((p) => p.status === "Waiting").length;
  const seenCount = queueList.filter((p) => p.status === "Completed").length;

  return (
    <div className="space-y-6">
      {/* Header Banner with Today's Date and Counts (PRD Section 6.3) */}
      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-[var(--color-muted)]">
              <Clock className="w-4 h-4 text-[var(--color-action)]" />
              <span>{todayDateString}</span>
            </div>
            <h2 className="text-xl font-bold text-[var(--color-text)] mt-1">
              Reception Desk & Patient Arrivals
            </h2>
          </div>

          {/* Counts & Actions */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold">
              <span className="text-[var(--color-muted)]">Waiting:</span>
              <span className="text-[var(--color-action)] text-sm font-mono">{waitingCount}</span>
            </div>
            <div className="flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold">
              <span className="text-[var(--color-muted)]">Seen today:</span>
              <span className="text-emerald-600 dark:text-emerald-400 text-sm font-mono">{seenCount}</span>
            </div>

            {/* Big Action Buttons (PRD Section 6.3) */}
            <button
              type="button"
              onClick={() => setActiveTab("new_patient")}
              className="px-4 py-2.5 rounded-2xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold text-xs hover:brightness-95 transition-all shadow-xs flex items-center gap-2 cursor-pointer"
            >
              <UserPlus className="w-4 h-4" />
              <span>New Patient</span>
            </button>
            <button
              type="button"
              onClick={() => setIsCheckInOpen(true)}
              className="px-4 py-2.5 rounded-2xl bg-[var(--color-raised)] text-[var(--color-text)] border border-[var(--color-border)] font-bold text-xs hover:bg-[var(--color-border)]/40 transition-all flex items-center gap-2 cursor-pointer"
            >
              <Ticket className="w-4 h-4 text-[var(--color-action)]" />
              <span>Check In Patient</span>
            </button>
          </div>
        </div>

        {/* Navigation Tabs (PRD Section 6.3 & Section 8.3) */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "queue", label: "Today's Queue", icon: ListOrdered },
            {
              id: "online_arrivals",
              label: "Online Arrivals",
              icon: Smartphone,
              badge: unreadArrivalsCount > 0 ? unreadArrivalsCount : undefined,
            },
            { id: "new_patient", label: "Register New Patient", icon: UserPlus },
            { id: "find_patient", label: "Find Patient Records", icon: Search },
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
                {tab.badge !== undefined && (
                  <span className="ml-1 px-1.5 py-0.2 rounded-full bg-emerald-500 text-white text-[10px] font-black animate-pulse">
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {toastMessage && (
        <div
          role="status"
          className="p-3 bg-[var(--color-raised)] border border-[var(--color-action)] text-[var(--color-text)] text-xs rounded-xl flex items-center justify-between shadow-xs animate-in fade-in"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            <span>{toastMessage}</span>
          </div>
          <button
            onClick={() => setToastMessage(null)}
            className="text-xs font-bold underline hover:opacity-80"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Quick Scan / Booking Reference Lookup Bar */}
      <form
        onSubmit={handleScanPassSubmit}
        className="rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] p-3.5 shadow-xs flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 text-xs"
      >
        <div className="flex items-center gap-2 text-[var(--color-muted)] shrink-0">
          <QrCode className="w-4 h-4 text-[var(--color-action)]" />
          <span className="font-bold text-[var(--color-text)]">Scan Pass / Booking Ref:</span>
        </div>
        <input
          type="text"
          value={scanCodeInput}
          onChange={(e) => {
            setScanCodeInput(e.target.value);
            if (scanLookupError) setScanLookupError(null);
          }}
          placeholder="Scan QR or enter 6-char booking ref (e.g. 2JTG4X) or patient name..."
          className="flex-1 px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono focus:outline-none focus:ring-1 focus:ring-[var(--color-action)]"
        />
        <button
          type="submit"
          className="px-4 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 transition-all cursor-pointer shrink-0"
        >
          Find &amp; Verify Pass
        </button>
        {unreadArrivalsCount > 0 && activeTab !== "online_arrivals" && (
          <button
            type="button"
            onClick={() => setActiveTab("online_arrivals")}
            className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer shrink-0"
          >
            View {unreadArrivalsCount} Online Arrival{unreadArrivalsCount > 1 ? "s" : ""}
          </button>
        )}
      </form>

      {scanLookupError && (
        <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-xs flex items-center justify-between">
          <span>{scanLookupError}</span>
          <button
            type="button"
            onClick={() => setScanLookupError(null)}
            className="text-xs font-bold underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tab 1: Live Arrivals Queue */}
      {activeTab === "queue" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Today's Patient Queue ({queueList.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Patients checked in for OPD consultation and therapy procedures.
              </p>
            </div>
            {/* Filter Search */}
            <div className="relative w-64">
              <input
                type="text"
                placeholder="Filter by name or token..."
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-1 focus:ring-[var(--color-action)]"
              />
              <Search className="w-3.5 h-3.5 text-[var(--color-muted)] absolute left-2.5 top-2.5 pointer-events-none" />
            </div>
          </div>

          {filteredQueue.length === 0 ? (
            <EmptyView
              title="No patients in queue"
              description="No patients match your search. Check in a patient or register a new one."
              actionLabel="Check In Patient"
              onAction={() => setIsCheckInOpen(true)}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                  <tr>
                    <th className="p-3">Token</th>
                    <th className="p-3">Patient Name</th>
                    <th className="p-3">UHID</th>
                    <th className="p-3">Age / Gender</th>
                    <th className="p-3">Assigned Doctor</th>
                    <th className="p-3">Check-in Time</th>
                    <th className="p-3">Status</th>
                    <th className="p-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {filteredQueue.map((p) => (
                    <tr key={p.id} className="hover:bg-[var(--color-raised)]/40 transition-colors">
                      <td className="p-3 font-mono font-bold text-[var(--color-action)] text-sm">
                        {p.token}
                      </td>
                      <td className="p-3 font-bold text-[var(--color-text)]">
                        <div className="flex items-center gap-2">
                          <span>{p.name}</span>
                          {p.isSample && <SampleBadge />}
                        </div>
                      </td>
                      <td className="p-3 font-mono text-[var(--color-muted)]">{p.uhid}</td>
                      <td className="p-3 text-[var(--color-muted)]">
                        {p.age} yrs · {p.gender}
                      </td>
                      <td className="p-3 font-medium text-[var(--color-text)]">{p.doctorName}</td>
                      <td className="p-3 text-[var(--color-muted)]">{p.checkedInTime}</td>
                      <td className="p-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            p.status === "Waiting"
                              ? "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300"
                              : "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
                          }`}
                        >
                          {p.status}
                        </span>
                      </td>
                      <td className="p-3 text-right">
                        <button
                          type="button"
                          onClick={() => handlePrintSlip(p)}
                          className="px-2.5 py-1 text-xs rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] hover:bg-[var(--color-border)]/50 text-[var(--color-text)] transition-colors inline-flex items-center gap-1 cursor-pointer"
                          title="Print 80mm check-in slip"
                        >
                          <Printer className="w-3 h-3 text-[var(--color-action)]" />
                          <span>Slip</span>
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

      {/* Tab: Online & Kiosk Arrivals Queue (PRD Section 8.3 & V2-WP4) */}
      {activeTab === "online_arrivals" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-sm text-[var(--color-text)]">
                  Online & Kiosk Arrivals Queue ({onlineArrivals.length})
                </h3>
                {unreadArrivalsCount > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold animate-pulse">
                    {unreadArrivalsCount} new
                  </span>
                )}
              </div>
              <p className="text-xs text-[var(--color-muted)]">
                Pre-registrations submitted via Patient Mobile App, Kiosk, or Remote Relay (&lt;2s LAN / &lt;5s relay timing).
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={fetchOnlineArrivals}
                disabled={onlineArrivalsLoading}
                className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-bold text-[var(--color-text)] hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <Clock className={`w-3.5 h-3.5 ${onlineArrivalsLoading ? "animate-spin" : ""}`} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          {onlineArrivals.length === 0 ? (
            <EmptyView
              title="No online arrivals pending"
              description="Patients who pre-register via mobile app, DMZ web relay, or lobby kiosk will appear here immediately."
              actionLabel="Refresh Arrivals"
              onAction={fetchOnlineArrivals}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                  <tr>
                    <th className="p-3">Booking Ref</th>
                    <th className="p-3">Patient Name</th>
                    <th className="p-3">Age / Gender</th>
                    <th className="p-3">Masked Phone</th>
                    <th className="p-3">Department</th>
                    <th className="p-3">Source Channel</th>
                    <th className="p-3">Arrival Time</th>
                    <th className="p-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {onlineArrivals.map((arrival) => (
                    <tr
                      key={arrival.prereg_id}
                      className={`hover:bg-[var(--color-raised)]/50 transition-colors ${
                        arrival.is_new ? "bg-emerald-500/5 animate-pulse" : ""
                      }`}
                    >
                      <td className="p-3">
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono font-black text-[var(--color-action)] text-xs tracking-wider">
                            {arrival.booking_ref}
                          </span>
                          {arrival.is_new && (
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-500 text-white uppercase">
                              New
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="p-3 font-bold text-[var(--color-text)]">
                        {arrival.patient_name}
                      </td>
                      <td className="p-3 text-[var(--color-muted)]">
                        {arrival.age !== null ? `${arrival.age} yrs` : "—"} · {arrival.gender}
                      </td>
                      <td className="p-3 font-mono text-[var(--color-muted)]">
                        {arrival.phone_masked}
                      </td>
                      <td className="p-3 font-medium text-[var(--color-text)]">
                        {arrival.department_name}
                      </td>
                      <td className="p-3">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300 font-mono">
                          {arrival.source_channel}
                        </span>
                      </td>
                      <td className="p-3 text-[var(--color-muted)] font-mono">
                        {new Date(arrival.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </td>
                      <td className="p-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleOpenVerifyModal(arrival)}
                          className="px-3 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer inline-flex items-center gap-1.5"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Verify &amp; Check In</span>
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

      {/* Tab 2: New Patient Registration */}
      {activeTab === "new_patient" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-6 max-w-2xl">
          <div>
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Register New Hospital Patient
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              All records generate atomic hospital UHIDs and zero-PII check-in tokens.
            </p>
          </div>

          <form onSubmit={handleRegisterPatient} className="space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Full Name (Original Script) *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Sunita Deshmukh or ಸುನೀತಾ ದೇಶಮುಖ್"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Name in Latin Script (Optional)</label>
                <input
                  type="text"
                  placeholder="e.g. Sunita Deshmukh"
                  value={newLatinName}
                  onChange={(e) => setNewLatinName(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Mobile Phone *</label>
                <input
                  type="tel"
                  required
                  placeholder="+91 98765 43210"
                  value={newPhone}
                  onChange={(e) => handlePhoneChange(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Age (Years) *</label>
                <input
                  type="number"
                  required
                  min="1"
                  max="120"
                  placeholder="38"
                  value={newAge}
                  onChange={(e) => setNewAge(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Gender *</label>
                <select
                  value={newGender}
                  onChange={(e) => setNewGender(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                  <option value="Other">Other</option>
                </select>
              </div>
            </div>

            {duplicateWarning && (
              <div className="p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-800 dark:text-amber-200 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-amber-600" />
                <span>{duplicateWarning}</span>
              </div>
            )}

            {/* General Consent */}
            <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/60 space-y-2">
              <label className="flex items-start gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  required
                  checked={hasGeneralConsent}
                  onChange={(e) => setHasGeneralConsent(e.target.checked)}
                  className="mt-0.5 rounded text-[var(--color-action)]"
                />
                <span className="text-xs text-[var(--color-text)] font-medium leading-relaxed">
                  Patient gives general consent for Ayurvedic clinical evaluation, pulse examination, and confidential hospital treatment.
                </span>
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setActiveTab("queue")}
                className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)] font-semibold text-xs"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!hasGeneralConsent}
                className="px-5 py-2.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold text-xs hover:brightness-95 transition-all shadow-xs cursor-pointer"
              >
                Complete Registration & Issue Token
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Tab 3: Find Patient Records */}
      {activeTab === "find_patient" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="space-y-1">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Search Patient Hospital Directory
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              Spelling-tolerant search across patient names, telephone numbers, and UHID codes.
            </p>
          </div>

          <div className="relative max-w-md">
            <input
              type="text"
              autoFocus
              placeholder="Type name, phone or UHID..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
            />
            <Search className="w-4 h-4 text-[var(--color-muted)] absolute left-3 top-2.5 pointer-events-none" />
          </div>

          <div className="space-y-2 pt-2">
            {filteredQueue.map((p) => (
              <div
                key={p.id}
                className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-[var(--color-text)]">{p.name}</span>
                    {p.isSample && <SampleBadge />}
                  </div>
                  <div className="text-[11px] text-[var(--color-muted)] space-x-2 mt-0.5">
                    <span>UHID: {p.uhid}</span>
                    <span>·</span>
                    <span>Phone: {p.phone}</span>
                    <span>·</span>
                    <span>{p.age} yrs, {p.gender}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setCheckInUhid(p.uhid);
                      setIsCheckInOpen(true);
                    }}
                    className="px-3 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 transition-all cursor-pointer"
                  >
                    Check In for Consultation
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Modal: Check In Existing Patient */}
      {isCheckInOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-2xl space-y-4">
            <div>
              <h3 className="font-bold text-base text-[var(--color-text)]">
                Check In Patient for Consultation
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Enter UHID or telephone number to generate today's consultation queue slip.
              </p>
            </div>

            <form onSubmit={handleCheckInExisting} className="space-y-4 text-xs">
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">UHID or Mobile Phone *</label>
                <input
                  type="text"
                  required
                  autoFocus
                  placeholder="e.g. AS-2026-0042 or 9876543210"
                  value={checkInUhid}
                  onChange={(e) => setCheckInUhid(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Consulting Ayurvedic Physician</label>
                <select
                  value={assignedDoctor}
                  onChange={(e) => setAssignedDoctor(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  <option value="Dr. Anita Desai">Dr. Anita Desai (Senior Doctor)</option>
                  <option value="Dr. Sandeep Joshi">Dr. Sandeep Joshi (PG Scholar)</option>
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsCheckInOpen(false)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 cursor-pointer shadow-xs"
                >
                  Issue Token Slip
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 80mm Check-In Slip Modal with Watermark */}
      {printedSlipPatient && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="w-full max-w-sm rounded-3xl bg-white text-slate-900 p-6 space-y-4 shadow-2xl relative overflow-hidden font-mono text-xs border-2 border-slate-300">
            {/* SAMPLE Watermark */}
            {printedSlipPatient.isSample && (
              <div className="absolute inset-0 flex items-center justify-center pointer-events-none select-none opacity-15">
                <span className="text-7xl font-black rotate-[-25deg] text-slate-900 border-4 border-slate-900 px-6 py-2 rounded-xl">
                  SAMPLE
                </span>
              </div>
            )}

            {/* Slip Header */}
            <div className="text-center pb-3 border-b border-dashed border-slate-300 space-y-1">
              <h4 className="font-bold text-sm font-sans text-slate-900">
                KLE Ayurvedic Hospital & Research Centre
              </h4>
              <p className="text-[10px] text-slate-500">Outpatient Consultation Token Slip</p>
              <p className="text-[10px] text-slate-500">{new Date().toLocaleDateString()}</p>
            </div>

            {/* Token Badge */}
            <div className="text-center py-2 bg-slate-50 rounded-xl border border-slate-200">
              <span className="text-[10px] text-slate-500 uppercase tracking-widest block font-sans">
                Queue Token
              </span>
              <span className="text-3xl font-black text-slate-900 font-mono">
                {printedSlipPatient.token}
              </span>
            </div>

            {/* Patient Meta */}
            <div className="space-y-1.5 pt-1 text-[11px]">
              <div className="flex justify-between">
                <span className="text-slate-500">Patient:</span>
                <span className="font-bold">{printedSlipPatient.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">UHID:</span>
                <span>{printedSlipPatient.uhid}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Consulting:</span>
                <span className="font-bold">{printedSlipPatient.doctorName}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Status:</span>
                <span>{printedSlipPatient.status}</span>
              </div>
            </div>

            <div className="pt-3 border-t border-dashed border-slate-300 flex justify-end">
              <button
                type="button"
                onClick={() => setPrintedSlipPatient(null)}
                className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold font-sans cursor-pointer hover:bg-slate-800"
              >
                Close Slip
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Verify & Atomic Check-In Modal (PRD Section 8.3 & Section 5.3) */}
      {isVerifyingArrival && selectedArrival && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-lg w-full p-6 shadow-2xl space-y-5">
            {checkInSuccessPayload ? (
              /* Success State with Minted Verhoeff UHID, Token, Symbol, Room */
              <div className="space-y-4 text-center">
                <div className="w-14 h-14 rounded-full bg-emerald-500/20 text-emerald-500 flex items-center justify-center mx-auto border border-emerald-500/40">
                  <CheckCircle2 className="w-8 h-8" />
                </div>
                <h3 className="text-lg font-bold text-[var(--color-text)]">
                  Patient Successfully Checked In!
                </h3>
                <p className="text-xs text-[var(--color-muted)]">
                  Verhoeff UHID, Visit ID, and Queue Token generated atomically.
                </p>

                <div className="p-4 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-left space-y-2 text-xs">
                  <div className="flex justify-between items-center py-1 border-b border-[var(--color-border)]">
                    <span className="text-[var(--color-muted)]">Minted UHID:</span>
                    <span className="font-mono font-bold text-sm text-[var(--color-action)]">
                      {checkInSuccessPayload.uhid}
                    </span>
                  </div>
                  <div className="flex justify-between items-center py-1 border-b border-[var(--color-border)]">
                    <span className="text-[var(--color-muted)]">Visit ID:</span>
                    <span className="font-mono font-bold text-[var(--color-text)]">
                      {checkInSuccessPayload.visit_id}
                    </span>
                  </div>
                  <div className="flex justify-between items-center py-1 border-b border-[var(--color-border)]">
                    <span className="text-[var(--color-muted)]">Queue Token:</span>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-black text-base text-[var(--color-text)]">
                        {checkInSuccessPayload.token_display}
                      </span>
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[var(--color-action)] text-white">
                        {checkInSuccessPayload.token_colour} · {checkInSuccessPayload.token_symbol}
                      </span>
                    </div>
                  </div>
                  <div className="flex justify-between items-center py-1 border-b border-[var(--color-border)]">
                    <span className="text-[var(--color-muted)]">Consultation Room:</span>
                    <span className="font-bold text-amber-500">
                      {checkInSuccessPayload.room_number}
                    </span>
                  </div>
                  <div className="flex justify-between items-center py-1">
                    <span className="text-[var(--color-muted)]">Doctor:</span>
                    <span className="font-bold text-[var(--color-text)]">
                      {checkInSuccessPayload.doctor_name}
                    </span>
                  </div>
                </div>

                <div className="pt-2 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setIsVerifyingArrival(false);
                      setSelectedArrival(null);
                      setCheckInSuccessPayload(null);
                    }}
                    className="px-5 py-2.5 rounded-xl bg-[var(--color-action)] text-white text-xs font-bold hover:brightness-95 cursor-pointer shadow-xs"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              /* Review & Verify State */
              <>
                <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
                  <div>
                    <h3 className="font-bold text-base text-[var(--color-text)]">
                      Verify Online Arrival
                    </h3>
                    <p className="text-xs text-[var(--color-muted)]">
                      Booking Reference: <strong className="font-mono text-[var(--color-action)]">{selectedArrival.booking_ref}</strong> ({selectedArrival.source_channel})
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setIsVerifyingArrival(false);
                      setSelectedArrival(null);
                    }}
                    className="p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)] cursor-pointer"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                {/* Patient Summary Card */}
                <div className="p-3.5 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <span className="text-[var(--color-muted)] block">Patient Name:</span>
                    <span className="font-bold text-[var(--color-text)] text-sm">{selectedArrival.patient_name}</span>
                  </div>
                  <div>
                    <span className="text-[var(--color-muted)] block">Age / Gender:</span>
                    <span className="font-bold text-[var(--color-text)]">{selectedArrival.age !== null ? `${selectedArrival.age} yrs` : "—"} · {selectedArrival.gender}</span>
                  </div>
                  <div>
                    <span className="text-[var(--color-muted)] block">Phone (Masked):</span>
                    <span className="font-mono text-[var(--color-muted)]">{selectedArrival.phone_masked}</span>
                  </div>
                  <div>
                    <span className="text-[var(--color-muted)] block">Department:</span>
                    <span className="font-bold text-[var(--color-action)]">{selectedArrival.department_name}</span>
                  </div>
                </div>

                {/* Phase 1 Duplicate Screening Advice / Blocking Bars */}
                {duplicateScreeningLoading ? (
                  <div className="p-3 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs text-[var(--color-muted)] flex items-center gap-2">
                    <Clock className="w-4 h-4 animate-spin text-[var(--color-action)]" />
                    <span>Running Phase 1 duplicate screening...</span>
                  </div>
                ) : duplicateResult?.is_blocking ? (
                  /* Red Blocking Alert (Score >= 80) */
                  <div className="p-4 rounded-2xl bg-rose-500/10 border-2 border-rose-500/40 text-rose-700 dark:text-rose-300 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-black">
                      <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600" />
                      <span>Duplicate Blocking Alert (Score: {duplicateResult.highest_score}%)</span>
                    </div>
                    <p className="text-[11px] leading-relaxed">
                      This arrival closely matches existing hospital records. To prevent duplicate UHIDs, link this visit to the existing patient, or provide a clinical override reason.
                    </p>

                    {duplicateResult.matches.map((m) => (
                      <div key={m.matched_uhid} className="p-2.5 rounded-xl bg-[var(--color-card)] border border-rose-500/30 flex items-center justify-between text-xs">
                        <div>
                          <span className="font-bold text-[var(--color-text)]">{m.matched_name}</span>
                          <span className="font-mono text-[10px] text-[var(--color-muted)] ml-2">UHID: {m.matched_uhid}</span>
                          <span className="text-[10px] text-[var(--color-muted)] block">{m.matched_age} yrs · {m.matched_gender}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setLinkExistingUhid(m.matched_uhid)}
                          className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                            linkExistingUhid === m.matched_uhid
                              ? "bg-emerald-600 text-white"
                              : "bg-[var(--color-action)] text-white hover:brightness-95"
                          }`}
                        >
                          {linkExistingUhid === m.matched_uhid ? "Linked ✓" : "Link UHID"}
                        </button>
                      </div>
                    ))}

                    {!linkExistingUhid && (
                      <div className="pt-2">
                        <label className="block text-[11px] font-bold mb-1">
                          Override Reason (Mandatory if creating separate UHID) *
                        </label>
                        <input
                          type="text"
                          value={duplicateOverrideReason}
                          onChange={(e) => setDuplicateOverrideReason(e.target.value)}
                          placeholder="e.g., Confirmed distinct twin / family member"
                          className="w-full p-2 rounded-xl border border-rose-500/40 bg-[var(--color-raised)] text-xs text-[var(--color-text)]"
                        />
                      </div>
                    )}
                  </div>
                ) : duplicateResult?.has_warning ? (
                  /* Yellow Advice Warning Bar (Score 60-79) */
                  <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/40 text-amber-800 dark:text-amber-200 space-y-2">
                    <div className="flex items-center gap-2 text-xs font-bold">
                      <AlertCircle className="w-4 h-4 shrink-0 text-amber-600" />
                      <span>Possible Duplicate Found (Score: {duplicateResult.highest_score}%)</span>
                    </div>
                    <p className="text-[11px]">
                      A patient with similar demographics exists. Review candidate records:
                    </p>
                    {duplicateResult.matches.map((m) => (
                      <div key={m.matched_uhid} className="p-2 rounded-xl bg-[var(--color-card)] border border-amber-500/30 flex items-center justify-between text-xs">
                        <div>
                          <span className="font-bold text-[var(--color-text)]">{m.matched_name}</span>
                          <span className="font-mono text-[10px] text-[var(--color-muted)] ml-2">{m.matched_uhid}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setLinkExistingUhid(m.matched_uhid)}
                          className="px-2 py-0.5 rounded text-[11px] font-bold bg-amber-600 text-white hover:brightness-95 cursor-pointer"
                        >
                          {linkExistingUhid === m.matched_uhid ? "Linked ✓" : "Link"}
                        </button>
                      </div>
                    ))}
                  </div>
                ) : null}

                {/* MANDATORY VERBAL CONFIRMATION TICK (PRD Section 8.3) */}
                <div className="p-4 rounded-2xl bg-amber-500/10 border-2 border-amber-500/40 space-y-1.5">
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={identityConfirmedVerbally}
                      onChange={(e) => setIdentityConfirmedVerbally(e.target.checked)}
                      className="mt-0.5 w-5 h-5 rounded border-amber-500 text-[var(--color-action)] focus:ring-[var(--color-action)] cursor-pointer"
                    />
                    <div>
                      <span className="font-extrabold text-xs text-[var(--color-text)]">
                        Identity confirmed verbally by receptionist *
                      </span>
                      <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                        PRD Section 8.3 Guard: Receptionist must read name and village or age aloud to the patient before approving.
                      </p>
                    </div>
                  </label>
                </div>

                {/* Action Buttons */}
                <div className="pt-2 flex justify-end gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setIsVerifyingArrival(false);
                      setSelectedArrival(null);
                    }}
                    className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)] font-semibold cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleApproveCheckIn}
                    disabled={
                      !identityConfirmedVerbally ||
                      checkInSubmitting ||
                      (duplicateResult?.is_blocking === true && !linkExistingUhid && !duplicateOverrideReason.trim())
                    }
                    className="px-5 py-2.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    {checkInSubmitting ? "Processing Check-In..." : "Approve & Check In"}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
