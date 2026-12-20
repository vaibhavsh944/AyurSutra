import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  Stethoscope,
  UserCheck,
  FileSignature,
  Printer,
  CheckCircle2,
  Search,
  Plus,
  Trash2,
  ChevronRight,
  AlertTriangle,
  RotateCcw,
  ShieldAlert,
  Lock,
  Clock,
  Sparkles,
  Save,
  History,
  FileText,
  X,
  Calendar,
  Activity,
  RefreshCw,
  Edit3,
  MessageSquare,
} from "lucide-react";
import { EmptyView } from "../ui/components/EmptyView";
import { PrintPreviewModal, PrintedDocumentState } from "../ui/components/PrintPreviewModal";
import { DoctorShuddhiSurakshaPanel } from "./DoctorShuddhiSurakshaPanel";
import { formatHospitalStatus } from "../utils/statusLabels";
import { DoctorIpdDischargePanel } from "./DoctorIpdDischargePanel";
import { useLanguage } from "../i18n/LanguageContext";

interface DoctorHomeScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  searchQuery?: string;
  userId?: string;
  userName?: string;
}

interface DoctorPatient {
  id: string;
  token: string;
  name: string;
  uhid: string;
  age: number;
  gender: string;
  chiefComplaint: string;
  waitTime: string;
  isSample: boolean;
  status: "Waiting" | "In Consultation" | "Signed";
  consultingDoctorId?: string | null;
  assignedDoctorId?: string | null;
  assignedDoctorName?: string | null;
}

interface ProcedureMasterItem {
  code: string;
  name_en: string;
  room_type_needed?: string | null;
  standard_duration_minutes?: number | null;
  rest_days_between?: number;
  is_fitness_checked?: boolean;
  is_active?: boolean;
}

interface FitnessChecklistQuestion {
  id: string;
  procedure_code: string;
  item_code: string;
  question_text_en: string;
  is_absolute_contraindication: boolean;
  display_order: number;
}

interface TherapyOrderDraft {
  id: number;
  procedure_code: string;
  procedure_name: string;
  durationMinutes: number;
  sittings: number;
  frequency: "DAILY" | "ALTERNATE_DAY" | "WEEKLY";
  start_date: string;
  end_date: string;
  preferred_start_window: string;
  medicine_or_oil_text: string;
  notes: string;
  contraindications_notes: string;
  needs_ground_floor: boolean;
  preferred_slot_time?: string;
  preferred_therapist_id?: string;
  assign_immediately?: boolean;
  checklist_responses: Record<string, boolean>;
}

interface AllergyEntryRow {
  allergen_type: string;
  allergen_code: string;
  allergen_name: string;
  reaction: string;
  severity: "MILD" | "MODERATE" | "SEVERE" | "LIFE_THREATENING";
  reaction_notes: string;
}

interface VitalsResponseItem {
  id: string;
  visit_id: string;
  systolic_bp: number;
  diastolic_bp: number;
  pulse_bpm: number;
  respiratory_rate: number | null;
  temperature_c: number | string;
  temperature_f: number | string | null;
  temperature_unit_entered: "C" | "F" | null;
  weight_kg: number | string;
  height_cm: number | string;
  bmi: number | string | null;
  spo2_percent: number;
  random_blood_sugar_mg_dl: number | null;
  alert_flags: Record<string, any>;
  recorded_by_name?: string | null;
  recorded_at?: string | null;
  supersedes_vitals_id?: string | null;
  correction_reason?: string | null;
}

interface StructuredPrescriptionLine {
  id: number;
  medicine_code: string;
  medicine_name: string;
  dose: string;
  unit: string;
  route: string;
  anupana: string;
  sevana_kala: string;
  duration_days: number;
  is_schedule_e1: boolean;
  caution_en?: string;
  caution_hi?: string;
}

interface PendingFacultyItem {
  consultation_id: string;
  visit_id: string;
  patient_uhid: string;
  patient_name: string;
  doctor_name: string;
  doctor_designation: string;
  diagnoses: string;
  submitted_at: string;
  prescriptions_count: number;
}

const DEFAULT_DIAGNOSES_FALLBACK = [
  { code: "KATISULA", name: "Katisula (Low back ache / Lumbar Spondylosis)" },
  { code: "SANDHIVATA", name: "Sandhivata (Osteoarthritis)" },
  { code: "AMAVATA", name: "Amavata (Rheumatoid arthritis)" },
  { code: "GRIDHRASI", name: "Gridhrasi (Sciatica)" },
  { code: "TAMAKA_SVASA", name: "Tamaka Svasa (Bronchial asthma)" },
];

const DEFAULT_MEDICINES_FALLBACK = [
  {
    code: "YOGARAJA_GUGGULU",
    name: "YOGARAJA GUGGULU",
    form: "VATI",
    defaultUnit: "TABLET",
    defaultDose: "2",
    defaultRoute: "ORAL",
    defaultAnupana: "Warm water",
    defaultSevanaKala: "ADHOBHUKTA",
    isScheduleE1: false,
  },
  {
    code: "TRIPHALA_GUGGULU",
    name: "TRIPHALA GUGGULU",
    form: "VATI",
    defaultUnit: "TABLET",
    defaultDose: "2",
    defaultRoute: "ORAL",
    defaultAnupana: "Warm water",
    defaultSevanaKala: "NISHA",
    isScheduleE1: false,
  },
  {
    code: "MAHANARAYANA_TAILA",
    name: "MAHANARAYANA TAILA",
    form: "TAILA",
    defaultUnit: "ML",
    defaultDose: "15",
    defaultRoute: "TOPICAL",
    defaultAnupana: "External application with warm fomentation",
    defaultSevanaKala: "ABHUKTA",
    isScheduleE1: false,
  },
  {
    code: "KSHEERABALA_TAILA",
    name: "KSHEERABALA TAILA (101)",
    form: "TAILA",
    defaultUnit: "DROPS",
    defaultDose: "10",
    defaultRoute: "ORAL",
    defaultAnupana: "Warm milk",
    defaultSevanaKala: "NISHA",
    isScheduleE1: false,
  },
  {
    code: "DASAMOOLARISHTA",
    name: "DASAMOOLARISHTA",
    form: "ARISHTA",
    defaultUnit: "ML",
    defaultDose: "20",
    defaultRoute: "ORAL",
    defaultAnupana: "Equal quantity of water after food",
    defaultSevanaKala: "ADHOBHUKTA",
    isScheduleE1: false,
  },
  {
    code: "MED-E1-TEST",
    name: "VATSANABHA YOGA",
    form: "VATI",
    defaultUnit: "TABLET",
    defaultDose: "1",
    defaultRoute: "ORAL",
    defaultAnupana: "Warm water after light meal",
    defaultSevanaKala: "ADHOBHUKTA",
    isScheduleE1: true,
    cautionEn: "Caution: To be taken under Ayurvedic medical supervision only.",
    cautionHi: "सावधानी: केवल आयुर्वेदिक चिकित्सा देखरेख में ही लें।",
  },
];

