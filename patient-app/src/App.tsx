import React, { useState, useEffect } from "react";
import { Bot, Home, Sparkles, CalendarClock, ListOrdered, HelpCircle, X, ChevronRight, Bell } from "lucide-react";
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
        notificationCount={portalUpdates.filter((u) => u.is_read === false).length}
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
            <div className="px-4 py-3 border-b border-ayur-border flex items-center justify-between bg-emerald-50/70">
              <div className="flex items-center gap-2 text-sm font-extrabold text-ayur-dark">
                <Bell className="w-4 h-4 text-ayur-primary" />
                <span>Hospital Care Notifications ({portalUpdates.length})</span>
              </div>
              <button
                type="button"
                onClick={() => setNotificationsOpen(false)}
                className="p-1 rounded-lg hover:bg-white text-ayur-muted hover:text-ayur-dark cursor-pointer"
                aria-label="Close notifications"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="overflow-y-auto p-3 space-y-2">
              {portalUpdates.length === 0 ? (
                <div className="text-center py-8 text-xs text-ayur-muted">
                  No notifications yet.
                </div>
              ) : (
                portalUpdates.map((upd) => (
                  <div
                    key={upd.id}
                    onClick={async () => {
                      if (upd.notification_id && upd.is_read === false) {
                        await patientApi.markNotificationRead(upd.notification_id).catch(() => {});
                        syncPortalState();
                      }
                      setNotificationsOpen(false);
                      if (upd.action_target === "direct_panchakarma") {
                        navigateTo("direct_panchakarma");
                      } else if (upd.action_target === "panchakarma_schedule") {
                        navigateTo("panchakarma_schedule");
                      } else if (upd.action_target === "care_summary") {
                        navigateTo("care_summary");
                      } else if (upd.action_target === "live_token") {
                        navigateTo("live_token");
                      }
                    }}
                    className={`p-3 rounded-xl border flex items-center justify-between gap-2 cursor-pointer transition-all ${
                      upd.is_read === false
                        ? "bg-emerald-50/60 border-emerald-400 shadow-xs"
                        : "bg-white border-ayur-border hover:border-emerald-300"
                    }`}
                  >
                    <div className="space-y-0.5 min-w-0">
                      <div className="text-xs font-bold text-ayur-dark flex items-center gap-1.5">
                        {upd.is_read === false && (
                          <span className="w-2 h-2 rounded-full bg-emerald-600 shrink-0" />
                        )}
                        <span className="truncate">{upd.title}</span>
                      </div>
                      <div className="text-[11px] text-ayur-muted leading-snug">{upd.detail}</div>
                    </div>
                    <ChevronRight className="w-4 h-4 text-emerald-700 shrink-0" />
                  </div>
                ))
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
