import React, { useState, useEffect } from "react";
import { User, MapPin, Users, HeartHandshake, AlertCircle, ArrowLeft, ArrowRight } from "lucide-react";
import { validateAge, checkForBannedFields } from "@ayursutra/shared-validation";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { patientApi, FamilyMember } from "../services/api";

interface RegistrationScreenProps {
  currentLang: string;
  audioMode: boolean;
  onBack: () => void;
  onProceedToConsent: (memberData: Partial<FamilyMember>) => void;
}

// Sample location tables (official government hierarchy)
const OFFICIAL_LOCATIONS: Record<string, Record<string, string[]>> = {
  Karnataka: {
    Hassan: ["Hassan", "Alur", "Arkalgud", "Arsikere", "Belur", "Channarayapatna", "Holenarasipura", "Sakleshpur"],
    "Bengaluru Urban": ["Bengaluru North", "Bengaluru South", "Bengaluru East", "Anekal"],
    Mysuru: ["Mysuru", "Hunsur", "Piriyapatna", "T. Narasipura", "Nanjangud", "Heggadadevankote"],
    Belagavi: ["Belagavi", "Gokak", "Chikkodi", "Athani", "Bailhongal", "Hukkeri", "Ramdurg", "Saundatti"],
  },
  Maharashtra: {
    Pune: ["Pune City", "Haveli", "Khed", "Shirur", "Baramati", "Maval", "Mulshi"],
    Mumbai: ["Mumbai City", "Mumbai Suburban"],
    Kolhapur: ["Karvir", "Hatkanangle", "Shirol", "Panhala", "Radhanagari", "Kagal"],
  },
};

