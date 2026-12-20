import React, { useState, useEffect, useMemo } from "react";
import {
  Bot,
  Home,
  Sparkles,
  CalendarClock,
  CalendarCheck,
  ListOrdered,
  HelpCircle,
  X,
  ChevronRight,
  Bell,
  HeartPulse,
  AlertTriangle,
  Info,
  CheckCheck,
} from "lucide-react";
import { Header } from "./components/Header";
import { AuthScreen } from "./screens/AuthScreen";
import { FamilyHubScreen } from "./screens/FamilyHubScreen";
import { RegistrationScreen } from "./screens/RegistrationScreen";
import { ConsentScreen } from "./screens/ConsentScreen";
import { PreBookingScreen } from "./screens/PreBookingScreen";
import { DigitalPassScreen } from "./screens/DigitalPassScreen";
import { LiveTokenScreen } from "./screens/LiveTokenScreen";
import { DpdpRightsScreen } from "./screens/DpdpRightsScreen";
import { TherapyScheduleScreen } from "./screens/TherapyScheduleScreen";
import { CareSummaryScreen } from "./screens/CareSummaryScreen";
import { DirectPanchakarmaBookingScreen } from "./screens/DirectPanchakarmaBookingScreen";
import { PrakritiIntakeWizard } from "./features/prakriti/PrakritiIntakeWizard";
import { PatientFaqDrawer } from "./features/assistant/PatientFaqDrawer";
import { patientApi, DashboardBooking, DashboardData, FamilyMember, PreregistrationResponse } from "./services/api";
import { audioService } from "./services/audio";
import {
  formatNotificationTime,
  organizePortalUpdates,
  type NotificationCategory,
  type OrganizedNotification,
} from "./utils/notificationOrganizer";

export type ScreenState =
  | "auth"
  | "family_hub"
  | "registration"
  | "consent"
  | "prebooking"
  | "digital_pass"
  | "live_token"
  | "dpdp_rights"
  | "prakriti_intake"
  | "panchakarma_schedule"
  | "direct_panchakarma"
  | "care_summary";

const LAST_PASS_KEY = "ayursutra_patient_last_pass";
const LAST_SCREEN_KEY = "ayursutra_patient_screen";

const NOTIFICATION_CATEGORY_META: Record<
  NotificationCategory,
  { icon: React.ComponentType<{ className?: string }>; badgeClass: string; iconWrapClass: string }
