import React, { useState, useEffect } from "react";
import { Header } from "./components/Header";
import { AuthScreen } from "./screens/AuthScreen";
import { FamilyHubScreen } from "./screens/FamilyHubScreen";
import { RegistrationScreen } from "./screens/RegistrationScreen";
import { ConsentScreen } from "./screens/ConsentScreen";
import { PreBookingScreen } from "./screens/PreBookingScreen";
import { DigitalPassScreen } from "./screens/DigitalPassScreen";
import { LiveTokenScreen } from "./screens/LiveTokenScreen";
import { DpdpRightsScreen } from "./screens/DpdpRightsScreen";
import { patientApi, FamilyMember, PreregistrationResponse } from "./services/api";
import { audioService } from "./services/audio";

export type ScreenState =
  | "auth"
  | "family_hub"
  | "registration"
  | "consent"
  | "prebooking"
  | "digital_pass"
  | "live_token"
  | "dpdp_rights";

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
  const [selectedMember, setSelectedMember] = useState<Partial<FamilyMember> | null>(null);
  const [consentSnapshot, setConsentSnapshot] = useState<any>(null);
  const [currentPass, setCurrentPass] = useState<PreregistrationResponse | null>(null);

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

  // Check initial session
  useEffect(() => {
    if (patientApi.isAuthenticated()) {
      patientApi
        .getFamilyMembers()
        .then((members) => {
          setFamilyMembers(members);
          setScreen("family_hub");
        })
        .catch(() => {
          patientApi.clearSession();
          setScreen("auth");
        });
    }
  }, []);

  const handleAuthSuccess = (_familyAccountId: string, members: FamilyMember[]) => {
    setFamilyMembers(members);
    setScreen("family_hub");
  };

  const handleSignOut = () => {
    patientApi.clearSession();
    setSelectedMember(null);
    setConsentSnapshot(null);
    setCurrentPass(null);
    setScreen("auth");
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
      />

      <main className="flex-1 pb-12">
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
            onSelectMember={(member) => {
              setSelectedMember(member);
              setScreen("consent");
            }}
            onAddNewMember={() => {
              setSelectedMember(null);
              setScreen("registration");
            }}
            onOpenRights={() => setScreen("dpdp_rights")}
            onOpenQueue={() => setScreen("live_token")}
          />
        )}

        {screen === "registration" && (
          <RegistrationScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => setScreen("family_hub")}
            onProceedToConsent={(memberData) => {
              setSelectedMember(memberData);
              setScreen("consent");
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
                setScreen("family_hub");
              } else {
                setScreen("registration");
              }
            }}
            onConsentSigned={(consent) => {
              setConsentSnapshot(consent);
              setScreen("prebooking");
            }}
          />
        )}

        {screen === "prebooking" && selectedMember && consentSnapshot && (
          <PreBookingScreen
            currentLang={currentLang}
            audioMode={audioMode}
            member={selectedMember}
            consentSnapshot={consentSnapshot}
            onBack={() => setScreen("consent")}
            onPassGenerated={(pass) => {
              setCurrentPass(pass);
              setScreen("digital_pass");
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
                setScreen("family_hub");
              }
            }}
            onViewQueue={() => setScreen("live_token")}
            isKioskMode={isKioskMode}
          />
        )}

        {screen === "live_token" && (
          <LiveTokenScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => setScreen("family_hub")}
          />
        )}

        {screen === "dpdp_rights" && (
          <DpdpRightsScreen
            currentLang={currentLang}
            audioMode={audioMode}
            onBack={() => setScreen("family_hub")}
          />
        )}
      </main>

      {/* Hospital Footer */}
      <footer className="mt-auto py-4 px-4 border-t border-ayur-border/50 bg-white/50 text-center text-[11px] text-ayur-muted print:hidden">
        <div className="max-w-2xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-1">
          <span>AyurSutra Ayurvedic Hospital · Clinical Management System v2</span>
          <span>DPDP Act 2023 · ISO 27001 Clinical Privacy</span>
        </div>
      </footer>
    </div>
  );
}
