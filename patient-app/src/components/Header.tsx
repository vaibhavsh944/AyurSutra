import React from "react";
import { Volume2, VolumeX, Globe, LogOut, HeartPulse, Bell } from "lucide-react";
import { SUPPORTED_LANGUAGES, SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { audioService } from "../services/audio";

interface HeaderProps {
  currentLang: string;
  onLanguageChange: (lang: string) => void;
  audioMode: boolean;
  onAudioModeToggle: (enabled: boolean) => void;
  onSignOut?: () => void;
  showSignOut?: boolean;
  isKioskMode?: boolean;
  notificationCount?: number;
  onOpenNotifications?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  currentLang,
  onLanguageChange,
  audioMode,
  onAudioModeToggle,
  onSignOut,
  showSignOut = false,
  isKioskMode = false,
  notificationCount = 0,
  onOpenNotifications,
}) => {
  const hospitalName =
    SHARED_TRANSLATIONS["hospital.name"]?.[currentLang] ||
    SHARED_TRANSLATIONS["hospital.name"]?.["en"] ||
    "AyurSutra Ayurvedic Hospital";

  const audioModeLabel =
    SHARED_TRANSLATIONS["common.audio_mode"]?.[currentLang] ||
    "Pictures and Voice";

  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-md border-b border-ayur-border px-4 py-2.5 shadow-sm">
      <div className="max-w-2xl mx-auto flex items-center justify-between gap-2">
        {/* Hospital Branding */}
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-ayur-primary/10 flex items-center justify-center text-ayur-primary flex-shrink-0">
            <HeartPulse className="w-5 h-5 text-ayur-primary" />
          </div>
          <div className="min-w-0">
            <h1 className="text-sm sm:text-base font-bold text-ayur-dark truncate">
              {hospitalName}
            </h1>
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-ayur-muted flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                {isKioskMode ? "Lobby Kiosk" : "Hospital Wi-Fi"}
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-1.5 sm:gap-2 flex-shrink-0">
          {/* Notifications Bell */}
          {showSignOut && onOpenNotifications && (
            <button
              type="button"
              onClick={onOpenNotifications}
              className="relative p-1.5 rounded-lg bg-ayur-raised text-ayur-dark hover:bg-emerald-50 hover:text-ayur-primary transition-colors cursor-pointer"
              title="Notifications"
              aria-label={`Notifications (${notificationCount})`}
            >
              <Bell className="w-4 h-4" />
              {notificationCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[17px] h-[17px] px-1 rounded-full bg-rose-600 text-white text-[10px] font-extrabold flex items-center justify-center shadow-sm">
                  {notificationCount > 99 ? "99+" : notificationCount}
                </span>
              )}
            </button>
          )}

          {/* Audio Mode Toggle */}
          <button
            type="button"
            onClick={() => onAudioModeToggle(!audioMode)}
            className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
              audioMode
                ? "bg-ayur-primary text-white shadow-sm ring-2 ring-ayur-primary/30"
                : "bg-ayur-raised text-ayur-dark hover:bg-ayur-secondary/20"
            }`}
            title={audioModeLabel}
            aria-pressed={audioMode}
          >
            {audioMode ? (
              <>
                <Volume2 className="w-4 h-4 text-amber-300 animate-bounce" />
                <span className="hidden sm:inline">Voice ON</span>
              </>
            ) : (
              <>
                <VolumeX className="w-4 h-4 text-ayur-muted" />
                <span className="hidden sm:inline">Voice</span>
              </>
            )}
          </button>

          {/* 4-Language Selector */}
          <div className="relative flex items-center bg-ayur-raised rounded-lg p-0.5 border border-ayur-border">
            <Globe className="w-3.5 h-3.5 text-ayur-muted ml-1.5 mr-0.5" />
            <select
              value={currentLang}
              onChange={(e) => {
                const next = e.target.value;
                onLanguageChange(next);
                if (audioMode) {
                  audioService.speak(
                    `Language changed to ${SUPPORTED_LANGUAGES.find((l) => l.code === next)?.nativeName}`,
                    next
                  );
                }
              }}
              className="bg-transparent text-xs font-semibold text-ayur-dark pl-1 pr-2 py-1 outline-none cursor-pointer"
              aria-label="Language selection"
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.nativeName} ({lang.name})
                </option>
              ))}
            </select>
          </div>

          {/* Sign Out */}
          {showSignOut && onSignOut && (
            <button
              type="button"
              onClick={onSignOut}
              className="p-1.5 rounded-lg text-ayur-muted hover:text-ayur-danger hover:bg-red-50 transition-colors"
              title="Sign Out"
              aria-label="Sign Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