export const DoctorHomeScreen: React.FC<DoctorHomeScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  searchQuery = "",
  userId = "",
  userName = "",
}) => {
  const { lang, tr } = useLanguage();
  const [activeTab, setActiveTab] = useState<
    "my_patients" | "to_sign" | "find_patient" | "panchakarma_progress" | "shuddhi_suraksha" | "ipd_discharge"
  >(() => {
    try {
      const saved = sessionStorage.getItem("ayursutra_doctor_active_tab");
      if (
        saved === "my_patients" ||
        saved === "to_sign" ||
        saved === "find_patient" ||
        saved === "panchakarma_progress" ||
        saved === "shuddhi_suraksha" ||
        saved === "ipd_discharge"
      ) {
        return saved;
      }
    } catch {
      // Ignore storage errors
    }
    return "my_patients";
  });
  useEffect(() => {
    try {
      sessionStorage.setItem("ayursutra_doctor_active_tab", activeTab);
    } catch {
      // Ignore storage errors
    }
  }, [activeTab]);
  const draftReadyVisitIdRef = useRef<string | null>(null);
  const restoredRefreshRef = useRef<boolean>(false);
  const [filterText, setFilterText] = useState(searchQuery);

  // Live Waiting Queue loaded strictly from PostgreSQL (zero fake sample patients)
  const [patientQueue, setPatientQueue] = useState<DoctorPatient[]>([]);
  const [directoryPatients, setDirectoryPatients] = useState<any[]>([]);
  const [directoryLoading, setDirectoryLoading] = useState(false);

  // Active Consultation State
  const [activePatient, setActivePatient] = useState<DoctorPatient | null>(null);
  const [, setActiveConsultationId] = useState<string | null>(null);
  const [followUpDate, setFollowUpDate] = useState<string>("");
  const [consultationSaving, setConsultationSaving] = useState(false);
  const [callingPatientId, setCallingPatientId] = useState<string | null>(null);

  // Pre-Visit Prakriti Intake & NIMHANS BPI Classification State
  const [prakritiIntake, setPrakritiIntake] = useState<any>(null);
  const [prakritiLoading, setPrakritiLoading] = useState(false);
  const [prakritiEvaluating, setPrakritiEvaluating] = useState(false);
  const [prakritiEvalResult, setPrakritiEvalResult] = useState<any>(null);
  const [showIntakeAnswers, setShowIntakeAnswers] = useState(false);
  const [doctorPrimaryDosha, setDoctorPrimaryDosha] = useState<string>("VATA");
  const [doctorSecondaryDosha, setDoctorSecondaryDosha] = useState<string>("");

  // Vitals State (Phase 1 2.1: Numeric Split Vitals + Respiratory Rate + Real C/F + History)
  const [systolicBp, setSystolicBp] = useState<string>("");
  const [diastolicBp, setDiastolicBp] = useState<string>("");
  const [pulseBpm, setPulseBpm] = useState<string>("");
  const [respRate, setRespRate] = useState<string>("");
  const [weightKg, setWeightKg] = useState<string>("");
  const [heightCm, setHeightCm] = useState<string>("");
  const [tempVal, setTempVal] = useState<string>("");
  const [tempUnit, setTempUnit] = useState<"C" | "F">("C");
  const [spo2Percent, setSpo2Percent] = useState<string>("");
  const [rbsMgDl, setRbsMgDl] = useState<string>("");
  const [savedVisitVitals, setSavedVisitVitals] = useState<VitalsResponseItem | null>(null);
  const [vitalsHistory, setVitalsHistory] = useState<VitalsResponseItem[]>([]);
  const [showVitalsHistory, setShowVitalsHistory] = useState(false);
  const [vitalsCorrectionReason, setVitalsCorrectionReason] = useState("");
  const [vitalsSaving, setVitalsSaving] = useState(false);

  // Ayurvedic Metabolic Status
  const [agni, setAgni] = useState<string>("Samagni");
  const [koshtha, setKoshtha] = useState<string>("Madhyama");
  const [ama, setAma] = useState<string>("Nirama");

  // Allergy Status State (Phase 1 2.2: No hardcoded Sesame default! Explicit 4-state + structured entries)
  const [allergyStatus, setAllergyStatus] = useState<
    "NOT_ASSESSED" | "NO_KNOWN_ALLERGIES" | "RECORDED_LIST" | "UNKNOWN"
  >("NOT_ASSESSED");
  const [allergiesList, setAllergiesList] = useState<AllergyEntryRow[]>([]);
  const [allergyStatusNotes, setAllergyStatusNotes] = useState<string>("");
  const [allergyRecordedMeta, setAllergyRecordedMeta] = useState<{
    recordedBy?: string | null;
    recordedAt?: string | null;
  } | null>(null);
  const [allergyAuditHistory, setAllergyAuditHistory] = useState<any[]>([]);
  const [showAllergyHistory, setShowAllergyHistory] = useState(false);
  const [allergySaving, setAllergySaving] = useState(false);
  const allergySectionRef = useRef<HTMLDivElement | null>(null);

  // Pregnancy Status State (females 12-55)
  const [pregnancyStatus, setPregnancyStatus] = useState<
    "NOT_PREGNANT" | "PREGNANT" | "LACTATING" | "UNKNOWN"
  >("UNKNOWN");

  // Ayurvedic Examination Notes (blank defaults — never copied forward from another patient/visit)
  const [darshanaNotes, setDarshanaNotes] = useState<string>("");
  const [sparshanaNotes, setSparshanaNotes] = useState<string>("");
  const [prashnaNotes, setPrashnaNotes] = useState<string>("");
  const [nadiExam, setNadiExam] = useState<string>("vata");
  const [jihvaExam, setJihvaExam] = useState<string>("niraama");

  // Real Clinical History (Phase 1 2.3: replaces hardcoded "14 days ago")
  const [patientHistory, setPatientHistory] = useState<any>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [selectedHistoryVisit, setSelectedHistoryVisit] = useState<any>(null);

  // Directory Patient History Viewer
  const [directoryHistoryPatient, setDirectoryHistoryPatient] = useState<any>(null);
  const [directoryHistoryData, setDirectoryHistoryData] = useState<any>(null);
  const [directoryHistoryLoading, setDirectoryHistoryLoading] = useState(false);

  // Diagnoses State (empty until physician selects)
  const [primaryDiagnosis, setPrimaryDiagnosis] = useState<string>("");
  const [secondaryDiagnoses, setSecondaryDiagnoses] = useState<string[]>([]);

  // Panchakarma Therapy Regimen (starts empty for clean slate)
  const [therapyOrders, setTherapyOrders] = useState<TherapyOrderDraft[]>([]);
  const [proceduresMaster, setProceduresMaster] = useState<ProcedureMasterItem[]>([]);
  const [checklistByProcedure, setChecklistByProcedure] = useState<Record<string, FitnessChecklistQuestion[]>>({});
  const [pkAvailByOrder, setPkAvailByOrder] = useState<Record<number, any>>({});
  const [pkAvailLoadingId, setPkAvailLoadingId] = useState<number | null>(null);
  const [editingPatPrefOrderId, setEditingPatPrefOrderId] = useState<number | null>(null);
  const [patPrefDays, setPatPrefDays] = useState<string[]>(["MON", "TUE", "WED", "THU", "FRI", "SAT"]);
  const [patPrefStart, setPatPrefStart] = useState<string>("08:00");
  const [patPrefEnd, setPatPrefEnd] = useState<string>("12:00");
  const [patPrefSaving, setPatPrefSaving] = useState<boolean>(false);

  const handleSavePatientPref = async (order: TherapyOrderDraft) => {
    if (!activePatient?.uhid) return;
    if (patPrefDays.length === 0) {
      notify("Select at least one available day for the patient.");
      return;
    }
    if (patPrefStart >= patPrefEnd) {
      notify("Preferred start time must be earlier than end time.");
      return;
    }
    setPatPrefSaving(true);
    try {
      const res = await fetch(`${apiBase}/scheduling/patients/${encodeURIComponent(activePatient.uhid)}/availability`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          available_days: patPrefDays,
          preferred_start_time: patPrefStart,
          preferred_end_time: patPrefEnd,
          blocked_dates: [],
          notes: "Updated during doctor consultation per patient request.",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        notify(err.detail || "Unable to update patient availability.");
        return;
      }
      setEditingPatPrefOrderId(null);
      notify("Patient availability updated — synced with Patient Portal & Supervisor!");
      await loadOrderAvailability(order.id, order.procedure_code, order.start_date, order.durationMinutes);
    } catch {
      notify("Network error while updating patient availability.");
    } finally {
      setPatPrefSaving(false);
    }
  };

  const loadOrderAvailability = async (
    orderId: number,
    procedureCode: string,
    targetDate: string,
    durationMins?: number
  ) => {
    setPkAvailLoadingId(orderId);
    try {
      const qs = new URLSearchParams({
        procedure_code: procedureCode,
        target_date: targetDate || new Date().toISOString().slice(0, 10),
      });
      if (durationMins && durationMins > 0) qs.set("duration_minutes", String(durationMins));
      if (activePatient?.uhid) qs.set("patient_uhid", activePatient.uhid);
      const res = await fetch(`${apiBase}/clinical/panchakarma/availability?${qs.toString()}`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setPkAvailByOrder((p) => ({ ...p, [orderId]: data }));
        // Auto-sync Preferred Window & Start Date with patient's saved availability (single source of truth)
        if (data?.patient_availability?.preferred_start_time) {
          const pStart: string = data.patient_availability.preferred_start_time;
          const pEnd: string = data.patient_availability.preferred_end_time || "18:00";
          const derivedWindow = pStart >= "12:00" ? "AFTERNOON" : pEnd <= "13:00" ? "MORNING" : "ANY";
          setTherapyOrders((prev) =>
            prev.map((it) =>
              it.id === orderId
                ? {
                    ...it,
                    preferred_start_window: derivedWindow,
                  }
                : it
            )
          );
        }
      }
    } catch {
      // Ignore transient network errors
    } finally {
      setPkAvailLoadingId(null);
    }
  };

  // Doctor Panchakarma Progress Dashboard
  const [panchakarmaCourses, setPanchakarmaCourses] = useState<any[]>([]);
  const [panchakarmaLoading, setPanchakarmaLoading] = useState(false);
  const [pkFilterMode, setPkFilterMode] = useState<"ALL" | "MINE" | "ALERTS">("ALL");
  const [expandedCourseId, setExpandedCourseId] = useState<string | null>(null);
  const [editingCourseId, setEditingCourseId] = useState<string | null>(null);
  const [editCourseSittings, setEditCourseSittings] = useState<number>(7);
  const [editCourseFreq, setEditCourseFreq] = useState<string>("DAILY");
  const [editCourseNotes, setEditCourseNotes] = useState<string>("");

  // Structured Prescriptions (starts empty for clean slate)
  const [prescriptions, setPrescriptions] = useState<StructuredPrescriptionLine[]>([]);

  // Print Preview Modal State
  const [printedDoc, setPrintedDoc] = useState<PrintedDocumentState | null>(null);

  // Pending Faculty Co-Sign List (loaded from PostgreSQL)
  const [pendingFacultyItems, setPendingFacultyItems] = useState<PendingFacultyItem[]>([]);

  // Signed Consultations Archive (loaded from PostgreSQL)
  const [signedConsultations, setSignedConsultations] = useState<any[]>([]);

  // Notification Toast
  const [toastMessage, setToastMessage] = useState<{ text: string; type: "success" | "error" | "warning" } | null>(null);
  const notify = (text: string, type: "success" | "error" | "warning" = "success") => {
    setToastMessage({ text, type });
    setTimeout(() => setToastMessage(null), 4000);
  };

  // Fetch Waiting Queue from API on mount and poll for newly checked-in patients
  const fetchQueue = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/clinical/queue`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data)) {
          const mapped: DoctorPatient[] = data.map((item: any) => ({
            id: item.visit_id,
            token: `${item.token_series === "MAIN" ? "T" : (item.token_series || "T")}-${String(item.token_number).padStart(2, "0")}`,
            name: item.patient_name,
            uhid: item.patient_uhid,
            age: item.patient_age || 40,
            gender: item.patient_gender || "Female",
            chiefComplaint: item.visit_type || "Routine Consultation",
            waitTime: `${item.minutes_waiting || 0} mins`,
            isSample: false,
            status: item.status === "IN_CONSULTATION" ? "In Consultation" : "Waiting",
            consultingDoctorId: item.consulting_doctor_id || null,
            assignedDoctorId: item.assigned_doctor_id || null,
            assignedDoctorName: item.assigned_doctor_name || null,
          }));
          setPatientQueue(mapped);
        }
      }
    } catch {
      // Retain queue when offline
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    fetchQueue();
    const interval = setInterval(() => {
      if (typeof document !== "undefined" && document.hidden) return;
      fetchQueue();
    }, 15000);
    return () => clearInterval(interval);
  }, [fetchQueue]);

  // Fetch Pending Faculty Co-Sign Notes & Signed Archive from PostgreSQL
  const fetchArchiveAndPending = useCallback(async () => {
    try {
      const [coRes, arcRes] = await Promise.all([
        fetch(`${apiBase}/clinical/consultations/to-sign`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
        fetch(`${apiBase}/clinical/consultations/signed-archive`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        }),
      ]);
      if (coRes.ok) {
        const data = await coRes.json();
        if (Array.isArray(data)) {
          const mapped: PendingFacultyItem[] = data.map((item: any) => ({
            consultation_id: item.consultation_id,
            visit_id: item.visit_id,
            patient_uhid: item.patient_uhid,
            patient_name: item.patient_name || "Outpatient",
            doctor_name: item.doctor_name || "PG Scholar",
            doctor_designation: "PG Resident",
            diagnoses: (item.diagnoses || []).join(", ") || "General Evaluation",
            submitted_at: item.created_at
              ? new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
              : "Today",
            prescriptions_count: item.prescriptions_count ?? 0,
          }));
          setPendingFacultyItems(mapped);
        }
      }
      if (arcRes.ok) {
        const arc = await arcRes.json();
        if (Array.isArray(arc)) {
          setSignedConsultations(
            arc.map((sc: any) => ({
              ...sc,
              signedAt: sc.signedAt
                ? new Date(sc.signedAt).toLocaleString([], {
                    day: "2-digit",
                    month: "short",
                    hour: "2-digit",
                    minute: "2-digit",
                  })
                : "Signed",
              isSample: false,
            }))
          );
        }
      }
    } catch {
      // Ignore offline errors
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    fetchArchiveAndPending();
  }, [fetchArchiveAndPending, activeTab]);

  // Load Procedure Master catalog from PostgreSQL
  const loadProcedureChecklist = useCallback(
    async (procedureCode: string) => {
      if (!procedureCode) return;
      if (checklistByProcedure[procedureCode]) return;
      try {
        const res = await fetch(
          `${apiBase}/clinical/reference/procedures/${encodeURIComponent(procedureCode)}/checklist`,
          { headers: { ...deviceHeaders }, credentials: "include" }
        );
        if (res.ok) {
          const items = await res.json();
          if (Array.isArray(items)) {
            setChecklistByProcedure((prev) => ({ ...prev, [procedureCode]: items }));
          }
        }
      } catch {
        // Ignore network errors
      }
    },
    [apiBase, deviceHeaders, checklistByProcedure]
  );

  const [diagnosesMaster, setDiagnosesMaster] = useState(DEFAULT_DIAGNOSES_FALLBACK);
  const [medicinesMaster, setMedicinesMaster] = useState(DEFAULT_MEDICINES_FALLBACK);

  useEffect(() => {
    fetch(`${apiBase}/clinical/reference/procedures`, {
      headers: { ...deviceHeaders },
      credentials: "include",
    })
      .then(async (res) => {
        if (!res.ok) return;
        const rows = await res.json();
        if (Array.isArray(rows)) setProceduresMaster(rows);
      })
      .catch(() => {});

    fetch(`${apiBase}/clinical/reference/diagnoses`, {
      headers: { ...deviceHeaders },
      credentials: "include",
    })
      .then(async (res) => {
        if (!res.ok) return;
        const rows = await res.json();
        if (Array.isArray(rows) && rows.length > 0) {
          setDiagnosesMaster(rows.map((d: any) => ({ code: d.code, name: d.name_en || d.code })));
        }
      })
      .catch(() => {});

    fetch(`${apiBase}/clinical/reference/medicines`, {
      headers: { ...deviceHeaders },
      credentials: "include",
    })
      .then(async (res) => {
        if (!res.ok) return;
        const rows = await res.json();
        if (Array.isArray(rows) && rows.length > 0) {
          setMedicinesMaster(
            rows.map((m: any) => ({
              code: m.code,
              name: m.name || m.code,
              form: m.dosage_form || "VATI",
              defaultUnit: m.dosage_form === "ARISHTA" || m.dosage_form === "TAILA" ? "ML" : "TABLET",
              defaultDose: m.standard_dose || "2",
              defaultRoute: m.dosage_form === "TAILA" ? "TOPICAL" : "ORAL",
              defaultAnupana: m.default_anupana || "Warm water",
              defaultSevanaKala: m.default_timing || "ADHOBHUKTA",
              isScheduleE1: Boolean(m.is_schedule_e1),
              cautionEn: m.schedule_e1_caution_en || undefined,
              cautionHi: m.schedule_e1_caution_hi || undefined,
            }))
          );
        }
      })
      .catch(() => {});
  }, [apiBase, deviceHeaders]);

  const fetchPanchakarmaCourses = useCallback(async () => {
    setPanchakarmaLoading(true);
    try {
      const mineFlag = pkFilterMode === "MINE" ? "true" : "false";
      const res = await fetch(`${apiBase}/clinical/panchakarma/courses?mine_only=${mineFlag}`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const rows = await res.json();
        if (Array.isArray(rows)) setPanchakarmaCourses(rows);
      }
    } catch {
      // Ignore offline errors
    } finally {
      setPanchakarmaLoading(false);
    }
  }, [apiBase, deviceHeaders, pkFilterMode]);

  useEffect(() => {
    fetchPanchakarmaCourses();
  }, [fetchPanchakarmaCourses, activeTab]);

  const handleDoctorUpdateCourse = async (
    courseId: string,
    payload: { total_sittings?: number; frequency?: string; supervisor_notes?: string; cancel?: boolean }
  ) => {
    try {
      const res = await fetch(`${apiBase}/clinical/panchakarma/courses/${courseId}/doctor-update`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Update failed" }));
        notify(err.detail || "Unable to update therapy course.", "error");
        return;
      }
      setEditingCourseId(null);
      await fetchPanchakarmaCourses();
      notify(payload.cancel ? "Panchakarma course cancelled." : "Panchakarma course order updated and sent to Supervisor.", "success");
    } catch (e: any) {
      notify(e?.message || "Network error updating therapy course.", "error");
    }
  };

  // Live directory lookup for Find Patient Directory tab
  useEffect(() => {
    if (activeTab !== "find_patient") return;
    const q = filterText.trim().length >= 2 ? filterText.trim() : "AS";
    let cancelled = false;
    setDirectoryLoading(true);
    fetch(`${apiBase}/patients/search?q=${encodeURIComponent(q)}&limit=20`, {
      headers: { ...deviceHeaders },
      credentials: "include",
    })
      .then(async (res) => {
        if (!res.ok || cancelled) return;
        const rows = await res.json();
        if (Array.isArray(rows) && !cancelled) {
          setDirectoryPatients(rows);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setDirectoryLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [apiBase, activeTab, filterText]);

  // Auto-calculated BMI
  const numWeight = parseFloat(weightKg);
  const numHeight = parseFloat(heightCm);
  const computedBmi = numWeight > 0 && numHeight > 0
    ? (numWeight / Math.pow(numHeight / 100, 2)).toFixed(1)
    : "";

  // Normalised temperature in °C
  const rawTemp = parseFloat(tempVal);
  const tempCelsius = !isNaN(rawTemp)
    ? tempUnit === "F"
      ? ((rawTemp - 32) * 5 / 9).toFixed(2)
      : rawTemp.toFixed(2)
    : "";

  const handleToggleTempUnit = () => {
    const nextUnit = tempUnit === "C" ? "F" : "C";
    if (tempVal.trim() !== "" && !isNaN(rawTemp)) {
      const converted =
        nextUnit === "F"
          ? ((rawTemp * 9) / 5 + 32).toFixed(2)
          : (((rawTemp - 32) * 5) / 9).toFixed(2);
      setTempVal(converted);
    }
    setTempUnit(nextUnit);
  };

  // Vitals Amber / Red Alerts (Phase 1 2.1)
  const numSystolic = parseInt(systolicBp, 10);
  const numDiastolic = parseInt(diastolicBp, 10);
  const numPulse = parseInt(pulseBpm, 10);
  const numResp = parseInt(respRate, 10);
  const numSpo2 = parseInt(spo2Percent, 10);
  const numRbs = parseInt(rbsMgDl, 10);
  const numTempC = tempCelsius ? parseFloat(tempCelsius) : NaN;

  const bpLogicError = !isNaN(numSystolic) && !isNaN(numDiastolic) && numDiastolic >= numSystolic;
  const respError = !isNaN(numResp) && (numResp < 6 || numResp > 60);
  const bpAlert = !isNaN(numSystolic) && !isNaN(numDiastolic) && (numSystolic > 140 || numDiastolic > 90 || numSystolic < 90 || numDiastolic < 60);
  const pulseAlert = !isNaN(numPulse) && (numPulse < 50 || numPulse > 100);
  const respAlert = !isNaN(numResp) && !respError && (numResp < 12 || numResp > 22);
  const tempAlert = !isNaN(numTempC) && (numTempC > 38.0 || numTempC < 35.5);
  const spo2Alert = !isNaN(numSpo2) && numSpo2 < 95;
  const rbsAlert = !isNaN(numRbs) && (numRbs > 200 || numRbs < 70);

  const hasAnyVitalsInput = [
    systolicBp,
    diastolicBp,
    pulseBpm,
    respRate,
    weightKg,
    heightCm,
    tempVal,
    spo2Percent,
    rbsMgDl,
  ].some((v) => v.trim() !== "");

  // Check if patient is female in reproductive age band
  const isFemaleReproductiveAge =
    activePatient?.gender?.toUpperCase() === "FEMALE" &&
    activePatient.age >= 12 &&
    activePatient.age <= 55;

  // Fetch pre-visit 21-Q NIMHANS Prakriti intake whenever activePatient changes
  useEffect(() => {
    if (!activePatient) {
      setPrakritiIntake(null);
      setPrakritiEvalResult(null);
      setShowIntakeAnswers(false);
      return;
    }
    let cancelled = false;
    setPrakritiLoading(true);
    setPrakritiEvalResult(null);
    fetch(`${apiBase}/consultations/${activePatient.id}/prakriti-intake`, {
      headers: { ...deviceHeaders },
      credentials: "include",
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data) {
          setPrakritiIntake(data);
          if (data.latest_assessment?.verified_dosha_primary) {
            setDoctorPrimaryDosha(data.latest_assessment.verified_dosha_primary);
          }
          if (data.latest_assessment?.verified_dosha_secondary) {
            setDoctorSecondaryDosha(data.latest_assessment.verified_dosha_secondary);
          }
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setPrakritiLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activePatient?.id]);

  const handleEvaluatePrakriti = async () => {
    if (!activePatient) return;
    setPrakritiEvaluating(true);
    try {
      const answers = prakritiIntake?.answers || {};
      const res = await fetch(`${apiBase}/consultations/${activePatient.id}/prakriti/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          answers,
          who_answered: prakritiIntake?.who_answered || "PATIENT",
          acute_illness: Boolean(prakritiIntake?.acute_illness),
          language: prakritiIntake?.language || "en",
          doctor_preliminary_dosha: doctorPrimaryDosha,
          doctor_secondary_dosha: doctorSecondaryDosha || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(data?.detail || "Failed to evaluate Prakriti.", "error");
        return;
      }
      setPrakritiEvalResult(data);
      if (data.status === "APPROVED") {
        notify(`Prakriti classified: ${data.patient_type} (Advisory · AI)`);
      } else {
        notify(data.message || `Prakriti recorded (${data.status}).`);
      }
    } catch {
      notify("Network error while evaluating Prakriti.", "error");
    } finally {
      setPrakritiEvaluating(false);
    }
  };

  const nextPatient = patientQueue.find((p) => p.status === "Waiting");
  const resumeablePatient = patientQueue.find(
    (p) =>
      p.status === "In Consultation" &&
      (!userId || !p.consultingDoctorId || p.consultingDoctorId === userId)
  );

  const resetConsultationFields = () => {
    setActiveConsultationId(null);
    setSystolicBp("");
    setDiastolicBp("");
    setPulseBpm("");
    setRespRate("");
    setWeightKg("");
    setHeightCm("");
    setTempVal("");
    setTempUnit("C");
    setSpo2Percent("");
    setRbsMgDl("");
    setSavedVisitVitals(null);
    setVitalsHistory([]);
    setVitalsCorrectionReason("");
    setAgni("Samagni");
    setKoshtha("Madhyama");
    setAma("Nirama");
    setAllergyStatus("NOT_ASSESSED");
    setAllergiesList([]);
    setAllergyStatusNotes("");
    setAllergyRecordedMeta(null);
    setAllergyAuditHistory([]);
    setPregnancyStatus("UNKNOWN");
    setDarshanaNotes("");
    setSparshanaNotes("");
    setPrashnaNotes("");
    setNadiExam("vata");
    setJihvaExam("niraama");
    setPrimaryDiagnosis("");
    setSecondaryDiagnoses([]);
    setTherapyOrders([]);
    setPrescriptions([]);
    setPatientHistory(null);
    setSelectedHistoryVisit(null);
  };

  const applySavedVitals = (latest: VitalsResponseItem) => {
    setSavedVisitVitals(latest);
    setSystolicBp(latest.systolic_bp != null ? String(latest.systolic_bp) : "");
    setDiastolicBp(latest.diastolic_bp != null ? String(latest.diastolic_bp) : "");
    setPulseBpm(latest.pulse_bpm != null ? String(latest.pulse_bpm) : "");
    setRespRate(latest.respiratory_rate != null ? String(latest.respiratory_rate) : "");
    setWeightKg(latest.weight_kg != null ? String(latest.weight_kg) : "");
    setHeightCm(latest.height_cm != null ? String(latest.height_cm) : "");
    const unit = latest.temperature_unit_entered === "F" ? "F" : "C";
    setTempUnit(unit);
    if (unit === "F" && latest.temperature_f != null) {
      setTempVal(String(latest.temperature_f));
    } else if (latest.temperature_c != null) {
      setTempVal(String(latest.temperature_c));
    } else {
      setTempVal("");
    }
    setSpo2Percent(latest.spo2_percent != null ? String(latest.spo2_percent) : "");
    setRbsMgDl(latest.random_blood_sugar_mg_dl != null ? String(latest.random_blood_sugar_mg_dl) : "");
    setVitalsCorrectionReason("");
  };

  const loadPatientConsultationWorkspace = async (patient: DoctorPatient) => {
    draftReadyVisitIdRef.current = null;
    resetConsultationFields();
    setActivePatient(patient);
    try {
      sessionStorage.setItem("ayursutra_doctor_active_visit_id", patient.id);
    } catch {
      // Ignore storage errors
    }
    setHistoryLoading(true);
    try {
      const [consultRes, visitVitalsRes, patientVitalsRes, allergyRes, historyRes] =
        await Promise.all([
          fetch(`${apiBase}/clinical/visits/${encodeURIComponent(patient.id)}/consultation`, {
            headers: { ...deviceHeaders },
            credentials: "include",
          }),
          fetch(`${apiBase}/clinical/visits/${encodeURIComponent(patient.id)}/vitals`, {
            headers: { ...deviceHeaders },
            credentials: "include",
          }),
          fetch(`${apiBase}/clinical/patients/${encodeURIComponent(patient.uhid)}/vitals`, {
            headers: { ...deviceHeaders },
            credentials: "include",
          }),
          fetch(`${apiBase}/clinical/patients/${encodeURIComponent(patient.uhid)}/allergies`, {
            headers: { ...deviceHeaders },
            credentials: "include",
          }),
          fetch(
            `${apiBase}/clinical/patients/${encodeURIComponent(patient.uhid)}/history?exclude_visit_id=${encodeURIComponent(patient.id)}`,
            { headers: { ...deviceHeaders }, credentials: "include" }
          ),
        ]);

      if (consultRes.ok) {
        const c = await consultRes.json();
        setActiveConsultationId(c.consultation_id || null);
        if (c.examination_notes) {
          const lines = String(c.examination_notes).split("\n");
          for (const line of lines) {
            if (line.startsWith("Darshana:")) setDarshanaNotes(line.replace("Darshana:", "").trim());
            else if (line.startsWith("Sparshana:")) setSparshanaNotes(line.replace("Sparshana:", "").trim());
            else if (line.startsWith("Prashna:")) setPrashnaNotes(line.replace("Prashna:", "").trim());
            else if (line.startsWith("Nadi:")) {
              const parts = line.split("|");
              const nVal = parts[0]?.replace("Nadi:", "").trim();
              const jVal = parts[1]?.replace("Jihva:", "").trim();
              if (nVal) setNadiExam(nVal);
              if (jVal) setJihvaExam(jVal);
            }
          }
        }
        if (c.follow_up_date) {
          setFollowUpDate(String(c.follow_up_date).slice(0, 10));
        } else {
          setFollowUpDate("");
        }
        if (c.advice_notes) {
          const parts = String(c.advice_notes).split("|");
          for (const p of parts) {
            if (p.trim().startsWith("Agni:")) setAgni(p.trim().replace("Agni:", "").trim());
            else if (p.trim().startsWith("Koshtha:")) setKoshtha(p.trim().replace("Koshtha:", "").trim());
            else if (p.trim().startsWith("Ama:")) setAma(p.trim().replace("Ama:", "").trim());
          }
        }
        if (Array.isArray(c.diagnoses) && c.diagnoses.length > 0) {
          const prim = c.diagnoses.find((d: any) => d.is_primary) || c.diagnoses[0];
          const primCode = prim?.diagnosis_code || prim?.code;
          if (primCode) setPrimaryDiagnosis(primCode);
          setSecondaryDiagnoses(
            c.diagnoses
              .filter((d: any) => !d.is_primary && (d.diagnosis_code || d.code) !== primCode)
              .map((d: any) => d.diagnosis_code || d.code)
              .filter(Boolean)
          );
        }
        if (Array.isArray(c.prescriptions) && c.prescriptions.length > 0) {
          setPrescriptions(
            c.prescriptions.map((rx: any, idx: number) => {
              const master = medicinesMaster.find((m) => m.code === rx.medicine_code);
              return {
                id: Date.now() + idx,
                medicine_code: rx.medicine_code,
                medicine_name: master?.name || rx.medicine_code,
                dose: rx.dose,
                unit: rx.unit,
                route: rx.route || "ORAL",
                anupana: rx.anupana || master?.defaultAnupana || "Warm water",
                sevana_kala: rx.sevana_kala || rx.timing || "ADHOBHUKTA",
                duration_days: rx.duration_days || 7,
                is_schedule_e1: Boolean(master?.isScheduleE1),
                caution_en: master?.cautionEn,
                caution_hi: master?.cautionHi,
              };
            })
          );
        }
        if (Array.isArray(c.plans) && c.plans.length > 0) {
          setTherapyOrders(
            c.plans.map((pl: any, idx: number) => {
              const matchedProc = proceduresMaster.find((p) => p.code === pl.procedure_code);
              if (pl.procedure_code) void loadProcedureChecklist(pl.procedure_code);
              return {
                id: Date.now() + idx + 100,
                procedure_code: pl.procedure_code,
                procedure_name: matchedProc?.name_en || pl.procedure_name || pl.procedure_code,
                durationMinutes: matchedProc?.standard_duration_minutes || 45,
                sittings: pl.number_of_sittings || pl.sittings || 7,
                frequency: (pl.frequency as "DAILY" | "ALTERNATE_DAY" | "WEEKLY") || "DAILY",
                start_date: pl.start_date || "",
                end_date: pl.end_date || "",
                preferred_start_window: pl.preferred_start_window || "MORNING",
                medicine_or_oil_text: pl.medicine_or_oil_text || "",
                notes: pl.special_instructions || pl.notes || "",
                contraindications_notes: pl.contraindications_notes || "",
                needs_ground_floor: Boolean(pl.needs_ground_floor),
                checklist_responses: {},
              };
            })
          );
        }
      }

      if (visitVitalsRes.ok) {
        const vv = await visitVitalsRes.json();
        if (Array.isArray(vv) && vv.length > 0) {
          applySavedVitals(vv[0]);
        }
      }
      if (patientVitalsRes.ok) {
        const pv = await patientVitalsRes.json();
        if (Array.isArray(pv)) setVitalsHistory(pv);
      }

      if (allergyRes.ok) {
        const al = await allergyRes.json();
        const rawStatus = al.status || "NOT_ASSESSED";
        const mappedStatus =
          rawStatus === "NO_KNOWN"
            ? "NO_KNOWN_ALLERGIES"
            : rawStatus === "ALLERGIC"
              ? "RECORDED_LIST"
              : rawStatus;
        setAllergyStatus(mappedStatus as any);
        setAllergyStatusNotes(al.notes || "");
        setAllergyRecordedMeta({
          recordedBy: al.recorded_by_name || al.recorded_by || null,
          recordedAt: al.recorded_at || null,
        });
        setAllergyAuditHistory(Array.isArray(al.audit_history) ? al.audit_history : []);
        if (Array.isArray(al.allergies) && al.allergies.length > 0) {
          setAllergiesList(
            al.allergies.map((item: any) => ({
              allergen_type: item.type || "SUBSTANCE",
              allergen_code: item.code || "RECORDED",
              allergen_name: item.name || "",
              reaction: item.reaction || "",
              severity: (item.severity || "MODERATE") as any,
              reaction_notes: item.notes || "",
            }))
          );
        } else {
          setAllergiesList([]);
        }
      }

      if (historyRes.ok) {
        const hist = await historyRes.json();
        setPatientHistory(hist);
      }

      // Restore unsaved local consultation draft for this visit (survives browser refresh)
      try {
        const rawDraft = localStorage.getItem(`ayursutra_consult_draft:${patient.id}`);
        if (rawDraft) {
          const d = JSON.parse(rawDraft);
          if (d && typeof d === "object") {
            if (typeof d.followUpDate === "string") setFollowUpDate(d.followUpDate);
            if (typeof d.doctorPrimaryDosha === "string") setDoctorPrimaryDosha(d.doctorPrimaryDosha);
            if (typeof d.doctorSecondaryDosha === "string") setDoctorSecondaryDosha(d.doctorSecondaryDosha);
            if (d.prakritiEvalResult !== undefined) setPrakritiEvalResult(d.prakritiEvalResult);
            if (typeof d.systolicBp === "string") setSystolicBp(d.systolicBp);
            if (typeof d.diastolicBp === "string") setDiastolicBp(d.diastolicBp);
            if (typeof d.pulseBpm === "string") setPulseBpm(d.pulseBpm);
            if (typeof d.respRate === "string") setRespRate(d.respRate);
            if (typeof d.weightKg === "string") setWeightKg(d.weightKg);
            if (typeof d.heightCm === "string") setHeightCm(d.heightCm);
            if (typeof d.tempVal === "string") setTempVal(d.tempVal);
            if (d.tempUnit === "C" || d.tempUnit === "F") setTempUnit(d.tempUnit);
            if (typeof d.spo2Percent === "string") setSpo2Percent(d.spo2Percent);
            if (typeof d.rbsMgDl === "string") setRbsMgDl(d.rbsMgDl);
            if (typeof d.agni === "string") setAgni(d.agni);
            if (typeof d.koshtha === "string") setKoshtha(d.koshtha);
            if (typeof d.ama === "string") setAma(d.ama);
            if (typeof d.allergyStatus === "string") setAllergyStatus(d.allergyStatus as any);
            if (Array.isArray(d.allergiesList)) setAllergiesList(d.allergiesList);
            if (typeof d.allergyStatusNotes === "string") setAllergyStatusNotes(d.allergyStatusNotes);
            if (typeof d.pregnancyStatus === "string") setPregnancyStatus(d.pregnancyStatus as any);
            if (typeof d.darshanaNotes === "string") setDarshanaNotes(d.darshanaNotes);
            if (typeof d.sparshanaNotes === "string") setSparshanaNotes(d.sparshanaNotes);
            if (typeof d.prashnaNotes === "string") setPrashnaNotes(d.prashnaNotes);
            if (typeof d.nadiExam === "string") setNadiExam(d.nadiExam);
            if (typeof d.jihvaExam === "string") setJihvaExam(d.jihvaExam);
            if (typeof d.primaryDiagnosis === "string") setPrimaryDiagnosis(d.primaryDiagnosis);
            if (Array.isArray(d.secondaryDiagnoses)) setSecondaryDiagnoses(d.secondaryDiagnoses);
            if (Array.isArray(d.therapyOrders)) setTherapyOrders(d.therapyOrders);
          }
        }
      } catch {
        // Ignore corrupt draft storage
      }
    } catch {
      notify("Loaded workspace with partial clinical data (check connection).", "warning");
    } finally {
      draftReadyVisitIdRef.current = patient.id;
      setHistoryLoading(false);
    }
  };

  // Automatically restore active consultation patient across browser refresh
  useEffect(() => {
    if (restoredRefreshRef.current || activePatient || patientQueue.length === 0) return;
    try {
      const savedVisitId = sessionStorage.getItem("ayursutra_doctor_active_visit_id");
      if (!savedVisitId) {
        restoredRefreshRef.current = true;
        return;
      }
      const match = patientQueue.find((p) => p.id === savedVisitId);
      if (match) {
        restoredRefreshRef.current = true;
        void loadPatientConsultationWorkspace(match);
      }
    } catch {
      restoredRefreshRef.current = true;
    }
  }, [patientQueue, activePatient]);

  // Auto-save active consultation edits locally so a refresh never loses work
  useEffect(() => {
    if (!activePatient || draftReadyVisitIdRef.current !== activePatient.id) return;
    try {
      localStorage.setItem(
        `ayursutra_consult_draft:${activePatient.id}`,
        JSON.stringify({
          followUpDate,
          doctorPrimaryDosha,
          doctorSecondaryDosha,
          prakritiEvalResult,
          systolicBp,
          diastolicBp,
          pulseBpm,
          respRate,
          weightKg,
          heightCm,
          tempVal,
          tempUnit,
          spo2Percent,
          rbsMgDl,
          agni,
          koshtha,
          ama,
          allergyStatus,
          allergiesList,
          allergyStatusNotes,
          pregnancyStatus,
          darshanaNotes,
          sparshanaNotes,
          prashnaNotes,
          nadiExam,
          jihvaExam,
          primaryDiagnosis,
          secondaryDiagnoses,
          therapyOrders,
        })
      );
    } catch {
      // Ignore quota errors
    }
  }, [
    activePatient,
    followUpDate,
    doctorPrimaryDosha,
    doctorSecondaryDosha,
    prakritiEvalResult,
    systolicBp,
    diastolicBp,
    pulseBpm,
    respRate,
    weightKg,
    heightCm,
    tempVal,
    tempUnit,
    spo2Percent,
    rbsMgDl,
    agni,
    koshtha,
    ama,
    allergyStatus,
    allergiesList,
    allergyStatusNotes,
    pregnancyStatus,
    darshanaNotes,
    sparshanaNotes,
    prashnaNotes,
    nadiExam,
    jihvaExam,
    primaryDiagnosis,
    secondaryDiagnoses,
    therapyOrders,
  ]);

  // Save Vitals cleanly to PostgreSQL (with correction tracking if superseding existing vitals)
  const saveVitalsToBackend = async (visitId: string, showToast = true): Promise<boolean> => {
    if (bpLogicError) {
      notify("Clinical Safety Error: Systolic BP must be strictly greater than Diastolic BP.", "error");
      return false;
    }
    if (respError) {
      notify("Respiratory rate must be between 6 and 60 breaths/min.", "error");
      return false;
    }
    if (!hasAnyVitalsInput) {
      if (showToast) notify("Enter vital signs before saving.", "warning");
      return true;
    }
    const missingCore: string[] = [];
    if (!systolicBp.trim()) missingCore.push("Systolic BP");
    if (!diastolicBp.trim()) missingCore.push("Diastolic BP");
    if (!pulseBpm.trim()) missingCore.push("Pulse");
    if (!weightKg.trim()) missingCore.push("Weight");
    if (!heightCm.trim()) missingCore.push("Height");
    if (!tempVal.trim()) missingCore.push("Temperature");
    if (!spo2Percent.trim()) missingCore.push("SpO2");
    if (missingCore.length > 0) {
      notify(`Please complete required vital signs: ${missingCore.join(", ")}.`, "error");
      return false;
    }
    if (savedVisitVitals && !vitalsCorrectionReason.trim()) {
      const tempMatches =
        Math.abs(parseFloat(tempCelsius || "0") - Number(savedVisitVitals.temperature_c ?? 0)) < 0.05;
      const unchanged =
        systolicBp.trim() === String(savedVisitVitals.systolic_bp ?? "") &&
        diastolicBp.trim() === String(savedVisitVitals.diastolic_bp ?? "") &&
        pulseBpm.trim() === String(savedVisitVitals.pulse_bpm ?? "") &&
        (respRate.trim() || "") === String(savedVisitVitals.respiratory_rate ?? "") &&
        Math.abs(parseFloat(weightKg) - Number(savedVisitVitals.weight_kg ?? 0)) < 0.01 &&
        Math.abs(parseFloat(heightCm) - Number(savedVisitVitals.height_cm ?? 0)) < 0.01 &&
        spo2Percent.trim() === String(savedVisitVitals.spo2_percent ?? "") &&
        (rbsMgDl.trim() || "") === String(savedVisitVitals.random_blood_sugar_mg_dl ?? "") &&
        tempMatches;
      if (unchanged) {
        if (showToast) notify("Vitals are already saved and up to date.");
        return true;
      }
      if (showToast) {
        notify("Please enter a Correction Reason below Vitals before updating previously recorded vitals.", "warning");
        return false;
      }
    }

    setVitalsSaving(true);
    try {
      const payload: Record<string, any> = {
        systolic_bp: parseInt(systolicBp, 10),
        diastolic_bp: parseInt(diastolicBp, 10),
        pulse_bpm: parseInt(pulseBpm, 10),
        respiratory_rate: respRate.trim() ? parseInt(respRate, 10) : null,
        temperature_val: parseFloat(tempVal),
        temperature_unit: tempUnit,
        weight_kg: parseFloat(weightKg),
        height_cm: parseFloat(heightCm),
        spo2_percent: parseInt(spo2Percent, 10),
        random_blood_sugar_mg_dl: rbsMgDl.trim() ? parseInt(rbsMgDl, 10) : null,
        supersedes_vitals_id: savedVisitVitals?.id || null,
        correction_reason: savedVisitVitals ? vitalsCorrectionReason.trim() || "Clinician update during visit" : null,
      };
      const res = await fetch(`${apiBase}/clinical/visits/${encodeURIComponent(visitId)}/vitals`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(
          typeof err?.detail === "string"
            ? err.detail
            : Array.isArray(err?.detail)
              ? err.detail.map((d: any) => d.msg).join("; ")
              : "Failed to save vitals."
        );
      }
      const saved: VitalsResponseItem = await res.json();
      applySavedVitals(saved);
      if (activePatient) {
        fetch(`${apiBase}/clinical/patients/${encodeURIComponent(activePatient.uhid)}/vitals`, {
          headers: { ...deviceHeaders },
          credentials: "include",
        })
          .then((r) => (r.ok ? r.json() : null))
          .then((pv) => {
            if (Array.isArray(pv)) setVitalsHistory(pv);
          })
          .catch(() => {});
      }
      const alertKeys = Object.keys(saved.alert_flags || {});
      if (showToast) {
        notify(
          alertKeys.length > 0
            ? `Vitals saved with clinical alerts: ${alertKeys.join(", ")}`
            : "Clinical vitals saved to patient record."
        );
      }
      return true;
    } catch (err: any) {
      notify(err?.message || "Failed to save clinical vitals.", "error");
      return false;
    } finally {
      setVitalsSaving(false);
    }
  };

  // Save Allergies explicitly to PostgreSQL
  const saveAllergiesToBackend = async (uhid: string, showToast = true): Promise<boolean> => {
    if (allergyStatus === "NOT_ASSESSED") {
      if (showToast) notify("Select an assessed allergy status before saving.", "warning");
      return false;
    }
    if (allergyStatus === "RECORDED_LIST") {
      const validRows = allergiesList.filter((a) => a.allergen_name.trim().length > 0);
      if (validRows.length === 0) {
        notify("Add at least one named substance/medicine allergen before saving.", "error");
        return false;
      }
    }
    setAllergySaving(true);
    try {
      const cleanRows =
        allergyStatus === "RECORDED_LIST"
          ? allergiesList
              .filter((a) => a.allergen_name.trim().length > 0)
              .map((a) => ({
                allergen_type: a.allergen_type || "SUBSTANCE",
                allergen_code:
                  a.allergen_code?.trim() ||
                  a.allergen_name.trim().toUpperCase().replace(/[^A-Z0-9]+/g, "_").slice(0, 32) ||
                  "RECORDED",
                allergen_name: a.allergen_name.trim(),
                reaction: a.reaction.trim() || null,
                severity: a.severity || "MODERATE",
                reaction_notes: a.reaction_notes.trim() || null,
              }))
          : [];
      const res = await fetch(`${apiBase}/clinical/patients/${encodeURIComponent(uhid)}/allergies`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({
          status: allergyStatus,
          notes: allergyStatusNotes.trim() || null,
          allergies: cleanRows,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to save allergy status.");
      }
      const data = await res.json();
      setAllergyRecordedMeta({
        recordedBy: userName || data.recorded_by || null,
        recordedAt: data.recorded_at || new Date().toISOString(),
      });
      fetch(`${apiBase}/clinical/patients/${encodeURIComponent(uhid)}/allergies`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((al) => {
          if (al) {
            setAllergyRecordedMeta({
              recordedBy: al.recorded_by_name || al.recorded_by || userName || null,
              recordedAt: al.recorded_at || null,
            });
            setAllergyAuditHistory(Array.isArray(al.audit_history) ? al.audit_history : []);
          }
        })
        .catch(() => {});
      if (showToast) notify("Allergy status verified and recorded.");
      return true;
    } catch (err: any) {
      notify(err?.message || "Failed to save allergy status.", "error");
      return false;
    } finally {
      setAllergySaving(false);
    }
  };

  // Claim & Call Next Patient via real server lock
  const handleCallNext = async () => {
    if (!nextPatient) {
      notify("No patients currently waiting in the OPD queue.", "warning");
      return;
    }
    await handleExamine(nextPatient);
  };

  // Claim / Resume specific patient via real server lock
  const handleExamine = async (patient: DoctorPatient) => {
    setCallingPatientId(patient.id);
    try {
      const res = await fetch(`${apiBase}/clinical/visits/call`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
        body: JSON.stringify({ visit_id: patient.id }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        const msg =
          typeof body?.detail === "string"
            ? body.detail
            : body?.detail?.message || "Could not claim patient for consultation.";
        notify(msg, "error");
        await fetchQueue();
        return;
      }
      const claimedPatient: DoctorPatient = {
        ...patient,
        status: "In Consultation",
        consultingDoctorId: body.consulting_doctor_id || userId || null,
      };
      setPatientQueue((prev) =>
        prev.map((p) => (p.id === patient.id ? claimedPatient : p))
      );
      await loadPatientConsultationWorkspace(claimedPatient);
      notify(`Consultation active for ${patient.name} (Token ${patient.token}).`);
    } catch {
      notify("Network error calling patient.", "error");
    } finally {
      setCallingPatientId(null);
    }
  };

  // Reversal: "Not this patient" (AUD-08) — awaited server-side release
  const handleReverseCall = async () => {
    if (!activePatient) return;
    const patientName = activePatient.name;
    const patientId = activePatient.id;
    try {
      const res = await fetch(`${apiBase}/clinical/visits/${encodeURIComponent(patientId)}/reverse-call`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Unable to release patient back to queue.");
      }
      setPatientQueue((prev) =>
        prev.map((p) =>
          p.id === patientId ? { ...p, status: "Waiting", consultingDoctorId: null } : p
        )
      );
      draftReadyVisitIdRef.current = null;
      try {
        localStorage.removeItem(`ayursutra_consult_draft:${patientId}`);
        sessionStorage.removeItem("ayursutra_doctor_active_visit_id");
      } catch {
        // Ignore storage errors
      }
      setActivePatient(null);
      resetConsultationFields();
      notify(`Patient ${patientName} returned to waiting queue ('Not this patient').`, "warning");
    } catch (err: any) {
      notify(err?.message || "Failed to return patient to waiting queue.", "error");
    }
  };

  const buildConsultationPayload = () => ({
    examination_notes: `Darshana: ${darshanaNotes}\nSparshana: ${sparshanaNotes}\nPrashna: ${prashnaNotes}\nNadi: ${nadiExam} | Jihva: ${jihvaExam}`,
    advice_notes: `Agni: ${agni} | Koshtha: ${koshtha} | Ama: ${ama}`,
    follow_up_date: followUpDate || null,
    diagnoses: primaryDiagnosis
      ? [
          { diagnosis_code: primaryDiagnosis, is_primary: true, diagnosis_type: "CONFIRMED" },
          ...secondaryDiagnoses.slice(0, 3).map((code) => ({
            diagnosis_code: code,
            is_primary: false,
            diagnosis_type: "PROVISIONAL",
          })),
        ]
      : [],
    prescriptions: prescriptions.map((rx) => ({
      medicine_code: rx.medicine_code,
      dose: String(rx.dose),
      unit: rx.unit,
      route: rx.route || "ORAL",
      timing: rx.sevana_kala || "AFTER_FOOD",
      sevana_kala: rx.sevana_kala,
      anupana: rx.anupana || "Warm water",
      duration_days: Math.max(1, Number(rx.duration_days) || 7),
    })),
    plans: therapyOrders
      .filter((th) => Boolean(th.procedure_code))
      .map((th) => ({
        procedure_code: th.procedure_code,
        number_of_sittings: Math.max(1, Math.min(60, Number(th.sittings) || 1)),
        frequency: th.frequency || "DAILY",
        start_date: th.start_date || null,
        end_date: th.end_date || null,
        contraindications_notes: th.contraindications_notes || null,
        preferred_start_window: th.preferred_start_window || null,
        medicine_or_oil_text: th.medicine_or_oil_text || null,
        special_instructions: th.notes || null,
        needs_ground_floor: Boolean(th.needs_ground_floor),
        custom_duration_minutes: th.durationMinutes ? Number(th.durationMinutes) : null,
        preferred_slot_time: th.preferred_slot_time || null,
        preferred_therapist_id: th.preferred_therapist_id || null,
        assign_immediately: Boolean(th.assign_immediately && th.preferred_slot_time),
        checklist_responses: Object.entries(th.checklist_responses || {}).map(([qid, val]) => ({
          checklist_item_id: qid,
          response_value: val,
        })),
      })),
  });

  // Save Draft without closing or signing
  const handleSaveDraft = async (): Promise<string | null> => {
    if (!activePatient) return null;
    setConsultationSaving(true);
    try {
      if (hasAnyVitalsInput) {
        const vitalsOk = await saveVitalsToBackend(activePatient.id, false);
        if (!vitalsOk) return null;
      }
      if (allergyStatus !== "NOT_ASSESSED") {
        const allergyOk = await saveAllergiesToBackend(activePatient.uhid, false);
        if (!allergyOk) return null;
      }
      if (isFemaleReproductiveAge && pregnancyStatus !== "UNKNOWN") {
        await fetch(`${apiBase}/clinical/patients/${encodeURIComponent(activePatient.uhid)}/pregnancy`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
          body: JSON.stringify({ status: pregnancyStatus }),
        });
      }
      const saveRes = await fetch(
        `${apiBase}/clinical/visits/${encodeURIComponent(activePatient.id)}/consultation`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
          body: JSON.stringify(buildConsultationPayload()),
        }
      );
      if (!saveRes.ok) {
        const err = await saveRes.json().catch(() => null);
        throw new Error(err?.detail || "Failed to save consultation draft.");
      }
      const saveData = await saveRes.json();
      setActiveConsultationId(saveData.consultation_id || null);
      notify(`Consultation draft saved for ${activePatient.name}. Safe across refresh.`);
      return saveData.consultation_id || null;
    } catch (err: any) {
      notify(err?.message || "Failed to save draft.", "error");
      return null;
    } finally {
      setConsultationSaving(false);
    }
  };

  // Sign Consultation with Strict PRD Safety Guards (Phase 1 2.1-2.4)
  const handleSignConsultation = async () => {
    if (!activePatient) return;

    if (bpLogicError) {
      notify("Clinical Safety Error: Systolic BP must be strictly greater than Diastolic BP.", "error");
      return;
    }
    if (respError) {
      notify("Clinical Safety Error: Respiratory rate must be between 6 and 60 breaths/min.", "error");
      return;
    }

    // Mandatory Allergy Guard
    if (!allergyStatus || allergyStatus === "NOT_ASSESSED") {
      notify(
        "Clinical Safety Stop: Patient allergy status must be explicitly assessed (No Known Allergies, Confirmed Allergies, or Unable to Confirm with reason) before signing.",
        "error"
      );
      allergySectionRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    if (allergyStatus === "UNKNOWN" && !allergyStatusNotes.trim()) {
      notify(
        "Clinical Safety Stop: Please enter a brief reason/note for 'Unable to Confirm' allergy status before signing.",
        "error"
      );
      allergySectionRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    if (allergyStatus === "RECORDED_LIST") {
      const validAllergens = allergiesList.filter((a) => a.allergen_name.trim().length > 0);
      if (validAllergens.length === 0) {
        notify("Clinical Safety Stop: Add at least one allergen substance/medicine entry before signing.", "error");
        allergySectionRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
    }

    // Mandatory Pregnancy Guard for females 12-55
    if (isFemaleReproductiveAge && (!pregnancyStatus || pregnancyStatus === "UNKNOWN")) {
      notify(
        "Clinical Safety Stop: Pregnancy status must be confirmed for female patient in reproductive age (12–55).",
        "error"
      );
      return;
    }

    if (!primaryDiagnosis) {
      notify("Clinical Safety Stop: Primary diagnosis code is mandatory to sign consultation.", "error");
      return;
    }

    setConsultationSaving(true);
    try {
      if (hasAnyVitalsInput) {
        const vitalsOk = await saveVitalsToBackend(activePatient.id, false);
        if (!vitalsOk) return;
      }

      const allergyOk = await saveAllergiesToBackend(activePatient.uhid, false);
      if (!allergyOk) return;

      if (isFemaleReproductiveAge) {
        const pregRes = await fetch(
          `${apiBase}/clinical/patients/${encodeURIComponent(activePatient.uhid)}/pregnancy`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json", ...deviceHeaders },
            credentials: "include",
            body: JSON.stringify({ status: pregnancyStatus }),
          }
        );
        if (!pregRes.ok) {
          const err = await pregRes.json().catch(() => null);
          throw new Error(err?.detail || "Failed to save pregnancy status.");
        }
      }

      const saveRes = await fetch(
        `${apiBase}/clinical/visits/${encodeURIComponent(activePatient.id)}/consultation`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
          body: JSON.stringify(buildConsultationPayload()),
        }
      );
      if (!saveRes.ok) {
        const err = await saveRes.json().catch(() => null);
        throw new Error(err?.detail || "Failed to save consultation draft.");
      }
      const saveData = await saveRes.json();
      setActiveConsultationId(saveData.consultation_id || null);

      const signRes = await fetch(
        `${apiBase}/clinical/consultations/${encodeURIComponent(saveData.consultation_id)}/sign`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }
      );
      if (!signRes.ok) {
        const err = await signRes.json().catch(() => null);
        throw new Error(err?.detail || "Failed to sign consultation.");
      }
    } catch (err: any) {
      notify(err?.message || "Failed to sign consultation.", "error");
      return;
    } finally {
      setConsultationSaving(false);
    }

    const hadPanchakarma = therapyOrders.some((th) => Boolean(th.procedure_code));
    await Promise.all([fetchQueue(), fetchArchiveAndPending(), fetchPanchakarmaCourses()]);
    notify(
      hadPanchakarma
        ? `Consultation signed for ${activePatient.name}. Panchakarma order sent to Supervisor Needs Scheduling & Patient Portal.`
        : `Consultation successfully signed and sealed for ${activePatient.name}.`
    );
    draftReadyVisitIdRef.current = null;
    try {
      localStorage.removeItem(`ayursutra_consult_draft:${activePatient.id}`);
      sessionStorage.removeItem("ayursutra_doctor_active_visit_id");
    } catch {
      // Ignore storage errors
    }
    setActivePatient(null);
    resetConsultationFields();
  };

  // Faculty Co-Sign (awaited backend dispatch)
  const handleFacultyCoSign = async (item: PendingFacultyItem) => {
    try {
      const res = await fetch(
        `${apiBase}/clinical/consultations/${encodeURIComponent(item.consultation_id)}/faculty-cosign`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", ...deviceHeaders },
          credentials: "include",
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Faculty co-sign failed.");
      }
      await fetchArchiveAndPending();
      notify(`Faculty co-signature sealed for ${item.patient_name} (${item.doctor_name}).`);
    } catch (err: any) {
      notify(err?.message || "Faculty co-sign failed.", "error");
    }
  };

  // Real Backend Printing (80mm Slip, A4 Prescription, A4 Visit Summary)
  const handlePrintSlip = async (visitId: string, patientName: string) => {
    try {
      const res = await fetch(`${apiBase}/clinical/visits/${encodeURIComponent(visitId)}/print-slip`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to generate OPD consultation slip.");
      }
      const data = await res.json();
      setPrintedDoc({
        title: `OPD Consultation Slip — ${patientName}`,
        printId: data.print_id,
        documentType: "thermal_slip_80mm",
        isReprint: Boolean(data.is_reprint),
        reprintCount: Number(data.reprint_count || 0),
        pdfBase64: data.pdf_base64,
        rawText: data.raw_text,
      });
    } catch (err: any) {
      notify(err?.message || "Print slip failed.", "error");
    }
  };

  const handlePrintVisitSummary = async (visitId: string, patientName: string) => {
    try {
      const res = await fetch(`${apiBase}/clinical/visits/${encodeURIComponent(visitId)}/print-summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to generate A4 Visit Summary.");
      }
      const data = await res.json();
      setPrintedDoc({
        title: `Visit Clinical Summary — ${patientName}`,
        printId: data.print_id,
        documentType: "a4_pdf",
        isReprint: Boolean(data.is_reprint),
        reprintCount: Number(data.reprint_count || 0),
        pdfBase64: data.pdf_base64,
        rawText: data.raw_text,
      });
    } catch (err: any) {
      notify(err?.message || "Visit summary print failed.", "error");
    }
  };

  const openDirectoryHistory = async (patient: any) => {
    setDirectoryHistoryPatient(patient);
    setDirectoryHistoryData(null);
    setDirectoryHistoryLoading(true);
    try {
      const res = await fetch(
        `${apiBase}/clinical/patients/${encodeURIComponent(patient.uhid)}/history`,
        { headers: { ...deviceHeaders }, credentials: "include" }
      );
      if (res.ok) {
        setDirectoryHistoryData(await res.json());
      }
    } catch {
      notify("Unable to fetch patient history.", "error");
    } finally {
      setDirectoryHistoryLoading(false);
    }
  };

  // Helper: Display Verhoeff UHID with styled check digit
  const renderVerhoeffUhid = (uhid: string) => {
    if (!uhid || uhid.length < 11) {
      return <span className="font-mono">{uhid}</span>;
    }
    const prefix = uhid.slice(0, -1);
    const checkDigit = uhid.slice(-1);
    return (
      <span className="font-mono inline-flex items-center" title="Patient UHID">
        <span>{prefix}</span>
        <span
          className="ml-0.5 px-1 py-0.2 rounded bg-amber-500/20 text-amber-600 dark:text-amber-400 font-bold border border-amber-500/30 text-[11px]"
          title={`UHID verification digit: ${checkDigit}`}
        >
          {checkDigit}
        </span>
      </span>
    );
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-center text-[var(--color-action)]">
              <Stethoscope className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-[var(--color-text)]">
                {tr("doctor.title", "Doctor Panchakarma Consultation & Orders")}
              </h2>
              <p className="text-xs text-[var(--color-muted)] mt-0.5">
                {tr("doctor.subtitle", "Review waiting patients, record clinical examination, and order Panchakarma therapy schedules.")}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="px-3 py-1 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-muted)] rounded-full text-xs font-semibold">
              {tr("doctor.workstation", "Clinical Workstation")}
            </span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "my_patients", label: tr("doctor.tab.my_patients", "My Patients & Consultation"), icon: UserCheck },
            {
              id: "to_sign",
              label: `${tr("doctor.tab.to_sign", "Signed & To Sign")} (${pendingFacultyItems.length + signedConsultations.length})`,
              icon: FileSignature,
            },
            {
              id: "panchakarma_progress",
              label: `${tr("doctor.tab.panchakarma", "Panchakarma Progress")} (${panchakarmaCourses.length})`,
              icon: Activity,
            },
            {
              id: "shuddhi_suraksha",
              label: tr("doctor.tab.shuddhi_suraksha", "Shuddhi & Suraksha"),
              icon: ShieldAlert,
            },
            {
              id: "ipd_discharge",
              label: tr("doctor.tab.ipd_discharge", "IPD & Discharge"),
              icon: FileText,
            },
            { id: "find_patient", label: tr("doctor.tab.find_patient", "Find Patient Directory"), icon: Search },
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

      {/* Toast Notification */}
      {toastMessage && (
        <div
          role="status"
          className={`p-3 border rounded-xl flex items-center justify-between shadow-xs animate-in fade-in text-xs ${
            toastMessage.type === "error"
              ? "bg-rose-50 dark:bg-rose-950/40 border-rose-300 dark:border-rose-800 text-rose-900 dark:text-rose-200"
              : toastMessage.type === "warning"
              ? "bg-amber-50 dark:bg-amber-950/40 border-amber-300 dark:border-amber-800 text-amber-900 dark:text-amber-200"
              : "bg-[var(--color-raised)] border-[var(--color-action)] text-[var(--color-text)]"
          }`}
        >
          <div className="flex items-center gap-2">
            {toastMessage.type === "error" ? (
              <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0" />
            ) : toastMessage.type === "warning" ? (
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            )}
            <span>{toastMessage.text}</span>
          </div>
          <button
            onClick={() => setToastMessage(null)}
            className="text-xs font-bold underline hover:opacity-80"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tab 1: My Patients & Consultation Flow */}
      {activeTab === "my_patients" && (
        <div className="space-y-6">
          {/* Resume In-Progress Consultation Banner (across refresh/re-login) */}
          {!activePatient && resumeablePatient && (
            <div className="rounded-3xl bg-emerald-500/10 border-2 border-emerald-500/50 p-5 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold font-mono px-2 py-0.5 rounded bg-emerald-600 text-white">
                    IN CONSULTATION · {resumeablePatient.token}
                  </span>
                  <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                    Unfinished Draft / Active Visit Found
                  </span>
                </div>
                <h3 className="text-lg font-bold text-[var(--color-text)]">{resumeablePatient.name}</h3>
                <p className="text-xs text-[var(--color-muted)]">
                  {resumeablePatient.age} yrs · {resumeablePatient.gender} · UHID: {renderVerhoeffUhid(resumeablePatient.uhid)}
                </p>
              </div>
              <button
                type="button"
                disabled={callingPatientId === resumeablePatient.id}
                onClick={() => handleExamine(resumeablePatient)}
                className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-2xl font-bold text-sm transition-all shadow-md flex items-center justify-center gap-2 cursor-pointer"
              >
                <Stethoscope className="w-4 h-4" />
                <span>Resume Consultation</span>
              </button>
            </div>
          )}

          {/* Next Patient in Queue Card */}
          {!activePatient && nextPatient && (
            <div className="rounded-3xl bg-[var(--color-card)] border-2 border-[var(--color-action)]/60 p-6 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold font-mono px-2 py-0.5 rounded bg-[var(--color-action)] text-[var(--color-action-text)]">
                    Next in Queue · {nextPatient.token}
                  </span>
                  <span className="text-xs text-[var(--color-muted)]">Wait time: {nextPatient.waitTime}</span>
                </div>
                <h3 className="text-lg font-bold text-[var(--color-text)] flex items-center gap-2 mt-1">
                  <span>{nextPatient.name}</span>
                </h3>
                <p className="text-xs text-[var(--color-muted)]">
                  {nextPatient.age} yrs · {nextPatient.gender} · UHID: {renderVerhoeffUhid(nextPatient.uhid)}
                </p>
                <p className="text-xs text-[var(--color-text)] pt-1 italic">
                  Chief Complaint: "{nextPatient.chiefComplaint}"
                </p>
              </div>

              <button
                type="button"
                disabled={callingPatientId === nextPatient.id}
                onClick={handleCallNext}
                className="px-6 py-3 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-2xl font-bold text-sm hover:brightness-95 transition-all shadow-md flex items-center justify-center gap-2 cursor-pointer self-start md:self-auto disabled:opacity-50"
              >
                <Stethoscope className="w-4 h-4" />
                <span>{callingPatientId === nextPatient.id ? "Calling..." : tr("doctor.call_next", "Call Next Patient")}</span>
              </button>
            </div>
          )}

          {/* Active Consultation Workspace */}
          {activePatient ? (
            <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-md space-y-6">
              {/* Patient Banner & Not-this-patient Reversal (AUD-08) */}
              <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[var(--color-border)]">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-emerald-700 text-white text-[10px] font-bold">
                      {tr("doctor.active_consult", "Active Consultation")}
                    </span>
                    <span className="font-mono text-xs text-[var(--color-action)] font-bold">
                      {activePatient.token}
                    </span>
                  </div>
                  <h3 className="text-xl font-bold text-[var(--color-text)] mt-1">
                    {activePatient.name}
                  </h3>
                  <p className="text-xs text-[var(--color-muted)] mt-0.5">
                    UHID: {renderVerhoeffUhid(activePatient.uhid)} · {activePatient.age} years · {activePatient.gender}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {/* AUD-08: "Not this patient" Reversal Button */}
                  <button
                    type="button"
                    onClick={handleReverseCall}
                    className="px-3 py-2 rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 text-xs font-bold hover:bg-rose-100 dark:hover:bg-rose-900/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Return patient to queue if called in error"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Not this patient</span>
                  </button>

                  <button
                    type="button"
                    disabled={consultationSaving}
                    onClick={handleSaveDraft}
                    className="px-3 py-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-xs font-bold hover:bg-emerald-500/20 transition-colors flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                    title="Save current consultation progress without signing"
                  >
                    <Save className="w-3.5 h-3.5" />
                    <span>{consultationSaving ? "Saving..." : "Save Draft"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handlePrintSlip(activePatient.id, activePatient.name)}
                    className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] text-xs font-bold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Print 80mm check-in receipt"
                  >
                    <Printer className="w-3.5 h-3.5" />
                    <span>Print Slip</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handlePrintVisitSummary(activePatient.id, activePatient.name)}
                    className="px-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] text-xs font-bold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Print A4 visit clinical summary"
                  >
                    <FileText className="w-3.5 h-3.5 text-[var(--color-action)]" />
                    <span>Visit Summary</span>
                  </button>

                  <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs">
                    <Calendar className="w-3.5 h-3.5 text-amber-400" />
                    <span className="text-[11px] font-semibold text-[var(--color-muted)]">Follow-up:</span>
                    <input
                      type="date"
                      value={followUpDate}
                      onChange={(e) => setFollowUpDate(e.target.value)}
                      className="bg-transparent text-xs font-bold text-[var(--color-text)] focus:outline-none"
                    />
                  </div>

                  <button
                    type="button"
                    disabled={consultationSaving}
                    onClick={handleSignConsultation}
                    className="px-5 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold hover:brightness-95 transition-all shadow-xs flex items-center gap-2 cursor-pointer disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>{consultationSaving ? "Signing..." : "Sign Consultation"}</span>
                  </button>
                </div>
              </div>

              {/* Section 0: Pre-Visit Prakriti Intake & Patient Type Classification (NIMHANS BPI) */}
              <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[var(--color-action)]" />
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-text)]">
                      {tr("doctor.section0_title", "0. Pre-Visit Prakriti & Constitution Check")}
                    </h4>
                    {prakritiIntake?.model_status && (
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          prakritiIntake.model_status === "APPROVED"
                            ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                            : "bg-amber-500/15 text-amber-600 dark:text-amber-400"
                        }`}
                      >
                        Model: {prakritiIntake.model_status}
                      </span>
                    )}
                  </div>
                  {prakritiIntake?.has_patient_intake && (
                    <button
                      type="button"
                      onClick={() => setShowIntakeAnswers((v) => !v)}
                      className="text-xs font-semibold text-[var(--color-action)] hover:underline cursor-pointer"
                    >
                      {showIntakeAnswers ? "Hide 21-Q Responses" : "View 21-Q Responses"}
                    </button>
                  )}
                </div>

                {prakritiLoading ? (
                  <p className="text-xs text-[var(--color-muted)]">Loading pre-visit wellness responses...</p>
                ) : (
                  <>
                    <div className="text-xs text-[var(--color-muted)]">
                      {prakritiIntake?.has_patient_intake ? (
                        <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
                          ✓ Patient submitted 21-question wellness assessment ({Object.keys(prakritiIntake.answers || {}).length} responses).
                        </span>
                      ) : (
                        <span>
                          No pre-visit 21-Q wellness questionnaire submitted by patient yet. You can still record Doctor-First Prakriti below.
                        </span>
                      )}
                    </div>

                    {showIntakeAnswers && prakritiIntake?.questions && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 max-h-56 overflow-y-auto p-2 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)]">
                        {prakritiIntake.questions.map((q: any) => {
                          const ansCode = prakritiIntake.answers?.[q.id] || "UNKNOWN";
                          const matchedOpt = (q.options || []).find((o: any) => o.code === ansCode);
                          const qText = q[`text_${lang}`] || q.text_en || q.prompt || q.category;
                          const optText = matchedOpt
                            ? matchedOpt[`text_${lang}`] || matchedOpt.text_en || matchedOpt.label || ansCode
                            : ansCode;
                          return (
                            <div key={q.id} className="text-[11px] p-2 rounded-lg bg-[var(--color-raised)]/60 border border-[var(--color-border)]/50">
                              <div className="font-semibold text-[var(--color-text)] truncate" title={qText}>
                                {q.id.toUpperCase()}: {q.category || qText}
                              </div>
                              <div className="text-[var(--color-muted)] mt-0.5">
                                {matchedOpt ? `${optText} (${ansCode})` : ansCode}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {/* Doctor-First Preliminary Assessment + Evaluate Trigger */}
                    <div className="flex flex-wrap items-end gap-3 pt-1">
                      <div>
                        <label className="block text-[11px] font-semibold text-[var(--color-muted)] mb-1">
                          Doctor-First Primary Dosha
                        </label>
                        <select
                          value={doctorPrimaryDosha}
                          onChange={(e) => setDoctorPrimaryDosha(e.target.value)}
                          className="px-3 py-1.5 rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] text-xs text-[var(--color-text)]"
                        >
                          <option value="VATA">Vata</option>
                          <option value="PITTA">Pitta</option>
                          <option value="KAPHA">Kapha</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-[var(--color-muted)] mb-1">
                          Secondary Dosha (Optional)
                        </label>
                        <select
                          value={doctorSecondaryDosha}
                          onChange={(e) => setDoctorSecondaryDosha(e.target.value)}
                          className="px-3 py-1.5 rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] text-xs text-[var(--color-text)]"
                        >
                          <option value="">None (Single Dosha)</option>
                          <option value="VATA">Vata</option>
                          <option value="PITTA">Pitta</option>
                          <option value="KAPHA">Kapha</option>
                        </select>
                      </div>
                      <button
                        type="button"
                        disabled={prakritiEvaluating}
                        onClick={handleEvaluatePrakriti}
                        className="px-4 py-1.5 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold hover:brightness-95 disabled:opacity-50 transition-all cursor-pointer flex items-center gap-1.5"
                      >
                        <Sparkles className="w-3.5 h-3.5" />
                        <span>{prakritiEvaluating ? "Evaluating..." : tr("doctor.classify_prakriti", "Classify Prakriti / Patient Type")}</span>
                      </button>
                    </div>

                    {/* Classification Output Card (Governance-aware) */}
                    {(() => {
                      const evalData = prakritiEvalResult;
                      const latestSugg = prakritiIntake?.latest_assessment?.ai_suggestion;
                      const patientType = evalData?.patient_type || prakritiIntake?.latest_assessment?.patient_type;
                      const showApprovedCard =
                        (evalData?.status === "APPROVED" && evalData?.advisory_available) ||
                        (!evalData && latestSugg && prakritiIntake?.model_status === "APPROVED");

                      if (evalData && evalData.status !== "APPROVED") {
                        return (
                          <div className="p-3 rounded-xl border border-amber-500/40 bg-amber-500/10 text-xs text-amber-700 dark:text-amber-300">
                            <span className="font-bold">{evalData.status}:</span> {evalData.message}
                          </div>
                        );
                      }

                      if (showApprovedCard && patientType) {
                        const vProb = Math.round(((evalData?.vata_prob ?? latestSugg?.vata_prob ?? 0) * 100));
                        const pProb = Math.round(((evalData?.pitta_prob ?? latestSugg?.pitta_prob ?? 0) * 100));
                        const kProb = Math.round(((evalData?.kapha_prob ?? latestSugg?.kapha_prob ?? 0) * 100));
                        const conf = Math.round(((evalData?.confidence ?? latestSugg?.confidence ?? 0) * 100));
                        const abstentionMsg = evalData?.abstention_message || latestSugg?.abstention_message;
                        const cautions: string[] = Array.isArray(evalData?.clinical_cautions)
                          ? evalData.clinical_cautions
                          : [];
                        const isDegraded = Boolean(evalData?.degraded_mode ?? latestSugg?.degraded_mode);
                        const isAbstained = Boolean(evalData?.abstained || abstentionMsg);
                        return (
                          <div
                            className={`p-3.5 rounded-xl border space-y-2.5 ${
                              isAbstained
                                ? "border-amber-500/50 bg-amber-500/10"
                                : "border-emerald-500/40 bg-emerald-500/5"
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-bold text-[var(--color-muted)] uppercase">Patient Type:</span>
                                <span
                                  className={`text-sm font-extrabold ${
                                    isAbstained
                                      ? "text-amber-700 dark:text-amber-300"
                                      : "text-emerald-700 dark:text-emerald-300"
                                  }`}
                                >
                                  {patientType}
                                </span>
                              </div>
                              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 text-[10px] font-bold border border-amber-500/30">
                                {isDegraded ? "Heuristic Fallback · Verify Clinically" : `Advisory · AI (${conf}% confidence)`}
                              </span>
                            </div>
                            {abstentionMsg && (
                              <div className="p-2.5 rounded-lg border border-amber-500/40 bg-amber-500/10 text-[11px] text-amber-900 dark:text-amber-200 font-medium">
                                <span className="font-bold">AI Abstained (Doctor Review Mandatory):</span> {abstentionMsg}
                              </div>
                            )}
                            {cautions.length > 0 && (
                              <div className="p-2.5 rounded-lg border border-rose-500/40 bg-rose-500/10 text-[11px] text-rose-800 dark:text-rose-200 space-y-1">
                                {cautions.map((cMsg, cIdx) => (
                                  <div key={cIdx} className="font-medium">• {cMsg}</div>
                                ))}
                              </div>
                            )}
                            <div className="grid grid-cols-3 gap-2 text-[11px]">
                              <div className="p-2 rounded-lg bg-[var(--color-card)] border border-[var(--color-border)]">
                                <div className="flex justify-between font-semibold"><span>Vata</span><span>{vProb}%</span></div>
                                <div className="h-1.5 rounded-full bg-[var(--color-border)] mt-1 overflow-hidden">
                                  <div className="h-full bg-sky-500" style={{ width: `${vProb}%` }} />
                                </div>
                              </div>
                              <div className="p-2 rounded-lg bg-[var(--color-card)] border border-[var(--color-border)]">
                                <div className="flex justify-between font-semibold"><span>Pitta</span><span>{pProb}%</span></div>
                                <div className="h-1.5 rounded-full bg-[var(--color-border)] mt-1 overflow-hidden">
                                  <div className="h-full bg-amber-500" style={{ width: `${pProb}%` }} />
                                </div>
                              </div>
                              <div className="p-2 rounded-lg bg-[var(--color-card)] border border-[var(--color-border)]">
                                <div className="flex justify-between font-semibold"><span>Kapha</span><span>{kProb}%</span></div>
                                <div className="h-1.5 rounded-full bg-[var(--color-border)] mt-1 overflow-hidden">
                                  <div className="h-full bg-emerald-500" style={{ width: `${kProb}%` }} />
                                </div>
                              </div>
                            </div>
                          </div>
                        );
                      }
                      return null;
                    })()}
                  </>
                )}
              </div>

              {/* Section 1: Clinical Vitals & Safety Boundaries (Phase 1 2.1) */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)] flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5 text-[var(--color-action)]" />
                      <span>1. Clinical Vitals & Metabolic Status</span>
                    </h4>
                    {savedVisitVitals && (
                      <p className="text-[10px] text-emerald-600 dark:text-emerald-400 mt-0.5">
                        Saved by {savedVisitVitals.recorded_by_name || userName || "Clinician"} ·{" "}
                        {savedVisitVitals.recorded_at
                          ? new Date(savedVisitVitals.recorded_at).toLocaleString([], {
                              day: "2-digit",
                              month: "short",
                              hour: "2-digit",
                              minute: "2-digit",
                            })
                          : "Current visit"}
                        {Object.keys(savedVisitVitals.alert_flags || {}).length > 0 && (
                          <span className="ml-2 text-amber-500 font-bold">
                            Alerts: {Object.keys(savedVisitVitals.alert_flags || {}).join(", ")}
                          </span>
                        )}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {bpLogicError && (
                      <span className="text-[11px] font-bold text-rose-500 flex items-center gap-1">
                        <AlertTriangle className="w-3 h-3" /> Systolic must be strictly greater than Diastolic
                      </span>
                    )}
                    {respError && (
                      <span className="text-[11px] font-bold text-rose-500 flex items-center gap-1">
                        <AlertTriangle className="w-3 h-3" /> Resp rate must be 6–60
                      </span>
                    )}
                    {vitalsHistory.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setShowVitalsHistory((s) => !s)}
                        className="px-2.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[11px] font-bold text-[var(--color-text)] flex items-center gap-1 cursor-pointer"
                      >
                        <History className="w-3 h-3 text-[var(--color-action)]" />
                        <span>Vitals History ({vitalsHistory.length})</span>
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={vitalsSaving}
                      onClick={() => saveVitalsToBackend(activePatient.id, true)}
                      className="px-3 py-1 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] text-[11px] font-bold cursor-pointer hover:brightness-95 disabled:opacity-50"
                    >
                      {vitalsSaving ? "Saving..." : savedVisitVitals ? "Update Vitals" : "Save Vitals"}
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-10 gap-2.5 text-xs">
                  {/* Systolic BP */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      bpAlert || bpLogicError
                        ? "bg-rose-50 dark:bg-rose-950/40 border-rose-400 text-rose-900 dark:text-rose-200"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Systolic</span>
                      {bpAlert && <span className="text-[9px] font-bold text-amber-500 uppercase">Alert</span>}
                    </div>
                    <input
                      type="number"
                      placeholder="120"
                      value={systolicBp}
                      onChange={(e) => setSystolicBp(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Diastolic BP */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      bpAlert || bpLogicError
                        ? "bg-rose-50 dark:bg-rose-950/40 border-rose-400 text-rose-900 dark:text-rose-200"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Diastolic</span>
                    <input
                      type="number"
                      placeholder="80"
                      value={diastolicBp}
                      onChange={(e) => setDiastolicBp(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Pulse */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      pulseAlert
                        ? "bg-amber-50 dark:bg-amber-950/40 border-amber-400"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Pulse</span>
                      {pulseAlert && <span className="text-[9px] font-bold text-amber-500">Alert</span>}
                    </div>
                    <input
                      type="number"
                      placeholder="74"
                      value={pulseBpm}
                      onChange={(e) => setPulseBpm(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Respiratory Rate */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      respError || respAlert
                        ? "bg-amber-50 dark:bg-amber-950/40 border-amber-400"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Resp/min</span>
                      {respAlert && <span className="text-[9px] font-bold text-amber-500">Alert</span>}
                    </div>
                    <input
                      type="number"
                      placeholder="16"
                      value={respRate}
                      onChange={(e) => setRespRate(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Weight & Height */}
                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Weight (kg)</span>
                    <input
                      type="number"
                      step="0.1"
                      placeholder="64.0"
                      value={weightKg}
                      onChange={(e) => setWeightKg(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Height (cm)</span>
                    <input
                      type="number"
                      step="0.5"
                      placeholder="165"
                      value={heightCm}
                      onChange={(e) => setHeightCm(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Auto-calculated Adult BMI */}
                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/30 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">BMI</span>
                    <div className="font-bold text-[var(--color-text)] font-mono">
                      {computedBmi || "—"} <span className="text-[9px] font-normal text-[var(--color-muted)]">kg/m²</span>
                    </div>
                  </div>

                  {/* Temperature with accurate °C/°F conversion toggle */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 col-span-2 sm:col-span-1 lg:col-span-1 ${
                      tempAlert
                        ? "bg-amber-50 dark:bg-amber-950/40 border-amber-400"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">
                        Temp (°{tempUnit})
                      </span>
                      <button
                        type="button"
                        onClick={handleToggleTempUnit}
                        className="text-[9px] font-bold text-[var(--color-action)] underline hover:opacity-80 cursor-pointer"
                      >
                        °{tempUnit === "C" ? "F" : "C"}
                      </button>
                    </div>
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        step="0.01"
                        placeholder={tempUnit === "C" ? "36.8" : "98.24"}
                        value={tempVal}
                        onChange={(e) => setTempVal(e.target.value)}
                        className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                      />
                    </div>
                    {tempUnit === "F" && tempCelsius && (
                      <div className="text-[9px] text-[var(--color-muted)] font-mono">({tempCelsius}°C)</div>
                    )}
                  </div>

                  {/* SpO2 */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      spo2Alert
                        ? "bg-rose-50 dark:bg-rose-950/40 border-rose-400 text-rose-900 dark:text-rose-200"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">SpO2 (%)</span>
                      {spo2Alert && <span className="text-[9px] font-bold text-rose-500">Low</span>}
                    </div>
                    <input
                      type="number"
                      placeholder="98"
                      value={spo2Percent}
                      onChange={(e) => setSpo2Percent(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Random Blood Sugar (mg/dL) */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      rbsAlert
                        ? "bg-amber-50 dark:bg-amber-950/40 border-amber-400"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">RBS</span>
                      {rbsAlert && <span className="text-[9px] font-bold text-amber-500">Alert</span>}
                    </div>
                    <input
                      type="number"
                      placeholder="110"
                      value={rbsMgDl}
                      onChange={(e) => setRbsMgDl(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>
                </div>

                {savedVisitVitals && (
                  <div className="flex flex-col sm:flex-row items-start sm:items-center gap-2 text-xs">
                    <span className="text-[11px] font-semibold text-[var(--color-muted)] shrink-0">
                      Correction Reason (required when revising saved vitals):
                    </span>
                    <input
                      type="text"
                      value={vitalsCorrectionReason}
                      onChange={(e) => setVitalsCorrectionReason(e.target.value)}
                      placeholder="e.g. Re-checked cuff reading / Thermometer verification"
                      className="flex-1 w-full px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                  </div>
                )}

                {showVitalsHistory && vitalsHistory.length > 0 && (
                  <div className="p-3 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-2 text-[11px]">
                    <div className="font-bold text-[var(--color-text)]">Historical Vitals & Correction Trail</div>
                    <div className="space-y-1.5 max-h-44 overflow-y-auto">
                      {vitalsHistory.map((vh) => (
                        <div
                          key={vh.id}
                          className="p-2 rounded-lg bg-[var(--color-card)] border border-[var(--color-border)] flex flex-wrap items-center justify-between gap-2"
                        >
                          <span className="font-mono text-[var(--color-muted)]">
                            {vh.recorded_at ? new Date(vh.recorded_at).toLocaleString() : vh.visit_id}
                          </span>
                          <span className="text-[var(--color-text)] font-medium">
                            BP {vh.systolic_bp ?? "—"}/{vh.diastolic_bp ?? "—"} · HR {vh.pulse_bpm ?? "—"} · RR {vh.respiratory_rate ?? "—"} · Temp {vh.temperature_c ?? "—"}°C ({vh.temperature_f ?? "—"}°F) · SpO2 {vh.spo2_percent ?? "—"}%
                          </span>
                          <span className="text-[10px] text-[var(--color-muted)]">
                            {vh.recorded_by_name || "Staff"}
                            {vh.correction_reason ? ` · Correction: ${vh.correction_reason}` : ""}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Ayurvedic Metabolic Controls (Agni, Koshtha, Ama) */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-1">
                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between">
                    <span className="font-semibold text-[var(--color-text)]">Agni:</span>
                    <select
                      value={agni}
                      onChange={(e) => setAgni(e.target.value)}
                      className="font-bold text-[var(--color-action)] bg-transparent border-none focus:outline-none cursor-pointer"
                    >
                      <option value="Samagni" className="bg-[var(--color-card)]">Samagni (Balanced)</option>
                      <option value="Mandagni" className="bg-[var(--color-card)]">Mandagni (Sluggish)</option>
                      <option value="Tikshnagni" className="bg-[var(--color-card)]">Tikshnagni (Intense)</option>
                      <option value="Vishamagni" className="bg-[var(--color-card)]">Vishamagni (Irregular)</option>
                    </select>
                  </div>

                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between">
                    <span className="font-semibold text-[var(--color-text)]">Koshtha:</span>
                    <select
                      value={koshtha}
                      onChange={(e) => setKoshtha(e.target.value)}
                      className="font-bold text-[var(--color-action)] bg-transparent border-none focus:outline-none cursor-pointer"
                    >
                      <option value="Madhyama" className="bg-[var(--color-card)]">Madhyama (Moderate)</option>
                      <option value="Mrudu" className="bg-[var(--color-card)]">Mrudu (Soft / Laxative sensitive)</option>
                      <option value="Krura" className="bg-[var(--color-card)]">Krura (Hard / Constipated)</option>
                    </select>
                  </div>

                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between">
                    <span className="font-semibold text-[var(--color-text)]">Ama Lakshan:</span>
                    <select
                      value={ama}
                      onChange={(e) => setAma(e.target.value)}
                      className="font-bold text-[var(--color-action)] bg-transparent border-none focus:outline-none cursor-pointer"
                    >
                      <option value="Nirama" className="bg-[var(--color-card)]">Nirama (No systemic toxins)</option>
                      <option value="Sama" className="bg-[var(--color-card)]">Sama (Active Ama present)</option>
                    </select>
                  </div>
                </div>
              </div>

              {/* Section 2: Allergy & Pregnancy Tri-State Guard (AUD-05) */}
              <div className="space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)] flex items-center gap-1.5">
                  <ShieldAlert className="w-3.5 h-3.5 text-rose-500" />
                  <span>2. Allergy &amp; Pregnancy Safety Check</span>
                </h4>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  {/* Allergy Status Control (Phase 1 2.2: No pre-populated allergens, 4-state + structured list) */}
                  <div
                    ref={allergySectionRef}
                    className={`p-4 rounded-2xl border space-y-3 ${
                      allergyStatus === "RECORDED_LIST"
                        ? "bg-rose-50 dark:bg-rose-950/30 border-rose-400"
                        : allergyStatus === "UNKNOWN" || allergyStatus === "NOT_ASSESSED"
                        ? "bg-amber-50 dark:bg-amber-950/30 border-amber-400"
                        : "bg-[var(--color-raised)]/30 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-bold text-[var(--color-text)]">Allergy Status *</span>
                        {allergyRecordedMeta?.recordedBy && (
                          <span className="ml-2 text-[10px] text-[var(--color-muted)]">
                            ({allergyRecordedMeta.recordedBy}
                            {allergyRecordedMeta.recordedAt
                              ? ` · ${new Date(allergyRecordedMeta.recordedAt).toLocaleString()}`
                              : ""}
                            )
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        {allergyAuditHistory.length > 0 && (
                          <button
                            type="button"
                            onClick={() => setShowAllergyHistory((s) => !s)}
                            className="text-[10px] font-bold text-[var(--color-action)] underline cursor-pointer"
                          >
                            Audit ({allergyAuditHistory.length})
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={allergySaving || allergyStatus === "NOT_ASSESSED"}
                          onClick={() => saveAllergiesToBackend(activePatient.uhid, true)}
                          className="px-2.5 py-1 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] text-[10px] font-bold cursor-pointer disabled:opacity-40"
                        >
                          {allergySaving ? "Saving..." : "Save Allergy"}
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {[
                        { id: "NOT_ASSESSED", label: "Not Assessed" },
                        { id: "NO_KNOWN_ALLERGIES", label: "No Known Allergies" },
                        { id: "RECORDED_LIST", label: "Confirmed Allergies" },
                        { id: "UNKNOWN", label: "Unable to Confirm" },
                      ].map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => {
                            setAllergyStatus(opt.id as any);
                            if (opt.id === "RECORDED_LIST" && allergiesList.length === 0) {
                              setAllergiesList([
                                {
                                  allergen_type: "SUBSTANCE",
                                  allergen_code: "",
                                  allergen_name: "",
                                  reaction: "",
                                  severity: "MODERATE",
                                  reaction_notes: "",
                                },
                              ]);
                            }
                          }}
                          className={`px-2.5 py-1 rounded-xl font-bold transition-all cursor-pointer ${
                            allergyStatus === opt.id
                              ? opt.id === "RECORDED_LIST"
                                ? "bg-rose-600 text-white"
                                : opt.id === "NO_KNOWN_ALLERGIES"
                                ? "bg-emerald-600 text-white"
                                : "bg-amber-600 text-white"
                              : "bg-[var(--color-raised)] text-[var(--color-muted)] border border-[var(--color-border)]"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>

                    {allergyStatus === "RECORDED_LIST" && (
                      <div className="space-y-2 pt-1">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-semibold text-rose-800 dark:text-rose-300">
                            Structured Confirmed Allergens:
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              setAllergiesList((prev) => [
                                ...prev,
                                {
                                  allergen_type: "SUBSTANCE",
                                  allergen_code: "",
                                  allergen_name: "",
                                  reaction: "",
                                  severity: "MODERATE",
                                  reaction_notes: "",
                                },
                              ])
                            }
                            className="text-[11px] font-bold text-[var(--color-action)] hover:underline flex items-center gap-0.5 cursor-pointer"
                          >
                            <Plus className="w-3 h-3" /> Add Allergen
                          </button>
                        </div>

                        {allergiesList.map((al, idx) => (
                          <div
                            key={idx}
                            className="p-2.5 rounded-xl border border-rose-400/50 bg-white/80 dark:bg-slate-900/80 grid grid-cols-1 sm:grid-cols-12 gap-2 items-center"
                          >
                            <input
                              type="text"
                              placeholder="Allergen / Substance *"
                              value={al.allergen_name}
                              onChange={(e) => {
                                const val = e.target.value;
                                setAllergiesList((prev) =>
                                  prev.map((row, rIdx) =>
                                    rIdx === idx ? { ...row, allergen_name: val } : row
                                  )
                                );
                              }}
                              className="sm:col-span-4 px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                            />
                            <input
                              type="text"
                              placeholder="Reaction (e.g. Rash)"
                              value={al.reaction}
                              onChange={(e) => {
                                const val = e.target.value;
                                setAllergiesList((prev) =>
                                  prev.map((row, rIdx) =>
                                    rIdx === idx ? { ...row, reaction: val } : row
                                  )
                                );
                              }}
                              className="sm:col-span-3 px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                            />
                            <select
                              value={al.severity}
                              onChange={(e) => {
                                const val = e.target.value as any;
                                setAllergiesList((prev) =>
                                  prev.map((row, rIdx) =>
                                    rIdx === idx ? { ...row, severity: val } : row
                                  )
                                );
                              }}
                              className="sm:col-span-2 px-1.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                            >
                              <option value="MILD">Mild</option>
                              <option value="MODERATE">Moderate</option>
                              <option value="SEVERE">Severe</option>
                              <option value="LIFE_THREATENING">Critical</option>
                            </select>
                            <input
                              type="text"
                              placeholder="Notes"
                              value={al.reaction_notes}
                              onChange={(e) => {
                                const val = e.target.value;
                                setAllergiesList((prev) =>
                                  prev.map((row, rIdx) =>
                                    rIdx === idx ? { ...row, reaction_notes: val } : row
                                  )
                                );
                              }}
                              className="sm:col-span-2 px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                            />
                            <button
                              type="button"
                              onClick={() =>
                                setAllergiesList((prev) => prev.filter((_, rIdx) => rIdx !== idx))
                              }
                              className="sm:col-span-1 p-1 text-rose-500 hover:bg-rose-500/10 rounded cursor-pointer flex justify-center"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    {(allergyStatus === "NOT_ASSESSED" || allergyStatus === "UNKNOWN") && (
                      <p className="text-[11px] text-amber-700 dark:text-amber-300 font-medium">
                        Safety Guard: Confirm either No Known Allergies or Confirmed Allergies before signing consultation.
                      </p>
                    )}

                    {showAllergyHistory && allergyAuditHistory.length > 0 && (
                      <div className="p-2 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)] text-[10px] space-y-1 max-h-28 overflow-y-auto">
                        {allergyAuditHistory.map((h: any, idx: number) => (
                          <div key={idx} className="flex justify-between text-[var(--color-muted)]">
                            <span>
                              {h.action} ({h.recorded_by || "Clinician"})
                            </span>
                            <span className="font-mono">
                              {h.timestamp ? new Date(h.timestamp).toLocaleString() : ""}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Pregnancy Status Control */}
                  <div
                    className={`p-4 rounded-2xl border space-y-2.5 ${
                      pregnancyStatus === "PREGNANT"
                        ? "bg-rose-50 dark:bg-rose-950/30 border-rose-400"
                        : pregnancyStatus === "UNKNOWN" && isFemaleReproductiveAge
                        ? "bg-amber-50 dark:bg-amber-950/30 border-amber-400"
                        : "bg-[var(--color-raised)]/30 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[var(--color-text)]">
                        Pregnancy Status {isFemaleReproductiveAge ? "*" : "(N/A)"}
                      </span>
                      <span className="text-[10px] font-semibold text-[var(--color-muted)]">
                        {isFemaleReproductiveAge ? "Female (12–55 yrs)" : "Male / Non-applicable"}
                      </span>
                    </div>

                    {isFemaleReproductiveAge ? (
                      <div className="space-y-2">
                        <div className="flex flex-wrap gap-2">
                          {[
                            { id: "NOT_PREGNANT", label: "Not Pregnant" },
                            { id: "PREGNANT", label: "Pregnant" },
                            { id: "LACTATING", label: "Lactating" },
                            { id: "UNKNOWN", label: "Unknown" },
                          ].map((pOpt) => (
                            <button
                              key={pOpt.id}
                              type="button"
                              onClick={() => setPregnancyStatus(pOpt.id as any)}
                              className={`px-3 py-1.5 rounded-xl font-bold transition-all cursor-pointer ${
                                pregnancyStatus === pOpt.id
                                  ? pOpt.id === "PREGNANT"
                                    ? "bg-rose-600 text-white"
                                    : pOpt.id === "UNKNOWN"
                                    ? "bg-amber-600 text-white"
                                    : "bg-emerald-600 text-white"
                                  : "bg-[var(--color-raised)] text-[var(--color-muted)] border border-[var(--color-border)]"
                              }`}
                            >
                              {pOpt.label}
                            </button>
                          ))}
                        </div>

                        {pregnancyStatus === "PREGNANT" && (
                          <div className="p-2.5 rounded-xl bg-rose-100 dark:bg-rose-900/50 border border-rose-400 text-rose-900 dark:text-rose-200 text-[11px] font-semibold">
                            Contraindication Active: Strong Shodhana therapies (Vamana, Virechana, Anuvasana Basti) and emmenagogue herbs are contraindicated.
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className="text-[11px] text-[var(--color-muted)] italic pt-1">
                        Not applicable for male patients or individuals outside the reproductive age range.
                      </p>
                    )}
                  </div>
                </div>
              </div>

              {/* Section 3: Coded Ayurvedic Examination & Prior Visit Reference (AUD-06) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)]">
                    3. Ayurvedic Examination & Historical Reference (Pariksha Panel v2.0)
                  </h4>
                  <span className="text-[11px] text-[var(--color-action)] font-semibold">
                    Coded & Versioned Form
                  </span>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  {/* Active Examination Inputs */}
                  <div className="lg:col-span-2 space-y-3 text-xs">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div className="space-y-1">
                        <label className="block font-semibold text-[var(--color-text)]">Darshana (Visual Inspection)</label>
                        <textarea
                          rows={2}
                          value={darshanaNotes}
                          onChange={(e) => setDarshanaNotes(e.target.value)}
                          className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] focus:outline-none"
                        />
                      </div>
                      <div className="space-y-1">
                        <label className="block font-semibold text-[var(--color-text)]">Sparshana (Palpation & Pulse)</label>
                        <textarea
                          rows={2}
                          value={sparshanaNotes}
                          onChange={(e) => setSparshanaNotes(e.target.value)}
                          className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] focus:outline-none"
                        />
                      </div>
                      <div className="space-y-1">
                        <label className="block font-semibold text-[var(--color-text)]">Prashna (History & Sleep)</label>
                        <textarea
                          rows={2}
                          value={prashnaNotes}
                          onChange={(e) => setPrashnaNotes(e.target.value)}
                          className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] focus:outline-none"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 pt-1">
                      <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/30 flex items-center justify-between">
                        <span className="font-semibold text-[var(--color-text)]">Nadi Pariksha:</span>
                        <select
                          value={nadiExam}
                          onChange={(e) => setNadiExam(e.target.value)}
                          className="font-bold text-[var(--color-action)] bg-transparent border-none focus:outline-none cursor-pointer"
                        >
                          <option value="vata" className="bg-[var(--color-card)]">Vata (Sarpa / Serpentine)</option>
                          <option value="pitta" className="bg-[var(--color-card)]">Pitta (Manduka / Frog)</option>
                          <option value="kapha" className="bg-[var(--color-card)]">Kapha (Hamsa / Swan)</option>
                          <option value="dvandva" className="bg-[var(--color-card)]">Dvandvaja (Dual Dosha)</option>
                          <option value="sannipata" className="bg-[var(--color-card)]">Sannipata (Tri-dosha)</option>
                        </select>
                      </div>

                      <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/30 flex items-center justify-between">
                        <span className="font-semibold text-[var(--color-text)]">Jihva Pariksha:</span>
                        <select
                          value={jihvaExam}
                          onChange={(e) => setJihvaExam(e.target.value)}
                          className="font-bold text-[var(--color-action)] bg-transparent border-none focus:outline-none cursor-pointer"
                        >
                          <option value="niraama" className="bg-[var(--color-card)]">Niraama (Clean / Pink)</option>
                          <option value="saama" className="bg-[var(--color-card)]">Saama (Coated / White)</option>
                          <option value="ruksha" className="bg-[var(--color-card)]">Ruksha (Dry / Fissured)</option>
                          <option value="rakta" className="bg-[var(--color-card)]">Raktavarna (Red / Inflamed)</option>
                        </select>
                      </div>
                    </div>
                  </div>

                  {/* Real Prior Visit Findings Side-by-Side (Phase 1 2.3 — Never Copied Forward) */}
                  <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/20 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 font-bold text-[var(--color-text)]">
                        <Clock className="w-3.5 h-3.5 text-[var(--color-muted)]" />
                        <span>Prior Visit Findings (Reference Only)</span>
                      </div>
                      {patientHistory?.total_visits > 0 && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-[var(--color-card)] border border-[var(--color-border)]">
                          {patientHistory.total_visits} past {patientHistory.total_visits === 1 ? "visit" : "visits"}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-[var(--color-muted)]">
                      Saved database records shown side-by-side; never copied forward into active note.
                    </p>
                    {historyLoading ? (
                      <div className="text-[11px] text-[var(--color-muted)] py-3">Loading clinical history...</div>
                    ) : !patientHistory?.visits?.length ? (
                      <div className="p-3 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)] text-[11px] text-[var(--color-muted)]">
                        No previous clinical visits available.
                      </div>
                    ) : (
                      <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                        {patientHistory.visits.map((hv: any) => (
                          <div
                            key={hv.visit_id}
                            className="p-2.5 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)] space-y-1 text-[11px]"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-[var(--color-text)]">
                                {hv.visit_date ? new Date(hv.visit_date).toLocaleDateString() : hv.visit_id}
                              </span>
                              <button
                                type="button"
                                onClick={() => setSelectedHistoryVisit(hv)}
                                className="text-[10px] font-bold text-[var(--color-action)] underline cursor-pointer"
                              >
                                Inspect Details
                              </button>
                            </div>
                            {hv.vitals && (
                              <div className="text-[var(--color-muted)]">
                                BP {hv.vitals.systolic_bp ?? "—"}/{hv.vitals.diastolic_bp ?? "—"} · Pulse {hv.vitals.pulse_bpm ?? "—"}
                              </div>
                            )}
                            <div>
                              <span className="text-[var(--color-muted)]">Dx: </span>
                              <span className="font-semibold text-[var(--color-text)]">
                                {hv.diagnoses?.map((d: any) => d.name || d.code).join(", ") || "—"}
                              </span>
                            </div>
                            {hv.panchakarma_courses?.length > 0 && (
                              <div className="text-[10px] text-emerald-600 dark:text-emerald-400">
                                {hv.panchakarma_courses.map((c: any) => `${c.procedure_name} (${c.completed_sittings}/${c.total_sittings})`).join(", ")}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Section 4: Validated Diagnosis Master Selection (AUD-07) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)]">
                    4. Ayurvedic Diagnosis (Nidana & Vyadhi from Master Catalogue) *
                  </h4>
                  <span className="text-[11px] text-[var(--color-muted)]">Max 1 Primary, up to 3 Secondary</span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  {/* Primary Diagnosis */}
                  <div className="space-y-1">
                    <label className="block font-semibold text-[var(--color-text)]">
                      Primary Diagnosis *
                    </label>
                    <select
                      value={primaryDiagnosis}
                      onChange={(e) => setPrimaryDiagnosis(e.target.value)}
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-bold text-xs text-[var(--color-text)] focus:outline-none cursor-pointer"
                    >
                      <option value="" className="bg-[var(--color-card)]">-- Select Primary Diagnosis --</option>
                      {diagnosesMaster.map((d) => (
                        <option key={d.code} value={d.code} className="bg-[var(--color-card)]">
                          {d.name} ({d.code})
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Secondary Diagnoses */}
                  <div className="space-y-1">
                    <label className="block font-semibold text-[var(--color-text)]">
                      Secondary Diagnoses (Optional, max 3)
                    </label>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {diagnosesMaster.filter((d) => d.code !== primaryDiagnosis).map((d) => {
                        const isSelected = secondaryDiagnoses.includes(d.code);
                        return (
                          <button
                            key={d.code}
                            type="button"
                            onClick={() => {
                              if (isSelected) {
                                setSecondaryDiagnoses((prev) => prev.filter((c) => c !== d.code));
                              } else {
                                if (secondaryDiagnoses.length >= 3) {
                                  notify("Maximum of 3 secondary diagnoses allowed.", "warning");
                                  return;
                                }
                                setSecondaryDiagnoses((prev) => [...prev, d.code]);
                              }
                            }}
                            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-all cursor-pointer ${
                              isSelected
                                ? "bg-[var(--color-action)] text-[var(--color-action-text)] border-[var(--color-action)]"
                                : "bg-[var(--color-raised)]/60 text-[var(--color-muted)] border-[var(--color-border)] hover:text-[var(--color-text)]"
                            }`}
                          >
                            {isSelected ? "✓ " : "+ "}
                            {d.name.split(" ")[0]}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>

              {/* Section 5: Panchakarma Therapy Courses */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)]">
                    5. Prescribed Panchakarma Therapy Courses
                  </h4>
                  <button
                    type="button"
                    onClick={() => {
                      const defaultProc =
                        proceduresMaster.find((p) => p.code === "KATI_BASTI") ||
                        proceduresMaster[0] || {
                          code: "KATI_BASTI",
                          name_en: "Kati Basti",
                          standard_duration_minutes: 45,
                        };
                      void loadProcedureChecklist(defaultProc.code);
                      const todayStr = new Date().toISOString().slice(0, 10);
                      const newOrderId = Date.now();
                      void loadOrderAvailability(newOrderId, defaultProc.code, todayStr, defaultProc.standard_duration_minutes || 30);
                      setTherapyOrders((prev) => [
                        ...prev,
                        {
                          id: newOrderId,
                          procedure_code: defaultProc.code,
                          procedure_name: defaultProc.name_en,
                          durationMinutes: defaultProc.standard_duration_minutes || 30,
                          sittings: 7,
                          frequency: "DAILY",
                          start_date: todayStr,
                          end_date: "",
                          preferred_start_window: "MORNING",
                          medicine_or_oil_text: "",
                          notes: "",
                          contraindications_notes: "",
                          needs_ground_floor: false,
                          preferred_slot_time: "",
                          assign_immediately: false,
                          checklist_responses: {},
                        },
                      ]);
                    }}
                    className="text-[11px] font-bold text-[var(--color-action)] hover:underline flex items-center gap-1 cursor-pointer"
                  >
                    <Plus className="w-3 h-3" />
                    <span>Add Panchakarma Course</span>
                  </button>
                </div>

                {therapyOrders.length === 0 ? (
                  <p className="text-xs text-[var(--color-muted)] italic">
                    No Panchakarma therapy prescribed for this visit. Click &quot;Add Panchakarma Course&quot; to order.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {therapyOrders.map((th) => {
                      const checklist = checklistByProcedure[th.procedure_code] || [];
                      return (
                        <div
                          key={th.id}
                          className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2 flex-1">
                              <select
                                aria-label="Panchakarma Procedure"
                                value={th.procedure_code}
                                onChange={(e) => {
                                  const code = e.target.value;
                                  const proc = proceduresMaster.find((p) => p.code === code);
                                  void loadProcedureChecklist(code);
                                  setTherapyOrders((prev) =>
                                    prev.map((item) =>
                                      item.id === th.id
                                        ? {
                                            ...item,
                                            procedure_code: code,
                                            procedure_name: proc?.name_en || code,
                                            durationMinutes: proc?.standard_duration_minutes || 45,
                                            checklist_responses: {},
                                          }
                                        : item
                                    )
                                  );
                                }}
                                className="flex-1 px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-bold"
                              >
                                {proceduresMaster.length > 0 ? (
                                  proceduresMaster.map((p) => (
                                    <option key={p.code} value={p.code}>
                                      {p.name_en} ({p.standard_duration_minutes || 45} mins)
                                    </option>
                                  ))
                                ) : (
                                  <option value={th.procedure_code}>{th.procedure_name || th.procedure_code}</option>
                                )}
                              </select>
                              <span className="font-mono text-[11px] font-bold text-[var(--color-action)] whitespace-nowrap">
                                {th.durationMinutes} mins
                              </span>
                            </div>
                            <button
                              type="button"
                              onClick={() => setTherapyOrders((prev) => prev.filter((item) => item.id !== th.id))}
                              className="p-1.5 text-rose-500 hover:bg-rose-500/10 rounded-lg cursor-pointer"
                              title="Remove therapy course"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>

                          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Sittings</span>
                              <input
                                type="number"
                                min={1}
                                max={60}
                                value={th.sittings}
                                onChange={(e) => {
                                  const val = Math.max(1, Math.min(60, Number(e.target.value) || 1));
                                  setTherapyOrders((prev) => prev.map((it) => (it.id === th.id ? { ...it, sittings: val } : it)));
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                              />
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Frequency</span>
                              <select
                                value={th.frequency}
                                onChange={(e) => {
                                  const freq = e.target.value as "DAILY" | "ALTERNATE_DAY" | "WEEKLY";
                                  setTherapyOrders((prev) => prev.map((it) => (it.id === th.id ? { ...it, frequency: freq } : it)));
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              >
                                <option value="DAILY">Daily</option>
                                <option value="ALTERNATE_DAY">Alternate Day</option>
                                <option value="WEEKLY">Weekly</option>
                              </select>
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Preferred Window</span>
                              {pkAvailByOrder[th.id]?.patient_availability?.preferred_start_time ? (
                                <div className="w-full px-2.5 py-1.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-300 text-xs font-semibold">
                                  Patient: {pkAvailByOrder[th.id].patient_availability.preferred_start_time}–{pkAvailByOrder[th.id].patient_availability.preferred_end_time}
                                </div>
                              ) : (
                                <select
                                  value={th.preferred_start_window}
                                  onChange={(e) => {
                                    const win = e.target.value;
                                    setTherapyOrders((prev) =>
                                      prev.map((it) => (it.id === th.id ? { ...it, preferred_start_window: win } : it))
                                    );
                                  }}
                                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                                >
                                  <option value="MORNING">Morning (08:00–12:00)</option>
                                  <option value="AFTERNOON">Afternoon (12:00–16:30)</option>
                                  <option value="ANY">Flexible / Any</option>
                                </select>
                              )}
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Start Date</span>
                              <input
                                type="date"
                                value={th.start_date}
                                onChange={(e) => {
                                  const d = e.target.value;
                                  setTherapyOrders((prev) =>
                                    prev.map((it) =>
                                      it.id === th.id ? { ...it, start_date: d, preferred_slot_time: "" } : it
                                    )
                                  );
                                  if (d) void loadOrderAvailability(th.id, th.procedure_code, d, th.durationMinutes);
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              />
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Therapy Time (mins)</span>
                              <input
                                type="number"
                                min={10}
                                max={120}
                                value={th.durationMinutes || 30}
                                onChange={(e) => {
                                  const dMins = Math.max(10, Math.min(120, Number(e.target.value) || 30));
                                  setTherapyOrders((prev) =>
                                    prev.map((it) =>
                                      it.id === th.id ? { ...it, durationMinutes: dMins, preferred_slot_time: "" } : it
                                    )
                                  );
                                  void loadOrderAvailability(th.id, th.procedure_code, th.start_date, dMins);
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              />
                            </label>
                          </div>

                          {/* Live 6-Room Panchakarma Scheduling Availability Box */}
                          {(() => {
                            const avail = pkAvailByOrder[th.id];
                            return (
                              <div className="p-3.5 rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] space-y-2.5">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div className="text-sm font-bold text-[var(--color-text)] flex flex-wrap items-center gap-2">
                                    <span>Live 6-Room Panchakarma Schedule</span>
                                    {avail?.hospital_timings && (
                                      <span className="text-xs font-normal text-[var(--color-muted)]">
                                        Hours: {avail.hospital_timings.open_time}–{avail.hospital_timings.close_time}
                                        {avail.hospital_timings.break_start ? ` · Break: ${avail.hospital_timings.break_start}–${avail.hospital_timings.break_end}` : ""}
                                        {` · ${avail.summary?.open_time_windows ?? 0} open slot(s) · ${avail.summary?.booked_sessions_today ?? 0} booked today`}
                                      </span>
                                    )}
                                  </div>
                                  <button
                                    type="button"
                                    disabled={pkAvailLoadingId === th.id}
                                    onClick={() => loadOrderAvailability(th.id, th.procedure_code, th.start_date, th.durationMinutes)}
                                    className="px-3 py-1.5 rounded-lg bg-[var(--color-raised)] border border-[var(--color-border)] text-xs font-bold cursor-pointer"
                                  >
                                    {pkAvailLoadingId === th.id ? "Checking..." : "Check Open Slots"}
                                  </button>
                                </div>

                                {/* Patient Availability — always visible for the doctor to update mid-consultation */}
                                {(() => {
                                  const WEEK_ORDER = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];
                                  const savedDaysRaw: string[] = avail?.patient_availability?.available_days || [];
                                  const savedDaysSorted = [...savedDaysRaw].sort(
                                    (a, b) => WEEK_ORDER.indexOf(a.toUpperCase()) - WEEK_ORDER.indexOf(b.toUpperCase())
                                  );
                                  const isEditing = editingPatPrefOrderId === th.id;
                                  return (
                                    <div className="space-y-2">
                                      <div className="text-xs text-emerald-400 flex flex-wrap items-center gap-2">
                                        <span>
                                          Patient Pref:{" "}
                                          <strong>
                                            {savedDaysSorted.length > 0 ? savedDaysSorted.join(", ") : "Not set yet"}
                                          </strong>
                                          {avail?.patient_availability?.preferred_start_time
                                            ? ` · ${avail.patient_availability.preferred_start_time}–${avail.patient_availability.preferred_end_time}`
                                            : ""}
                                        </span>
                                        <button
                                          type="button"
                                          onClick={() => {
                                            if (isEditing) {
                                              setEditingPatPrefOrderId(null);
                                            } else {
                                              setPatPrefDays(
                                                savedDaysSorted.length > 0
                                                  ? savedDaysSorted
                                                  : ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
                                              );
                                              setPatPrefStart(avail?.patient_availability?.preferred_start_time || "08:00");
                                              setPatPrefEnd(avail?.patient_availability?.preferred_end_time || "12:00");
                                              setEditingPatPrefOrderId(th.id);
                                            }
                                          }}
                                          className="px-2 py-0.5 rounded-md bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-text)] text-xs font-semibold cursor-pointer hover:border-emerald-500"
                                        >
                                          {isEditing ? "Hide" : "Edit Days & Hours"}
                                        </button>
                                        {(avail?.next_matching_dates?.length ?? 0) > 0 && (
                                          <span className="inline-flex flex-wrap items-center gap-1.5">
                                            {avail.next_matching_dates.slice(0, 4).map((d: any) => (
                                              <button
                                                key={d.date}
                                                type="button"
                                                onClick={() => {
                                                  setTherapyOrders((prev) =>
                                                    prev.map((it) =>
                                                      it.id === th.id ? { ...it, start_date: d.date, preferred_slot_time: "" } : it
                                                    )
                                                  );
                                                  void loadOrderAvailability(th.id, th.procedure_code, d.date, th.durationMinutes);
                                                }}
                                                className="px-2 py-1 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-semibold cursor-pointer"
                                              >
                                                {d.label}
                                              </button>
                                            ))}
                                          </span>
                                        )}
                                      </div>
                                      {isEditing && (
                                        <div className="p-2.5 rounded-xl bg-[var(--color-raised)] border border-emerald-500/30 space-y-2 text-xs">
                                          <div className="text-[11px] text-[var(--color-muted)]">
                                            Update only if the patient changed their mind during consultation (syncs to Patient Portal &amp; notifies Supervisor).
                                          </div>
                                          <div className="flex flex-wrap gap-1.5">
                                            {WEEK_ORDER.map((day) => {
                                              const on = patPrefDays.includes(day);
                                              return (
                                                <button
                                                  key={day}
                                                  type="button"
                                                  onClick={() =>
                                                    setPatPrefDays((prev) =>
                                                      prev.includes(day) ? prev.filter((x) => x !== day) : [...prev, day]
                                                    )
                                                  }
                                                  className={`px-2.5 py-1 rounded-md text-xs font-bold border cursor-pointer ${
                                                    on
                                                      ? "bg-emerald-600 text-white border-emerald-500"
                                                      : "bg-[var(--color-card)] text-[var(--color-muted)] border-[var(--color-border)]"
                                                  }`}
                                                >
                                                  {day}
                                                </button>
                                              );
                                            })}
                                          </div>
                                          <div className="flex flex-wrap items-center gap-2">
                                            <label className="flex items-center gap-1.5">
                                              <span className="text-[var(--color-muted)] font-semibold">From</span>
                                              <input
                                                type="time"
                                                value={patPrefStart}
                                                onChange={(e) => setPatPrefStart(e.target.value)}
                                                className="px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                                              />
                                            </label>
                                            <label className="flex items-center gap-1.5">
                                              <span className="text-[var(--color-muted)] font-semibold">To</span>
                                              <input
                                                type="time"
                                                value={patPrefEnd}
                                                onChange={(e) => setPatPrefEnd(e.target.value)}
                                                className="px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                                              />
                                            </label>
                                            <button
                                              type="button"
                                              disabled={patPrefSaving}
                                              onClick={() => void handleSavePatientPref(th)}
                                              className="px-3 py-1 rounded-lg bg-emerald-600 text-white font-bold cursor-pointer disabled:opacity-60"
                                            >
                                              {patPrefSaving ? "Saving..." : "Save & Refresh Slots"}
                                            </button>
                                          </div>
                                        </div>
                                      )}
                                    </div>
                                  );
                                })()}

                                {avail?.availability_warning && (
                                  <div className="text-xs text-amber-300 bg-amber-500/15 border border-amber-500/30 rounded-lg px-2.5 py-1.5">
                                    {avail.availability_warning}
                                  </div>
                                )}

                                {(() => {
                                  const allSlots: any[] = avail?.slots || [];
                                  const hasPatPref = Boolean(avail?.patient_availability?.preferred_start_time);
                                  const visibleSlots = hasPatPref
                                    ? allSlots.filter((sl: any) => sl.matches_patient_pref !== false)
                                    : allSlots.filter((sl: any) => {
                                        if (th.preferred_start_window === "MORNING") return sl.start_time < "12:00";
                                        if (th.preferred_start_window === "AFTERNOON") return sl.start_time >= "12:00";
                                        return true;
                                      });

                                  // Preview upcoming sitting dates from Start Date + Frequency + Sittings + Patient's allowed days
                                  const sittingDatesPreview: string[] = [];
                                  if (th.start_date && th.sittings > 0) {
                                    const stepDays = th.frequency === "WEEKLY" ? 7 : th.frequency === "ALTERNATE_DAY" ? 2 : 1;
                                    const allowedDaySet = new Set<string>(
                                      (avail?.patient_availability?.available_days || []).map((d: string) => d.toUpperCase())
                                    );
                                    const dayNames = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
                                    const cur = new Date(`${th.start_date}T00:00:00`);
                                    let guard = 0;
                                    while (sittingDatesPreview.length < Math.min(th.sittings, 10) && guard < 180) {
                                      guard++;
                                      const dayCode = dayNames[cur.getDay()];
                                      if (allowedDaySet.size === 0 || allowedDaySet.has(dayCode)) {
                                        sittingDatesPreview.push(
                                          cur.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })
                                        );
                                        cur.setDate(cur.getDate() + stepDays);
                                      } else {
                                        cur.setDate(cur.getDate() + 1);
                                      }
                                    }
                                  }

                                  if (visibleSlots.length > 0) {
                                    return (
                                      <div className="space-y-2">
                                        <div className="flex flex-wrap gap-2 max-h-44 overflow-y-auto">
                                          {visibleSlots.map((sl: any) => {
                                            const isPicked = th.preferred_slot_time === sl.start_time;
                                            const rangeLabel = sl.room_block_end_time
                                              ? `${sl.start_time}–${sl.room_block_end_time}`
                                              : sl.start_time;
                                            return (
                                              <button
                                                key={sl.start_time}
                                                type="button"
                                                onClick={() =>
                                                  setTherapyOrders((prev) =>
                                                    prev.map((it) =>
                                                      it.id === th.id
                                                        ? {
                                                            ...it,
                                                            preferred_slot_time: isPicked ? "" : sl.start_time,
                                                            preferred_start_window: sl.period,
                                                            assign_immediately: !isPicked,
                                                          }
                                                        : it
                                                    )
                                                  )
                                                }
                                                className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold border cursor-pointer ${
                                                  isPicked
                                                    ? "bg-emerald-600 text-white border-emerald-500"
                                                    : "bg-[var(--color-raised)] text-[var(--color-text)] border-[var(--color-border)] hover:border-emerald-500"
                                                }`}
                                              >
                                                {rangeLabel} ({sl.available_room_count} rm free)
                                              </button>
                                            );
                                          })}
                                        </div>
                                        {th.preferred_slot_time && (
                                          <div className="text-xs text-emerald-500 font-semibold">
                                            {(() => {
                                              const picked = visibleSlots.find((s: any) => s.start_time === th.preferred_slot_time);
                                              const label = picked?.room_block_end_time
                                                ? `${picked.start_time}–${picked.room_block_end_time}`
                                                : th.preferred_slot_time;
                                              return `Selected ${label} — will auto-reserve an open room & therapist and update the Supervisor when consultation is signed!`;
                                            })()}
                                          </div>
                                        )}
                                        {sittingDatesPreview.length > 0 && (
                                          <div className="text-xs text-[var(--color-muted)]">
                                            <strong className="text-[var(--color-text)]">
                                              Planned Sittings ({th.frequency === "WEEKLY" ? "Weekly" : th.frequency === "ALTERNATE_DAY" ? "Alternate Day" : "Daily"} · {th.sittings} total):
                                            </strong>{" "}
                                            {sittingDatesPreview.join(" · ")}
                                            {th.sittings > 10 ? ` … (+${th.sittings - 10} more)` : ""}
                                          </div>
                                        )}
                                      </div>
                                    );
                                  }
                                  if (avail) {
                                    return (
                                      <div className="text-xs text-amber-400">
                                        {hasPatPref
                                          ? `No open room slots fit the patient's window (${avail.patient_availability.preferred_start_time}–${avail.patient_availability.preferred_end_time}) for ${th.durationMinutes} min therapy on ${th.start_date}. Click Edit Days & Hours to adjust or pick another date.`
                                          : `No open slots match on ${th.start_date}. Supervisor will propose the earliest available slot after sign-off.`}
                                      </div>
                                    );
                                  }
                                  return null;
                                })()}
                              </div>
                            );
                          })()}

                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Medicated Oil / Taila / Kvatha</span>
                              <input
                                type="text"
                                placeholder="e.g., Mahanarayana Taila 200ml"
                                value={th.medicine_or_oil_text}
                                onChange={(e) => {
                                  const v = e.target.value;
                                  setTherapyOrders((prev) =>
                                    prev.map((it) => (it.id === th.id ? { ...it, medicine_or_oil_text: v } : it))
                                  );
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              />
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Special Instructions</span>
                              <input
                                type="text"
                                placeholder="Supervisor / Therapist clinical guidance..."
                                value={th.notes}
                                onChange={(e) => {
                                  const v = e.target.value;
                                  setTherapyOrders((prev) => prev.map((it) => (it.id === th.id ? { ...it, notes: v } : it)));
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              />
                            </label>
                            <label className="space-y-1">
                              <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Contraindications / Precautions</span>
                              <input
                                type="text"
                                placeholder="e.g., Monitor BP pre-procedure..."
                                value={th.contraindications_notes}
                                onChange={(e) => {
                                  const v = e.target.value;
                                  setTherapyOrders((prev) =>
                                    prev.map((it) => (it.id === th.id ? { ...it, contraindications_notes: v } : it))
                                  );
                                }}
                                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                              />
                            </label>
                          </div>

                          {checklist.length > 0 && (
                            <div className="pt-2 border-t border-[var(--color-border)] space-y-1.5">
                              <div className="text-[10px] font-bold uppercase tracking-wider text-[var(--color-muted)]">
                                Procedure Fitness Checklist ({checklist.length})
                              </div>
                              {checklist.map((q) => {
                                const val = th.checklist_responses?.[q.id];
                                return (
                                  <div
                                    key={q.id}
                                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)]/70"
                                  >
                                    <span className="text-[11px] text-[var(--color-text)]">
                                      {q.question_text_en}
                                      {q.is_absolute_contraindication && (
                                        <span className="ml-1.5 text-[9px] font-bold px-1.5 py-0.5 rounded bg-rose-500/10 text-rose-500 uppercase">
                                          Critical Screen
                                        </span>
                                      )}
                                    </span>
                                    <div className="flex items-center gap-1.5 shrink-0">
                                      <button
                                        type="button"
                                        onClick={() =>
                                          setTherapyOrders((prev) =>
                                            prev.map((it) =>
                                              it.id === th.id
                                                ? { ...it, checklist_responses: { ...it.checklist_responses, [q.id]: true } }
                                                : it
                                            )
                                          )
                                        }
                                        className={`px-2 py-1 rounded-lg text-[10px] font-bold cursor-pointer ${
                                          val === true
                                            ? "bg-emerald-600 text-white"
                                            : "bg-[var(--color-raised)] text-[var(--color-muted)]"
                                        }`}
                                      >
                                        Fit / Clear
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() =>
                                          setTherapyOrders((prev) =>
                                            prev.map((it) =>
                                              it.id === th.id
                                                ? { ...it, checklist_responses: { ...it.checklist_responses, [q.id]: false } }
                                                : it
                                            )
                                          )
                                        }
                                        className={`px-2 py-1 rounded-lg text-[10px] font-bold cursor-pointer ${
                                          val === false
                                            ? "bg-rose-600 text-white"
                                            : "bg-[var(--color-raised)] text-[var(--color-muted)]"
                                        }`}
                                      >
                                        Contraindicated
                                      </button>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : (
            /* Waiting Queue Table */
            <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-bold text-sm text-[var(--color-text)]">
                    {tr("doctor.waiting_title", "Waiting for Consultation")} ({patientQueue.length})
                  </h3>
                  <p className="text-xs text-[var(--color-muted)]">
                    {tr("doctor.waiting_sub", "Patients checked in at reception and assigned to your OPD room.")}
                  </p>
                </div>
              </div>

              {patientQueue.length === 0 ? (
                <EmptyView
                  title={tr("doctor.no_waiting_title", "No patients waiting")}
                  description={tr("doctor.no_waiting_desc", "All checked-in patients have been consulted. New arrivals will appear here.")}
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
                        <th className="p-3">Chief Complaint</th>
                        <th className="p-3">Wait Time</th>
                        <th className="p-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)]">
                      {patientQueue.map((p) => (
                        <tr key={p.id} className="hover:bg-[var(--color-raised)]/40 transition-colors">
                          <td className="p-3 font-mono font-bold text-[var(--color-action)] text-sm">
                            {p.token}
                          </td>
                          <td className="p-3 font-bold text-[var(--color-text)]">
                            <div className="flex items-center gap-2">
                              <span>{p.name}</span>
                            </div>
                          </td>
                          <td className="p-3 text-[var(--color-muted)]">{renderVerhoeffUhid(p.uhid)}</td>
                          <td className="p-3 text-[var(--color-muted)]">
                            {p.age} yrs · {p.gender}
                          </td>
                          <td className="p-3 text-[var(--color-text)]">{p.chiefComplaint}</td>
                          <td className="p-3 text-[var(--color-muted)]">{p.waitTime}</td>
                          <td className="p-3 text-right">
                            <button
                              type="button"
                              disabled={callingPatientId === p.id}
                              onClick={() => handleExamine(p)}
                              className="px-3 py-1 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer inline-flex items-center gap-1 disabled:opacity-50"
                            >
                              <span>
                                {callingPatientId === p.id
                                  ? "Claiming..."
                                  : p.status === "In Consultation"
                                    ? "Resume"
                                    : "Examine"}
                              </span>
                              <ChevronRight className="w-3 h-3" />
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
        </div>
      )}

      {/* Tab 2: Signed & To Sign (PG Co-sign Workflow - AUD-08) */}
      {activeTab === "to_sign" && (
        <div className="space-y-6">
          {/* Section A: Pending Faculty Co-Sign (PG Scholar / Intern Notes) */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)] flex items-center gap-2">
                  <Lock className="w-4 h-4 text-amber-500" />
                  <span>Pending Faculty Co-Sign ({pendingFacultyItems.length})</span>
                </h3>
                <p className="text-xs text-[var(--color-muted)]">
                  Consultation notes signed by PG Residents and Interns requiring Faculty confirmation.
                </p>
              </div>
            </div>

            {pendingFacultyItems.length === 0 ? (
              <EmptyView
                title="No notes pending faculty co-sign"
                description="All junior doctor consultations have been reviewed and co-signed."
              />
            ) : (
              <div className="space-y-3">
                {pendingFacultyItems.map((item) => (
                  <div
                    key={item.consultation_id}
                    className="p-4 rounded-2xl border border-amber-500/40 bg-amber-500/5 flex flex-col md:flex-row md:items-center justify-between gap-4 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-sm text-[var(--color-text)]">{item.patient_name}</span>
                        <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-700 dark:text-amber-300 font-bold text-[10px]">
                          PENDING FACULTY CO-SIGN
                        </span>
                      </div>
                      <p className="text-[11px] text-[var(--color-muted)]">
                        UHID: {renderVerhoeffUhid(item.patient_uhid)} · Primary Diagnosis: {item.diagnoses}
                      </p>
                      <p className="text-[11px] text-[var(--color-muted)]">
                        Examining Resident: <span className="font-semibold text-[var(--color-text)]">{item.doctor_name}</span> ({item.doctor_designation}) · Submitted at {item.submitted_at}
                      </p>
                    </div>

                    <div className="flex items-center gap-2 self-end md:self-auto">
                      <button
                        type="button"
                        onClick={() => handleFacultyCoSign(item)}
                        className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs shadow-xs flex items-center gap-1.5 cursor-pointer"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Faculty Co-Sign & Seal</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Section B: Signed Prescriptions Archive */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Completed & Signed Consultations Archive ({signedConsultations.length})
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Prescriptions ready for pharmacy dispensing and Panchakarma scheduling.
              </p>
            </div>

            {signedConsultations.length === 0 ? (
              <EmptyView
                title="No completed consultations yet"
                description="Consultations signed during this session will be archived here for reference and reprinting."
              />
            ) : (
              <div className="space-y-3">
                {signedConsultations.map((sc, i) => (
                  <div
                    key={i}
                    className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-sm text-[var(--color-text)]">{sc.patientName}</span>
                        <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 font-bold text-[10px]">
                          SIGNED
                        </span>
                      </div>
                      <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                        Diagnosis: {sc.diagnosis} · UHID: {renderVerhoeffUhid(sc.uhid)} · Signed at {sc.signedAt}
                      </p>
                      <p className="text-[10px] text-[var(--color-muted)]">
                        {sc.therapiesCount} Panchakarma therapy course(s) ordered
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {sc.visit_id && (
                        <button
                          type="button"
                          onClick={() => handlePrintVisitSummary(sc.visit_id, sc.patientName)}
                          className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-semibold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          <span>Visit Summary</span>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 4: Panchakarma Progress Dashboard (3.12) */}
      {activeTab === "panchakarma_progress" && (
        <div className="space-y-4">
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)] flex items-center gap-2">
                  <Activity className="w-4 h-4 text-[var(--color-action)]" />
                  <span>Panchakarma Therapy Progress &amp; Course Orders</span>
                </h3>
                <p className="text-xs text-[var(--color-muted)] mt-0.5">
                  Live course scheduling, sitting completion, holds, missed appointments, adverse flags, and Supervisor clarification requests.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {(["ALL", "MINE", "ALERTS"] as const).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setPkFilterMode(mode)}
                    className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                      pkFilterMode === mode
                        ? "bg-[var(--color-action)] text-[var(--color-action-text)]"
                        : "bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                    }`}
                  >
                    {mode === "ALL" ? "All Courses" : mode === "MINE" ? "My Ordered Courses" : "Clarifications & Alerts"}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={fetchPanchakarmaCourses}
                  className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-bold flex items-center gap-1 cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${panchakarmaLoading ? "animate-spin" : ""}`} />
                  <span>Refresh</span>
                </button>
              </div>
            </div>

            {(() => {
              const filteredCourses =
                pkFilterMode === "ALERTS"
                  ? panchakarmaCourses.filter(
                      (c) =>
                        c.status === "CLARIFICATION_REQUESTED" ||
                        c.status === "HOLD" ||
                        c.status === "PARTIAL" ||
                        (c.missed_sittings || 0) > 0 ||
                        (c.hold_sittings || 0) > 0 ||
                        (c.sessions || []).some((s: any) => (s.adverse_events || []).length > 0)
                    )
                  : panchakarmaCourses;

              if (panchakarmaLoading && panchakarmaCourses.length === 0) {
                return <div className="py-8 text-center text-xs text-[var(--color-muted)]">Loading Panchakarma courses...</div>;
              }
              if (filteredCourses.length === 0) {
                return (
                  <EmptyView
                    title="No Panchakarma courses match this filter"
                    description="Prescribe and sign a Panchakarma Therapy Order inside a consultation to initiate Supervisor scheduling."
                  />
                );
              }
              return (
                <div className="space-y-3">
                  {filteredCourses.map((c) => {
                    const isExpanded = expandedCourseId === c.course_id;
                    const isEditing = editingCourseId === c.course_id;
                    const pct = c.total_sittings > 0 ? Math.round(((c.completed_sittings || 0) / c.total_sittings) * 100) : 0;
                    const canModify = c.completed_sittings === 0 && c.status !== "CANCELLED" && c.status !== "COMPLETED";
                    return (
                      <div
                        key={c.course_id}
                        className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-3 text-xs"
                      >
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-bold text-sm text-[var(--color-text)]">{c.patient_name || c.patient_uhid}</span>
                              <span className="font-mono text-[11px] text-[var(--color-muted)]">{renderVerhoeffUhid(c.patient_uhid)}</span>
                              <span className="px-2 py-0.5 rounded-full font-bold text-[10px] bg-[var(--color-action)]/15 text-[var(--color-action)]">
                                {c.procedure_name || c.procedure_code}
                              </span>
                              <span
                                className={`px-2 py-0.5 rounded-full font-bold text-[10px] uppercase ${
                                  c.status === "COMPLETED"
                                    ? "bg-emerald-500/15 text-emerald-500"
                                    : c.status === "CLARIFICATION_REQUESTED" || c.status === "HOLD" || c.status === "PARTIAL"
                                      ? "bg-amber-500/15 text-amber-500"
                                      : c.status === "CANCELLED"
                                        ? "bg-rose-500/15 text-rose-500"
                                        : "bg-sky-500/15 text-sky-400"
                                }`}
                              >
                                {formatHospitalStatus(c.status)}
                              </span>
                            </div>
                            <div className="text-[11px] text-[var(--color-muted)] mt-1 flex flex-wrap gap-3">
                              <span>Course: <strong className="font-mono">{c.course_id}</strong></span>
                              <span>Ordered by: {c.doctor_name || c.doctor_id}</span>
                              <span>Frequency: {c.frequency || "DAILY"}</span>
                              {c.next_session_date && (
                                <span className="text-emerald-500 font-semibold flex items-center gap-1">
                                  <Calendar className="w-3 h-3" />
                                  Next: {c.next_session_date} {c.next_session_time || ""} ({c.next_room_name || "Room TBD"})
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-2 shrink-0">
                            <span className="font-mono font-bold text-[var(--color-text)]">
                              {c.completed_sittings}/{c.total_sittings} done · {c.scheduled_sittings} scheduled
                              {c.missed_sittings > 0 ? ` · ${c.missed_sittings} missed` : ""}
                              {c.hold_sittings > 0 ? ` · ${c.hold_sittings} hold` : ""}
                            </span>
                            {canModify && (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingCourseId(isEditing ? null : c.course_id);
                                  setEditCourseSittings(c.total_sittings || 7);
                                  setEditCourseFreq(c.frequency || "DAILY");
                                  setEditCourseNotes(c.supervisor_notes || "");
                                }}
                                className="px-2.5 py-1 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] font-bold flex items-center gap-1 cursor-pointer"
                              >
                                <Edit3 className="w-3 h-3" />
                                <span>Modify Order</span>
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => setExpandedCourseId(isExpanded ? null : c.course_id)}
                              className="px-2.5 py-1 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)] font-bold cursor-pointer"
                            >
                              {isExpanded ? "Hide Sittings" : `View Sittings (${(c.sessions || []).length})`}
                            </button>
                          </div>
                        </div>

                        <div className="w-full h-2 rounded-full bg-[var(--color-border)] overflow-hidden">
                          <div className="h-full bg-emerald-500 transition-all" style={{ width: `${pct}%` }} />
                        </div>

                        {c.clarification_notes && (
                          <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-200 flex items-start gap-2">
                            <MessageSquare className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                            <div>
                              <div className="font-bold text-[11px]">Supervisor Clarification Request:</div>
                              <div>{c.clarification_notes}</div>
                            </div>
                          </div>
                        )}

                        {isEditing && (
                          <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] space-y-2.5">
                            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                              <label className="space-y-1">
                                <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Total Sittings</span>
                                <input
                                  type="number"
                                  min={1}
                                  max={60}
                                  value={editCourseSittings}
                                  onChange={(e) => setEditCourseSittings(Math.max(1, Number(e.target.value) || 1))}
                                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                                />
                              </label>
                              <label className="space-y-1">
                                <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Frequency</span>
                                <select
                                  value={editCourseFreq}
                                  onChange={(e) => setEditCourseFreq(e.target.value)}
                                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                                >
                                  <option value="DAILY">Daily</option>
                                  <option value="ALTERNATE_DAY">Alternate Day</option>
                                  <option value="WEEKLY">Weekly</option>
                                </select>
                              </label>
                              <label className="space-y-1">
                                <span className="block text-[10px] font-bold uppercase text-[var(--color-muted)]">Reply / Supervisor Note</span>
                                <input
                                  type="text"
                                  value={editCourseNotes}
                                  onChange={(e) => setEditCourseNotes(e.target.value)}
                                  placeholder="Doctor guidance or reply..."
                                  className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                                />
                              </label>
                            </div>
                            <div className="flex flex-wrap justify-end gap-2">
                              <button
                                type="button"
                                onClick={() => handleDoctorUpdateCourse(c.course_id, { cancel: true, supervisor_notes: editCourseNotes || "Cancelled by prescribing doctor" })}
                                className="px-3 py-1.5 rounded-xl bg-rose-600 text-white font-bold cursor-pointer"
                              >
                                Cancel Course
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  handleDoctorUpdateCourse(c.course_id, {
                                    total_sittings: editCourseSittings,
                                    frequency: editCourseFreq,
                                    supervisor_notes: editCourseNotes,
                                  })
                                }
                                className="px-3 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
                              >
                                Save &amp; Resubmit to Supervisor
                              </button>
                            </div>
                          </div>
                        )}

                        {isExpanded && (
                          <div className="pt-2 border-t border-[var(--color-border)] space-y-1.5">
                            {!(c.sessions || []).length ? (
                              <div className="text-[11px] text-[var(--color-muted)] italic">
                                Awaiting Supervisor scheduling of individual therapy sittings.
                              </div>
                            ) : (
                              (c.sessions || []).map((s: any) => (
                                <div
                                  key={s.session_id}
                                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2.5 rounded-xl bg-[var(--color-card)] border border-[var(--color-border)]/70"
                                >
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="font-mono font-bold text-[var(--color-action)]">Sitting #{s.sitting_number}</span>
                                    <span>{s.session_date} · {s.start_time}–{s.end_time}</span>
                                    <span className="text-[var(--color-muted)]">
                                      Room: {s.room_name || "TBD"} · Therapist: {s.therapist_name || "TBD"} ({s.planned_duration_minutes || 30}m + {s.planned_bath_minutes ?? 10}m bath)
                                    </span>
                                    {s.therapist_progress_notes && (
                                      <span className="text-[11px] text-sky-400">
                                        · Therapist ({s.progress_rating || "ON_TRACK"}): {s.therapist_progress_notes}
                                      </span>
                                    )}
                                    {s.patient_acknowledged && (
                                      <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-500 font-bold text-[10px]">
                                        Patient Confirmed
                                      </span>
                                    )}
                                  </div>
                                  <div className="flex flex-wrap items-center gap-2">
                                    {s.hold_reason && <span className="text-amber-400 font-semibold">Hold: {s.hold_reason}</span>}
                                    {s.missed_reason && <span className="text-rose-400 font-semibold">Missed: {s.missed_reason}</span>}
                                    {(s.adverse_events || []).length > 0 && (
                                      <span className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-400 font-bold">
                                        Adverse Flag ({s.adverse_events.length})
                                      </span>
                                    )}
                                    <span className="font-bold text-[10px] px-2 py-0.5 rounded bg-[var(--color-raised)]">
                                      {formatHospitalStatus(s.status)}
                                    </span>
                                  </div>
                                </div>
                              ))
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              );
            })()}
          </div>
        </div>
      )}

      {/* Tab 5: Shuddhi & Ayush Suraksha */}
      {activeTab === "shuddhi_suraksha" && (
        <DoctorShuddhiSurakshaPanel apiBase={apiBase} deviceHeaders={deviceHeaders} />
      )}

      {/* Tab 6: IPD Admissions & Discharge Summary */}
      {activeTab === "ipd_discharge" && (
        <DoctorIpdDischargePanel apiBase={apiBase} deviceHeaders={deviceHeaders} />
      )}

      {/* Tab 3: Find Patient Directory */}
      {activeTab === "find_patient" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="space-y-1">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Search Patient Clinical Records
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              Lookup prior visits, Panchakarma therapy outcomes, and historical prescriptions.
            </p>
          </div>

          <div className="relative max-w-md">
            <input
              type="text"
              autoFocus
              placeholder="Search by patient name or UHID..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
            />
            <Search className="w-4 h-4 text-[var(--color-muted)] absolute left-3 top-2.5 pointer-events-none" />
          </div>

          {directoryLoading && directoryPatients.length === 0 ? (
            <div className="p-8 text-center text-xs text-[var(--color-muted)]">
              Searching clinical patient records...
            </div>
          ) : directoryPatients.length === 0 ? (
            <EmptyView
              title="No clinical patient records found"
              description="Checked-in and registered patients will appear here permanently."
            />
          ) : (
            <div className="space-y-2">
              {directoryPatients.map((p: any) => (
                <div
                  key={p.uhid}
                  onClick={() => openDirectoryHistory(p)}
                  className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 hover:bg-[var(--color-raised)]/80 flex items-center justify-between gap-3 text-xs cursor-pointer transition-colors"
                >
                  <div>
                    <div className="font-bold text-sm text-[var(--color-text)]">{p.name}</div>
                    <div className="text-[11px] text-[var(--color-muted)] mt-0.5">
                      UHID: <span className="font-mono">{renderVerhoeffUhid(p.uhid)}</span> · {p.age ?? "—"} yrs · {p.gender}
                      {p.village ? ` · ${p.village}` : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      openDirectoryHistory(p);
                    }}
                    className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-bold hover:bg-[var(--color-border)]/40 flex items-center gap-1.5 cursor-pointer"
                  >
                    <History className="w-3.5 h-3.5 text-[var(--color-action)]" />
                    <span>View Clinical History</span>
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Modal: Past Visit Detail Inspector */}
      {selectedHistoryVisit && (
        <div className="fixed inset-0 z-50 bg-black/65 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-base text-[var(--color-text)]">
                  Clinical Visit Record · {selectedHistoryVisit.visit_date ? new Date(selectedHistoryVisit.visit_date).toLocaleDateString() : selectedHistoryVisit.visit_id}
                </h3>
                <p className="text-[11px] text-[var(--color-muted)]">
                  Doctor: {selectedHistoryVisit.consulting_doctor_name || "OPD Physician"} · Department: {selectedHistoryVisit.department_code || "KAYACHIKITSA"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedHistoryVisit(null)}
                className="p-1.5 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {selectedHistoryVisit.vitals && (
              <div className="p-3 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)] space-y-1">
                <div className="font-bold text-[var(--color-text)]">Vitals</div>
                <div className="text-[var(--color-muted)]">
                  BP {selectedHistoryVisit.vitals.systolic_bp ?? "—"}/{selectedHistoryVisit.vitals.diastolic_bp ?? "—"} mmHg · Pulse {selectedHistoryVisit.vitals.pulse_bpm ?? "—"} bpm · Temp {selectedHistoryVisit.vitals.temperature_c ?? "—"}°C ({selectedHistoryVisit.vitals.temperature_f ?? "—"}°F) · SpO2 {selectedHistoryVisit.vitals.spo2_percent ?? "—"}% · BMI {selectedHistoryVisit.vitals.bmi ?? "—"}
                </div>
              </div>
            )}

            <div className="space-y-2">
              {selectedHistoryVisit.diagnoses?.length > 0 && (
                <div className="p-3 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)]">
                  <div className="font-bold text-[var(--color-text)]">Diagnoses</div>
                  <div>
                    {selectedHistoryVisit.diagnoses.map((d: any) => d.name || d.code).join(", ")}
                  </div>
                </div>
              )}
              {selectedHistoryVisit.examination_notes && (
                <div className="p-3 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)] whitespace-pre-line">
                  <div className="font-bold text-[var(--color-text)] mb-1">Examination Findings</div>
                  {selectedHistoryVisit.examination_notes}
                </div>
              )}
              {selectedHistoryVisit.prescriptions?.length > 0 && (
                <div className="p-3 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)] space-y-1">
                  <div className="font-bold text-[var(--color-text)]">Prescriptions</div>
                  {selectedHistoryVisit.prescriptions.map((rx: any, idx: number) => (
                    <div key={idx} className="text-[var(--color-muted)]">
                      • <strong className="text-[var(--color-text)]">{rx.medicine_name || rx.medicine_code}</strong> — {rx.dose} {rx.unit} ({rx.timing}, {rx.duration_days} days)
                    </div>
                  ))}
                </div>
              )}
              {selectedHistoryVisit.plans?.length > 0 && (
                <div className="p-3 rounded-xl bg-[var(--color-raised)]/50 border border-[var(--color-border)] space-y-1">
                  <div className="font-bold text-[var(--color-text)]">Panchakarma Plans</div>
                  {selectedHistoryVisit.plans.map((pl: any, idx: number) => (
                    <div key={idx} className="text-[var(--color-muted)]">
                      • <strong className="text-[var(--color-text)]">{pl.procedure_name || pl.procedure_code}</strong> — {pl.sittings} sittings ({pl.status})
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => handlePrintVisitSummary(selectedHistoryVisit.visit_id, activePatient?.name || directoryHistoryPatient?.name || "Patient")}
                className="px-4 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] font-bold cursor-pointer"
              >
                Print Visit Summary
              </button>
              <button
                type="button"
                onClick={() => setSelectedHistoryVisit(null)}
                className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Find Patient Directory Clinical History */}
      {directoryHistoryPatient && (
        <div className="fixed inset-0 z-50 bg-black/65 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-base text-[var(--color-text)]">
                  Clinical History — {directoryHistoryPatient.name}
                </h3>
                <p className="text-[11px] text-[var(--color-muted)]">
                  UHID: {directoryHistoryPatient.uhid} · {directoryHistoryPatient.age ?? "—"} yrs · {directoryHistoryPatient.gender}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDirectoryHistoryPatient(null)}
                className="p-1.5 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {directoryHistoryLoading ? (
              <div className="py-8 text-center text-[var(--color-muted)]">Loading longitudinal record...</div>
            ) : !directoryHistoryData?.visits?.length ? (
              <EmptyView
                title="No previous clinical visits available."
                description="This patient has no recorded prior visits or consultations yet."
              />
            ) : (
              <div className="space-y-3">
                {directoryHistoryData.visits.map((hv: any) => (
                  <div
                    key={hv.visit_id}
                    className="p-3.5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                  >
                    <div className="space-y-0.5">
                      <div className="font-bold text-[var(--color-text)]">
                        {hv.visit_date ? new Date(hv.visit_date).toLocaleDateString() : hv.visit_id} · {hv.visit_status}
                      </div>
                      <div className="text-[11px] text-[var(--color-muted)]">
                        Doctor: {hv.consulting_doctor_name || "OPD Physician"} · Dx: {hv.diagnoses?.map((d: any) => d.name || d.code).join(", ") || "Pending/None"}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setSelectedHistoryVisit(hv)}
                        className="px-3 py-1.5 rounded-lg bg-[var(--color-action)] text-[var(--color-action-text)] font-bold cursor-pointer"
                      >
                        Open Record
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Official Backend PDF Print Preview Modal */}
      <PrintPreviewModal doc={printedDoc} onClose={() => setPrintedDoc(null)} />
    </div>
  );
};
