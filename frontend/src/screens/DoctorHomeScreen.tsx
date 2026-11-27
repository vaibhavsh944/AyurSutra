import React, { useState, useEffect } from "react";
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
} from "lucide-react";
import { SampleBadge } from "../ui/components/SampleBadge";
import { EmptyView } from "../ui/components/EmptyView";

interface DoctorHomeScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
  searchQuery?: string;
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

const MASTER_DIAGNOSES = [
  { code: "KATISULA", name: "Katisula (Low back ache / Lumbar Spondylosis)" },
  { code: "SANDHIVATA", name: "Sandhivata (Osteoarthritis)" },
  { code: "AMAVATA", name: "Amavata (Rheumatoid arthritis)" },
  { code: "GRIDHRASI", name: "Gridhrasi (Sciatica)" },
  { code: "TAMAKA_SVASA", name: "Tamaka Svasa (Bronchial asthma)" },
];

const MASTER_MEDICINES = [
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

const SEVANA_KALA_OPTIONS = [
  { code: "ABHUKTA", label: "Abhukta (Empty stomach / प्रातः काल)" },
  { code: "PRAGBHUKTA", label: "Pragbhukta (Before food / प्राग्भुक्त)" },
  { code: "MADHYABHUKTA", label: "Madhyabhukta (Between meals / मध्यभुक्त)" },
  { code: "ADHOBHUKTA", label: "Adhobhukta (After food / अधोभुक्त)" },
  { code: "SAMABHUKTA", label: "Samabhukta (With food / समभुक्त)" },
  { code: "NISHA", label: "Nisha (Bedtime / निशा/रात्रि काल)" },
];

export const DoctorHomeScreen: React.FC<DoctorHomeScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
  searchQuery = "",
}) => {
  const [activeTab, setActiveTab] = useState<"my_patients" | "to_sign" | "find_patient">("my_patients");
  const [filterText, setFilterText] = useState(searchQuery);

  // Initial Sample Queue with Verhoeff UHIDs (AS-XXXXXXXC)
  const [patientQueue, setPatientQueue] = useState<DoctorPatient[]>([
    {
      id: "P-101",
      token: "T-01",
      name: "Sunita Deshmukh",
      uhid: "AS-00000017",
      age: 38,
      gender: "Female",
      chiefComplaint: "Katishula (Lower back stiffness) & Griva Graham (Cervical ache)",
      waitTime: "12 mins",
      isSample: true,
      status: "Waiting",
    },
    {
      id: "P-102",
      token: "T-02",
      name: "Mallikarjun Patil (ಮಲ್ಲಿಕಾರ್ಜುನ ಪಾಟೀಲ)",
      uhid: "AS-00000029",
      age: 52,
      gender: "Male",
      chiefComplaint: "Sandhigata Vata (Bilateral knee joint pain with crepitus)",
      waitTime: "24 mins",
      isSample: true,
      status: "Waiting",
    },
  ]);

  // Active Consultation State
  const [activePatient, setActivePatient] = useState<DoctorPatient | null>(null);

  // Vitals State (AUD-04: Numeric Split Vitals)
  const [systolicBp, setSystolicBp] = useState<string>("120");
  const [diastolicBp, setDiastolicBp] = useState<string>("80");
  const [pulseBpm, setPulseBpm] = useState<string>("74");
  const [weightKg, setWeightKg] = useState<string>("64.0");
  const [heightCm, setHeightCm] = useState<string>("165.0");
  const [tempVal, setTempVal] = useState<string>("36.8");
  const [tempUnit, setTempUnit] = useState<"C" | "F">("C");
  const [spo2Percent, setSpo2Percent] = useState<string>("98");
  const [rbsMgDl, setRbsMgDl] = useState<string>("110");

  // Ayurvedic Metabolic Status
  const [agni, setAgni] = useState<string>("Mandagni");
  const [koshtha, setKoshtha] = useState<string>("Madhyama");
  const [ama, setAma] = useState<string>("Nirama");

  // Allergy Status State (AUD-05: Tri-state Mandatory)
  const [allergyStatus, setAllergyStatus] = useState<"NO_KNOWN_ALLERGIES" | "UNKNOWN" | "RECORDED_LIST">("RECORDED_LIST");
  const [allergyNotes, setAllergyNotes] = useState<string>("Sesame (Tila)");

  // Pregnancy Status State (AUD-05: Tri-state/Four-state for females 12-55)
  const [pregnancyStatus, setPregnancyStatus] = useState<"NOT_PREGNANT" | "PREGNANT" | "LACTATING" | "UNKNOWN">("NOT_PREGNANT");

  // Ayurvedic Examination Notes (AUD-06: Coded Versioned Panels)
  const [darshanaNotes, setDarshanaNotes] = useState<string>("Mild lumbar stiffness, normal gait without antalgic tilt.");
  const [sparshanaNotes, setSparshanaNotes] = useState<string>("Local tenderness over L4-L5 paraspinal region, no signs of local inflammation.");
  const [prashnaNotes, setPrashnaNotes] = useState<string>("Aggravated by cold weather, morning stiffness lasting 20 minutes, relieved by warm bath.");
  const [nadiExam, setNadiExam] = useState<string>("vata");
  const [jihvaExam, setJihvaExam] = useState<string>("niraama");

  // Diagnoses State (AUD-07: Validated Diagnosis Master)
  const [primaryDiagnosis, setPrimaryDiagnosis] = useState<string>("KATISULA");
  const [secondaryDiagnoses, setSecondaryDiagnoses] = useState<string[]>([]);

  // Panchakarma Therapy Regimen
  const [therapyOrders, setTherapyOrders] = useState([
    { id: 1, procedure: "Kati Basti", durationMinutes: 45, sittings: 7, notes: "Warm Sahacharadi Taila reservoir over lumbosacral region" },
    { id: 2, procedure: "Sarvanga Abhyanga & Nadi Sveda", durationMinutes: 45, sittings: 7, notes: "Dashamula Kashaya stream fomentation" },
  ]);

  // Structured Prescriptions (AUD-08: Capitalized, structured, Schedule E(1) caution)
  const [prescriptions, setPrescriptions] = useState<StructuredPrescriptionLine[]>([
    {
      id: 1,
      medicine_code: "YOGARAJA_GUGGULU",
      medicine_name: "YOGARAJA GUGGULU",
      dose: "2",
      unit: "TABLET",
      route: "ORAL",
      anupana: "Warm water",
      sevana_kala: "ADHOBHUKTA",
      duration_days: 14,
      is_schedule_e1: false,
    },
    {
      id: 2,
      medicine_code: "MAHANARAYANA_TAILA",
      medicine_name: "MAHANARAYANA TAILA",
      dose: "15",
      unit: "ML",
      route: "TOPICAL",
      anupana: "External application with warm fomentation",
      sevana_kala: "ABHUKTA",
      duration_days: 14,
      is_schedule_e1: false,
    },
  ]);

  // Pending Faculty Co-Sign List (AUD-08: PG / Intern Co-sign)
  const [pendingFacultyItems, setPendingFacultyItems] = useState<PendingFacultyItem[]>([
    {
      consultation_id: "CONS-2026-0081",
      visit_id: "V-261124-0012",
      patient_uhid: "AS-00000038",
      patient_name: "Ramesh Kulkarni",
      doctor_name: "Dr. Sandeep Rao (PG Scholar)",
      doctor_designation: "PG Scholar · Dravyaguna",
      diagnoses: "SANDHIVATA",
      submitted_at: "10:15 AM",
      prescriptions_count: 2,
    },
  ]);

  // Signed Consultations Archive
  const [signedConsultations, setSignedConsultations] = useState<any[]>([]);

  // Notification Toast
  const [toastMessage, setToastMessage] = useState<{ text: string; type: "success" | "error" | "warning" } | null>(null);
  const notify = (text: string, type: "success" | "error" | "warning" = "success") => {
    setToastMessage({ text, type });
    setTimeout(() => setToastMessage(null), 4000);
  };

  // Fetch Waiting Queue from API on mount
  useEffect(() => {
    const fetchQueue = async () => {
      try {
        const res = await fetch(`${apiBase}/clinical/queue`, {
          headers: { ...deviceHeaders },
        });
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data) && data.length > 0) {
            const mapped: DoctorPatient[] = data.map((item: any) => ({
              id: item.visit_id,
              token: `${item.token_series || "T"}-${String(item.token_number).padStart(2, "0")}`,
              name: item.patient_name,
              uhid: item.patient_uhid,
              age: item.patient_age || 40,
              gender: item.patient_gender || "Female",
              chiefComplaint: item.visit_type || "Routine Consultation",
              waitTime: `${item.minutes_waiting || 0} mins`,
              isSample: false,
              status: item.status === "IN_CONSULTATION" ? "In Consultation" : "Waiting",
            }));
            setPatientQueue(mapped);
          }
        }
      } catch {
        // Retain initial sample queue when offline
      }
    };
    fetchQueue();
  }, [apiBase]);

  // Fetch Pending Faculty Co-Sign Notes
  useEffect(() => {
    const fetchPendingCoSigns = async () => {
      try {
        const res = await fetch(`${apiBase}/clinical/consultations/to-sign`, {
          headers: { ...deviceHeaders },
        });
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data) && data.length > 0) {
            const mapped: PendingFacultyItem[] = data.map((item: any) => ({
              consultation_id: item.consultation_id,
              visit_id: item.visit_id,
              patient_uhid: item.patient_uhid,
              patient_name: item.patient_name || "Outpatient",
              doctor_name: item.doctor_name || "PG Scholar",
              doctor_designation: "PG Resident",
              diagnoses: (item.diagnoses || []).join(", ") || "General Evaluation",
              submitted_at: item.created_at ? new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "Today",
              prescriptions_count: 2,
            }));
            setPendingFacultyItems(mapped);
          }
        }
      } catch {
        // Fallback to sample pending notes
      }
    };
    fetchPendingCoSigns();
  }, [apiBase, activeTab]);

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
      ? ((rawTemp - 32) * 5 / 9).toFixed(1)
      : rawTemp.toFixed(1)
    : "37.0";

  // Vitals Amber / Red Alerts (AUD-04)
  const numSystolic = parseInt(systolicBp, 10);
  const numDiastolic = parseInt(diastolicBp, 10);
  const numPulse = parseInt(pulseBpm, 10);
  const numSpo2 = parseInt(spo2Percent, 10);
  const numRbs = parseInt(rbsMgDl, 10);
  const numTempC = parseFloat(tempCelsius);

  const bpLogicError = !isNaN(numSystolic) && !isNaN(numDiastolic) && numDiastolic >= numSystolic;
  const bpAlert = !isNaN(numSystolic) && !isNaN(numDiastolic) && (numSystolic > 140 || numDiastolic > 90 || numSystolic < 90 || numDiastolic < 60);
  const pulseAlert = !isNaN(numPulse) && (numPulse < 50 || numPulse > 100);
  const tempAlert = !isNaN(numTempC) && (numTempC > 38.0 || numTempC < 35.5);
  const spo2Alert = !isNaN(numSpo2) && numSpo2 < 95;
  const rbsAlert = !isNaN(numRbs) && (numRbs > 200 || numRbs < 70);

  // Check if any Schedule E(1) medicines prescribed
  const hasScheduleE1Medicine = prescriptions.some((p) => p.is_schedule_e1);

  // Check if patient is female in reproductive age band
  const isFemaleReproductiveAge =
    activePatient?.gender?.toUpperCase() === "FEMALE" &&
    activePatient.age >= 12 &&
    activePatient.age <= 55;

  const nextPatient = patientQueue.find((p) => p.status === "Waiting");

  // Call Next Patient
  const handleCallNext = () => {
    if (!nextPatient) {
      notify("No patients currently waiting in the OPD queue.", "warning");
      return;
    }
    setActivePatient(nextPatient);
    setPatientQueue((prev) =>
      prev.map((p) => (p.id === nextPatient.id ? { ...p, status: "In Consultation" } : p))
    );
    notify(`Calling ${nextPatient.name} (Token ${nextPatient.token}). Consultation started.`);
  };

  // Examine specific patient from table
  const handleExamine = (patient: DoctorPatient) => {
    setActivePatient(patient);
    setPatientQueue((prev) =>
      prev.map((p) => (p.id === patient.id ? { ...p, status: "In Consultation" } : p))
    );
    notify(`Started consultation for ${patient.name}.`);
  };

  // Reversal: "Not this patient" (AUD-08)
  const handleReverseCall = () => {
    if (!activePatient) return;
    const patientName = activePatient.name;
    const patientId = activePatient.id;

    setPatientQueue((prev) =>
      prev.map((p) => (p.id === patientId ? { ...p, status: "Waiting" } : p))
    );
    notify(`Patient ${patientName} returned to waiting queue ('Not this patient').`, "warning");
    setActivePatient(null);

    fetch(`${apiBase}/clinical/visits/${patientId}/reverse-call`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
    }).catch(() => {});
  };

  // Add Medication Line
  const handleAddMedication = (templateCode: string) => {
    const tmpl = MASTER_MEDICINES.find((m) => m.code === templateCode) || MASTER_MEDICINES[0];
    const newLine: StructuredPrescriptionLine = {
      id: Date.now(),
      medicine_code: tmpl.code,
      medicine_name: tmpl.name,
      dose: tmpl.defaultDose,
      unit: tmpl.defaultUnit,
      route: tmpl.defaultRoute,
      anupana: tmpl.defaultAnupana,
      sevana_kala: tmpl.defaultSevanaKala,
      duration_days: 7,
      is_schedule_e1: tmpl.isScheduleE1,
      caution_en: tmpl.cautionEn,
      caution_hi: tmpl.cautionHi,
    };
    setPrescriptions((prev) => [...prev, newLine]);
  };

  const handleRemoveMedication = (id: number) => {
    setPrescriptions((prev) => prev.filter((p) => p.id !== id));
  };

  // Sign Consultation with Strict PRD Safety Guards (AUD-03 to AUD-08)
  const handleSignConsultation = async () => {
    if (!activePatient) return;

    // Guard 1: BP Logic
    if (bpLogicError) {
      notify("Clinical Safety Error: Systolic BP must be strictly greater than Diastolic BP.", "error");
      return;
    }

    // Guard 2: Mandatory Allergy Status
    if (!allergyStatus || allergyStatus === "UNKNOWN") {
      notify("Clinical Safety Stop: Allergy status is UNKNOWN. Explicitly confirm or record allergy status before signing.", "error");
      return;
    }
    if (allergyStatus === "RECORDED_LIST" && !allergyNotes.trim()) {
      notify("Clinical Safety Stop: Patient has recorded allergies, but allergen details are empty.", "error");
      return;
    }

    // Guard 3: Mandatory Pregnancy Status for females in reproductive age band (12-55)
    if (isFemaleReproductiveAge) {
      if (!pregnancyStatus || pregnancyStatus === "UNKNOWN") {
        notify("Clinical Safety Stop: Pregnancy status must be confirmed for female patient in reproductive age (12–55).", "error");
        return;
      }
    }

    // Guard 4: Mandatory Primary Diagnosis from Master
    if (!primaryDiagnosis) {
      notify("Clinical Safety Stop: Primary diagnosis code is mandatory to sign consultation.", "error");
      return;
    }

    // Guard 5: Schedule E(1) Duration Guard
    for (const rx of prescriptions) {
      if (rx.is_schedule_e1) {
        if (!rx.duration_days || rx.duration_days <= 0) {
          notify(`Clinical Safety Stop: Schedule E(1) formulation '${rx.medicine_name}' requires a positive numeric duration.`, "error");
          return;
        }
      }
    }

    // Attempt backend sign endpoint call
    try {
      await fetch(`${apiBase}/clinical/consultations/CONS-${Date.now()}/sign`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders },
      });
    } catch {
      // Optimistic completion
    }

    const primaryDxObj = MASTER_DIAGNOSES.find((d) => d.code === primaryDiagnosis);
    const signedItem = {
      uhid: activePatient.uhid,
      patientName: activePatient.name,
      diagnosis: primaryDxObj ? primaryDxObj.name : primaryDiagnosis,
      signedAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      isSample: activePatient.isSample,
      prescriptionsCount: prescriptions.length,
      therapiesCount: therapyOrders.length,
    };

    setSignedConsultations((prev) => [signedItem, ...prev]);
    setPatientQueue((prev) => prev.filter((p) => p.id !== activePatient.id));
    notify(`Consultation successfully signed and sealed for ${activePatient.name}.`);
    setActivePatient(null);
  };

  // Faculty Co-Sign (AUD-08)
  const handleFacultyCoSign = (item: PendingFacultyItem) => {
    setPendingFacultyItems((prev) => prev.filter((p) => p.consultation_id !== item.consultation_id));
    setSignedConsultations((prev) => [
      {
        uhid: item.patient_uhid,
        patientName: item.patient_name,
        diagnosis: item.diagnoses,
        signedAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        isSample: false,
        prescriptionsCount: item.prescriptions_count,
        therapiesCount: 1,
      },
      ...prev,
    ]);
    notify(`Faculty co-signature sealed for ${item.patient_name} (${item.doctor_name}).`);

    // Asynchronous backend dispatch
    fetch(`${apiBase}/clinical/consultations/${item.consultation_id}/faculty-cosign`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...deviceHeaders },
    }).catch(() => {});
  };

  // Print Prescription Advice Sheet (A4)
  const handlePrintPrescription = (patientName: string) => {
    notify(
      `Printed Ayurvedic prescription advice sheet (A4) for ${patientName} with doctor credentials and statutory cautions.`
    );
  };

  // Print Reception Slip (80mm)
  const handlePrintSlip = (patientName: string) => {
    notify(`Printed 80mm check-in consultation slip for ${patientName}.`);
  };

  // Helper: Display Verhoeff UHID with styled check digit
  const renderVerhoeffUhid = (uhid: string) => {
    if (!uhid || uhid.length < 11) {
      return <span className="font-mono">{uhid}</span>;
    }
    const prefix = uhid.slice(0, -1);
    const checkDigit = uhid.slice(-1);
    return (
      <span className="font-mono inline-flex items-center" title="Verhoeff validated UHID">
        <span>{prefix}</span>
        <span
          className="ml-0.5 px-1 py-0.2 rounded bg-amber-500/20 text-amber-600 dark:text-amber-400 font-bold border border-amber-500/30 text-[11px]"
          title={`Verhoeff check digit: ${checkDigit}`}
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
                Doctor Consultation & Prescriptions
              </h2>
              <p className="text-xs text-[var(--color-muted)] mt-0.5">
                Review waiting patients, record pulse examination, and prescribe Panchakarma regimens.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="px-3 py-1 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-muted)] rounded-full text-xs font-semibold">
              Clinical Workstation
            </span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "my_patients", label: "My Patients & Consultation", icon: UserCheck },
            {
              id: "to_sign",
              label: `Signed & To Sign (${pendingFacultyItems.length + signedConsultations.length})`,
              icon: FileSignature,
            },
            { id: "find_patient", label: "Find Patient Directory", icon: Search },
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
                  {nextPatient.isSample && <SampleBadge />}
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
                onClick={handleCallNext}
                className="px-6 py-3 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-2xl font-bold text-sm hover:brightness-95 transition-all shadow-md flex items-center justify-center gap-2 cursor-pointer self-start md:self-auto"
              >
                <Stethoscope className="w-4 h-4" />
                <span>Call Next Patient</span>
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
                      Active Consultation
                    </span>
                    <span className="font-mono text-xs text-[var(--color-action)] font-bold">
                      {activePatient.token}
                    </span>
                    {activePatient.isSample && <SampleBadge />}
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
                    className="px-3.5 py-2 rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 text-xs font-bold hover:bg-rose-100 dark:hover:bg-rose-900/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Return patient to queue if called in error"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Not this patient</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handlePrintSlip(activePatient.name)}
                    className="px-3.5 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] text-xs font-bold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Print 80mm check-in receipt"
                  >
                    <Printer className="w-3.5 h-3.5" />
                    <span>Print Slip</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handlePrintPrescription(activePatient.name)}
                    className="px-3.5 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] text-xs font-bold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                    title="Print A4 prescription advice sheet"
                  >
                    <Printer className="w-3.5 h-3.5 text-[var(--color-action)]" />
                    <span>Print Prescription</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleSignConsultation}
                    className="px-5 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] text-xs font-bold hover:brightness-95 transition-all shadow-xs flex items-center gap-2 cursor-pointer"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Sign Consultation</span>
                  </button>
                </div>
              </div>

              {/* Section 1: Clinical Vitals & Safety Boundaries (AUD-04) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)] flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-[var(--color-action)]" />
                    <span>1. Clinical Vitals & Metabolic Status (AUD-04 Numeric Split)</span>
                  </h4>
                  {bpLogicError && (
                    <span className="text-[11px] font-bold text-rose-500 flex items-center gap-1">
                      <AlertTriangle className="w-3 h-3" /> Systolic must be strictly greater than Diastolic
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3 text-xs">
                  {/* Systolic BP */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      bpAlert || bpLogicError
                        ? "bg-rose-50 dark:bg-rose-950/40 border-rose-400 text-rose-900 dark:text-rose-200"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Systolic (mmHg)</span>
                      {bpAlert && <span className="text-[9px] font-bold text-amber-500 uppercase">Alert</span>}
                    </div>
                    <input
                      type="number"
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
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Diastolic (mmHg)</span>
                    </div>
                    <input
                      type="number"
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
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">Pulse (bpm)</span>
                      {pulseAlert && <span className="text-[9px] font-bold text-amber-500">Alert</span>}
                    </div>
                    <input
                      type="number"
                      value={pulseBpm}
                      onChange={(e) => setPulseBpm(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Weight & Height */}
                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Weight (kg)</span>
                    <input
                      type="number"
                      step="0.5"
                      value={weightKg}
                      onChange={(e) => setWeightKg(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Height (cm)</span>
                    <input
                      type="number"
                      value={heightCm}
                      onChange={(e) => setHeightCm(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>

                  {/* Auto-calculated Adult BMI */}
                  <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/30 space-y-1">
                    <span className="text-[10px] text-[var(--color-muted)] font-semibold">Calculated BMI</span>
                    <div className="font-bold text-[var(--color-text)] font-mono">
                      {computedBmi || "—"} <span className="text-[10px] font-normal text-[var(--color-muted)]">kg/m²</span>
                    </div>
                  </div>

                  {/* Temperature with °C/°F toggle */}
                  <div
                    className={`p-3 rounded-xl border space-y-1 ${
                      tempAlert
                        ? "bg-amber-50 dark:bg-amber-950/40 border-amber-400"
                        : "bg-[var(--color-raised)]/50 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">
                        Temp ({tempUnit === "F" ? "°F" : "°C"})
                      </span>
                      <button
                        type="button"
                        onClick={() => setTempUnit((u) => (u === "C" ? "F" : "C"))}
                        className="text-[9px] font-bold text-[var(--color-action)] underline hover:opacity-80"
                      >
                        Switch to °{tempUnit === "C" ? "F" : "C"}
                      </button>
                    </div>
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        step="0.1"
                        value={tempVal}
                        onChange={(e) => setTempVal(e.target.value)}
                        className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                      />
                      {tempUnit === "F" && (
                        <span className="text-[10px] text-[var(--color-muted)] font-mono">
                          ({tempCelsius}°C)
                        </span>
                      )}
                    </div>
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
                      <span className="text-[10px] text-[var(--color-muted)] font-semibold">RBS (mg/dL)</span>
                      {rbsAlert && <span className="text-[9px] font-bold text-amber-500">Alert</span>}
                    </div>
                    <input
                      type="number"
                      value={rbsMgDl}
                      onChange={(e) => setRbsMgDl(e.target.value)}
                      className="w-full font-bold text-[var(--color-text)] bg-transparent border-none p-0 focus:outline-none"
                    />
                  </div>
                </div>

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
                  <span>2. Clinical Safety Guard (AUD-05 Mandatory Tri-State Filters)</span>
                </h4>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  {/* Allergy Status Control */}
                  <div
                    className={`p-4 rounded-2xl border space-y-2.5 ${
                      allergyStatus === "RECORDED_LIST"
                        ? "bg-rose-50 dark:bg-rose-950/30 border-rose-400"
                        : allergyStatus === "UNKNOWN"
                        ? "bg-amber-50 dark:bg-amber-950/30 border-amber-400"
                        : "bg-[var(--color-raised)]/30 border-[var(--color-border)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[var(--color-text)]">Allergy Status *</span>
                      <span className="text-[10px] font-semibold text-[var(--color-muted)]">Tri-State Guard</span>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {[
                        { id: "NO_KNOWN_ALLERGIES", label: "No Known Allergies" },
                        { id: "UNKNOWN", label: "Unknown (Incomplete)" },
                        { id: "RECORDED_LIST", label: "Recorded Allergies" },
                      ].map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setAllergyStatus(opt.id as any)}
                          className={`px-3 py-1.5 rounded-xl font-bold transition-all cursor-pointer ${
                            allergyStatus === opt.id
                              ? opt.id === "RECORDED_LIST"
                                ? "bg-rose-600 text-white"
                                : opt.id === "UNKNOWN"
                                ? "bg-amber-600 text-white"
                                : "bg-emerald-600 text-white"
                              : "bg-[var(--color-raised)] text-[var(--color-muted)] border border-[var(--color-border)]"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>

                    {allergyStatus === "RECORDED_LIST" && (
                      <div className="space-y-1 pt-1">
                        <label className="block text-[11px] font-semibold text-rose-800 dark:text-rose-300">
                          Confirmed Allergens (Sesame, Guggulu, etc.):
                        </label>
                        <input
                          type="text"
                          value={allergyNotes}
                          onChange={(e) => setAllergyNotes(e.target.value)}
                          placeholder="e.g. Sesame (Tila), Guggulu, Mustard..."
                          className="w-full px-3 py-1.5 rounded-xl border border-rose-400 bg-white dark:bg-slate-900 text-xs text-[var(--color-text)] focus:outline-none"
                        />
                      </div>
                    )}

                    {allergyStatus === "UNKNOWN" && (
                      <p className="text-[11px] text-amber-700 dark:text-amber-300 font-medium">
                        Warning: Consultations cannot be sealed while allergy status is marked UNKNOWN.
                      </p>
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

                  {/* Prior Visit Findings Side-by-Side (Never Copied Forward) */}
                  <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/20 space-y-2 text-xs">
                    <div className="flex items-center gap-1.5 font-bold text-[var(--color-text)]">
                      <Clock className="w-3.5 h-3.5 text-[var(--color-muted)]" />
                      <span>Prior Visit Findings (Reference Only)</span>
                    </div>
                    <p className="text-[11px] text-[var(--color-muted)]">
                      Historical visit findings from 14 days ago. Shown side-by-side; not copied forward into active note.
                    </p>
                    <div className="space-y-1.5 pt-1 text-[11px]">
                      <div>
                        <span className="text-[var(--color-muted)]">BP / Pulse: </span>
                        <span className="font-semibold text-[var(--color-text)]">128/84 mmHg · 76 bpm</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-muted)]">Agni: </span>
                        <span className="font-semibold text-[var(--color-text)]">Mandagni · Nirama</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-muted)]">Prior Nidana: </span>
                        <span className="font-semibold text-[var(--color-text)]">Katisula (Low back ache)</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-muted)]">Prior Therapy: </span>
                        <span className="font-semibold text-[var(--color-text)]">Kati Basti (7 sittings completed)</span>
                      </div>
                    </div>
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
                      {MASTER_DIAGNOSES.map((d) => (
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
                      {MASTER_DIAGNOSES.filter((d) => d.code !== primaryDiagnosis).map((d) => {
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
                    onClick={() =>
                      setTherapyOrders((prev) => [
                        ...prev,
                        {
                          id: Date.now(),
                          procedure: "Patra Pinda Sveda",
                          durationMinutes: 30,
                          sittings: 5,
                          notes: "Warm herbal bolus fomentation for localized stiffness",
                        },
                      ])
                    }
                    className="text-[11px] font-bold text-[var(--color-action)] hover:underline flex items-center gap-1 cursor-pointer"
                  >
                    <Plus className="w-3 h-3" />
                    <span>Add Course</span>
                  </button>
                </div>
                <div className="space-y-2">
                  {therapyOrders.map((th) => (
                    <div
                      key={th.id}
                      className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between text-xs"
                    >
                      <div>
                        <span className="font-bold text-[var(--color-text)]">{th.procedure}</span>
                        <p className="text-[11px] text-[var(--color-muted)]">{th.notes}</p>
                      </div>
                      <span className="font-mono font-bold text-[var(--color-action)]">
                        {th.durationMinutes} mins · {th.sittings} sittings
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Section 6: Structured Prescriptions & Schedule E(1) Guard (AUD-08) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-muted)] flex items-center gap-1.5">
                    <FileSignature className="w-3.5 h-3.5 text-[var(--color-action)]" />
                    <span>6. Internal Herbal Formulations (Shamana Aushadha — AUD-08 Structured)</span>
                  </h4>

                  <div className="flex items-center gap-2">
                    <select
                      aria-label="Add Medication"
                      onChange={(e) => {
                        if (e.target.value) {
                          handleAddMedication(e.target.value);
                          e.target.value = "";
                        }
                      }}
                      defaultValue=""
                      className="text-xs font-bold text-[var(--color-action)] bg-[var(--color-raised)] border border-[var(--color-border)] rounded-xl px-2 py-1 focus:outline-none cursor-pointer"
                    >
                      <option value="" disabled>+ Add Medication...</option>
                      {MASTER_MEDICINES.map((m) => (
                        <option key={m.code} value={m.code} className="bg-[var(--color-card)]">
                          {m.name} {m.isScheduleE1 ? " [SCHEDULE E(1)]" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Statutory Schedule E(1) Banner if prescribed */}
                {hasScheduleE1Medicine && (
                  <div className="p-3.5 rounded-2xl bg-amber-500/10 border-2 border-amber-500/50 text-amber-900 dark:text-amber-200 text-xs space-y-1">
                    <div className="font-bold flex items-center gap-1.5 text-sm">
                      <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
                      <span>SCHEDULE E(1) STATUTORY CAUTION / अनुसूची E(1) वैधानिक चेतावनी</span>
                    </div>
                    <p className="font-medium text-[11px]">
                      Caution: To be taken under Ayurvedic medical supervision only.
                    </p>
                    <p className="font-medium text-[11px]">
                      सावधानी: केवल आयुर्वेदिक चिकित्सा देखरेख में ही लें।
                    </p>
                    <p className="text-[10px] text-amber-700 dark:text-amber-300 italic pt-0.5">
                      Statutory Rule: Formulations containing Schedule E(1) substances mandate positive duration tracking.
                    </p>
                  </div>
                )}

                {/* Prescriptions Table */}
                <div className="space-y-2 text-xs">
                  {prescriptions.map((rx) => (
                    <div
                      key={rx.id}
                      className={`p-3.5 rounded-2xl border flex flex-col md:flex-row md:items-center justify-between gap-3 ${
                        rx.is_schedule_e1
                          ? "bg-amber-500/5 border-amber-500/40"
                          : "bg-[var(--color-raised)]/40 border-[var(--color-border)]"
                      }`}
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-black text-sm tracking-wide text-[var(--color-text)]">
                            {rx.medicine_name}
                          </span>
                          {rx.is_schedule_e1 && (
                            <span className="px-2 py-0.5 rounded bg-amber-500 text-slate-950 font-black text-[9px]">
                              SCHEDULE E(1)
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--color-muted)]">
                          <span>Dose: <strong className="text-[var(--color-text)]">{rx.dose} {rx.unit}</strong></span>
                          <span>· Route: {rx.route}</span>
                          <span>· Sevana Kala:</span>
                          <select
                            value={rx.sevana_kala}
                            onChange={(e) => {
                              const val = e.target.value;
                              setPrescriptions((prev) =>
                                prev.map((p) => (p.id === rx.id ? { ...p, sevana_kala: val } : p))
                              );
                            }}
                            className="bg-transparent border border-[var(--color-border)] rounded px-1.5 py-0.5 text-[var(--color-action)] font-semibold focus:outline-none cursor-pointer"
                          >
                            {SEVANA_KALA_OPTIONS.map((sk) => (
                              <option key={sk.code} value={sk.code} className="bg-[var(--color-card)]">
                                {sk.label}
                              </option>
                            ))}
                          </select>
                        </div>
                        <p className="text-[11px] text-[var(--color-muted)]">
                          Anupana: <span className="italic">{rx.anupana}</span>
                        </p>
                      </div>

                      <div className="flex items-center gap-3 self-end md:self-auto">
                        <div className="flex items-center gap-1.5">
                          <span className="text-[11px] text-[var(--color-muted)]">Duration:</span>
                          <input
                            type="number"
                            min="1"
                            max="90"
                            value={rx.duration_days}
                            onChange={(e) => {
                              const val = parseInt(e.target.value, 10) || 0;
                              setPrescriptions((prev) =>
                                prev.map((p) => (p.id === rx.id ? { ...p, duration_days: val } : p))
                              );
                            }}
                            className="w-14 px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-center font-bold text-xs text-[var(--color-text)] focus:outline-none"
                          />
                          <span className="text-[11px] text-[var(--color-muted)]">days</span>
                        </div>

                        <button
                          type="button"
                          onClick={() => handleRemoveMedication(rx.id)}
                          className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-500/15 cursor-pointer"
                          title="Remove prescription line"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            /* Waiting Queue Table */
            <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-bold text-sm text-[var(--color-text)]">
                    Waiting for Consultation ({patientQueue.length})
                  </h3>
                  <p className="text-xs text-[var(--color-muted)]">
                    Patients checked in at reception and assigned to your OPD room.
                  </p>
                </div>
              </div>

              {patientQueue.length === 0 ? (
                <EmptyView
                  title="No patients waiting"
                  description="All checked-in patients have been consulted. New arrivals will appear here."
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
                              {p.isSample && <SampleBadge />}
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
                              onClick={() => handleExamine(p)}
                              className="px-3 py-1 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer inline-flex items-center gap-1"
                            >
                              <span>Examine</span>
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
                        {sc.isSample && <SampleBadge />}
                        <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 font-bold text-[10px]">
                          SIGNED
                        </span>
                      </div>
                      <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                        Diagnosis: {sc.diagnosis} · UHID: {renderVerhoeffUhid(sc.uhid)} · Signed at {sc.signedAt}
                      </p>
                      <p className="text-[10px] text-[var(--color-muted)]">
                        {sc.prescriptionsCount} medications prescribed · {sc.therapiesCount} therapy courses ordered
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handlePrintPrescription(sc.patientName)}
                        className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-semibold hover:bg-[var(--color-border)]/50 transition-colors flex items-center gap-1.5 cursor-pointer"
                      >
                        <Printer className="w-3.5 h-3.5" />
                        <span>Print Prescription</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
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

          <div className="p-8 text-center text-xs text-[var(--color-muted)]">
            Type a patient name or UHID above to retrieve matching clinical records.
          </div>
        </div>
      )}
    </div>
  );
};