> = {
  booking: {
    icon: CalendarCheck,
    badgeClass: "bg-emerald-50 text-emerald-800 border-emerald-200",
    iconWrapClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  availability: {
    icon: CalendarClock,
    badgeClass: "bg-teal-50 text-teal-800 border-teal-200",
    iconWrapClass: "bg-teal-50 text-teal-700 border-teal-200",
  },
  care: {
    icon: HeartPulse,
    badgeClass: "bg-sky-50 text-sky-800 border-sky-200",
    iconWrapClass: "bg-sky-50 text-sky-700 border-sky-200",
  },
  queue: {
    icon: ListOrdered,
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
    iconWrapClass: "bg-amber-50 text-amber-700 border-amber-200",
  },
  urgent: {
    icon: AlertTriangle,
    badgeClass: "bg-rose-50 text-rose-700 border-rose-200",
    iconWrapClass: "bg-rose-50 text-rose-700 border-rose-200",
  },
  update: {
    icon: Info,
    badgeClass: "bg-slate-100 text-slate-700 border-slate-200",
    iconWrapClass: "bg-slate-100 text-slate-700 border-slate-200",
  },
};

export function App() {
  const [currentLang, setCurrentLang] = useState<string>(() => {
    return localStorage.getItem("ayursutra_patient_lang") || "en";
  });
  const [audioMode, setAudioMode] = useState<boolean>(() => {
    return localStorage.getItem("ayursutra_audio_mode") === "true";
  });
  const [isKioskMode, setIsKioskMode] = useState<boolean>(() => {
    return window.location.search.includes("mode=kiosk") || false;
  });

  const [screen, setScreen] = useState<ScreenState>("auth");
  const [familyMembers, setFamilyMembers] = useState<FamilyMember[]>([]);
  const [recentBookings, setRecentBookings] = useState<DashboardBooking[]>([]);
  const [panchakarmaSummary, setPanchakarmaSummary] = useState<DashboardData["panchakarma_summary"] | undefined>(undefined);
  const [whatToDoNext, setWhatToDoNext] = useState<DashboardData["what_to_do_next"] | undefined>(undefined);
  const [portalUpdates, setPortalUpdates] = useState<NonNullable<DashboardData["updates"]>>([]);
  const [selectedMember, setSelectedMember] = useState<Partial<FamilyMember> | null>(null);
  const [consentSnapshot, setConsentSnapshot] = useState<any>(null);
  const [currentPass, setCurrentPass] = useState<PreregistrationResponse | null>(() => {
    try {
      const saved = localStorage.getItem(LAST_PASS_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [intakePreregId, setIntakePreregId] = useState<string | null>(null);
  const [bookingIntent, setBookingIntent] = useState<"direct_panchakarma" | "doctor_consult" | null>(null);
  const [faqOpen, setFaqOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  // Persist current screen (for safe reload restoration)
  const navigateTo = (next: ScreenState) => {
    setScreen(next);
    if (next !== "auth") {
      localStorage.setItem(LAST_SCREEN_KEY, next);
    }
  };

  // Sync language with localStorage
  const handleLanguageChange = (lang: string) => {
    setCurrentLang(lang);
    localStorage.setItem("ayursutra_patient_lang", lang);
  };

  // Sync audio mode with service
  const handleAudioModeToggle = (enabled: boolean) => {
    setAudioMode(enabled);
    audioService.setAudioMode(enabled);
  };

  const syncPortalState = () => {
    if (!patientApi.isAuthenticated()) return;
    patientApi
      .getFamilyMembers()
      .then((members) => setFamilyMembers(members))
      .catch(() => {});
    patientApi
      .getDashboard()
      .then((dash) => {
        setRecentBookings(dash.recent_bookings || []);
        setPanchakarmaSummary(dash.panchakarma_summary);
        setWhatToDoNext(dash.what_to_do_next);
        setPortalUpdates(dash.updates || []);
      })
      .catch(() => {});
  };

  // Check initial session & restore booking/pass state cleanly on reload
  useEffect(() => {
    if (patientApi.isAuthenticated()) {
      Promise.all([patientApi.getFamilyMembers(), patientApi.getDashboard().catch(() => null)])
        .then(([members, dash]) => {
          setFamilyMembers(members);
          const bookings = dash?.recent_bookings || [];
          setRecentBookings(bookings);
          setPanchakarmaSummary(dash?.panchakarma_summary);
          setWhatToDoNext(dash?.what_to_do_next);
          setPortalUpdates(dash?.updates || []);
          const savedScreen = localStorage.getItem(LAST_SCREEN_KEY) as ScreenState | null;
          if (savedScreen === "digital_pass" && currentPass) {
            setScreen("digital_pass");
          } else if (savedScreen === "live_token") {
            setScreen("live_token");
          } else if (savedScreen === "dpdp_rights") {
            setScreen("dpdp_rights");
          } else if (savedScreen === "panchakarma_schedule") {
            setScreen("panchakarma_schedule");
          } else if (savedScreen === "direct_panchakarma") {
            setScreen("direct_panchakarma");
          } else if (savedScreen === "care_summary") {
            setScreen("care_summary");
          } else {
            setScreen("family_hub");
          }
        })
        .catch((err: any) => {
          if (err?.status === 401) {
            patientApi.clearSession();
            setScreen("auth");
          } else {
            setScreen("family_hub");
          }
        });
    }
  }, []);

  // Keep family members and active bookings synced when returning to Family Hub + 15s live poll
  useEffect(() => {
    if (screen !== "family_hub") return;
    syncPortalState();
    const timer = window.setInterval(syncPortalState, 15000);
    return () => window.clearInterval(timer);
  }, [screen]);

  const handleAuthSuccess = (_familyAccountId: string, members: FamilyMember[]) => {
    setFamilyMembers(members);
    navigateTo("family_hub");
    syncPortalState();
  };

  const handleSignOut = () => {
    patientApi.clearSession();
    localStorage.removeItem(LAST_PASS_KEY);
    localStorage.removeItem(LAST_SCREEN_KEY);
    setSelectedMember(null);
    setConsentSnapshot(null);
    setCurrentPass(null);
    setRecentBookings([]);
    setScreen("auth");
  };

  const handleOpenExistingBooking = async (booking: DashboardBooking, member: FamilyMember) => {
    setSelectedMember(member);
    const statusUpper = (booking.status || "").toUpperCase();
    if (["VERIFIED_CHECKED_IN", "CHECKED_IN", "IN_CONSULTATION"].includes(statusUpper)) {
      navigateTo("live_token");
      return;
    }
    try {
      const pass = await patientApi.getPreregistration(booking.prereg_id);
      setCurrentPass(pass);
      localStorage.setItem(LAST_PASS_KEY, JSON.stringify(pass));
      navigateTo("digital_pass");
    } catch {
      if (booking.qr_payload) {
        let parsedQr = booking.qr_payload;
        if (typeof parsedQr === "string") {
          try {
            parsedQr = JSON.parse(parsedQr);
          } catch {
            parsedQr = { prereg_id: booking.prereg_id, booking_ref: booking.booking_ref, checksum: "" };
          }
        }
        const pass: PreregistrationResponse = {
          prereg_id: booking.prereg_id,
          booking_ref: booking.booking_ref,
          status: booking.status,
          qr_payload: parsedQr,
          requested_date: booking.requested_date,
          department_name: booking.department_code || "Panchakarma Department",
        };
        setCurrentPass(pass);
        localStorage.setItem(LAST_PASS_KEY, JSON.stringify(pass));
        navigateTo("digital_pass");
      }
    }
  };

  const organizedUpdates = useMemo(() => organizePortalUpdates(portalUpdates), [portalUpdates]);

  const handleOpenNotification = async (entry: OrganizedNotification) => {
    if (entry.isUnread && entry.notificationIds.length > 0) {
      await Promise.all(
        entry.notificationIds.map((nid) => patientApi.markNotificationRead(nid).catch(() => {}))
      );
      syncPortalState();
    }
    setNotificationsOpen(false);
    const target = entry.item.action_target;
    if (target === "direct_panchakarma") {
      navigateTo("direct_panchakarma");
    } else if (target === "panchakarma_schedule") {
      navigateTo("panchakarma_schedule");
    } else if (target === "care_summary") {
      navigateTo("care_summary");
    } else if (target === "live_token") {
      navigateTo("live_token");
    }
  };

  return (
    <div className="min-h-screen bg-[#f7f9f6] flex flex-col font-sans">
      <Header
        currentLang={currentLang}
        onLanguageChange={handleLanguageChange}
        audioMode={audioMode}
        onAudioModeToggle={handleAudioModeToggle}
        onSignOut={handleSignOut}
        showSignOut={screen !== "auth"}
        isKioskMode={isKioskMode}
        notificationCount={organizedUpdates.unreadDisplayedCount}
        onOpenNotifications={() => setNotificationsOpen((prev) => !prev)}
      />

      {/* Notifications Drawer opened from Top Bell Icon */}
      {screen !== "auth" && notificationsOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/35 flex items-start justify-center pt-16 px-4"
          onClick={() => setNotificationsOpen(false)}
        >
          <div
            className="w-full max-w-md bg-white rounded-2xl border border-ayur-border shadow-2xl overflow-hidden max-h-[75vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-4 py-3 border-b border-ayur-border flex items-center justify-between gap-2 bg-emerald-50/60">
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="p-2 rounded-xl bg-emerald-100 border border-emerald-200 text-ayur-primary shrink-0">
                  <Bell className="w-4 h-4" />
                </span>
                <div className="min-w-0">
                  <div className="text-sm font-extrabold text-ayur-dark">Notifications</div>
                  <div className="text-[10px] font-semibold text-ayur-muted">
                    {organizedUpdates.totalCount === 0
                      ? "No updates yet"
                      : `${organizedUpdates.unreadDisplayedCount > 0 ? `${organizedUpdates.unreadDisplayedCount} new` : "All caught up"} · ${organizedUpdates.totalCount} update${organizedUpdates.totalCount === 1 ? "" : "s"}`}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {organizedUpdates.unreadDisplayedCount > 0 && (
                  <button
                    type="button"
                    onClick={async () => {
                      await Promise.all(
                        organizedUpdates.allUnreadNotificationIds.map((nid) =>
                          patientApi.markNotificationRead(nid).catch(() => {})
                        )
                      );
                      syncPortalState();
                    }}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white border border-emerald-200 text-[10px] font-bold text-emerald-700 hover:bg-emerald-50 cursor-pointer"
                  >
                    <CheckCheck className="w-3.5 h-3.5" />
                    <span>Mark all read</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setNotificationsOpen(false)}
                  className="p-1.5 rounded-lg hover:bg-white text-ayur-muted hover:text-ayur-dark cursor-pointer"
                  aria-label="Close notifications"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="overflow-y-auto p-3 space-y-2">
              {organizedUpdates.items.length === 0 ? (
                <div className="text-center py-10 px-4 space-y-2">
                  <span className="inline-flex p-3 rounded-2xl bg-emerald-50 border border-emerald-100 text-ayur-primary">
                    <Bell className="w-5 h-5" />
                  </span>
                  <div className="text-xs font-bold text-ayur-dark">You&apos;re all caught up</div>
                  <div className="text-[11px] text-ayur-muted">
                    New booking, schedule, and availability updates will appear here.
                  </div>
                </div>
              ) : (
                <>
                  {organizedUpdates.items.map((entry) => {
                    const { item, summary, isUnread, groupCount } = entry;
                    const meta = NOTIFICATION_CATEGORY_META[summary.category];
                    const MetaIcon = meta.icon;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleOpenNotification(entry)}
                        className={`w-full text-left p-3 rounded-2xl border flex items-start gap-2.5 transition-all cursor-pointer ${
                          isUnread
                            ? "bg-emerald-50/60 border-emerald-300 border-l-4 border-l-emerald-600 shadow-xs"
                            : "bg-white border-ayur-border hover:border-emerald-200 hover:bg-emerald-50/20"
                        }`}
                      >
                        <span className={`p-2 rounded-xl border shrink-0 ${meta.iconWrapClass}`}>
                          <MetaIcon className="w-4 h-4" />
                        </span>
                        <span className="min-w-0 flex-1 space-y-1 block">
                          <span className="flex items-center justify-between gap-2">
                            <span className="flex flex-wrap items-center gap-1.5">
                              {isUnread && (
                                <span
                                  className="w-2 h-2 rounded-full bg-emerald-600 shrink-0"
                                  aria-label="Unread"
                                />
                              )}
                              <span
                                className={`px-1.5 py-0.5 rounded-md border text-[9px] font-extrabold uppercase tracking-wide ${meta.badgeClass}`}
                              >
                                {summary.label}
                              </span>
                              <span className="text-[10px] font-semibold text-ayur-muted">
                                {formatNotificationTime(item.timestamp)}
                              </span>
                            </span>
                            <ChevronRight className="w-4 h-4 text-ayur-muted shrink-0" />
                          </span>

                          <span
                            className={`block text-xs leading-snug ${
                              isUnread ? "font-extrabold text-ayur-dark" : "font-bold text-ayur-dark/85"
                            }`}
                          >
                            {summary.title}
                          </span>

                          {summary.subtitle && (
                            <span className="block text-[11px] font-semibold text-ayur-dark/85 leading-snug">
                              {summary.subtitle}
                            </span>
                          )}

                          {summary.category === "availability" && (!!summary.days?.length || !!summary.timeRange) && (
                            <span className="flex flex-wrap items-center gap-1 pt-0.5">
                              {(summary.days || []).map((day) => (
                                <span
                                  key={day}
                                  className="px-1.5 py-0.5 rounded-md bg-white border border-teal-200 text-[10px] font-bold text-teal-800"
                                >
                                  {day}
                                </span>
                              ))}
                              {summary.timeRange && (
                                <span className="px-2 py-0.5 rounded-md bg-teal-700 text-white text-[10px] font-bold">
                                  {summary.timeRange}
                                </span>
                              )}
                            </span>
                          )}

                          {summary.schedule && (
                            <span className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-[11px] font-bold text-emerald-800">
                              <CalendarClock className="w-3 h-3 shrink-0" />
                              <span>{summary.schedule}</span>
                            </span>
                          )}

                          {summary.detail && (
                            <span className="block text-[11px] text-ayur-muted leading-snug line-clamp-3">
                              {summary.detail}
                            </span>
                          )}

                          {!!summary.nextDates?.length && (
                            <span className="flex flex-wrap items-center gap-1 pt-0.5">
                              <span className="text-[10px] font-bold uppercase tracking-wide text-ayur-muted">
                                Next matching
                              </span>
                              {summary.nextDates.slice(0, 3).map((dateLabel) => (
                                <span
                                  key={dateLabel}
                                  className="px-1.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-bold"
                                >
                                  {dateLabel}
                                </span>
                              ))}
                            </span>
                          )}

                          <span className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                            <span className="text-[10px] font-bold text-ayur-primary">
                              {summary.actionHint} →
                            </span>
                            {groupCount > 1 && (
                              <span className="text-[10px] font-semibold text-ayur-muted">
                                Latest of {groupCount} availability updates
                              </span>
                            )}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                  {organizedUpdates.hiddenGroupedCount > 0 && (
                    <div className="text-center text-[10px] text-ayur-muted pt-1 pb-0.5">
                      {organizedUpdates.hiddenGroupedCount} older availability update
                      {organizedUpdates.hiddenGroupedCount > 1 ? "s" : ""} summarized into the latest update above.
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}

      <main className={`flex-1 ${screen !== "auth" ? "pb-28" : "pb-12"}`}>
        {screen === "auth" && (
          <AuthScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onSuccess={handleAuthSuccess}
            isKioskMode={isKioskMode}
          />
        )}

        {screen === "family_hub" && (
          <FamilyHubScreen
            currentLang={currentLang}
            audioMode={audioMode}
            members={familyMembers}
            recentBookings={recentBookings}
            panchakarmaSummary={panchakarmaSummary}
            whatToDoNext={whatToDoNext}
            updates={portalUpdates}
            onSelectMember={(member) => {
              setSelectedMember(member);
              setBookingIntent("doctor_consult");
              navigateTo("consent");
            }}
            onBookDirectPanchakarma={(member) => {
              if (member) setSelectedMember(member);
              setBookingIntent("direct_panchakarma");
              navigateTo("direct_panchakarma");
            }}
            onMarkNotificationRead={async (nid) => {
              await patientApi.markNotificationRead(nid).catch(() => {});
              syncPortalState();
            }}
            onOpenExistingBooking={handleOpenExistingBooking}
            onStartWellnessIntake={(member, preregId) => {
              setSelectedMember(member);
              setIntakePreregId(preregId || null);
              navigateTo("prakriti_intake");
            }}
            onAddNewMember={(intent) => {
              setSelectedMember(null);
              if (intent) setBookingIntent(intent);
              navigateTo("registration");
            }}
            onOpenRights={() => navigateTo("dpdp_rights")}
            onOpenQueue={() => navigateTo("live_token")}
            onOpenPanchakarma={() => navigateTo("panchakarma_schedule")}
            onOpenCareSummary={() => navigateTo("care_summary")}
            onOpenFaq={() => setFaqOpen(true)}
          />
        )}

        {screen === "registration" && (
          <RegistrationScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => navigateTo("family_hub")}
            onProceedToConsent={async (memberData) => {
              if (bookingIntent === "direct_panchakarma") {
                try {
                  let savedMember = memberData;
                  if (!savedMember?.id) {
                    const created = await patientApi.addFamilyMember(memberData);
                    savedMember = created;
                    const updated = await patientApi.getFamilyMembers().catch(() => null);
                    if (Array.isArray(updated)) {
                      setFamilyMembers(updated);
                    } else if (created.id) {
                      setFamilyMembers((prev) =>
                        prev.some((m) => m.id === created.id) ? prev : [...prev, created]
                      );
                    }
                  }
                  setSelectedMember(savedMember);
                  navigateTo("direct_panchakarma");
                } catch (err: any) {
                  alert(err?.message || "Unable to save new patient profile. Please try again.");
                }
              } else {
                setSelectedMember(memberData);
                navigateTo("consent");
              }
            }}
          />
        )}

        {screen === "consent" && selectedMember && (
          <ConsentScreen
            currentLang={currentLang}
            audioMode={audioMode}
            memberData={selectedMember}
            onBack={() => {
              if (selectedMember.id) {
                navigateTo("family_hub");
              } else {
                navigateTo("registration");
              }
            }}
            onConsentSigned={(consent) => {
              setConsentSnapshot(consent);
              navigateTo("prebooking");
            }}
          />
        )}

        {screen === "prebooking" && selectedMember && consentSnapshot && (
          <PreBookingScreen
            currentLang={currentLang}
            audioMode={audioMode}
            member={selectedMember}
            consentSnapshot={consentSnapshot}
            onBack={() => navigateTo("consent")}
            onPassGenerated={(pass) => {
              setCurrentPass(pass);
              localStorage.setItem(LAST_PASS_KEY, JSON.stringify(pass));
              syncPortalState();
              navigateTo("digital_pass");
            }}
            isKioskMode={isKioskMode}
          />
        )}

        {screen === "digital_pass" && currentPass && (
          <DigitalPassScreen
            currentLang={currentLang}
            audioMode={audioMode}
            passData={currentPass}
            onGoHome={() => {
              if (isKioskMode) {
                handleSignOut();
              } else {
                navigateTo("family_hub");
              }
            }}
            onViewQueue={() => navigateTo("live_token")}
            onStartWellnessIntake={() => {
              setIntakePreregId(currentPass.prereg_id);
              navigateTo("prakriti_intake");
            }}
            isKioskMode={isKioskMode}
          />
        )}

        {screen === "prakriti_intake" && (
          <PrakritiIntakeWizard
            currentLang={currentLang}
            preregId={intakePreregId || currentPass?.prereg_id || null}
            patientName={selectedMember?.name}
            onBack={() => navigateTo(currentPass ? "digital_pass" : "family_hub")}
            onCompleted={() => {
              syncPortalState();
              navigateTo("family_hub");
            }}
          />
        )}

        {screen === "live_token" && (
          <LiveTokenScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => navigateTo("family_hub")}
          />
        )}

        {screen === "dpdp_rights" && (
          <DpdpRightsScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => navigateTo("family_hub")}
          />
        )}

        {screen === "panchakarma_schedule" && (
          <TherapyScheduleScreen
            currentLang={currentLang}
            onBack={() => navigateTo("family_hub")}
            onBookDirectSlot={() => navigateTo("direct_panchakarma")}
          />
        )}

        {screen === "direct_panchakarma" && (
          <DirectPanchakarmaBookingScreen
            currentLang={currentLang}
            members={familyMembers}
            initialMember={selectedMember}
            onBack={() => {
              syncPortalState();
              navigateTo("family_hub");
            }}
            onBookedSuccess={() => {
              syncPortalState();
              navigateTo("panchakarma_schedule");
            }}
            onBookDoctorConsult={() => {
              if (familyMembers[0]) {
                setSelectedMember(familyMembers[0]);
                setBookingIntent("doctor_consult");
                navigateTo("consent");
              } else {
                setBookingIntent("doctor_consult");
                navigateTo("registration");
              }
            }}
            onRegisterNewPatient={() => {
              setSelectedMember(null);
              setBookingIntent("direct_panchakarma");
              navigateTo("registration");
            }}
          />
        )}

        {screen === "care_summary" && (
          <CareSummaryScreen onBack={() => navigateTo("family_hub")} />
        )}
      </main>

      {screen !== "auth" && (
        <>
          <button
            type="button"
            onClick={() => setFaqOpen(true)}
            className="fixed bottom-20 right-4 z-40 inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-ayur-primary text-white text-xs font-bold shadow-lg hover:bg-ayur-dark active:scale-95 transition-all print:hidden"
          >
            <Bot className="w-4 h-4" />
            <span>Ask Guide</span>
          </button>

          <nav
            aria-label="Patient Portal Navigation"
            className="fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-ayur-border shadow-[0_-4px_16px_rgba(0,0,0,0.06)] print:hidden"
          >
            <div className="max-w-xl mx-auto grid grid-cols-5">
              {[
                { id: "family_hub" as ScreenState, label: "Home", icon: Home },
                { id: "direct_panchakarma" as ScreenState, label: "Book Slot", icon: Sparkles },
                { id: "panchakarma_schedule" as ScreenState, label: "My Therapy", icon: CalendarClock },
                { id: "live_token" as ScreenState, label: "Live Queue", icon: ListOrdered },
                { id: "dpdp_rights" as ScreenState, label: "Privacy", icon: HelpCircle },
              ].map((item) => {
                const Icon = item.icon;
                const active = screen === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      if (item.id === "direct_panchakarma") {
                        setBookingIntent("direct_panchakarma");
                        if (familyMembers.length === 0) {
                          setSelectedMember(null);
                          navigateTo("registration");
                          return;
                        }
                      }
                      navigateTo(item.id);
                    }}
                    className={`flex flex-col items-center justify-center gap-1 py-2.5 min-h-[58px] text-[11px] font-bold transition-colors cursor-pointer ${
                      active
                        ? "text-ayur-primary bg-emerald-50/80 border-t-2 border-ayur-primary"
                        : "text-ayur-muted hover:text-ayur-dark border-t-2 border-transparent"
                    }`}
                  >
                    <Icon className="w-5 h-5" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </nav>
        </>
      )}

      <PatientFaqDrawer isOpen={faqOpen} onClose={() => setFaqOpen(false)} currentLang={currentLang} />

      {/* Hospital Footer */}
      <footer className={`mt-auto py-4 px-4 border-t border-ayur-border/50 bg-white/50 text-center text-[11px] text-ayur-muted print:hidden ${screen !== "auth" ? "pb-20" : ""}`}>
        <div className="max-w-2xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-1">
          <span>AyurSutra Ayurvedic Hospital</span>
          <span>DPDP Act 2023 · Private &amp; Secure</span>
        </div>
      </footer>
    </div>
  );
}
