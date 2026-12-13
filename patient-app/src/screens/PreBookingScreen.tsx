import React, { useState, useEffect } from "react";
import { Calendar, Stethoscope, Clock, AlertCircle, ArrowLeft, CheckCircle2 } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { patientApi, FamilyMember, PreregistrationResponse } from "../services/api";

interface PreBookingScreenProps {
  currentLang: string;
  audioMode: boolean;
  member: Partial<FamilyMember>;
  consentSnapshot: any;
  onBack: () => void;
  onPassGenerated: (res: PreregistrationResponse) => void;
  isKioskMode?: boolean;
}

const DEFAULT_DEPARTMENTS = [
  { id: "dept_panchakarma", code: "PANCHAKARMA", name: "Panchakarma Department (Detoxification, Basti, Shirodhara & Rejuvenation)" },
];

export const PreBookingScreen: React.FC<PreBookingScreenProps> = ({
  currentLang,
  audioMode,
  member,
  consentSnapshot,
  onBack,
  onPassGenerated,
  isKioskMode = false,
}) => {
  const [departments, setDepartments] = useState(DEFAULT_DEPARTMENTS);
  const [selectedDeptId, setSelectedDeptId] = useState(DEFAULT_DEPARTMENTS[0].id);

  // Default to today
  const todayStr = new Date().toISOString().split("T")[0];
  const [selectedDate, setSelectedDate] = useState(todayStr);
  const [symptomCategory, setSymptomCategory] = useState("panchakarma_detox");
  const [preferredWindow, setPreferredWindow] = useState("MORNING");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  // Load departments from API (filtered strictly to Panchakarma)
  useEffect(() => {
    patientApi
      .getDepartments()
      .then((depts) => {
        const panch = (depts || []).filter((d: any) => d.code === "PANCHAKARMA");
        if (panch.length > 0) {
          setDepartments(panch as any);
          setSelectedDeptId(panch[0].id);
        }
      })
      .catch(() => {
        // Fallback to Panchakarma default
      });
  }, []);

  // Compute maximum date (14 days advance booking setting)
  const maxDate = new Date();
  maxDate.setDate(maxDate.getDate() + 14);
  const maxDateStr = maxDate.toISOString().split("T")[0];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const selectedDept = departments.find((d) => d.id === selectedDeptId);
      const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        selectedDeptId || ""
      );

      const normalizedConsent = {
        ...consentSnapshot,
        general_treatment: Boolean(
          consentSnapshot?.general_treatment ?? consentSnapshot?.treatment_consent
        ),
        health_data_processing: Boolean(
          consentSnapshot?.health_data_processing ?? consentSnapshot?.data_processing_consent
        ),
        sms_whatsapp: Boolean(
          consentSnapshot?.sms_whatsapp ?? consentSnapshot?.communication_consent
        ),
        research_ai: Boolean(
          consentSnapshot?.research_ai ?? consentSnapshot?.research_ai_consent
        ),
        guardian_name:
          consentSnapshot?.guardian_name ?? consentSnapshot?.guardian?.name ?? null,
        guardian_confirm: Boolean(
          consentSnapshot?.guardian_confirm ?? consentSnapshot?.guardian?.confirmed
        ),
      };

      const payload = {
        family_member_id: member.id || null,
        source_channel: isKioskMode ? "LAN_KIOSK" : "RELAY_WEB",
        requested_department_id: isUuid ? selectedDeptId : null,
        requested_date: selectedDate,
        payload: {
          full_name: member.name || (member as any).full_name || "Patient",
          native_name: member.native_name,
          relationship: (member.relationship || "SELF").toUpperCase(),
          gender: (member.gender || "OTHER").toUpperCase(),
          age_years: member.age ?? (member as any).age_years ?? null,
          language: member.language || currentLang,
          state: member.state,
          district: member.district,
          taluka: member.taluka,
          village: member.village,
          attendant_name: member.attendant_name,
          attendant_phone: member.attendant_phone,
          attendant_relation: member.attendant_relation,
          blood_group: member.blood_group,
          referral_source: member.referral_source,
          department_code: selectedDept?.code || "PANCHAKARMA",
          symptom_category: symptomCategory,
          preferred_window: preferredWindow,
        },
        consent_snapshot: normalizedConsent,
      };

      const res = await patientApi.submitPreregistration(payload);
      onPassGenerated({
        ...res,
        department_name: selectedDept?.name || res.department_name || "Panchakarma Department",
        requested_date: res.requested_date || selectedDate,
      });
    } catch (err: any) {
      setError(err.message || "Failed to generate check-in pass. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const audioPrompt = t(
    "audio.booking_screen",
    "Choose your clinical department and preferred appointment date to generate your check-in pass."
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
            <h2 className="text-xl font-bold text-ayur-dark flex items-center gap-2">
              <Stethoscope className="w-6 h-6 text-ayur-primary" />
              <span>{t("booking.title", "Schedule Visit & Pass")}</span>
            </h2>
            <p className="text-xs text-ayur-muted">
              {t("booking.for_patient", "Generating intake pass for")} <strong className="text-ayur-dark">{member.name}</strong> ({member.age} yrs)
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2 text-xs text-red-700">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Clinical Department */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider">
              {t("booking.department", "Clinical Department / Specialty")} *
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {departments.map((dept) => (
                <button
                  key={dept.id}
                  type="button"
                  onClick={() => setSelectedDeptId(dept.id)}
                  className={`p-3 rounded-xl text-left border transition-all ${
                    selectedDeptId === dept.id
                      ? "bg-ayur-primary/10 border-ayur-primary text-ayur-primary shadow-xs"
                      : "bg-ayur-raised/40 border-ayur-border text-ayur-dark hover:bg-ayur-raised"
                  }`}
                >
                  <div className="text-xs font-bold">{dept.name}</div>
                  <div className="text-[10px] text-ayur-muted font-mono mt-0.5">{dept.code}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Date Selector */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider">
              {t("booking.date", "Appointment Date (within 14 days)")} *
            </label>
            <div className="relative">
              <input
                type="date"
                min={todayStr}
                max={maxDateStr}
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                className="w-full px-4 py-2.5 bg-ayur-raised/40 border border-ayur-border rounded-xl text-sm font-semibold text-ayur-dark focus:bg-white focus:border-ayur-primary outline-none transition-all"
                required
              />
            </div>
            <p className="mt-1 text-[11px] text-ayur-muted">
              Hospital hours: 08:30 AM to 05:00 PM. Walk-in queue allocation upon arrival.
            </p>
          </div>

          {/* Panchakarma Therapy / Consultation Reason */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider">
              {t("booking.reason", "Panchakarma Consultation Focus (Optional)")}
            </label>
            <select
              value={symptomCategory}
              onChange={(e) => setSymptomCategory(e.target.value)}
              className="w-full px-3 py-2 bg-ayur-raised/40 border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none"
            >
              <option value="panchakarma_detox">General Panchakarma Evaluation &amp; Shodhana Planning</option>
              <option value="abhyanga_shirodhara">Abhyanga / Shirodhara Relaxation &amp; Stress Relief</option>
              <option value="joint_pain_spine">Kati Basti / Janu Basti · Spine &amp; Joint Care</option>
              <option value="basti_shodhana">Basti / Virechana / Vamana Detoxification</option>
              <option value="nasya_head">Nasya / Greeva Basti · ENT, Migraine &amp; Neck</option>
            </select>
          </div>

          {/* Preferred Therapy Slot Window */}
          <div>
            <label className="block text-xs font-semibold text-ayur-dark mb-1.5 uppercase tracking-wider">
              Preferred Time Window for Panchakarma Sessions
            </label>
            <div className="grid grid-cols-3 gap-2">
              {[
                { id: "MORNING", label: "Morning", sub: "08:00 – 12:00" },
                { id: "AFTERNOON", label: "Afternoon", sub: "12:00 – 16:30" },
                { id: "FLEXIBLE", label: "Flexible", sub: "Any slot" },
              ].map((win) => (
                <button
                  key={win.id}
                  type="button"
                  onClick={() => setPreferredWindow(win.id)}
                  className={`p-2.5 rounded-xl border text-center transition-all ${
                    preferredWindow === win.id
                      ? "bg-ayur-primary/10 border-ayur-primary text-ayur-primary"
                      : "bg-ayur-raised/40 border-ayur-border text-ayur-dark"
                  }`}
                >
                  <div className="text-xs font-bold">{win.label}</div>
                  <div className="text-[10px] text-ayur-muted">{win.sub}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Form Actions */}
          <div className="pt-2 flex gap-3">
            <button
              type="button"
              onClick={onBack}
              className="flex-1 py-3 px-4 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs sm:text-sm hover:bg-ayur-secondary/20 transition-all"
            >
              {t("common.back", "Back")}
            </button>
            <button
              type="submit"
              disabled={loading}
              className="flex-2 py-3 px-5 bg-ayur-primary text-white rounded-xl font-bold text-xs sm:text-sm hover:bg-ayur-dark active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed shadow-sm transition-all flex items-center justify-center gap-2"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{loading ? "Generating Pass..." : t("booking.get_pass", "Generate Digital Check-In Pass")}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
