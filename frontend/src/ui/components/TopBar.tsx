import React, { useState, useRef, useEffect } from "react";
import {
  Search,
  Languages,
  Sun,
  Moon,
  LogOut,
  ChevronDown,
  Users,
  RefreshCw,
} from "lucide-react";
import { SUPPORTED_LANGUAGES } from "../../i18n/translations";
import { useLanguage } from "../../i18n/LanguageContext";
import { useTheme } from "../ThemeContext";
import { ConnectionStatus } from "../../offline/liveChannel";
import { QUICK_LOGIN_ROLES, QuickLoginRole } from "../../config/quickRoles";

interface TopBarProps {
  currentUser: {
    user_id: string;
    name: string;
    role_id: string;
    language: string;
    job_title?: string;
  } | null;
  selectedLang: string;
  onLanguageChange: (lang: string) => void;
  onLogout: () => void;
  onPatientSearch?: (query: string) => void;
  isPresenterMode?: boolean;
  onSwitchRole?: (role: string) => void;
  onQuickSwitchAccount?: (role: QuickLoginRole) => void;
  liveStatus?: ConnectionStatus;
  notSyncedCount?: number;
  hospitalName?: string;
}

export const TopBar: React.FC<TopBarProps> = ({
  currentUser,
  selectedLang,
  onLanguageChange,
  onLogout,
  onPatientSearch,
  isPresenterMode = false,
  onSwitchRole,
  onQuickSwitchAccount,
  liveStatus = "connected",
  notSyncedCount = 0,
  hospitalName = "AyurSutra",
}) => {
  const { theme, toggleTheme } = useTheme();
  const { tr } = useLanguage();
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const menuRef = useRef<HTMLDivElement>(null);

  // Close menu on click outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const getRoleDisplayName = (roleId?: string, title?: string) => {
    if (
      roleId &&
      ["ADMIN", "DOCTOR", "SUPERVISOR", "THERAPIST", "RECEPTION", "NURSE"].includes(roleId)
    ) {
      return tr(`role.${roleId}`, title || roleId);
    }
    if (title) return title;
    return "Staff Member";
  };

  const canSearch =
    currentUser &&
    ["RECEPTION", "DOCTOR", "SUPERVISOR", "ADMIN"].includes(currentUser.role_id);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (onPatientSearch && searchQuery.trim()) {
      onPatientSearch(searchQuery.trim());
    }
  };

  return (
    <>
      <header className="sticky top-0 z-40 w-full bg-[var(--color-card)] border-b border-[var(--color-border)] shadow-xs transition-colors">
        <div className="max-w-7xl mx-auto px-4 py-2.5 flex items-center justify-between gap-4">
          {/* Logo & Hospital Name */}
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-center text-lg select-none shadow-xs">
              🌿
            </div>
            <div>
              <span className="font-bold text-base tracking-tight text-[var(--color-text)]">
                {hospitalName}
              </span>
            </div>
          </div>

          {/* Patient Search (for clinical & reception roles) */}
          {canSearch && (
            <form
              onSubmit={handleSearchSubmit}
              className="hidden md:flex flex-1 max-w-xs relative items-center"
            >
              <input
                type="text"
                placeholder={tr("topbar.search_placeholder", "Find patient by name, phone or number...")}
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                }}
                className="w-full pl-9 pr-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs text-[var(--color-text)] placeholder-[var(--color-muted)]/60 focus:outline-none focus:ring-2 focus:ring-[var(--color-action)]"
              />
              <Search className="w-4 h-4 text-[var(--color-muted)] absolute left-3 pointer-events-none" />
            </form>
          )}

          {/* Right Controls: Language, Theme, User Menu */}
          <div className="flex items-center gap-2">
            {/* Language Selector */}
            <div className="relative flex items-center">
              <select
                aria-label="Language"
                value={selectedLang}
                onChange={(e) => onLanguageChange(e.target.value)}
                className="appearance-none pl-7 pr-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-medium text-[var(--color-text)] focus:outline-none focus:ring-2 focus:ring-[var(--color-action)] cursor-pointer"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code} className="bg-[var(--color-card)] text-[var(--color-text)]">
                    {l.nativeName}
                  </option>
                ))}
              </select>
              <Languages className="w-3.5 h-3.5 text-[var(--color-muted)] absolute left-2 pointer-events-none" />
            </div>

            {/* Theme Toggle Button */}
            <button
              type="button"
              onClick={toggleTheme}
              className="p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)] transition-colors cursor-pointer"
              title={`Switch to ${theme === "dark" ? "Light" : "Dark"} theme`}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? (
                <Sun className="w-4 h-4" />
              ) : (
                <Moon className="w-4 h-4" />
              )}
            </button>

            {/* User Menu */}
            {currentUser && (
              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  onClick={() => setIsMenuOpen((prev) => !prev)}
                  className="flex items-center gap-2 px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] hover:bg-[var(--color-border)]/30 transition-colors cursor-pointer"
                  aria-expanded={isMenuOpen}
                >
                  <div className="w-6 h-6 rounded-full bg-[var(--color-card)] border border-[var(--color-border)] flex items-center justify-center text-[var(--color-text)] text-xs font-bold">
                    {currentUser.name.charAt(0)}
                  </div>
                  <div className="text-left hidden sm:block">
                    <div className="text-xs font-bold leading-tight text-[var(--color-text)]">
                      {currentUser.name}
                    </div>
                    <div className="text-[10px] text-[var(--color-muted)] leading-tight">
                      {getRoleDisplayName(currentUser.role_id, currentUser.job_title)}
                    </div>
                  </div>
                  <ChevronDown className="w-3.5 h-3.5 text-[var(--color-muted)]" />
                </button>

                {/* Dropdown Menu */}
                {isMenuOpen && (
                  <div className="absolute right-0 mt-2 w-56 rounded-2xl bg-[var(--color-card)] border border-[var(--color-border)] shadow-xl py-2 z-50 text-xs animate-in fade-in zoom-in-95">
                    <div className="px-4 py-2 border-b border-[var(--color-border)]">
                      <p className="font-bold text-[var(--color-text)]">{currentUser.name}</p>
                      <p className="text-[11px] text-[var(--color-muted)]">
                        {getRoleDisplayName(currentUser.role_id, currentUser.job_title)}
                      </p>
                    </div>

                    {/* Quick Role Switch — strictly visible only in Presenter Mode */}
                    {isPresenterMode && onQuickSwitchAccount && (
                      <div className="py-1 border-b border-[var(--color-border)]">
                        <div className="px-4 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--color-muted)] flex items-center gap-1">
                          <Users className="w-3 h-3" />
                          <span>{tr("auth.switch_role", "Switch Role")}</span>
                        </div>
                        {QUICK_LOGIN_ROLES.map((r) => (
                          <button
                            key={r.role_id}
                            type="button"
                            onClick={() => {
                              setIsMenuOpen(false);
                              if (onQuickSwitchAccount) {
                                onQuickSwitchAccount(r);
                              } else if (onSwitchRole) {
                                onSwitchRole(r.role_id);
                              }
                            }}
                            className={`w-full text-left px-4 py-1.5 hover:bg-[var(--color-raised)] transition-colors flex items-center justify-between cursor-pointer ${
                              currentUser.role_id === r.role_id
                                ? "font-bold text-[var(--color-action)]"
                                : "text-[var(--color-text)]"
                            }`}
                          >
                            <div>
                              <div>{tr(`role.${r.role_id}`, r.label)}</div>
                              <div className="text-[10px] text-[var(--color-muted)]">{r.name}</div>
                            </div>
                            {currentUser.role_id === r.role_id && <span>✓</span>}
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="pt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setIsMenuOpen(false);
                          onLogout();
                        }}
                        className="w-full text-left px-4 py-2 text-[var(--color-danger)] hover:bg-[var(--color-danger)]/10 font-semibold transition-colors flex items-center gap-2 cursor-pointer"
                      >
                        <LogOut className="w-3.5 h-3.5" />
                        <span>{tr("auth.logout", "Sign out")}</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Slim Connection Alert Bar (PRD Section 4 & Section 6.2) */}
      {/* Shown ONLY when offline or changes are waiting to sync */}
      {liveStatus !== "connected" && liveStatus !== "polling" && (
        <div className="w-full bg-[var(--color-warning)] text-[var(--color-page)] py-1 px-4 text-xs font-semibold flex items-center justify-center gap-2 shadow-sm animate-in slide-in-from-top">
          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
          <span>{tr("topbar.reconnecting", "Reconnecting to hospital server…")}</span>
        </div>
      )}
      {(liveStatus === "connected" || liveStatus === "polling") && notSyncedCount > 0 && (
        <div className="w-full bg-[var(--color-info)] text-white py-1 px-4 text-xs font-semibold flex items-center justify-center gap-2 shadow-sm animate-in slide-in-from-top">
          <span>{notSyncedCount} changes waiting to sync</span>
        </div>
      )}
    </>
  );
};