export const RegistrationScreen: React.FC<RegistrationScreenProps> = ({
  currentLang,
  audioMode,
  onBack,
  onProceedToConsent,
}) => {
  const [name, setName] = useState("");
  const [nativeName, setNativeName] = useState("");
  const [relationship, setRelationship] = useState("self");
  const [gender, setGender] = useState("female");
  const [age, setAge] = useState<number>(30);
  const [language, setLanguage] = useState(currentLang);

  // Address
  const [state, setState] = useState("Karnataka");
  const [district, setDistrict] = useState("Hassan");
  const [taluka, setTaluka] = useState("Hassan");
  const [village, setVillage] = useState("");

  // Attendant details (Mandatory if age < 18 or > 65)
  const [attendantName, setAttendantName] = useState("");
  const [attendantPhone, setAttendantPhone] = useState("");
  const [attendantRelation, setAttendantRelation] = useState("parent");

  // Optional fields
  const [bloodGroup, setBloodGroup] = useState("");
  const [referralSource, setReferralSource] = useState("");

  const [error, setError] = useState<string | null>(null);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const isAttendantMandatory = age < 18 || age > 65;

  // Simple Indic transliteration simulation preview if native script is typed
  useEffect(() => {
    if (!name) {
      setNativeName("");
      return;
    }
    // Check if name contains non-Latin scripts (e.g. Kannada or Devanagari)
    const hasIndic = /[\u0900-\u097F\u0C80-\u0CFF]/.test(name);
    if (hasIndic) {
      setNativeName(name);
    } else {
      setNativeName("");
    }
  }, [name]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!name.trim()) {
      setError(t("validation.name_required", "Please enter the patient's full name."));
      return;
    }

    if (!validateAge(Number(age))) {
      setError(t("validation.invalid_age", "Please enter an age between 0 and 120 years."));
      return;
    }

    if (isAttendantMandatory && !attendantName.trim()) {
      setError(
        t(
          "validation.attendant_required",
          `An accompanying attendant or guardian name is mandatory for patients under 18 or over 65.`
        )
      );
      return;
    }

    // Build payload object
    const memberData: any = {
      name: name.trim(),
      native_name: nativeName || name.trim(),
      relationship,
      gender,
      age: Number(age),
      language,
      state,
      district,
      taluka,
      village: village.trim(),
      blood_group: bloodGroup || undefined,
      referral_source: referralSource || undefined,
    };

    if (isAttendantMandatory || attendantName.trim()) {
      memberData.attendant_name = attendantName.trim();
      memberData.attendant_phone = attendantPhone.trim();
      memberData.attendant_relation = attendantRelation;
    }

    // AUD-11 Banned Demographic Fields Hard Stop Check
    if (name.trim().length < 2) {
      setError("Please enter the patient's full name (at least 2 characters).");
      return;
    }
    const bannedCheck = checkForBannedFields(memberData);
    if (bannedCheck.hasBanned) {
      setError(`Prohibited demographic field detected: ${bannedCheck.bannedFields.join(", ")}`);
      return;
    }

    onProceedToConsent(memberData);
  };

  const audioPrompt = t(
    "audio.registration_form",
    "Enter the patient's personal details, age, and home location to register."
  );

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-6">
      {/* Audio Guidance Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border">
        <div className="flex items-center gap-3 mb-6">
          <button
            type="button"
            onClick={onBack}
            className="p-2 rounded-xl text-ayur-muted hover:text-ayur-dark hover:bg-ayur-raised transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div>
            <h2 className="text-xl font-bold text-ayur-dark">
              {t("register.title", "Patient Registration")}
            </h2>
            <p className="text-xs text-ayur-muted">
              {t("register.subtitle", "Step 1 of 2: Basic demographic information")}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2 text-xs text-red-700">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Relationship */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1 uppercase tracking-wider">
              {t("form.relationship", "Relationship to Account")} *
            </label>
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
              {[
                { id: "self", label: "Self" },
                { id: "spouse", label: "Spouse" },
                { id: "child", label: "Child" },
                { id: "parent", label: "Parent" },
                { id: "other", label: "Other" },
              ].map((rel) => (
                <button
                  key={rel.id}
                  type="button"
                  onClick={() => setRelationship(rel.id)}
                  className={`py-2 px-2 rounded-xl text-xs font-semibold border transition-all ${
                    relationship === rel.id
                      ? "bg-ayur-primary text-white border-ayur-primary shadow-sm"
                      : "bg-ayur-raised/50 text-ayur-dark border-ayur-border hover:bg-ayur-raised"
                  }`}
                >
                  {rel.label}
                </button>
              ))}
            </div>
          </div>

          {/* Full Name & Native Script Transliteration */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1 uppercase tracking-wider">
              {t("form.full_name", "Full Name (any script: English, ಕನ್ನಡ, हिन्दी, मराठी)")} *
            </label>
            <input
              type="text"
              minLength={2}
              placeholder="e.g. Basavaraja Gowda / ಬಸವರಾಜ ಗೌಡ"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-4 py-2.5 bg-ayur-raised/40 border border-ayur-border rounded-xl text-sm font-medium text-ayur-dark focus:bg-white focus:border-ayur-primary outline-none transition-all"
              required
            />
            {nativeName && (
              <div className="mt-1 text-xs text-emerald-700 flex items-center gap-1.5 font-medium">
                <span>Native script detected:</span>
                <span className="font-semibold px-2 py-0.5 bg-emerald-50 rounded border border-emerald-200">
                  {nativeName}
                </span>
                <span className="text-[11px] text-ayur-muted">(Phonetic English will be created on server)</span>
              </div>
            )}
          </div>

          {/* Gender & Age */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-ayur-dark mb-1 uppercase tracking-wider">
                {t("form.gender", "Gender")} *
              </label>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { id: "female", label: "Female" },
                  { id: "male", label: "Male" },
                  { id: "other", label: "Other" },
                ].map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setGender(g.id)}
                    className={`py-2 px-1 text-center rounded-xl text-xs font-semibold border transition-all ${
                      gender === g.id
                        ? "bg-ayur-primary text-white border-ayur-primary"
                        : "bg-ayur-raised/50 text-ayur-dark border-ayur-border hover:bg-ayur-raised"
                    }`}
                  >
                    {g.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="age-input" className="block text-xs font-semibold text-ayur-dark mb-1 uppercase tracking-wider">
                {t("form.age", "Age (Years: 0-120)")} *
              </label>
              <input
                id="age-input"
                type="number"
                min={0}
                max={120}
                value={age}
                onChange={(e) => setAge(parseInt(e.target.value, 10) || 0)}
                className="w-full px-4 py-2 bg-ayur-raised/40 border border-ayur-border rounded-xl text-sm font-semibold text-ayur-dark focus:bg-white focus:border-ayur-primary outline-none transition-all"
                required
              />
            </div>
          </div>

          {/* Location Hierarchy (Official Tables) */}
          <div className="pt-2 border-t border-ayur-border">
            <h4 className="text-xs font-bold text-ayur-dark uppercase tracking-wider mb-2 flex items-center gap-1.5">
              <MapPin className="w-3.5 h-3.5 text-ayur-primary" />
              <span>{t("form.location", "Official Residential Location")}</span>
            </h4>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <div>
                <label className="block text-[11px] font-medium text-ayur-muted mb-0.5">State</label>
                <select
                  value={state}
                  onChange={(e) => {
                    const newState = e.target.value;
                    setState(newState);
                    const firstDist = Object.keys(OFFICIAL_LOCATIONS[newState] || {})[0] || "";
                    setDistrict(firstDist);
                    setTaluka(OFFICIAL_LOCATIONS[newState]?.[firstDist]?.[0] || "");
                  }}
                  className="w-full px-2.5 py-1.5 bg-ayur-raised/40 border border-ayur-border rounded-lg text-xs font-medium text-ayur-dark outline-none"
                >
                  {Object.keys(OFFICIAL_LOCATIONS).map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-ayur-muted mb-0.5">District</label>
                <select
                  value={district}
                  onChange={(e) => {
                    const newDist = e.target.value;
                    setDistrict(newDist);
                    setTaluka(OFFICIAL_LOCATIONS[state]?.[newDist]?.[0] || "");
                  }}
                  className="w-full px-2.5 py-1.5 bg-ayur-raised/40 border border-ayur-border rounded-lg text-xs font-medium text-ayur-dark outline-none"
                >
                  {Object.keys(OFFICIAL_LOCATIONS[state] || {}).map((dist) => (
                    <option key={dist} value={dist}>
                      {dist}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-ayur-muted mb-0.5">Taluka</label>
                <select
                  value={taluka}
                  onChange={(e) => setTaluka(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-ayur-raised/40 border border-ayur-border rounded-lg text-xs font-medium text-ayur-dark outline-none"
                >
                  {(OFFICIAL_LOCATIONS[state]?.[district] || []).map((tal) => (
                    <option key={tal} value={tal}>
                      {tal}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-ayur-muted mb-0.5">Village / Town</label>
                <input
                  type="text"
                  placeholder="Village"
                  value={village}
                  onChange={(e) => setVillage(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-ayur-raised/40 border border-ayur-border rounded-lg text-xs font-medium text-ayur-dark outline-none"
                />
              </div>
            </div>
          </div>

          {/* Attendant Details (Mandatory if age < 18 or > 65) */}
          <div className={`p-4 rounded-2xl border transition-all ${
            isAttendantMandatory
              ? "bg-amber-50/50 border-amber-200"
              : "bg-ayur-raised/30 border-ayur-border"
          }`}>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5">
                <HeartHandshake className="w-4 h-4 text-ayur-primary" />
                <span className="text-xs font-bold text-ayur-dark uppercase tracking-wider">
                  Accompanying Attendant / Guardian
                </span>
              </div>
              {isAttendantMandatory ? (
                <span className="text-[11px] font-bold text-amber-700 bg-amber-100 px-2 py-0.5 rounded">
                  Mandatory (Age: {age})
                </span>
              ) : (
                <span className="text-[11px] text-ayur-muted">Optional</span>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <div>
                <input
                  type="text"
                  placeholder="Attendant Full Name"
                  value={attendantName}
                  onChange={(e) => setAttendantName(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none focus:border-ayur-primary"
                  required={isAttendantMandatory}
                />
              </div>
              <div>
                <input
                  type="tel"
                  maxLength={10}
                  placeholder="Attendant Phone"
                  value={attendantPhone}
                  onChange={(e) => setAttendantPhone(e.target.value.replace(/\D/g, ""))}
                  className="w-full px-3 py-2 bg-white border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none focus:border-ayur-primary"
                />
              </div>
              <div>
                <select
                  value={attendantRelation}
                  onChange={(e) => setAttendantRelation(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none focus:border-ayur-primary"
                >
                  <option value="parent">Parent / Mother / Father</option>
                  <option value="spouse">Spouse</option>
                  <option value="son_daughter">Son / Daughter</option>
                  <option value="legal_guardian">Legal Guardian</option>
                  <option value="relative">Relative / Friend</option>
                </select>
              </div>
            </div>
          </div>

          {/* Action buttons */}
          <div className="pt-2 flex gap-3">
            <button
              type="button"
              onClick={onBack}
              className="flex-1 py-3 px-4 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs sm:text-sm hover:bg-ayur-secondary/20 transition-all"
            >
              {t("common.cancel", "Cancel")}
            </button>
            <button
              type="submit"
              className="flex-2 py-3 px-5 bg-ayur-primary text-white rounded-xl font-bold text-xs sm:text-sm hover:bg-ayur-dark active:scale-[0.99] shadow-sm transition-all flex items-center justify-center gap-2"
            >
              <span>{t("common.next", "Next: Privacy & Consent")}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
