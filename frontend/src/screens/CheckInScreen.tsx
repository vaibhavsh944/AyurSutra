import React, { useState, useEffect } from "react";
import {
  Search,
  QrCode,
  CheckCircle2,
  AlertTriangle,
  Printer,
  UserCheck,
  Phone,
  ShieldAlert,
} from "lucide-react";

interface SearchItem {
  uhid: string;
  name: string;
  name_latin: string;
  age?: number;
  gender: string;
  village?: string;
  last_visit_date?: string;
  status: string;
}

interface PatientDetails {
  uhid: string;
  name_original: string;
  name_latin: string;
  gender: string;
  dob?: string;
  estimated_age_years?: number;
  phone?: string;
  whose_phone?: string;
  village?: string;
  taluka?: string;
  district?: string;
  state?: string;
}

interface ConsentSummary {
  needs_consent_update: boolean;
  missing_required: string[];
  older_versions: string[];
}

interface VisitResult {
  visit_id: string;
  token_number: number;
  token_series: string;
  token_colour: string;
  token_symbol: string;
  service_code: string;
  slip_pdf_base64?: string;
  slip_raw_text?: string;
}

interface ServiceItem {
  code: string;
  name_en: string;
  next_place_en: string;
}

export const CheckInScreen: React.FC<{ onNewPatientClick?: () => void }> = ({
  onNewPatientClick,
}) => {
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchItem[]>([]);
  const [selectedUhid, setSelectedUhid] = useState<string | null>(null);
  const [patient, setPatient] = useState<PatientDetails | null>(null);
  const [consentSummary, setConsentSummary] = useState<ConsentSummary | null>(null);
  const [services, setServices] = useState<ServiceItem[]>([]);

  // Form inputs
  const [verbalConfirmed, setVerbalConfirmed] = useState(false);
  const [serviceCode, setServiceCode] = useState("OPD_GENERAL");
  const [visitType, setVisitType] = useState("OPD");
  const [counterCode, setCounterCode] = useState("C1");
  const [paymentCategory, setPaymentCategory] = useState("SELF_PAY");

  // Inline Phone Edit
  const [isEditingPhone, setIsEditingPhone] = useState(false);
  const [newPhone, setNewPhone] = useState("");
  const [phoneUpdating, setPhoneUpdating] = useState(false);

  // Consent recording modal
  const [showConsentModal, setShowConsentModal] = useState(false);
  const [consentRecording, setConsentRecording] = useState(false);

  // Result state
  const [checkingIn, setCheckingIn] = useState(false);
  const [visitResult, setVisitResult] = useState<VisitResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Load services list
  useEffect(() => {
    fetch("/api/v1/reference/services")
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => setServices(data))
      .catch(() => {});
  }, []);

  // Search patients
  const handleSearch = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (query.trim().length < 2) return;

    setSearching(true);
    setErrorMsg(null);
    setSelectedUhid(null);
    setPatient(null);
    setConsentSummary(null);
    setVisitResult(null);

    try {
      const res = await fetch(`/api/v1/patients/search?q=${encodeURIComponent(query.trim())}&limit=10`);
      if (!res.ok) throw new Error("Search request failed");
      const data = await res.json();
      setSearchResults(data);
    } catch {
      setErrorMsg("Failed to search patients. Please check network connection.");
    } finally {
      setSearching(false);
    }
  };

  // Select patient row (never auto-selects)
  const handleSelectPatient = async (uhid: string) => {
    setSelectedUhid(uhid);
    setVerbalConfirmed(false);
    setErrorMsg(null);
    setVisitResult(null);

    try {
      // 1. Fetch patient details
      const pRes = await fetch(`/api/v1/patients/${uhid}`);
      if (pRes.ok) {
        const pData = await pRes.json();
        setPatient(pData);
      }

      // 2. Fetch consent summary
      const cRes = await fetch(`/api/v1/patients/${uhid}/consents/summary`);
      if (cRes.ok) {
        const cData = await cRes.json();
        setConsentSummary(cData);
      }
    } catch {
      setErrorMsg("Could not retrieve patient details.");
    }
  };

  // Inline Phone Update
  const handleUpdatePhone = async () => {
    if (!selectedUhid || !newPhone.startsWith("+91") || newPhone.length !== 13) {
      alert("Please enter a valid +91XXXXXXXXXX mobile number.");
      return;
    }
    setPhoneUpdating(true);
    try {
      const res = await fetch(`/api/v1/patients/${selectedUhid}/contacts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: newPhone, whose_phone: "SELF", is_primary: true }),
      });
      if (!res.ok) throw new Error("Failed to update contact");
      setIsEditingPhone(false);
      setNewPhone("");
      // Refresh patient details
      handleSelectPatient(selectedUhid);
    } catch {
      alert("Error updating phone number.");
    } finally {
      setPhoneUpdating(false);
    }
  };

  // Record required consents
  const handleRecordConsents = async () => {
    if (!selectedUhid || !patient) return;
    setConsentRecording(true);
    try {
      const formsRes = await fetch("/api/v1/consents/current?language=kn");
      const forms = await formsRes.json();
      for (const f of forms) {
        if (f.consent_type === "GENERAL_TREATMENT" || f.consent_type === "DATA_NOTICE") {
          await fetch(`/api/v1/patients/${selectedUhid}/consents`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              consent_type: f.consent_type,
              form_version_id: f.id,
              language: "kn",
              granted: true,
              given_by_name: patient.name_original,
              relation: "SELF",
            }),
          });
        }
      }
      setShowConsentModal(false);
      // Refresh consent summary
      const cRes = await fetch(`/api/v1/patients/${selectedUhid}/consents/summary`);
      if (cRes.ok) {
        setConsentSummary(await cRes.json());
      }
    } catch {
      alert("Failed to record consents.");
    } finally {
      setConsentRecording(false);
    }
  };

  // Perform Check In
  const handleCheckIn = async () => {
    if (!selectedUhid) return;
    if (!verbalConfirmed) {
      setErrorMsg("Identity confirmed verbally checkbox must be ticked before check-in.");
      return;
    }

    setCheckingIn(true);
    setErrorMsg(null);

    try {
      const payload = {
        patient_uhid: selectedUhid,
        service_code: serviceCode,
        visit_type: visitType,
        payment_category_code: paymentCategory,
        counter_code: counterCode,
        verbal_identity_confirmed: true,
      };

      const res = await fetch("/api/v1/visits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json();
        if (res.status === 428) {
          setShowConsentModal(true);
          throw new Error("Consent required before check-in.");
        }
        throw new Error(err.detail?.message || err.detail || "Check in failed.");
      }

      const result: VisitResult = await res.json();
      setVisitResult(result);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Failed to check in visit.");
      }
    } finally {
      setCheckingIn(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="bg-teal-900 text-white rounded-xl p-5 border border-teal-700 shadow-sm flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <span className="text-xs font-mono uppercase tracking-wider text-teal-300 font-semibold">
            PRD Section 4.1 · Returning Patient
          </span>
          <h2 className="text-xl font-bold mt-0.5">Patient Check In & Slip Print</h2>
          <p className="text-xs text-teal-200 mt-1">
            Target &lt; 30s returning flow. Verify identity aloud, confirm phone, issue deterministic token and 80mm thermal slip.
          </p>
        </div>
        {onNewPatientClick && (
          <button
            type="button"
            onClick={onNewPatientClick}
            className="px-4 py-2 bg-teal-600 hover:bg-teal-500 text-white rounded-lg text-sm font-semibold shadow-xs transition-colors"
          >
            + Register New Patient
          </button>
        )}
      </div>

      {/* Step 1: Search Form */}
      <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-5 shadow-xs">
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative flex-1">
            <Search className="w-5 h-5 absolute left-3 top-3 text-slate-400" />
            <input
              type="text"
              placeholder="Scan QR code, enter UHID, mobile (4+ digits), or name / village..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm focus:outline-hidden focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <button
            type="submit"
            disabled={searching || query.trim().length < 2}
            className="px-5 py-2.5 bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white rounded-lg text-sm font-semibold flex items-center gap-2"
          >
            <QrCode className="w-4 h-4" />
            {searching ? "Searching..." : "Search"}
          </button>
        </form>

        {errorMsg && (
          <div className="mt-3 p-3 bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 rounded-lg text-red-700 dark:text-red-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Search Results Table (Never auto-selects) */}
        {searchResults.length > 0 && !selectedUhid && (
          <div className="mt-4 border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden">
            <div className="bg-slate-50 dark:bg-slate-900/60 px-4 py-2 text-xs font-semibold text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-700">
              Found {searchResults.length} match(es). Select patient below to proceed (auto-select disabled):
            </div>
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {searchResults.map((item) => (
                <div
                  key={item.uhid}
                  onClick={() => handleSelectPatient(item.uhid)}
                  className="p-3.5 hover:bg-teal-50/60 dark:hover:bg-slate-700/50 cursor-pointer flex items-center justify-between transition-colors"
                >
                  <div>
                    <div className="font-semibold text-sm text-slate-900 dark:text-white">
                      {item.name} ({item.name_latin})
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      {item.gender} · {item.age ? `${item.age} yrs` : "Age unknown"} · Village: {item.village || "Not specified"}
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="font-mono text-xs bg-slate-100 dark:bg-slate-900 px-2 py-1 rounded text-teal-700 dark:text-teal-400 border border-slate-200 dark:border-slate-800">
                      {item.uhid}
                    </span>
                    {item.last_visit_date && (
                      <div className="text-[11px] text-slate-400 mt-1">
                        Last: {item.last_visit_date}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Selected Patient Card & Check-In Workflow */}
      {selectedUhid && patient && !visitResult && (
        <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-5 shadow-xs space-y-5">
          <div className="flex items-start justify-between pb-4 border-b border-slate-200 dark:border-slate-700">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  {patient.name_original} ({patient.name_latin})
                </h3>
                <span className="text-xs font-mono bg-teal-100 dark:bg-teal-900 text-teal-800 dark:text-teal-200 px-2 py-0.5 rounded font-bold">
                  {patient.uhid}
                </span>
              </div>
              <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                {patient.gender} · {patient.estimated_age_years ? `${patient.estimated_age_years} yrs` : "Age unknown"} · Village: {patient.village || "Belagavi"}
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                setSelectedUhid(null);
                setPatient(null);
              }}
              className="text-xs text-slate-500 hover:text-slate-700 underline"
            >
              Choose different patient
            </button>
          </div>

          {/* Mandatory Step 3: Verbal Identity Confirmation Gate */}
          <div className="p-4 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 rounded-lg">
            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={verbalConfirmed}
                onChange={(e) => setVerbalConfirmed(e.target.checked)}
                className="w-5 h-5 text-teal-600 rounded border-amber-400 focus:ring-teal-500"
              />
              <div>
                <span className="font-semibold text-sm text-amber-900 dark:text-amber-200 flex items-center gap-1.5">
                  <UserCheck className="w-4 h-4 text-amber-700 dark:text-amber-400" />
                  Identity confirmed verbally (PRD Section 4.1 Step 3 &amp; Section 12)
                </span>
                <p className="text-xs text-amber-800 dark:text-amber-300 mt-0.5">
                  Ask aloud for patient name and village. Check In stays disabled until verified.
                </p>
              </div>
            </label>
          </div>

          {/* Step 4: Phone Verification & Inline Edit */}
          <div className="p-3.5 bg-slate-50 dark:bg-slate-900/40 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
              <Phone className="w-4 h-4 text-teal-600" />
              <span>
                Registered phone: <strong>{patient.phone || "No phone recorded"}</strong>
              </span>
            </div>
            {!isEditingPhone ? (
              <button
                type="button"
                onClick={() => setIsEditingPhone(true)}
                className="text-xs text-teal-700 dark:text-teal-400 font-semibold hover:underline"
              >
                Change Phone
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  placeholder="+91XXXXXXXXXX"
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  className="px-2 py-1 border border-slate-300 dark:border-slate-600 rounded text-xs"
                />
                <button
                  type="button"
                  disabled={phoneUpdating}
                  onClick={handleUpdatePhone}
                  className="px-2 py-1 bg-teal-600 text-white rounded text-xs font-semibold"
                >
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => setIsEditingPhone(false)}
                  className="text-xs text-slate-500"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>

          {/* Step 5: Consents Status */}
          {consentSummary?.needs_consent_update && (
            <div className="p-3.5 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 rounded-lg flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs text-rose-800 dark:text-rose-200">
                <ShieldAlert className="w-4 h-4 shrink-0 text-rose-600" />
                <span>
                  Required consents missing or outdated ({consentSummary.missing_required.join(", ")}).
                </span>
              </div>
              <button
                type="button"
                onClick={() => setShowConsentModal(true)}
                className="px-3 py-1 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded"
              >
                Record Consents
              </button>
            </div>
          )}

          {/* Visit Options Form */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Service / Department
              </label>
              <select
                value={serviceCode}
                onChange={(e) => setServiceCode(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
              >
                {services.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.name_en}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Visit Type
              </label>
              <select
                value={visitType}
                onChange={(e) => setVisitType(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
              >
                <option value="OPD">Regular OPD</option>
                <option value="PRIORITY">Priority (Elderly / Disabled)</option>
                <option value="EMERGENCY">Emergency</option>
                <option value="VIP">VIP (Supervisor Required)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Payment Category
              </label>
              <select
                value={paymentCategory}
                onChange={(e) => setPaymentCategory(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
              >
                <option value="SELF_PAY">Self Pay / Cash</option>
                <option value="HOSPITAL_SCHEME">KLE Trust Scheme</option>
                <option value="GOVT_SCHEME">Ayushman Bharat</option>
                <option value="STAFF">Staff / Concession</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Counter
              </label>
              <select
                value={counterCode}
                onChange={(e) => setCounterCode(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
              >
                <option value="C1">Reception Counter 1</option>
                <option value="C2">Reception Counter 2</option>
              </select>
            </div>
          </div>

          {/* Action Check In Button */}
          <div className="pt-2">
            <button
              type="button"
              disabled={!verbalConfirmed || checkingIn}
              onClick={handleCheckIn}
              className="w-full py-3 bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white rounded-lg font-bold text-base shadow-sm transition-all flex items-center justify-center gap-2"
            >
              <CheckCircle2 className="w-5 h-5" />
              {checkingIn ? "Checking In & Printing..." : "Confirm & Check In"}
            </button>
          </div>
        </div>
      )}

      {/* Check In Success Card */}
      {visitResult && (
        <div className="bg-white dark:bg-slate-800 rounded-xl border border-teal-500 p-6 shadow-md text-center space-y-4">
          <div className="inline-flex items-center justify-center p-3 bg-teal-100 dark:bg-teal-900/50 text-teal-700 dark:text-teal-300 rounded-full">
            <CheckCircle2 className="w-8 h-8" />
          </div>
          <div>
            <span className="text-xs font-mono uppercase tracking-wider text-teal-600 font-bold">
              Visit Checked In · {visitResult.visit_id}
            </span>
            <div className="text-5xl font-black text-slate-900 dark:text-white mt-2">
              #{visitResult.token_number}
            </div>
            <div className="flex items-center justify-center gap-2 mt-2">
              <span className="px-3 py-1 bg-slate-100 dark:bg-slate-700 rounded-full text-xs font-bold text-slate-700 dark:text-slate-200">
                Colour: {visitResult.token_colour}
              </span>
              <span className="px-3 py-1 bg-slate-100 dark:bg-slate-700 rounded-full text-xs font-bold text-slate-700 dark:text-slate-200">
                Symbol: {visitResult.token_symbol}
              </span>
            </div>
          </div>

          <div className="p-4 bg-slate-50 dark:bg-slate-900 rounded-lg max-w-md mx-auto text-left text-xs font-mono whitespace-pre-wrap border border-slate-200 dark:border-slate-700">
            {visitResult.slip_raw_text}
          </div>

          <div className="flex justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => {
                setVisitResult(null);
                setSelectedUhid(null);
                setPatient(null);
                setQuery("");
                setSearchResults([]);
              }}
              className="px-6 py-2.5 bg-teal-700 text-white rounded-lg text-sm font-semibold hover:bg-teal-800"
            >
              Done / Next Patient
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="px-4 py-2.5 border border-slate-300 dark:border-slate-600 rounded-lg text-sm font-semibold flex items-center gap-2"
            >
              <Printer className="w-4 h-4" />
              Print Thermal Slip
            </button>
          </div>
        </div>
      )}

      {/* Consent Recording Modal */}
      {showConsentModal && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white dark:bg-slate-800 rounded-xl max-w-lg w-full p-6 space-y-4 shadow-xl border border-slate-200 dark:border-slate-700">
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">
              Record Required Patient Consents
            </h3>
            <p className="text-xs text-slate-500">
              PRD Section 4.5: Patient or legal representative must grant General Treatment and Data Notice consents before OPD care.
            </p>
            <div className="space-y-2 text-xs bg-slate-50 dark:bg-slate-900 p-3 rounded-lg border border-slate-200 dark:border-slate-700">
              <div className="font-semibold text-slate-700 dark:text-slate-300">
                1. General Treatment Consent (KLE Trust)
              </div>
              <div className="font-semibold text-slate-700 dark:text-slate-300">
                2. Data Notice &amp; Medical Record Storage
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowConsentModal(false)}
                className="px-4 py-2 border border-slate-300 rounded text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={consentRecording}
                onClick={handleRecordConsents}
                className="px-4 py-2 bg-teal-700 text-white rounded text-xs font-semibold"
              >
                {consentRecording ? "Recording..." : "Record Verbal/Signed Consent"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
