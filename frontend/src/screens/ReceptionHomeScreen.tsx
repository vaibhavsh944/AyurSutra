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
  RefreshCw,
  Calendar,
  Users,
} from "lucide-react";
import { SampleBadge } from "../ui/components/SampleBadge";
import { EmptyView } from "../ui/components/EmptyView";
import { PrintPreviewModal, PrintedDocumentState } from "../ui/components/PrintPreviewModal";
import { ReceptionFollowUpPanel } from "./ReceptionFollowUpPanel";
import { useLanguage } from "../i18n/LanguageContext";
import { formatHospitalStatus } from "../utils/statusLabels";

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
  patient_email?: string | null;
  source_channel: string;
  department_code: string;
  department_name: string;
  requested_date: string;
  preferred_window?: string | null;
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
  departmentCode: string;
  assignedDoctorId: string | null;
  doctorName: string;
  checkedInTime: string;
  status: "Waiting" | "In Consultation" | "Completed";
  isSample: boolean;
}

interface DoctorOption {
  user_id: string;
  name: string;
  cadre: string;
  qualifications: string;
  department_id: string;
}

interface DepartmentOption {
  code: string;
  name_en: string;
}

interface DuplicateVisitAlert {
  message: string;
  existing_visit_id: string;
  existing_token_display: string;
  existing_status: string;
  existing_department: string;
  existing_doctor_name: string;
}

const DEFAULT_DEVICE_HEADERS: Record<string, string> = {
  "X-Device-Id": "DEV-DESK-01",
  "X-Device-Token": "dev_desk_secret_token_123",
};

