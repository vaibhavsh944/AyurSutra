import React, { useEffect, useState } from "react";
import { User, Users, Plus, Calendar, ShieldCheck, ChevronRight, Activity, Bot, QrCode, ClipboardCheck, CheckCircle2, Sparkles, Mail, Phone, History } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { DashboardBooking, DashboardData, FamilyMember, patientApi, PatientProfileData } from "../services/api";
import { isFirebaseGoogleAuthConfigured, signInWithGooglePopup } from "../services/firebaseAuth";

interface FamilyHubScreenProps {
  currentLang: string;
  audioMode: boolean;
  members: FamilyMember[];
  recentBookings?: DashboardBooking[];
  panchakarmaSummary?: DashboardData["panchakarma_summary"];
  whatToDoNext?: DashboardData["what_to_do_next"];
  updates?: NonNullable<DashboardData["updates"]>;
  onSelectMember: (member: FamilyMember) => void;
  onBookDirectPanchakarma?: (member?: FamilyMember) => void;
  onMarkNotificationRead?: (notificationId: string) => void;
  onOpenExistingBooking?: (booking: DashboardBooking, member: FamilyMember) => void;
  onStartWellnessIntake?: (member: FamilyMember, preregId?: string) => void;
  onAddNewMember: (intent?: "direct_panchakarma" | "doctor_consult") => void;
  onOpenRights: () => void;
  onOpenQueue: () => void;
  onOpenPanchakarma?: () => void;
  onOpenCareSummary?: () => void;
  onOpenFaq?: () => void;
}

