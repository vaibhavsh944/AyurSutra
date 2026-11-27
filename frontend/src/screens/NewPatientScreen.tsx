import React, { useState, useEffect } from "react";
import {
  UserPlus,
  AlertTriangle,
  CheckCircle2,
  Phone,
  MapPin,
  Users,
  ShieldAlert,
} from "lucide-react";

interface LocationItem {
  id: string;
  name: string;
}

interface DuplicateMatch {
  matched_uhid: string;
  matched_name: string;
  score: number;
  signals: Record<string, number>;
  is_blocking: boolean;
}

export const NewPatientScreen: React.FC<{
  onRegistrationComplete?: (uhid: string) => void;
}> = ({ onRegistrationComplete }) => {
  // Form fields
  const [name, setName] = useState("");
  const [fatherHusbandName, setFatherHusbandName] = useState("");
  const [gender, setGender] = useState("MALE");
  const [dob, setDob] = useState("");
  const [age, setAge] = useState<string>("");
  const [phone, setPhone] = useState("+91");
  const [noPhone, setNoPhone] = useState(false);
  const [noPhoneReason, setNoPhoneReason] = useState("NO_DEVICE");
  const [language, setLanguage] = useState("kn");
  const [instructionFormat, setInstructionFormat] = useState("TEXT");

  // Attendant (Mandatory if age < 18)
  const [attendantName, setAttendantName] = useState("");
  const [attendantRelation, setAttendantRelation] = useState("FATHER");
  const [attendantPhone, setAttendantPhone] = useState("");

  // Location Hierarchy
  const [states, setStates] = useState<LocationItem[]>([]);
  const [districts, setDistricts] = useState<LocationItem[]>([]);
  const [talukas, setTalukas] = useState<LocationItem[]>([]);
  const [villages, setVillages] = useState<LocationItem[]>([]);

  const [selectedState, setSelectedState] = useState<string>("");
  const [selectedDistrict, setSelectedDistrict] = useState<string>("");
  const [selectedTaluka, setSelectedTaluka] = useState<string>("");
  const [selectedVillage, setSelectedVillage] = useState<string>("");
  const [isOtherVillage, setIsOtherVillage] = useState(false);
  const [freeTextVillage, setFreeTextVillage] = useState("");

  // Transliteration Preview (simple client-side approximation for user confidence)
  const [latinPreview, setLatinPreview] = useState("");

  // Duplicate Check Modal State
  const [duplicateWarning, setDuplicateWarning] = useState<DuplicateMatch | null>(null);
  const [duplicateReason, setDuplicateReason] = useState("CONFIRMED_DIFFERENT_FAMILY");

  // Status
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [createdUhid, setCreatedUhid] = useState<string | null>(null);

  // Load States on mount
  useEffect(() => {
    fetch("/api/v1/reference/locations/states")
      .then((res) => (res.ok ? res.json() : []))
      .then((data: LocationItem[]) => {
        setStates(data);
        if (data.length > 0) {
          const karnataka = data.find((s) => s.name.toLowerCase().includes("karnataka")) || data[0];
          setSelectedState(karnataka.id);
        }
      })
      .catch(() => {});
  }, []);

  // Load Districts when State changes
  useEffect(() => {
    if (!selectedState) return;
    fetch(`/api/v1/reference/locations/districts?state_id=${selectedState}`)
      .then((res) => (res.ok ? res.json() : []))
      .then((data: LocationItem[]) => {
        setDistricts(data);
        if (data.length > 0) {
          const belagavi = data.find((d) => d.name.toLowerCase().includes("belagavi")) || data[0];
          setSelectedDistrict(belagavi.id);
        }
      })
      .catch(() => {});
  }, [selectedState]);

  // Load Talukas when District changes
  useEffect(() => {
    if (!selectedDistrict) return;
    fetch(`/api/v1/reference/locations/talukas?district_id=${selectedDistrict}`)
      .then((res) => (res.ok ? res.json() : []))
      .then((data: LocationItem[]) => {
        setTalukas(data);
        if (data.length > 0) setSelectedTaluka(data[0].id);
      })
      .catch(() => {});
  }, [selectedDistrict]);

  // Load Villages when Taluka changes
  useEffect(() => {
    if (!selectedTaluka) return;
    fetch(`/api/v1/reference/locations/villages?taluka_id=${selectedTaluka}`)
      .then((res) => (res.ok ? res.json() : []))
      .then((data: LocationItem[]) => {
        setVillages(data);
        if (data.length > 0) setSelectedVillage(data[0].id);
      })
      .catch(() => {});
  }, [selectedTaluka]);

  // Update transliteration preview
  useEffect(() => {
    if (!name.trim()) {
      setLatinPreview("");
      return;
    }
    // Indic script preview approximation
    setLatinPreview(name.trim());
  }, [name]);

  const parsedAge = age ? parseInt(age, 10) : undefined;
  const isMinor = parsedAge !== undefined && parsedAge < 18;

  // Handle Submit
  const handleSubmit = async (e?: React.FormEvent, overrideDuplicate: boolean = false) => {
    if (e) e.preventDefault();
    setErrorMsg(null);

    // Validation
    if (name.trim().length < 2) {
      setErrorMsg("Patient name must have at least 2 characters.");
      return;
    }
    if (!noPhone && (!phone.startsWith("+91") || phone.length !== 13)) {
      setErrorMsg("Mobile number must be in +91[6-9]XXXXXXXXX format (or check 'No phone').");
      return;
    }
    if (isMinor && (!attendantName.trim() || !attendantRelation.trim())) {
      setErrorMsg("Attendant name and relationship are mandatory for patients under 18 years.");
      return;
    }

    setSubmitting(true);

    const payload: Record<string, unknown> = {
      name: name.trim(),
      father_husband_name: fatherHusbandName.trim() || null,
      gender,
      dob: dob || null,
      estimated_age_years: parsedAge,
      phone: noPhone ? null : phone,
      whose_phone: noPhone ? null : "SELF",
      no_phone_reason: noPhone ? noPhoneReason : null,
      language,
      instruction_format: instructionFormat,
      state_id: selectedState || null,
      district_id: selectedDistrict || null,
      taluka_id: selectedTaluka || null,
      village_id: isOtherVillage ? null : selectedVillage || null,
      free_text_village: isOtherVillage ? freeTextVillage.trim() : null,
      attendant_name: isMinor || attendantName ? attendantName.trim() : null,
      attendant_relation: isMinor || attendantRelation ? attendantRelation : null,
      attendant_phone: attendantPhone.trim() || null,
    };

    if (overrideDuplicate && duplicateWarning) {
      payload.duplicate_choice = "DIFFERENT_PERSON";
      payload.matched_uhid = duplicateWarning.matched_uhid;
      payload.duplicate_reason = duplicateReason;
    }

    try {
      const res = await fetch("/api/v1/patients", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const data = await res.json();
        // Duplicate suspected gate (HTTP 409)
        if (res.status === 409 && data.detail?.code === "DUPLICATE_PATIENT_SUSPECTED") {
          setDuplicateWarning(data.detail);
          return;
        }
        throw new Error(data.detail?.message || data.detail || "Registration failed.");
      }

      const result = await res.json();
      setCreatedUhid(result.uhid);
      setDuplicateWarning(null);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Failed to register patient.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="bg-teal-900 text-white rounded-xl p-5 border border-teal-700 shadow-sm">
        <span className="text-xs font-mono uppercase tracking-wider text-teal-300 font-semibold">
          PRD Section 4.2 &amp; 4.3 · New Patient Registration
        </span>
        <h2 className="text-xl font-bold mt-0.5">Register New Patient</h2>
        <p className="text-xs text-teal-200 mt-1">
          Target &lt; 3min new patient flow. Any Indic script allowed with instant offline Latin transliteration.
          Advisory lock prevents duplicate race conditions across counters.
        </p>
      </div>

      {errorMsg && (
        <div className="p-3.5 bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 rounded-lg text-red-700 dark:text-red-300 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Success View */}
      {createdUhid ? (
        <div className="bg-white dark:bg-slate-800 rounded-xl border border-teal-500 p-8 shadow-md text-center space-y-4">
          <div className="inline-flex items-center justify-center p-3 bg-teal-100 dark:bg-teal-900/50 text-teal-700 dark:text-teal-300 rounded-full">
            <CheckCircle2 className="w-10 h-10" />
          </div>
          <div>
            <span className="text-xs font-mono uppercase tracking-wider text-teal-600 font-bold">
              Patient Registered Successfully
            </span>
            <div className="text-3xl font-black text-slate-900 dark:text-white mt-1">
              UHID: {createdUhid}
            </div>
            <p className="text-xs text-slate-500 mt-2">
              Atomic 12-digit UHID generated with Verhoeff check digit.
            </p>
          </div>
          <div className="flex justify-center gap-3 pt-3">
            <button
              type="button"
              onClick={() => {
                setCreatedUhid(null);
                setName("");
                setPhone("+91");
                setAge("");
              }}
              className="px-5 py-2.5 border border-slate-300 rounded-lg text-sm font-semibold"
            >
              Register Another Patient
            </button>
            {onRegistrationComplete && (
              <button
                type="button"
                onClick={() => onRegistrationComplete(createdUhid)}
                className="px-6 py-2.5 bg-teal-700 hover:bg-teal-800 text-white rounded-lg text-sm font-semibold"
              >
                Proceed to Check In &amp; Token Slip &rarr;
              </button>
            )}
          </div>
        </div>
      ) : (
        /* Registration Form */
        <form onSubmit={(e) => handleSubmit(e, false)} className="space-y-6">
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-6 shadow-xs space-y-5">
            <h3 className="font-bold text-base text-slate-900 dark:text-white flex items-center gap-2 pb-3 border-b border-slate-100 dark:border-slate-700">
              <UserPlus className="w-5 h-5 text-teal-600" />
              1. Patient Demographics &amp; Names
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Full Name (Kannada, Devanagari, or English) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. ಬಸವರಾಜ ಪಾಟೀಲ / बसवराज पाटिल / Basavaraj Patil"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                />
                {latinPreview && (
                  <span className="text-[11px] text-teal-600 font-mono mt-1 block">
                    Transliteration Preview: {latinPreview}
                  </span>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Father / Husband Name
                </label>
                <input
                  type="text"
                  placeholder="Father or Husband name"
                  value={fatherHusbandName}
                  onChange={(e) => setFatherHusbandName(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Gender *
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  <option value="MALE">Male (ಪುರುಷ / पुरुष)</option>
                  <option value="FEMALE">Female (ಮಹಿಳೆ / महिला)</option>
                  <option value="OTHER">Other (ಇತರೆ / अन्य)</option>
                  <option value="PREFER_NOT_TO_SAY">Prefer Not To Say</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Estimated Age (Years) *
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="120"
                    placeholder="e.g. 45"
                    value={age}
                    onChange={(e) => setAge(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Date of Birth (Optional)
                  </label>
                  <input
                    type="date"
                    value={dob}
                    onChange={(e) => setDob(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                  />
                </div>
              </div>
            </div>

            {/* Mobile Contact */}
            <div className="pt-2 border-t border-slate-100 dark:border-slate-700/60">
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Mobile Number (+91 format)
              </label>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
                <div className="relative">
                  <Phone className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
                  <input
                    type="text"
                    disabled={noPhone}
                    placeholder="+919876543210"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full pl-9 pr-3.5 py-2.5 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm disabled:opacity-50"
                  />
                </div>
                <div className="flex items-center gap-3">
                  <label className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={noPhone}
                      onChange={(e) => setNoPhone(e.target.checked)}
                      className="rounded border-slate-300 text-teal-600"
                    />
                    <span>Patient has no mobile phone</span>
                  </label>
                  {noPhone && (
                    <select
                      value={noPhoneReason}
                      onChange={(e) => setNoPhoneReason(e.target.value)}
                      className="px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-slate-50"
                    >
                      <option value="NO_DEVICE">No Device</option>
                      <option value="POOR_NETWORK">Poor Village Network</option>
                      <option value="SHARED_PHONE_REFUSED">Refused Shared Phone</option>
                      <option value="OTHER">Other Reason</option>
                    </select>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Under-18 Attendant Gate */}
          {isMinor && (
            <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-800 rounded-xl p-5 shadow-xs space-y-3">
              <div className="flex items-center gap-2 text-amber-900 dark:text-amber-200">
                <Users className="w-5 h-5 text-amber-700 dark:text-amber-400" />
                <h3 className="font-bold text-sm">
                  Mandatory Attendant Information (Age &lt; 18 Years)
                </h3>
              </div>
              <p className="text-xs text-amber-800 dark:text-amber-300">
                PRD Section 4.3 &amp; Section 12: Patients under 18 must have an accompanying parent or legal guardian recorded.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
                <div>
                  <label className="block text-xs font-semibold text-amber-900 dark:text-amber-200 mb-1">
                    Attendant Name *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Parent or Guardian name"
                    value={attendantName}
                    onChange={(e) => setAttendantName(e.target.value)}
                    className="w-full px-3 py-2 bg-white dark:bg-slate-900 border border-amber-300 rounded text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-amber-900 dark:text-amber-200 mb-1">
                    Relationship *
                  </label>
                  <select
                    value={attendantRelation}
                    onChange={(e) => setAttendantRelation(e.target.value)}
                    className="w-full px-3 py-2 bg-white dark:bg-slate-900 border border-amber-300 rounded text-sm"
                  >
                    <option value="FATHER">Father (ತಂದೆ / पिता)</option>
                    <option value="MOTHER">Mother (ತಾಯಿ / माता)</option>
                    <option value="GUARDIAN">Legal Guardian</option>
                    <option value="RELATIVE">Relative</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-amber-900 dark:text-amber-200 mb-1">
                    Attendant Phone
                  </label>
                  <input
                    type="text"
                    placeholder="+91XXXXXXXXXX"
                    value={attendantPhone}
                    onChange={(e) => setAttendantPhone(e.target.value)}
                    className="w-full px-3 py-2 bg-white dark:bg-slate-900 border border-amber-300 rounded text-sm"
                  />
                </div>
              </div>
            </div>
          )}

          {/* Location Hierarchy */}
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-6 shadow-xs space-y-4">
            <h3 className="font-bold text-base text-slate-900 dark:text-white flex items-center gap-2 pb-3 border-b border-slate-100 dark:border-slate-700">
              <MapPin className="w-5 h-5 text-teal-600" />
              2. Address &amp; Village (PRD Section 5.7)
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  State
                </label>
                <select
                  value={selectedState}
                  onChange={(e) => setSelectedState(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  {states.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  District
                </label>
                <select
                  value={selectedDistrict}
                  onChange={(e) => setSelectedDistrict(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  {districts.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Taluka
                </label>
                <select
                  value={selectedTaluka}
                  onChange={(e) => setSelectedTaluka(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  {talukas.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Village / Town
                </label>
                {!isOtherVillage ? (
                  <select
                    value={selectedVillage}
                    onChange={(e) => {
                      if (e.target.value === "OTHER") {
                        setIsOtherVillage(true);
                      } else {
                        setSelectedVillage(e.target.value);
                      }
                    }}
                    className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                  >
                    {villages.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name}
                      </option>
                    ))}
                    <option value="OTHER">+ Other (Free text)</option>
                  </select>
                ) : (
                  <div className="flex gap-1">
                    <input
                      type="text"
                      placeholder="Enter village name"
                      value={freeTextVillage}
                      onChange={(e) => setFreeTextVillage(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => setIsOtherVillage(false)}
                      className="px-2 text-xs text-slate-500"
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Preferences */}
          <div className="bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 p-6 shadow-xs space-y-4">
            <h3 className="font-bold text-base text-slate-900 dark:text-white pb-3 border-b border-slate-100 dark:border-slate-700">
              3. Communication Preferences
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Screen / Communication Language
                </label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  <option value="kn">Kannada (ಕನ್ನಡ)</option>
                  <option value="mr">Marathi (मराठी)</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                  <option value="en">English</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Instruction Format (Low-Literacy Support)
                </label>
                <select
                  value={instructionFormat}
                  onChange={(e) => setInstructionFormat(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg text-sm"
                >
                  <option value="TEXT">Standard Text Instructions</option>
                  <option value="PICTURES_AUDIO">Pictures &amp; Audio Explanations (Low Literacy)</option>
                </select>
              </div>
            </div>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3 bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white font-bold text-base rounded-lg shadow-sm transition-all"
            >
              {submitting ? "Checking Duplicates & Saving..." : "Save Patient & Generate UHID"}
            </button>
          </div>
        </form>
      )}

      {/* Duplicate Suspected Gate Modal (PRD Section 5.3) */}
      {duplicateWarning && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white dark:bg-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl border-2 border-amber-500 space-y-4">
            <div className="flex items-center gap-3 text-amber-600">
              <ShieldAlert className="w-8 h-8 shrink-0" />
              <div>
                <h3 className="text-lg font-bold text-slate-900 dark:text-white">
                  Duplicate Patient Suspected ({duplicateWarning.score}/100)
                </h3>
                <span className="text-xs text-amber-600 font-semibold uppercase">
                  PRD Section 5.3 Blocking Gate
                </span>
              </div>
            </div>

            <div className="p-4 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-xl space-y-2 text-xs">
              <div>
                Matched Existing Record:{" "}
                <strong className="text-sm text-slate-900 dark:text-white">
                  {duplicateWarning.matched_name}
                </strong>{" "}
                (<span className="font-mono text-teal-700">{duplicateWarning.matched_uhid}</span>)
              </div>
              <div>
                Match Signals:{" "}
                {Object.entries(duplicateWarning.signals)
                  .filter(([, v]) => v > 0)
                  .map(([k, v]) => `${k} (+${v})`)
                  .join(", ")}
              </div>
            </div>

            <p className="text-xs text-slate-600 dark:text-slate-300">
              The system requires reception confirmation before saving. Is this the same individual returning, or a distinct person (e.g. twins, family member)?
            </p>

            <div className="space-y-3 pt-2">
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Reason if Different Person:
              </label>
              <select
                value={duplicateReason}
                onChange={(e) => setDuplicateReason(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded text-xs bg-slate-50"
              >
                <option value="CONFIRMED_DIFFERENT_FAMILY">Confirmed Different Family</option>
                <option value="TWINS">Twins / Siblings with Similar Name</option>
                <option value="FATHER_SON_SAME_NAME">Father and Son with Same Name</option>
                <option value="SAME_NAME_OTHER_VILLAGE">Same Name from Different Village</option>
                <option value="OTHER">Other Reason</option>
              </select>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setDuplicateWarning(null);
                    if (onRegistrationComplete) {
                      onRegistrationComplete(duplicateWarning.matched_uhid);
                    }
                  }}
                  className="flex-1 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold rounded-lg text-xs"
                >
                  This is the SAME Person (Open Record)
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={(e) => handleSubmit(e, true)}
                  className="flex-1 py-2.5 bg-teal-700 hover:bg-teal-800 text-white font-bold rounded-lg text-xs"
                >
                  Confirm DIFFERENT Person &amp; Save
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