export const ReceptionHomeScreen: React.FC<ReceptionHomeScreenProps> = ({
  apiBase: _apiBase = "/api/v1",
  deviceHeaders: _deviceHeaders = DEFAULT_DEVICE_HEADERS,
  searchQuery = "",
}) => {
  const { tr, lang } = useLanguage();
  const [activeTab, setActiveTab] = useState<"queue" | "online_arrivals" | "therapy_arrivals" | "previous_patients" | "new_patient" | "find_patient" | "followups">("queue");
  const [filterText, setFilterText] = useState(searchQuery);
  const [previousPatients, setPreviousPatients] = useState<Array<{
    uhid: string;
    name: string;
    age: number | null;
    gender: string;
    phone_masked: string;
    registered_at: string | null;
    total_visits: number;
    last_visit_date: string | null;
    last_visit_type: string | null;
    total_courses: number;
    completed_sittings: number;
    total_sittings: number;
    status: string;
  }>>([]);
  const [previousPatientsLoading, setPreviousPatientsLoading] = useState(false);
  const [previousPatientsQuery, setPreviousPatientsQuery] = useState("");
  const [therapyArrivals, setTherapyArrivals] = useState<Array<{
    session_id: string;
    session_code: string;
    course_id: string;
    patient_uhid: string;
    patient_name: string;
    procedure_name: string;
    sitting_number: number;
    total_sittings: number;
    start_time: string;
    end_time: string;
    room_name: string;
    therapist_name: string;
    status: string;
    patient_acknowledged: boolean;
  }>>([]);
  const [therapyArrivalsLoading, setTherapyArrivalsLoading] = useState<boolean>(false);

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

  // Fetch all previous/registered patients when tab is open
  const fetchPreviousPatients = useCallback(async (qStr = "") => {
    setPreviousPatientsLoading(true);
    try {
      const url = `${_apiBase}/reception/previous-patients?limit=150${qStr.trim() ? `&q=${encodeURIComponent(qStr.trim())}` : ""}`;
      const res = await fetch(url, {
        headers: { ..._deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setPreviousPatients(Array.isArray(data?.items) ? data.items : []);
      }
    } catch {
      // silent
    } finally {
      setPreviousPatientsLoading(false);
    }
  }, [_apiBase, _deviceHeaders]);

  useEffect(() => {
    if (activeTab !== "previous_patients") return;
    const t = setTimeout(() => {
      void fetchPreviousPatients(previousPatientsQuery);
    }, 200);
    return () => clearTimeout(t);
  }, [activeTab, previousPatientsQuery, fetchPreviousPatients]);

  // Fetch online arrivals from Hospital API (<2s LAN / <5s relay timing per Section 8.3)
  const fetchOnlineArrivals = useCallback(async (): Promise<OnlineArrivalItem[]> => {
    try {
      setOnlineArrivalsLoading(true);
      const res = await fetch(`${_apiBase}/reception/online-arrivals`, {
        headers: { ..._deviceHeaders },
        credentials: "include",
      });
      if (res.status === 401 || res.status === 403) {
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

  const fetchTherapyArrivals = useCallback(async () => {
    setTherapyArrivalsLoading(true);
    try {
      const res = await fetch(`${_apiBase}/reception/panchakarma-arrivals`, {
        headers: { ..._deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const rows = await res.json();
        setTherapyArrivals(Array.isArray(rows) ? rows : []);
      }
    } catch {
      // Ignore offline errors
    } finally {
      setTherapyArrivalsLoading(false);
    }
  }, [_apiBase, _deviceHeaders]);

  useEffect(() => {
    void fetchTherapyArrivals();
  }, [fetchTherapyArrivals, activeTab]);

  const handleMarkTherapyArrived = async (sessionId: string, patientName: string, roomName: string) => {
    const res = await fetch(`${_apiBase}/reception/panchakarma-arrivals/${encodeURIComponent(sessionId)}/arrive`, {
      method: "POST",
      headers: { ..._deviceHeaders },
      credentials: "include",
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Unable to mark arrived" }));
      notify(err.detail || "Unable to mark Panchakarma arrival.");
      return;
    }
    notify(`Marked ${patientName} arrived — please direct patient to ${roomName}.`);
    await fetchTherapyArrivals();
  };

  // Fetch real live queue from PostgreSQL so checked-in & registered patients persist across reloads/role switches
  const fetchTodayQueue = useCallback(async () => {
    try {
      const res = await fetch(`${_apiBase}/queue?include_all_today=true`, {
        headers: { ..._deviceHeaders },
        credentials: "include",
      });
      if (res.status === 401 || res.status === 403) {
        return;
      }
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data)) {
          const mapped: QueuePatient[] = data.map((item: any) => ({
            id: item.visit_id,
            token: `${item.token_series === "MAIN" ? "T" : item.token_series || "T"}-${String(item.token_number).padStart(2, "0")}`,
            name: item.name,
            uhid: item.patient_uhid || item.visit_id,
            phone: "Verified Patient",
            age: item.age ?? 30,
            gender: item.gender || "Other",
            departmentCode: item.department_code || "PANCHAKARMA",
            assignedDoctorId: item.assigned_doctor_id || null,
            doctorName: item.assigned_doctor_name || item.consulting_doctor_name || "Shared OPD Pool",
            checkedInTime: item.check_in_time
              ? new Date(item.check_in_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
              : "Today",
            status:
              item.status === "CHECKED_IN" || item.status === "WAITING"
                ? "Waiting"
                : item.status === "IN_CONSULTATION"
                  ? "In Consultation"
                  : item.status === "COMPLETED" || item.status === "CONSULT_DONE"
                    ? "Completed"
                    : item.status,
            isSample: false,
          }));
          setQueueList(mapped);
        }
      }
    } catch (err) {
      console.error("Failed to fetch live queue:", err);
    }
  }, [_apiBase, _deviceHeaders]);

  useEffect(() => {
    fetchOnlineArrivals();
    fetchTodayQueue();
    const interval = setInterval(() => {
      if (typeof document !== "undefined" && document.hidden) return;
      fetchOnlineArrivals();
      fetchTodayQueue();
    }, 15000);
    return () => clearInterval(interval);
  }, [fetchOnlineArrivals, fetchTodayQueue]);

  // Fetch real doctors & departments from PostgreSQL
  const [doctorsList, setDoctorsList] = useState<DoctorOption[]>([]);
  const [departmentsList, setDepartmentsList] = useState<DepartmentOption[]>([
    { code: "PANCHAKARMA", name_en: "Panchakarma (Detox & Room Therapy Scheduling)" },
  ]);

  useEffect(() => {
    fetch(`${_apiBase}/reference/doctors`, { headers: { ..._deviceHeaders }, credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((rows) => {
        if (Array.isArray(rows) && rows.length > 0) {
          setDoctorsList(rows);
          setAssignedDoctorId((prev) => prev || rows[0].user_id);
        }
      })
      .catch(() => {});
    fetch(`${_apiBase}/reference/departments`, { headers: { ..._deviceHeaders }, credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((rows) => {
        if (Array.isArray(rows) && rows.length > 0) {
          const pkOnly = rows.filter((d: any) => d.code === "PANCHAKARMA");
          if (pkOnly.length > 0) setDepartmentsList(pkOnly);
        }
      })
      .catch(() => {});
  }, [_apiBase]);

  // Open Verify modal and run Phase 1 duplicate screening engine (PRD Section 8.3 & Section 5.3)
  const handleOpenVerifyModal = async (arrival: OnlineArrivalItem) => {
    setSelectedArrival(arrival);
    setIsVerifyingArrival(true);
    setIdentityConfirmedVerbally(false);
    setLinkExistingUhid(null);
    setDuplicateOverrideReason("");
    setCheckInSuccessPayload(null);
    setDuplicateResult(null);
    setDuplicateScreeningLoading(true);

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 15000);
    try {
      const res = await fetch(`${_apiBase}/reception/screen-duplicate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        signal: controller.signal,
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
      window.clearTimeout(timeoutId);
      setDuplicateScreeningLoading(false);
    }
  };

  // Atomic Check-In Execution (PRD Section 8.3: Single atomic DB transaction, verbal confirmation guard)
  const [arrivalDoctorId, setArrivalDoctorId] = useState<string>("");
  const [arrivalDupAlert, setArrivalDupAlert] = useState<DuplicateVisitAlert | null>(null);
  const [arrivalDupReason, setArrivalDupReason] = useState<string>("");

  const handleApproveCheckIn = async (allowDuplicate = false) => {
    if (!selectedArrival) return;
    if (!identityConfirmedVerbally) {
      alert("Identity confirmed verbally is required to approve and check in.");
      return;
    }
    if (duplicateResult?.is_blocking && !linkExistingUhid && !duplicateOverrideReason.trim()) {
      alert("High-confidence duplicate alert requires linking to existing UHID or recording an override reason.");
      return;
    }
    if (allowDuplicate && arrivalDupReason.trim().length < 3) {
      alert("Please enter an operational/clinical reason (min 3 chars) for a second same-day encounter.");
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
          assigned_doctor_id: arrivalDoctorId || null,
          counter_code: "C1",
          payment_category_code: "SELF_PAY",
          link_existing_uhid: linkExistingUhid,
          allow_duplicate_encounter: allowDuplicate,
          duplicate_override_reason: (allowDuplicate ? arrivalDupReason : duplicateOverrideReason) || null,
        }),
      });

      if (res.status === 409) {
        const errJson = await res.json().catch(() => null);
        if (errJson?.detail?.code === "ACTIVE_VISIT_EXISTS") {
          setArrivalDupAlert(errJson.detail);
          return;
        }
        throw new Error(errJson?.detail?.message || errJson?.detail || "Conflict during check-in");
      }

      if (!res.ok) {
        const errJson = await res.json();
        throw new Error(errJson.detail || "Atomic check-in failed");
      }

      const result = await res.json();
      setArrivalDupAlert(null);
      setArrivalDupReason("");
      setCheckInSuccessPayload(result);
      await fetchOnlineArrivals();
      await fetchTodayQueue();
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
      // Direct backend lookup by booking ref — catches already-verified or any-status bookings
      if (targetRef.length === 6) {
        try {
          const lookupRes = await fetch(`${_apiBase}/reception/lookup-booking/${targetRef}`, {
            headers: { ..._deviceHeaders },
            credentials: "include",
          });
          if (lookupRes.ok) {
            const data = await lookupRes.json();
            if (data.found) {
              // Synthesize an OnlineArrivalItem so the verify modal can show info
              const synth: OnlineArrivalItem = {
                prereg_id: data.prereg_id,
                booking_ref: data.booking_ref,
                patient_name: data.patient_name || "Patient",
                gender: data.gender || "Unknown",
                age: data.age ?? null,
                phone_masked: data.phone_masked || "***",
                department_code: data.department_code || "PANCHAKARMA",
                department_name: data.department_name || "OPD",
                source_channel: data.source_channel || "LAN_KIOSK",
                requested_date: data.preferred_date || new Date().toISOString().split("T")[0],
                status: data.status || "SUBMITTED",
                created_at: new Date().toISOString(),
                is_new: false,
              };
              setScanCodeInput("");
              if (data.is_checked_in) {
                notify(`${data.patient_name} (${data.booking_ref}) is already checked in. Status: ${data.status}`);
              } else {
                handleOpenVerifyModal(synth);
              }
              return;
            }
          }
        } catch {
          // Fall through to error
        }
      }
      setScanLookupError(`No booking found for "${raw}". Check the QR code or enter the patient's name.`);
      return;
    }

    setScanCodeInput("");
    handleOpenVerifyModal(found);
  };

  // Today's Date formatted
  const dateLocale =
    lang === "kn" ? "kn-IN" : lang === "hi" ? "hi-IN" : lang === "mr" ? "mr-IN" : "en-IN";
  const todayDateString = new Intl.DateTimeFormat(dateLocale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  // Live Hospital Patient Queue (loaded strictly from PostgreSQL, zero fake sample data)
  const [queueList, setQueueList] = useState<QueuePatient[]>([]);

  // New Patient Form State
  const [newName, setNewName] = useState("");
  const [newLatinName, setNewLatinName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newAge, setNewAge] = useState("");
  const [newGender, setNewGender] = useState("Female");
  const [newDepartmentCode, setNewDepartmentCode] = useState("PANCHAKARMA");
  const [newVisitType, setNewVisitType] = useState<"OPD" | "EMERGENCY">("OPD");
  const [newDoctorId, setNewDoctorId] = useState("");
  const [hasGeneralConsent, setHasGeneralConsent] = useState(true);
  const [duplicateWarning, setDuplicateWarning] = useState<string | null>(null);
  const [walkInDupMatches, setWalkInDupMatches] = useState<Array<{ matched_uhid: string; matched_name: string; matched_age: number | null; matched_gender: string; score: number }>>([]);

  // Check In Modal State
  const [isCheckInOpen, setIsCheckInOpen] = useState(false);
  const [checkInUhid, setCheckInUhid] = useState("");
  const [checkInDeptCode, setCheckInDeptCode] = useState("PANCHAKARMA");
  const [assignedDoctorId, setAssignedDoctorId] = useState("");
  const [checkInDupAlert, setCheckInDupAlert] = useState<DuplicateVisitAlert | null>(null);
  const [checkInDupReason, setCheckInDupReason] = useState("");

  // Reassign Doctor Modal State
  const [reassignTarget, setReassignTarget] = useState<QueuePatient | null>(null);
  const [reassignDoctorId, setReassignDoctorId] = useState("");
  const [reassignReason, setReassignReason] = useState("");

  // Notification Toast
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [scanCodeInput, setScanCodeInput] = useState<string>("");
  const [scanLookupError, setScanLookupError] = useState<string | null>(null);
  const notify = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 3500);
  };

  // Directory search results from PostgreSQL
  const [directoryResults, setDirectoryResults] = useState<
    Array<{
      uhid: string;
      name: string;
      age: number | null;
      gender: string;
      village: string | null;
      status: string;
      isSample?: boolean;
    }>
  >([]);
  const [directoryLoading, setDirectoryLoading] = useState(false);

  // Sync external search query
  useEffect(() => {
    if (searchQuery) {
      setFilterText(searchQuery);
      setActiveTab("find_patient");
    }
  }, [searchQuery]);

  // Query PostgreSQL patient directory when Find Patient tab is active
  useEffect(() => {
    if (activeTab !== "find_patient") return;
    const q = filterText.trim().length >= 2 ? filterText.trim() : "AS";
    let cancelled = false;
    setDirectoryLoading(true);
    fetch(`${_apiBase}/patients/search?q=${encodeURIComponent(q)}&limit=20`, {
      headers: { ..._deviceHeaders },
      credentials: "include",
    })
      .then(async (res) => {
        if (!res.ok || cancelled) return;
        const rows = await res.json();
        if (Array.isArray(rows) && !cancelled) {
          setDirectoryResults(rows);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setDirectoryLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, filterText, _apiBase, _deviceHeaders]);

  // Shared helper: record mandatory consents (if missing) and issue real OPD visit + token
  const recordConsentsAndIssueVisit = async (
    uhid: string,
    givenByName: string,
    patientKind: "NEW" | "RETURNING",
    deptCode: string,
    doctorId: string | null,
    allowDuplicate = false,
    duplicateReason = "",
    visitType: "OPD" | "EMERGENCY" = "OPD"
  ) => {
    const formsRes = await fetch(`${_apiBase}/consents/current?language=en`, {
      headers: { ..._deviceHeaders },
      credentials: "include",
    });
    if (formsRes.ok) {
      const forms = await formsRes.json();
      if (Array.isArray(forms)) {
        for (const form of forms) {
          if (form.consent_type === "GENERAL_TREATMENT" || form.consent_type === "DATA_NOTICE") {
            const cRes = await fetch(`${_apiBase}/patients/${encodeURIComponent(uhid)}/consents`, {
              method: "POST",
              headers: { "Content-Type": "application/json", ..._deviceHeaders },
              credentials: "include",
              body: JSON.stringify({
                consent_type: form.consent_type,
                form_version_id: form.id,
                language: "en",
                granted: true,
                given_by_name: givenByName || "Patient",
                relation: "SELF",
              }),
            });
            if (!cRes.ok) {
              const errBody = await cRes.json().catch(() => null);
              throw new Error(errBody?.detail || `Unable to record consent for UHID ${uhid}.`);
            }
          }
        }
      }
    }

    const deptServiceMap: Record<string, string> = {
      PANCHAKARMA: "OPD_PANCHAKARMA",
      SHALYA_TANTRA: "OPD_SHALYA",
      KAYACHIKITSA: "OPD_KAYA_CHIKITSA",
    };

    const visitRes = await fetch(`${_apiBase}/visits`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ..._deviceHeaders },
      credentials: "include",
      body: JSON.stringify({
        patient_uhid: uhid,
        service_code: deptServiceMap[deptCode] || "OPD_GENERAL",
        department_code: deptCode,
        assigned_doctor_id: doctorId || null,
        visit_type: visitType,
        priority_reason_code: null,
        payment_category_code: "SELF_PAY",
        counter_code: "C1",
        who_answered: "PATIENT",
        verbal_identity_confirmed: true,
        patient_kind: patientKind,
        allow_duplicate_encounter: allowDuplicate,
        duplicate_override_reason: allowDuplicate ? duplicateReason : null,
      }),
    });
    if (!visitRes.ok) {
      const errJson = await visitRes.json().catch(() => null);
      if (visitRes.status === 409 && errJson?.detail?.code === "ACTIVE_VISIT_EXISTS") {
        const err: any = new Error(errJson.detail.message);
        err.activeVisitConflict = errJson.detail;
        throw err;
      }
      throw new Error(
        typeof errJson?.detail === "string"
          ? errJson.detail
          : errJson?.detail?.message || "Failed to issue OPD visit token"
      );
    }
    return visitRes.json();
  };

  // Real Server Duplicate Screening for Walk-In Registration
  const runWalkInDuplicateCheck = useCallback(async (nameVal: string, phoneVal: string, genderVal: string, ageVal: string) => {
    const cleanPhone = phoneVal.replace(/\D/g, "");
    if (nameVal.trim().length < 2 && cleanPhone.length < 10) {
      setWalkInDupMatches([]);
      setDuplicateWarning(null);
      return;
    }
    try {
      const res = await fetch(`${_apiBase}/reception/screen-duplicate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          name: nameVal.trim().length >= 2 ? nameVal.trim() : "Walk In",
          gender: genderVal.toUpperCase(),
          age_years: ageVal ? parseInt(ageVal, 10) : null,
          phone: cleanPhone.length >= 10 ? `+91${cleanPhone.slice(-10)}` : null,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        const matches = data?.matches || [];
        setWalkInDupMatches(matches);
        if (matches.length > 0) {
          setDuplicateWarning(
            `Possible existing patient match found: ${matches[0].matched_name} (${matches[0].matched_uhid}, score ${matches[0].score}%).`
          );
        } else {
          setDuplicateWarning(null);
        }
      }
    } catch {
      // Ignore network check error
    }
  }, [_apiBase]);

  useEffect(() => {
    if (activeTab !== "new_patient") return;
    const timer = setTimeout(() => {
      void runWalkInDuplicateCheck(newName, newPhone, newGender, newAge);
    }, 350);
    return () => clearTimeout(timer);
  }, [activeTab, newName, newPhone, newGender, newAge, runWalkInDuplicateCheck]);

  const handlePhoneChange = (val: string) => {
    setNewPhone(val);
  };

  const handleRegisterPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newPhone.trim() || !newAge.trim()) return;

    const cleanDigits = newPhone.replace(/\D/g, "");
    let formattedPhone = "";
    if (cleanDigits.length === 10) {
      formattedPhone = `+91${cleanDigits}`;
    } else if (cleanDigits.length === 11 && cleanDigits.startsWith("0")) {
      formattedPhone = `+91${cleanDigits.slice(1)}`;
    } else if (cleanDigits.length === 12 && cleanDigits.startsWith("91")) {
      formattedPhone = `+${cleanDigits}`;
    } else {
      notify("Please enter a valid 10-digit mobile number (e.g. 9876543210).");
      return;
    }
    const ageInt = parseInt(newAge, 10) || 30;

    try {
      const createPayload: Record<string, any> = {
        name: newName.trim(),
        gender: newGender.toUpperCase(),
        estimated_age_years: ageInt,
        phone: formattedPhone,
        language: "en",
        instruction_format: "TEXT",
        who_is_answering: ageInt < 18 ? "ATTENDANT" : "PATIENT",
      };
      if (ageInt < 18) {
        createPayload.attendant_name = "Parent / Guardian";
        createPayload.attendant_relation = "PARENT";
      }

      const createRes = await fetch(`${_apiBase}/patients`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        body: JSON.stringify(createPayload),
      });

      const createBody = await createRes.json().catch(() => null);
      if (!createRes.ok) {
        if (createRes.status === 409 && createBody?.detail?.matched_uhid) {
          setDuplicateWarning(
            `Existing patient matched (${createBody.detail.matched_uhid}). Use Check In Patient instead.`
          );
          notify(`Duplicate matched: UHID ${createBody.detail.matched_uhid}`);
          return;
        }
        throw new Error(
          typeof createBody?.detail === "string"
            ? createBody.detail
            : createBody?.detail?.message || "Patient registration failed"
        );
      }

      const uhid: string = createBody.uhid;
      const visit = await recordConsentsAndIssueVisit(
        uhid,
        newName.trim(),
        "NEW",
        newDepartmentCode,
        newDoctorId || null,
        false,
        "",
        newVisitType
      );
      const tokenDisplay = `${visit.token_series === "MAIN" ? "T" : visit.token_series || "T"}-${String(visit.token_number).padStart(2, "0")}`;

      await fetchTodayQueue();
      notify(
        newVisitType === "EMERGENCY"
          ? `EMERGENCY registered: ${newName.trim()}. Priority token ${tokenDisplay} (UHID ${uhid}) placed at front of queue & waiting OPD patients notified.`
          : `Registered ${newName.trim()}. Assigned token ${tokenDisplay} with UHID ${uhid}.`
      );
      setNewName("");
      setNewLatinName("");
      setNewPhone("");
      setNewAge("");
      setNewVisitType("OPD");
      setDuplicateWarning(null);
      setWalkInDupMatches([]);
      setActiveTab("queue");
    } catch (err: any) {
      notify(err?.message || "Unable to register patient. Check inputs.");
    }
  };

  const executeExistingCheckIn = async (allowDuplicate = false) => {
    const raw = checkInUhid.trim();
    if (!raw) return;
    if (allowDuplicate && checkInDupReason.trim().length < 3) {
      notify("Please enter a valid operational/clinical reason (min 3 chars) for creating a second same-day token.");
      return;
    }

    try {
      let targetUhid = raw;
      let targetName = "Patient";

      const searchRes = await fetch(
        `${_apiBase}/patients/search?q=${encodeURIComponent(raw)}&limit=5`,
        { headers: { ..._deviceHeaders }, credentials: "include" }
      );
      if (searchRes.ok) {
        const matches = await searchRes.json();
        if (Array.isArray(matches) && matches.length > 0) {
          const exact =
            matches.find((m: any) => m.uhid.toLowerCase() === raw.toLowerCase()) || matches[0];
          targetUhid = exact.uhid;
          targetName = exact.name;
        } else {
          notify(`No patient found matching "${raw}". Please check the UHID or register as a new patient.`);
          return;
        }
      }

      const visit = await recordConsentsAndIssueVisit(
        targetUhid,
        targetName,
        "RETURNING",
        checkInDeptCode,
        assignedDoctorId || null,
        allowDuplicate,
        checkInDupReason
      );
      const tokenDisplay = `${visit.token_series === "MAIN" ? "T" : visit.token_series || "T"}-${String(visit.token_number).padStart(2, "0")}`;
      await fetchTodayQueue();
      notify(`Checked in ${targetName} (${targetUhid}). Token: ${tokenDisplay} · ${visit.assigned_doctor_name || "Shared Pool"}.`);
      setIsCheckInOpen(false);
      setCheckInUhid("");
      setCheckInDupAlert(null);
      setCheckInDupReason("");
    } catch (err: any) {
      if (err?.activeVisitConflict) {
        setCheckInDupAlert(err.activeVisitConflict);
        return;
      }
      notify(err?.message || "Check-in failed. Please verify UHID and consent.");
    }
  };

  const handleCheckInExisting = async (e: React.FormEvent) => {
    e.preventDefault();
    await executeExistingCheckIn(false);
  };

  const handleReassignSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reassignTarget) return;
    if (reassignReason.trim().length < 3) {
      notify("Reassignment reason is mandatory (min 3 chars).");
      return;
    }
    try {
      const res = await fetch(`${_apiBase}/visits/${encodeURIComponent(reassignTarget.id)}/reassign-doctor`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          assigned_doctor_id: reassignDoctorId || null,
          reason: reassignReason.trim(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Doctor reassignment failed.");
      }
      await fetchTodayQueue();
      notify(`Doctor reassigned for ${reassignTarget.name} (${reassignTarget.token}).`);
      setReassignTarget(null);
      setReassignReason("");
    } catch (err: any) {
      notify(err?.message || "Unable to reassign doctor.");
    }
  };

  const [printedDoc, setPrintedDoc] = useState<PrintedDocumentState | null>(null);

  const handlePrintSlip = async (patient: QueuePatient) => {
    try {
      const res = await fetch(`${_apiBase}/clinical/visits/${encodeURIComponent(patient.id)}/print-slip`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ..._deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to generate official 80mm token slip.");
      }
      const data = await res.json();
      setPrintedDoc({
        title: `OPD Token Slip — ${patient.name} (${patient.token})`,
        printId: data.print_id,
        documentType: "thermal_slip_80mm",
        isReprint: Boolean(data.is_reprint),
        reprintCount: Number(data.reprint_count || 0),
        pdfBase64: data.pdf_base64,
        rawText: data.raw_text,
      });
    } catch (err: any) {
      notify(err?.message || "Slip print failed.");
    }
  };

  const filteredQueue = queueList.filter(
    (p) =>
      p.name.toLowerCase().includes(filterText.toLowerCase()) ||
      p.token.toLowerCase().includes(filterText.toLowerCase()) ||
      p.phone.includes(filterText) ||
      p.uhid.toLowerCase().includes(filterText.toLowerCase()) ||
      p.doctorName.toLowerCase().includes(filterText.toLowerCase())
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
              {tr("reception.title", "Reception Desk & Patient Arrivals")}
            </h2>
          </div>

          {/* Counts & Actions */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold">
              <span className="text-[var(--color-muted)]">{tr("reception.waiting", "Waiting")}:</span>
              <span className="text-[var(--color-action)] text-sm font-mono">{waitingCount}</span>
            </div>
            <div className="flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold">
              <span className="text-[var(--color-muted)]">{tr("reception.seen_today", "Seen today")}:</span>
              <span className="text-emerald-600 dark:text-emerald-400 text-sm font-mono">{seenCount}</span>
            </div>

            {/* Big Action Buttons (PRD Section 6.3) */}
            <button
              type="button"
              onClick={() => setActiveTab("new_patient")}
              className="px-4 py-2.5 rounded-2xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold text-xs hover:brightness-95 transition-all shadow-xs flex items-center gap-2 cursor-pointer"
            >
              <UserPlus className="w-4 h-4" />
              <span>{tr("reception.new_patient", "New Patient")}</span>
            </button>
            <button
              type="button"
              onClick={() => setIsCheckInOpen(true)}
              className="px-4 py-2.5 rounded-2xl bg-[var(--color-raised)] text-[var(--color-text)] border border-[var(--color-border)] font-bold text-xs hover:bg-[var(--color-border)]/40 transition-all flex items-center gap-2 cursor-pointer"
            >
              <Ticket className="w-4 h-4 text-[var(--color-action)]" />
              <span>{tr("reception.check_in_patient", "Check In Patient")}</span>
            </button>
          </div>
        </div>

        {/* Navigation Tabs (PRD Section 6.3 & Section 8.3) */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "queue", label: tr("reception.tab.queue", "Today's Queue"), icon: ListOrdered },
            {
              id: "online_arrivals",
              label: tr("reception.tab.online_arrivals", "Online Arrivals"),
              icon: Smartphone,
              badge: onlineArrivals.length > 0 ? onlineArrivals.length : undefined,
            },
            {
              id: "therapy_arrivals",
              label: tr("reception.tab.therapy_arrivals", "Therapy Arrivals"),
              icon: Calendar,
              badge: therapyArrivals.filter((t) => t.status === "SCHEDULED").length || undefined,
            },
            { id: "new_patient", label: tr("reception.tab.register", "Register New Patient"), icon: UserPlus },
            { id: "previous_patients", label: tr("reception.tab.previous_patients", "Previous Patients"), icon: Users },
            { id: "find_patient", label: tr("reception.tab.find_patient", "Find Patient Records"), icon: Search },
            { id: "followups", label: tr("reception.tab.followups", "Follow-Up Tracker"), icon: Clock },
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
          <span className="font-bold text-[var(--color-text)]">{tr("reception.scan_label", "Scan Pass / Booking Ref:")}</span>
        </div>
        <input
          type="text"
          value={scanCodeInput}
          onChange={(e) => {
            setScanCodeInput(e.target.value);
            if (scanLookupError) setScanLookupError(null);
          }}
          placeholder={tr("reception.scan_placeholder", "Scan QR or enter 6-char booking ref (e.g. 2JTG4X) or patient name...")}
          className="flex-1 px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono focus:outline-none focus:ring-1 focus:ring-[var(--color-action)]"
        />
        <button
          type="submit"
          className="px-4 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 transition-all cursor-pointer shrink-0"
        >
          {tr("reception.find_verify_pass", "Find & Verify Pass")}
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
                {tr("reception.todays_queue_title", "Today's Patient Queue")} ({queueList.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                {tr("reception.todays_queue_sub", "Patients checked in for OPD consultation and therapy procedures.")}
              </p>
            </div>
            {/* Filter Search */}
            <div className="relative w-64">
              <input
                type="text"
                placeholder={tr("reception.filter_queue_ph", "Filter by name or token...")}
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-1 focus:ring-[var(--color-action)]"
              />
              <Search className="w-3.5 h-3.5 text-[var(--color-muted)] absolute left-2.5 top-2.5 pointer-events-none" />
            </div>
          </div>

          {filteredQueue.length === 0 ? (
            <EmptyView
              title={tr("reception.no_queue_title", "No patients in queue")}
              description={tr("reception.no_queue_desc", "No patients match your search. Check in a patient or register a new one.")}
              actionLabel={tr("reception.check_in_patient", "Check In Patient")}
              onAction={() => setIsCheckInOpen(true)}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                  <tr>
                    <th className="p-3">{tr("reception.col.token", "Token")}</th>
                    <th className="p-3">{tr("reception.col.patient_name", "Patient Name")}</th>
                    <th className="p-3">{tr("reception.col.uhid", "UHID")}</th>
                    <th className="p-3">{tr("reception.col.age_gender", "Age / Gender")}</th>
                    <th className="p-3">{tr("reception.col.doctor", "Assigned Doctor")}</th>
                    <th className="p-3">{tr("reception.col.checkin_time", "Check-in Time")}</th>
                    <th className="p-3">{tr("common.status", "Status")}</th>
                    <th className="p-3 text-right">{tr("common.actions", "Actions")}</th>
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
                        {p.age} {tr("common.yrs", "yrs")} · {p.gender}
                      </td>
                      <td className="p-3 font-medium text-[var(--color-text)]">
                        <div>{p.doctorName}</div>
                        <div className="text-[10px] font-mono text-[var(--color-muted)]">{p.departmentCode}</div>
                      </td>
                      <td className="p-3 text-[var(--color-muted)]">{p.checkedInTime}</td>
                      <td className="p-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            p.status === "Waiting"
                              ? "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300"
                              : "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
                          }`}
                        >
                          {p.status === "Waiting"
                            ? tr("common.waiting", "Waiting")
                            : p.status === "Completed"
                              ? tr("common.completed", "Completed")
                              : p.status}
                        </span>
                      </td>
                      <td className="p-3 text-right">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          {p.status !== "Completed" && (
                            <button
                              type="button"
                              onClick={() => {
                                setReassignTarget(p);
                                setReassignDoctorId(p.assignedDoctorId || "");
                                setReassignReason("");
                              }}
                              className="px-2.5 py-1 text-xs rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] hover:bg-[var(--color-border)]/50 text-[var(--color-text)] transition-colors inline-flex items-center gap-1 cursor-pointer"
                              title="Reassign consulting physician"
                            >
                              <RefreshCw className="w-3 h-3 text-amber-500" />
                              <span>Reassign</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handlePrintSlip(p)}
                            className="px-2.5 py-1 text-xs rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] hover:bg-[var(--color-border)]/50 text-[var(--color-text)] transition-colors inline-flex items-center gap-1 cursor-pointer"
                            title="Print official 80mm check-in slip"
                          >
                            <Printer className="w-3 h-3 text-[var(--color-action)]" />
                            <span>{tr("reception.slip", "Slip")}</span>
                          </button>
                        </div>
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
                  {tr("reception.online_arrivals_title", "Online & Kiosk Arrivals Queue")} ({onlineArrivals.length})
                </h3>
                {unreadArrivalsCount > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold animate-pulse">
                    {unreadArrivalsCount} new
                  </span>
                )}
              </div>
              <p className="text-xs text-[var(--color-muted)]">
                {tr("reception.online_arrivals_sub", "Pre-registrations submitted via Patient Mobile App, Kiosk, or Remote Relay (<2s LAN / <5s relay timing).")}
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
                <span>{tr("reception.refresh", "Refresh")}</span>
              </button>
            </div>
          </div>

          {onlineArrivals.length === 0 ? (
            <EmptyView
              title={tr("reception.no_arrivals_title", "No online arrivals pending")}
              description={tr("reception.no_arrivals_desc", "Patients who pre-register via mobile app, DMZ web relay, or lobby kiosk will appear here immediately.")}
              actionLabel={tr("reception.refresh", "Refresh Arrivals")}
              onAction={fetchOnlineArrivals}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                  <tr>
                    <th className="p-3">{tr("reception.col.booking_ref", "Booking Ref")}</th>
                    <th className="p-3">{tr("reception.col.patient_name", "Patient Name")}</th>
                    <th className="p-3">{tr("reception.col.age_gender", "Age / Gender")}</th>
                    <th className="p-3">{tr("reception.col.masked_phone", "Masked Phone")}</th>
                    <th className="p-3">{tr("reception.col.department", "Department")}</th>
                    <th className="p-3">{tr("reception.col.source_channel", "Source Channel")}</th>
                    <th className="p-3">{tr("reception.col.arrival_time", "Arrival Time")}</th>
                    <th className="p-3 text-right">{tr("common.actions", "Actions")}</th>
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
                        <div>{arrival.phone_masked}</div>
                        {arrival.patient_email && (
                          <div className="text-[10px] text-emerald-500 font-sans truncate max-w-[160px]">{arrival.patient_email}</div>
                        )}
                      </td>
                      <td className="p-3 font-medium text-[var(--color-text)]">
                        <div>{arrival.department_name}</div>
                        {arrival.preferred_window && (
                          <div className="text-[10px] text-[var(--color-muted)]">Slot pref: {arrival.preferred_window}</div>
                        )}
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
                          <span>{tr("reception.verify_check_in", "Verify & Check In")}</span>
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
                  maxLength={14}
                  placeholder="10-digit mobile (e.g. 9876543210)"
                  value={newPhone}
                  onChange={(e) => handlePhoneChange(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
                <p className="text-[10px] text-[var(--color-muted)]">Enter 10 digits (or +91 followed by 10 digits).</p>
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

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">OPD Department *</label>
                <select
                  value={newDepartmentCode}
                  onChange={(e) => setNewDepartmentCode(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  {departmentsList.map((d) => (
                    <option key={d.code} value={d.code}>
                      {d.name_en}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Assign Consulting Physician</label>
                <select
                  value={newDoctorId}
                  onChange={(e) => setNewDoctorId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  <option value="">Shared OPD Pool (Any Doctor)</option>
                  {doctorsList.map((doc) => (
                    <option key={doc.user_id} value={doc.user_id}>
                      {doc.name} {doc.cadre ? `(${doc.cadre})` : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Receptionist-Only Case Priority Selector */}
            <div
              className={`p-3.5 rounded-xl border space-y-2 ${
                newVisitType === "EMERGENCY"
                  ? "bg-red-500/10 border-red-500/40"
                  : "bg-[var(--color-raised)]/60 border-[var(--color-border)]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-xs font-bold text-[var(--color-text)]">
                    Visit Priority (Receptionist Only)
                  </span>
                  <p className="text-[11px] text-[var(--color-muted)]">
                    Patients cannot mark themselves as Emergency on the Patient Portal.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setNewVisitType("OPD")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold border cursor-pointer transition-all ${
                      newVisitType === "OPD"
                        ? "bg-[var(--color-action)] text-[var(--color-action-text)] border-[var(--color-action)]"
                        : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
                    }`}
                  >
                    Normal OPD
                  </button>
                  <button
                    type="button"
                    onClick={() => setNewVisitType("EMERGENCY")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-bold border cursor-pointer transition-all ${
                      newVisitType === "EMERGENCY"
                        ? "bg-red-600 text-white border-red-600 shadow-xs"
                        : "bg-[var(--color-card)] text-red-600 border-red-500/40 hover:bg-red-500/10"
                    }`}
                  >
                    Emergency / High Priority
                  </button>
                </div>
              </div>
              {newVisitType === "EMERGENCY" && (
                <div className="text-[11px] font-semibold text-red-700 dark:text-red-300 flex items-center gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    Places this patient at the front of the doctor queue immediately. Waiting OPD patients automatically receive a rescheduled wait-time alert.
                  </span>
                </div>
              )}
            </div>

            {(duplicateWarning || walkInDupMatches.length > 0) && (
              <div className="p-3.5 rounded-xl bg-amber-500/15 border border-amber-500/40 text-amber-900 dark:text-amber-200 text-xs space-y-2">
                <div className="flex items-center gap-2 font-bold">
                  <AlertCircle className="w-4 h-4 shrink-0 text-amber-600" />
                  <span>{duplicateWarning || "Possible existing patient found by phone/demographics:"}</span>
                </div>
                {walkInDupMatches.map((m) => (
                  <div
                    key={m.matched_uhid}
                    className="p-2 rounded-lg bg-[var(--color-card)] border border-amber-500/30 flex items-center justify-between gap-2"
                  >
                    <div>
                      <span className="font-bold text-[var(--color-text)]">{m.matched_name}</span>
                      <span className="font-mono text-[11px] text-[var(--color-muted)] ml-2">{m.matched_uhid}</span>
                      <span className="text-[11px] text-[var(--color-muted)] ml-2">
                        ({m.matched_age ?? "—"} yrs · {m.matched_gender} · {m.score}% match)
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setCheckInUhid(m.matched_uhid);
                        setCheckInDeptCode(newDepartmentCode);
                        setAssignedDoctorId(newDoctorId);
                        setCheckInDupAlert(null);
                        setCheckInDupReason("");
                        setIsCheckInOpen(true);
                      }}
                      className="px-2.5 py-1 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer hover:brightness-95"
                    >
                      Check In Existing
                    </button>
                  </div>
                ))}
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

      {/* Tab: Previous Patients (All Registered History) */}
      {activeTab === "previous_patients" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Previous &amp; Registered Patients ({previousPatients.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Complete list of previously registered patients with visit counts, Panchakarma therapy progress, and quick check-in.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <div className="relative">
                <input
                  type="text"
                  value={previousPatientsQuery}
                  onChange={(e) => setPreviousPatientsQuery(e.target.value)}
                  placeholder="Filter by name or UHID..."
                  className="pl-8 pr-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
                />
                <Search className="w-3.5 h-3.5 text-[var(--color-muted)] absolute left-2.5 top-2 pointer-events-none" />
              </div>
              <button
                type="button"
                onClick={() => void fetchPreviousPatients(previousPatientsQuery)}
                className="px-3 py-1.5 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold cursor-pointer"
              >
                {previousPatientsLoading ? "Refreshing..." : "Refresh"}
              </button>
            </div>
          </div>

          {previousPatientsLoading && previousPatients.length === 0 ? (
            <div className="py-10 text-center text-xs text-[var(--color-muted)]">
              Loading previous patient records...
            </div>
          ) : previousPatients.length === 0 ? (
            <EmptyView
              title="No previous patients found"
              description="Registered patients and their visit/therapy history will appear here permanently."
              actionLabel={tr("reception.new_patient", "New Patient")}
              onAction={() => setActiveTab("new_patient")}
            />
          ) : (
            <div className="overflow-x-auto border border-[var(--color-border)] rounded-2xl">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] border-b border-[var(--color-border)]">
                  <tr>
                    <th className="py-2.5 px-3 font-bold">UHID</th>
                    <th className="py-2.5 px-3 font-bold">Patient Name</th>
                    <th className="py-2.5 px-3 font-bold">Age / Gender</th>
                    <th className="py-2.5 px-3 font-bold">Phone</th>
                    <th className="py-2.5 px-3 font-bold">Visits</th>
                    <th className="py-2.5 px-3 font-bold">Last Visit</th>
                    <th className="py-2.5 px-3 font-bold">Therapy Progress</th>
                    <th className="py-2.5 px-3 font-bold text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {previousPatients.map((p) => (
                    <tr key={p.uhid} className="hover:bg-[var(--color-raised)]/40 transition-colors">
                      <td className="py-2.5 px-3 font-mono font-semibold text-[var(--color-action)] whitespace-nowrap">
                        {p.uhid}
                      </td>
                      <td className="py-2.5 px-3 font-bold text-[var(--color-text)] whitespace-nowrap">
                        {p.name}
                      </td>
                      <td className="py-2.5 px-3 text-[var(--color-muted)] whitespace-nowrap">
                        {p.age ?? "—"} yrs · {p.gender}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[var(--color-muted)] whitespace-nowrap">
                        {p.phone_masked}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <span className="px-2 py-0.5 rounded-full bg-[var(--color-raised)] font-bold">
                          {p.total_visits}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-[var(--color-muted)] whitespace-nowrap">
                        {p.last_visit_date || p.registered_at || "—"}
                        {p.last_visit_type === "EMERGENCY" && (
                          <span className="ml-1.5 px-1.5 py-0.5 rounded bg-red-500/15 text-red-500 text-[10px] font-bold">
                            EMERGENCY
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        {p.total_courses > 0 ? (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-bold text-[11px]">
                            {p.completed_sittings}/{p.total_sittings} sittings ({p.total_courses} course{p.total_courses > 1 ? "s" : ""})
                          </span>
                        ) : (
                          <span className="text-[var(--color-muted)]">—</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => {
                            setCheckInUhid(p.uhid);
                            setCheckInDupAlert(null);
                            setCheckInDupReason("");
                            setIsCheckInOpen(true);
                          }}
                          className="px-3 py-1 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] font-bold text-[11px] hover:brightness-95 cursor-pointer"
                        >
                          Check In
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

      {/* Tab: Today's Panchakarma Therapy Arrivals */}
      {activeTab === "therapy_arrivals" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Today&apos;s Scheduled Panchakarma Sittings ({therapyArrivals.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Verify arriving therapy patients and direct them to their assigned Panchakarma room and therapist.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void fetchTherapyArrivals()}
              className="px-3 py-1.5 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold cursor-pointer"
            >
              {therapyArrivalsLoading ? "Refreshing..." : "Refresh"}
            </button>
          </div>

          {therapyArrivals.length === 0 ? (
            <EmptyView
              title="No Panchakarma sittings scheduled for today"
              description="Scheduled therapy sittings will appear here once approved by the Panchakarma Supervisor."
            />
          ) : (
            <div className="space-y-2.5 text-xs">
              {therapyArrivals.map((item) => (
                <div
                  key={item.session_id}
                  className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-[var(--color-action)]/15 text-[var(--color-action)] font-mono font-bold">
                        {item.start_time}–{item.end_time}
                      </span>
                      <span className="font-bold text-sm text-[var(--color-text)]">{item.patient_name}</span>
                      <span className="font-mono text-[11px] text-[var(--color-muted)]">{item.patient_uhid}</span>
                      <span className="px-2 py-0.5 rounded-full bg-[var(--color-card)] border border-[var(--color-border)] text-[10px] font-bold">
                        {formatHospitalStatus(item.status)}
                      </span>
                    </div>
                    <div className="text-[11px] text-[var(--color-muted)]">
                      {item.procedure_name} (Sitting #{item.sitting_number} of {item.total_sittings}) · Room:{" "}
                      <strong className="text-[var(--color-text)]">{item.room_name}</strong> · Therapist:{" "}
                      <strong className="text-[var(--color-text)]">{item.therapist_name}</strong>
                    </div>
                  </div>
                  {item.status === "SCHEDULED" ? (
                    <button
                      type="button"
                      onClick={() => void handleMarkTherapyArrived(item.session_id, item.patient_name, item.room_name)}
                      className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer shrink-0"
                    >
                      Mark Arrived → Send to Room
                    </button>
                  ) : (
                    <span className="px-3 py-1.5 rounded-xl bg-emerald-500/15 text-emerald-400 font-bold text-[11px] shrink-0">
                      {item.status === "ARRIVED" ? "In Room Queue" : formatHospitalStatus(item.status)}
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Follow-Up Tracker Tab */}
      {activeTab === "followups" && (
        <ReceptionFollowUpPanel
          apiBase={_apiBase}
          deviceHeaders={_deviceHeaders}
          onCheckedIn={(msg) => setToastMessage(msg)}
        />
      )}

      {/* Tab 3: Find Patient Records */}
      {activeTab === "find_patient" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="space-y-1">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              {tr("reception.directory_title", "Search Patient Hospital Directory")}
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              {tr("reception.directory_sub", "Spelling-tolerant search across patient names, telephone numbers, and UHID codes.")}
            </p>
          </div>

          <div className="relative max-w-md">
            <input
              type="text"
              autoFocus
              placeholder={tr("reception.directory_ph", "Type name, phone or UHID...")}
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
            />
            <Search className="w-4 h-4 text-[var(--color-muted)] absolute left-3 top-2.5 pointer-events-none" />
          </div>

          <div className="space-y-2 pt-2">
            {directoryLoading && directoryResults.length === 0 ? (
              <div className="py-6 text-center text-xs text-[var(--color-muted)]">
                Searching hospital patient directory...
              </div>
            ) : directoryResults.length === 0 ? (
              <EmptyView
                title="No registered patients found"
                description="Patients registered through Patient Portal or Reception Desk will appear here permanently."
                actionLabel={tr("reception.new_patient", "New Patient")}
                onAction={() => setActiveTab("new_patient")}
              />
            ) : directoryResults.map((p: any) => (
              <div
                key={p.uhid || p.id}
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
                    <span>{p.age ?? "—"} {tr("common.yrs", "yrs")}, {p.gender}</span>
                    {p.village && (
                      <>
                        <span>·</span>
                        <span>{p.village}</span>
                      </>
                    )}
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
                    {tr("reception.checkin_for_consultation", "Check In for Consultation")}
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
                  placeholder="e.g. AS-00000017 or 9876543210"
                  value={checkInUhid}
                  onChange={(e) => {
                    setCheckInUhid(e.target.value);
                    if (checkInDupAlert) setCheckInDupAlert(null);
                  }}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">OPD Department</label>
                <select
                  value={checkInDeptCode}
                  onChange={(e) => setCheckInDeptCode(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  {departmentsList.map((d) => (
                    <option key={d.code} value={d.code}>
                      {d.name_en}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Consulting Ayurvedic Physician</label>
                <select
                  value={assignedDoctorId}
                  onChange={(e) => setAssignedDoctorId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  <option value="">Shared OPD Pool (Any Doctor)</option>
                  {doctorsList.map((doc) => (
                    <option key={doc.user_id} value={doc.user_id}>
                      {doc.name} {doc.cadre ? `(${doc.cadre})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              {checkInDupAlert && (
                <div className="p-3.5 rounded-2xl bg-amber-500/15 border-2 border-amber-500/40 text-amber-900 dark:text-amber-200 space-y-2.5">
                  <div className="flex items-center gap-2 font-bold">
                    <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
                    <span>Active Visit Already Exists Today</span>
                  </div>
                  <p className="text-[11px] leading-relaxed">{checkInDupAlert.message}</p>
                  <div className="text-[11px] font-mono bg-[var(--color-card)] p-2 rounded-lg border border-amber-500/30">
                    Token: <strong>{checkInDupAlert.existing_token_display || checkInDupAlert.existing_visit_id}</strong> · Doctor: <strong>{checkInDupAlert.existing_doctor_name || "Shared Pool"}</strong>
                  </div>
                  <div className="space-y-1.5">
                    <label className="block text-[11px] font-bold">
                      Override Reason (only if a separate encounter is genuinely required)
                    </label>
                    <input
                      type="text"
                      value={checkInDupReason}
                      onChange={(e) => setCheckInDupReason(e.target.value)}
                      placeholder="e.g., Separate cross-department consultation"
                      className="w-full p-2 rounded-xl border border-amber-500/40 bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setFilterText(checkInDupAlert.existing_token_display || checkInUhid);
                        setActiveTab("queue");
                        setIsCheckInOpen(false);
                        setCheckInDupAlert(null);
                      }}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold cursor-pointer hover:brightness-95"
                    >
                      Open in Queue
                    </button>
                    <button
                      type="button"
                      disabled={checkInDupReason.trim().length < 3}
                      onClick={() => executeExistingCheckIn(true)}
                      className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-bold cursor-pointer hover:brightness-95 disabled:opacity-40"
                    >
                      Create Separate Encounter
                    </button>
                  </div>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setIsCheckInOpen(false);
                    setCheckInDupAlert(null);
                    setCheckInDupReason("");
                  }}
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

      {/* Modal: Reassign Assigned Doctor */}
      {reassignTarget && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-2xl space-y-4">
            <div>
              <h3 className="font-bold text-base text-[var(--color-text)]">
                Reassign Consulting Doctor
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Patient: <strong className="text-[var(--color-text)]">{reassignTarget.name}</strong> ({reassignTarget.token} · {reassignTarget.uhid})
              </p>
            </div>
            <form onSubmit={handleReassignSubmit} className="space-y-4 text-xs">
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">New Assigned Physician</label>
                <select
                  value={reassignDoctorId}
                  onChange={(e) => setReassignDoctorId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                >
                  <option value="">Shared OPD Pool (Any Doctor)</option>
                  {doctorsList.map((doc) => (
                    <option key={doc.user_id} value={doc.user_id}>
                      {doc.name} {doc.cadre ? `(${doc.cadre})` : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="block font-semibold text-[var(--color-text)]">Reassignment Reason *</label>
                <input
                  type="text"
                  required
                  value={reassignReason}
                  onChange={(e) => setReassignReason(e.target.value)}
                  placeholder="e.g., Doctor unavailable / Patient requested specialist"
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setReassignTarget(null)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={reassignReason.trim().length < 3}
                  className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 cursor-pointer disabled:opacity-40"
                >
                  Save Reassignment
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Official Backend PDF Print Preview Modal */}
      <PrintPreviewModal doc={printedDoc} onClose={() => setPrintedDoc(null)} />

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
                  Patient UHID, Visit ID, and Queue Token generated.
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
                    <span className="text-[var(--color-muted)] block">Phone / Gmail:</span>
                    <span className="font-mono text-[var(--color-muted)]">{selectedArrival.phone_masked}</span>
                    {selectedArrival.patient_email && (
                      <span className="block text-[11px] text-emerald-400 font-semibold truncate">{selectedArrival.patient_email}</span>
                    )}
                  </div>
                  <div>
                    <span className="text-[var(--color-muted)] block">Department:</span>
                    <span className="font-bold text-[var(--color-action)]">{selectedArrival.department_name}</span>
                  </div>
                </div>

                <div className="space-y-1 text-xs">
                  <label className="block font-semibold text-[var(--color-text)]">Assign Consulting Physician</label>
                  <select
                    value={arrivalDoctorId}
                    onChange={(e) => setArrivalDoctorId(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                  >
                    <option value="">Auto / Shared OPD Pool</option>
                    {doctorsList.map((doc) => (
                      <option key={doc.user_id} value={doc.user_id}>
                        {doc.name} {doc.cadre ? `(${doc.cadre})` : ""}
                      </option>
                    ))}
                  </select>
                </div>

                {arrivalDupAlert && (
                  <div className="p-3.5 rounded-2xl bg-amber-500/15 border-2 border-amber-500/40 text-amber-900 dark:text-amber-200 space-y-2 text-xs">
                    <div className="flex items-center gap-2 font-bold">
                      <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
                      <span>Active Same-Day Visit Found ({arrivalDupAlert.existing_token_display || arrivalDupAlert.existing_visit_id})</span>
                    </div>
                    <p className="text-[11px]">{arrivalDupAlert.message}</p>
                    <input
                      type="text"
                      value={arrivalDupReason}
                      onChange={(e) => setArrivalDupReason(e.target.value)}
                      placeholder="Mandatory reason to issue separate encounter..."
                      className="w-full p-2 rounded-xl border border-amber-500/40 bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setFilterText(arrivalDupAlert.existing_token_display || "");
                          setActiveTab("queue");
                          setIsVerifyingArrival(false);
                          setSelectedArrival(null);
                          setArrivalDupAlert(null);
                        }}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold cursor-pointer"
                      >
                        Open Existing in Queue
                      </button>
                      <button
                        type="button"
                        disabled={arrivalDupReason.trim().length < 3 || checkInSubmitting}
                        onClick={() => handleApproveCheckIn(true)}
                        className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-bold cursor-pointer disabled:opacity-40"
                      >
                        Approve Separate Encounter
                      </button>
                    </div>
                  </div>
                )}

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
                        Receptionist must read the patient's name and village or age aloud to confirm before approving.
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
                      setArrivalDupAlert(null);
                    }}
                    className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)] font-semibold cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => handleApproveCheckIn(false)}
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