export const FamilyHubScreen: React.FC<FamilyHubScreenProps> = ({
  currentLang,
  audioMode,
  members,
  recentBookings = [],
  panchakarmaSummary,
  whatToDoNext,
  updates = [],
  onSelectMember,
  onBookDirectPanchakarma,
  onMarkNotificationRead,
  onOpenExistingBooking,
  onStartWellnessIntake,
  onAddNewMember,
  onOpenRights,
  onOpenQueue,
  onOpenPanchakarma,
  onOpenCareSummary,
  onOpenFaq,
}) => {
  const findActiveBooking = (member: FamilyMember): DashboardBooking | undefined => {
    const activeStatuses = new Set(["SUBMITTED", "ARRIVED_LOBBY", "VERIFIED_CHECKED_IN", "CHECKED_IN", "WAITING", "IN_CONSULTATION"]);
    return recentBookings.find((b) => {
      if (!activeStatuses.has((b.status || "").toUpperCase())) return false;
      if (b.family_member_id && b.family_member_id === member.id) return true;
      if (b.linked_uhid && member.uhid && b.linked_uhid === member.uhid) return true;
      if (b.patient_name && member.name && b.patient_name.trim().toLowerCase() === member.name.trim().toLowerCase()) return true;
      return false;
    });
  };
  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const [profile, setProfile] = useState<PatientProfileData | null>(null);
  const [visitIntent, setVisitIntent] = useState<"direct_panchakarma" | "doctor_consult" | null>(null);
  const [intentWarning, setIntentWarning] = useState<boolean>(false);
  const [showEmailHistory, setShowEmailHistory] = useState(false);
  const [linkingEmail, setLinkingEmail] = useState(false);
  const [demoEmailInput, setDemoEmailInput] = useState("");
  const [showDemoEmailBox, setShowDemoEmailBox] = useState(false);
  const [emailStatusMsg, setEmailStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    patientApi.getMyProfile().then(setProfile).catch(() => {});
  }, []);

  const handleLinkGmail = async () => {
    setEmailStatusMsg(null);
    if (!isFirebaseGoogleAuthConfigured()) {
      setShowDemoEmailBox(true);
      return;
    }
    setLinkingEmail(true);
    try {
      const fb = await signInWithGooglePopup();
      const updated = await patientApi.linkEmailToken({ idToken: fb.idToken });
      setProfile(updated);
      setEmailStatusMsg(`Linked ${updated.primary_email}`);
    } catch (err: any) {
      const msg = String(err?.code || err?.message || "");
      if (
        msg.includes("popup") ||
        msg.includes("unauthorized-domain") ||
        msg.includes("operation-not-allowed") ||
        msg.includes("network-request-failed")
      ) {
        setShowDemoEmailBox(true);
      } else {
        setEmailStatusMsg(err?.message || "Unable to link Gmail.");
      }
    } finally {
      setLinkingEmail(false);
    }
  };

  const handleDemoLinkGmail = async () => {
    if (!demoEmailInput.includes("@")) return;
    setLinkingEmail(true);
    setEmailStatusMsg(null);
    try {
      const updated = await patientApi.linkEmailToken({ demoEmail: demoEmailInput.trim() });
      setProfile(updated);
      setShowDemoEmailBox(false);
      setDemoEmailInput("");
      setEmailStatusMsg(`Linked ${updated.primary_email}`);
    } catch (err: any) {
      setEmailStatusMsg(err?.message || "Unable to link Gmail.");
    } finally {
      setLinkingEmail(false);
    }
  };

  const audioPrompt = t("audio.select_patient", "Select which family member this hospital visit is for, or add a new person.");

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-5">
      {/* Voice Prompt Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      {/* Prominent "What You Should Do Next" Guidance Card */}
      {whatToDoNext && (
        <div className="bg-white rounded-2xl p-4 border-2 border-emerald-500/40 shadow-xs space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
              {whatToDoNext.badge || "NEXT STEP"}
            </span>
            <span className="text-[11px] font-bold text-ayur-muted">What You Should Do Next</span>
          </div>
          <div className="font-bold text-sm text-ayur-dark">{whatToDoNext.title}</div>
          <p className="text-xs text-ayur-muted leading-relaxed">{whatToDoNext.message}</p>
          <div className="pt-1 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                if (whatToDoNext.action_target === "direct_panchakarma" && onBookDirectPanchakarma) {
                  onBookDirectPanchakarma(members[0]);
                } else if (whatToDoNext.action_target === "panchakarma_schedule" && onOpenPanchakarma) {
                  onOpenPanchakarma();
                } else if (whatToDoNext.action_target === "care_summary" && onOpenCareSummary) {
                  onOpenCareSummary();
                } else {
                  onOpenQueue();
                }
              }}
              className="px-3.5 py-2 rounded-xl bg-ayur-primary text-white text-xs font-bold cursor-pointer"
            >
              {whatToDoNext.action_label}
            </button>
          </div>
        </div>
      )}

      {/* STEP 1 (Mandatory): Choose Visit Type — Book Therapy Slot OR See a Doctor */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="text-xs font-extrabold uppercase tracking-wider text-ayur-dark">
            Step 1 · What would you like to book?
          </div>
          {visitIntent && (
            <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
              {visitIntent === "direct_panchakarma" ? "Therapy Slot Selected" : "Doctor Visit Selected"}
            </span>
          )}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <button
            type="button"
            onClick={() => {
              setVisitIntent("direct_panchakarma");
              setIntentWarning(false);
            }}
            className={`p-5 rounded-2xl text-left space-y-1.5 shadow-sm cursor-pointer transition-all active:scale-[0.99] border-2 ${
              visitIntent === "direct_panchakarma"
                ? "bg-emerald-700 text-white border-emerald-900 ring-2 ring-emerald-300"
                : "bg-emerald-700/95 hover:bg-emerald-800 text-white border-transparent"
            }`}
          >
            <div className="flex items-center gap-2 font-extrabold text-base">
              <Sparkles className="w-5 h-5 shrink-0" />
              <span>Book Therapy Slot</span>
            </div>
            <p className="text-xs text-emerald-100 leading-relaxed">
              Choose an open Panchakarma time directly — no doctor visit needed
            </p>
          </button>

          <button
            type="button"
            onClick={() => {
              setVisitIntent("doctor_consult");
              setIntentWarning(false);
            }}
            className={`p-5 rounded-2xl bg-white text-left space-y-1.5 shadow-xs cursor-pointer transition-all active:scale-[0.99] border-2 ${
              visitIntent === "doctor_consult"
                ? "border-ayur-primary ring-2 ring-emerald-200"
                : "border-ayur-border hover:border-ayur-primary"
            }`}
          >
            <div className="flex items-center gap-2 font-extrabold text-base text-ayur-dark">
              <Calendar className="w-5 h-5 text-ayur-primary shrink-0" />
              <span>See a Doctor</span>
            </div>
            <p className="text-xs text-ayur-muted leading-relaxed">
              Book a checkup and get a personalized treatment plan
            </p>
          </button>
        </div>
        {intentWarning && (
          <div className="text-xs font-semibold text-amber-800 bg-amber-50 border border-amber-300 rounded-xl px-3 py-2">
            Please select <strong>Book Therapy Slot</strong> or <strong>See a Doctor</strong> first before selecting or registering a patient.
          </div>
        )}
      </div>

      {/* Live Panchakarma & Care Updates Feed */}
      {updates.length > 0 && (
        <div className="bg-emerald-50/80 rounded-2xl p-4 border border-emerald-200 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-emerald-800 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-emerald-700" />
              <span>Hospital Care Notifications ({updates.length})</span>
            </span>
          </div>
          <div className="space-y-2">
            {updates.slice(0, 4).map((upd) => (
              <div
                key={upd.id}
                onClick={() => {
                  if (upd.notification_id && !upd.is_read && onMarkNotificationRead) {
                    onMarkNotificationRead(upd.notification_id);
                  }
                  if (upd.action_target === "direct_panchakarma" && onBookDirectPanchakarma) {
                    onBookDirectPanchakarma(members[0]);
                  } else if (upd.action_target === "panchakarma_schedule" && onOpenPanchakarma) {
                    onOpenPanchakarma();
                  } else if (upd.action_target === "care_summary" && onOpenCareSummary) {
                    onOpenCareSummary();
                  } else if (upd.action_target === "live_token") {
                    onOpenQueue();
                  }
                }}
                className={`w-full text-left p-3 rounded-xl bg-white border transition-all flex items-center justify-between gap-2 cursor-pointer ${
                  upd.is_read === false ? "border-emerald-400 shadow-xs" : "border-emerald-200/80 hover:border-emerald-400"
                }`}
              >
                <div className="space-y-0.5 min-w-0">
                  <div className="text-xs font-bold text-ayur-dark truncate flex items-center gap-1.5">
                    {upd.is_read === false && <span className="w-2 h-2 rounded-full bg-emerald-600 shrink-0" />}
                    <span>{upd.title}</span>
                  </div>
                  <div className="text-[11px] text-ayur-muted leading-snug">{upd.detail}</div>
                </div>
                <ChevronRight className="w-4 h-4 text-emerald-700 shrink-0" />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Header & Quick Action */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-ayur-dark flex items-center gap-2">
            <Users className="w-5 h-5 text-ayur-primary" />
            <span>Step 2 · {t("family.title", "Select or Add Patient")}</span>
          </h2>
          <p className="text-xs text-ayur-muted mt-0.5">
            {visitIntent === "direct_panchakarma"
              ? "Choose who this Panchakarma therapy slot is for, or add a new person"
              : visitIntent === "doctor_consult"
              ? "Choose who this doctor consultation is for, or add a new person"
              : "First choose Book Therapy Slot or See a Doctor above"}
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            if (!visitIntent) {
              setIntentWarning(true);
              return;
            }
            onAddNewMember(visitIntent);
          }}
          className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold active:scale-95 transition-all shadow-sm cursor-pointer ${
            visitIntent
              ? "bg-ayur-primary text-white hover:bg-ayur-dark"
              : "bg-ayur-raised text-ayur-muted border border-ayur-border"
          }`}
        >
          <Plus className="w-4 h-4" />
          <span>{t("family.add_member", "Add Person")}</span>
        </button>
      </div>

      {/* Family Members Grid / Cards */}
      <div className="space-y-3">
        {members.length === 0 ? (
          <div className="bg-white rounded-2xl p-8 border border-dashed border-ayur-border text-center space-y-3">
            <div className="w-12 h-12 bg-ayur-raised rounded-2xl flex items-center justify-center mx-auto text-ayur-muted">
              <User className="w-6 h-6" />
            </div>
            <div>
              <p className="font-semibold text-sm text-ayur-dark">
                {t("family.no_members", "No family members registered yet")}
              </p>
              <p className="text-xs text-ayur-muted mt-1">
                {t("family.add_first_prompt", "Add yourself or a family member to generate an intake pass")}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                if (!visitIntent) {
                  setIntentWarning(true);
                  return;
                }
                onAddNewMember(visitIntent);
              }}
              className="py-2.5 px-5 bg-ayur-primary text-white rounded-xl text-xs font-bold hover:bg-ayur-dark active:scale-95 transition-all cursor-pointer"
            >
              {t("family.register_now", "Register Patient")}
            </button>
          </div>
        ) : (
          members.map((member) => {
            const activeBooking = findActiveBooking(member);
            const isCheckedIn = activeBooking && ["VERIFIED_CHECKED_IN", "CHECKED_IN", "IN_CONSULTATION"].includes((activeBooking.status || "").toUpperCase());
            return (
              <div
                key={member.id}
                onClick={() => {
                  if (activeBooking && onOpenExistingBooking && visitIntent !== "direct_panchakarma") {
                    onOpenExistingBooking(activeBooking, member);
                    return;
                  }
                  if (!visitIntent) {
                    setIntentWarning(true);
                    return;
                  }
                  if (visitIntent === "direct_panchakarma" && onBookDirectPanchakarma) {
                    onBookDirectPanchakarma(member);
                  } else {
                    onSelectMember(member);
                  }
                }}
                className="bg-white rounded-2xl p-4 sm:p-5 border border-ayur-border hover:border-ayur-primary hover:shadow-md cursor-pointer transition-all space-y-3 group"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3.5 min-w-0">
                    <div className="w-11 h-11 rounded-2xl bg-ayur-raised group-hover:bg-ayur-primary/10 flex items-center justify-center text-ayur-primary flex-shrink-0 transition-colors">
                      <User className="w-5 h-5" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="font-bold text-sm sm:text-base text-ayur-dark truncate">
                          {member.name}
                        </h3>
                        {member.native_name && member.native_name !== member.name && (
                          <span className="text-xs font-normal text-ayur-muted px-1.5 py-0.5 bg-ayur-raised rounded">
                            {member.native_name}
                          </span>
                        )}
                        {activeBooking && (
                          <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3" />
                            {isCheckedIn ? "Checked In" : `Booked · Ref ${activeBooking.booking_ref}`}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-xs text-ayur-muted mt-0.5 flex-wrap">
                        <span className="capitalize font-medium text-ayur-primary">
                          {member.relationship}
                        </span>
                        <span>•</span>
                        <span>{member.age} yrs</span>
                        <span>•</span>
                        <span className="capitalize">{member.gender}</span>
                        {member.uhid && (
                          <>
                            <span>•</span>
                            <span className="font-mono text-emerald-700 bg-emerald-50 px-1.5 py-0.2 rounded font-semibold">
                              {member.uhid}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-shrink-0 ml-2">
                    <span className="hidden sm:inline-flex items-center gap-1 text-xs font-semibold text-ayur-primary bg-ayur-primary/5 px-2.5 py-1 rounded-lg">
                      {activeBooking ? <QrCode className="w-3.5 h-3.5" /> : <Calendar className="w-3.5 h-3.5" />}
                      <span>
                        {activeBooking
                          ? isCheckedIn
                            ? t("family.view_queue", "View Queue")
                            : t("family.view_pass", "View Check-In Pass")
                          : t("family.book_visit", "Book Visit")}
                      </span>
                    </span>
                    <ChevronRight className="w-5 h-5 text-ayur-muted group-hover:text-ayur-primary group-hover:translate-x-0.5 transition-all" />
                  </div>
                </div>

                {activeBooking && onStartWellnessIntake && (
                  <div className="pt-2 border-t border-ayur-border/60 flex items-center justify-between gap-2">
                    <span className="text-[11px] text-ayur-muted">
                      {activeBooking.intake_submitted
                        ? "Pre-visit 21-Q Wellness Form shared with doctor"
                        : "Save time at OPD: fill 21-question wellness profile before check-in"}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onStartWellnessIntake(member, activeBooking.prereg_id);
                      }}
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all ${
                        activeBooking.intake_submitted
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
                          : "bg-amber-50 text-amber-800 border border-amber-300 hover:bg-amber-100"
                      }`}
                    >
                      <ClipboardCheck className="w-3.5 h-3.5" />
                      <span>{activeBooking.intake_submitted ? "Update 21-Q Form" : "Fill 21-Q Form"}</span>
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Auxiliary Nav Buttons (Queue, Panchakarma Schedule, DPDP Rights, Hospital FAQ Guide) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
        <button
          type="button"
          onClick={onOpenQueue}
          className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3 cursor-pointer"
        >
          <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center flex-shrink-0">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-ayur-dark">{t("family.live_queue", "Live Queue")}</div>
            <div className="text-[11px] text-ayur-muted">{t("family.live_queue_sub", "Check token status")}</div>
          </div>
        </button>

        {onOpenPanchakarma && (
          <button
            type="button"
            onClick={onOpenPanchakarma}
            className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3 cursor-pointer"
          >
            <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center flex-shrink-0">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-ayur-dark flex items-center gap-1.5">
                <span>Therapy Schedule</span>
                {panchakarmaSummary && panchakarmaSummary.active_courses > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full bg-emerald-600 text-white text-[10px] font-black">
                    {panchakarmaSummary.active_courses}
                  </span>
                )}
              </div>
              <div className="text-[11px] text-ayur-muted">
                {panchakarmaSummary?.next_session
                  ? `Next: ${panchakarmaSummary.next_session.session_date} ${panchakarmaSummary.next_session.start_time} · ${panchakarmaSummary.next_session.room_name}`
                  : panchakarmaSummary && panchakarmaSummary.awaiting_availability > 0
                    ? "Action needed: set preferred timings"
                    : "Panchakarma sittings & availability"}
              </div>
            </div>
          </button>
        )}

        {onOpenCareSummary && (
          <button
            type="button"
            onClick={onOpenCareSummary}
            className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3 cursor-pointer"
          >
            <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-700 flex items-center justify-center flex-shrink-0">
              <ClipboardCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-ayur-dark">Follow-Up &amp; Discharge Care</div>
              <div className="text-[11px] text-ayur-muted">IPD discharge summary &amp; follow-up visits</div>
            </div>
          </button>
        )}

        <button
          type="button"
          onClick={onOpenRights}
          className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3 cursor-pointer"
        >
          <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center flex-shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-ayur-dark">{t("family.privacy_rights", "Privacy & Rights")}</div>
            <div className="text-[11px] text-ayur-muted">{t("family.privacy_rights_sub", "Privacy & Record Requests")}</div>
          </div>
        </button>

        {onOpenFaq && (
          <button
            type="button"
            onClick={onOpenFaq}
            className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3"
          >
            <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center flex-shrink-0">
              <Bot className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-ayur-dark">{t("family.faq_guide", "Hospital Guide AI")}</div>
              <div className="text-[11px] text-ayur-muted">{t("family.faq_guide_sub", "OPD & Panchakarma FAQs")}</div>
            </div>
          </button>
        )}
      </div>

      {/* Patient Account Identity & Gmail Sign-In History */}
      <div className="bg-white rounded-2xl p-4 border border-ayur-border space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <div className="text-xs font-bold text-ayur-dark flex items-center gap-1.5">
              <Mail className="w-4 h-4 text-ayur-primary" />
              <span>Account Contact &amp; Gmail History</span>
            </div>
            <div className="text-[11px] text-ayur-muted flex flex-wrap items-center gap-2">
              {profile?.primary_phone && (
                <span className="inline-flex items-center gap-1 font-medium text-ayur-dark">
                  <Phone className="w-3 h-3 text-emerald-700" /> +91 {profile.primary_phone}
                </span>
              )}
              {profile?.primary_email ? (
                <span className="inline-flex items-center gap-1 font-medium text-emerald-800 bg-emerald-50 px-2 py-0.5 rounded-full">
                  {profile.primary_email}
                </span>
              ) : (
                <span>No Gmail linked yet</span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={linkingEmail}
              onClick={handleLinkGmail}
              className="px-3 py-1.5 rounded-xl bg-ayur-raised border border-ayur-border hover:border-ayur-primary text-xs font-semibold text-ayur-dark transition-all"
            >
              {profile?.primary_email ? "Switch Gmail" : "Link Gmail"}
            </button>
            <button
              type="button"
              onClick={() => setShowEmailHistory((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-ayur-raised/60 text-xs font-semibold text-ayur-muted hover:text-ayur-dark"
            >
              <History className="w-3.5 h-3.5" />
              <span>History ({profile?.email_history?.length ?? 0})</span>
            </button>
          </div>
        </div>

        {emailStatusMsg && (
          <div className="text-[11px] font-medium text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-lg">
            {emailStatusMsg}
          </div>
        )}

        {showDemoEmailBox && (
          <div className="flex gap-2 pt-1">
            <input
              type="email"
              placeholder="Enter Gmail address (e.g. name@gmail.com)"
              value={demoEmailInput}
              onChange={(e) => setDemoEmailInput(e.target.value)}
              className="flex-1 px-3 py-1.5 bg-ayur-raised/40 border border-ayur-border rounded-lg text-xs outline-none focus:border-ayur-primary"
            />
            <button
              type="button"
              disabled={linkingEmail || !demoEmailInput.includes("@")}
              onClick={handleDemoLinkGmail}
              className="px-3 py-1.5 bg-ayur-primary text-white rounded-lg text-xs font-bold disabled:opacity-50"
            >
              Save
            </button>
          </div>
        )}

        {showEmailHistory && (
          <div className="pt-2 border-t border-ayur-border space-y-1.5">
            {!profile?.email_history?.length ? (
              <p className="text-[11px] text-ayur-muted">No Gmail sign-in events recorded yet.</p>
            ) : (
              profile.email_history.map((h) => (
                <div key={h.id} className="flex items-center justify-between text-[11px] bg-ayur-raised/40 px-2.5 py-1.5 rounded-lg">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="px-1.5 py-0.5 rounded bg-white border border-ayur-border font-mono text-[10px] font-bold text-ayur-dark">
                      {h.event_type}
                    </span>
                    <span className="font-medium text-ayur-dark truncate">{h.email}</span>
                  </div>
                  <span className="text-ayur-muted shrink-0 ml-2">
                    {new Date(h.created_at).toLocaleString()}
                  </span>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
};
