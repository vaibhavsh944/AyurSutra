import { useEffect, useState, useCallback, useRef, useMemo } from "react";
import { ThemeProvider } from "./ui/ThemeContext";
import { ToastProvider, useToast } from "./ui/components/Toast";
import { SizeClassProvider } from "./ui/SizeClassContext";
import { TopBar } from "./ui/components/TopBar";
import { SignInScreen } from "./screens/SignInScreen";
import { RoleHomeScreenRouter } from "./screens/RoleHomeScreenRouter";
import { OpdQueueTvScreen } from "./screens/OpdQueueTvScreen";
import { liveChannel, ConnectionStatus } from "./offline/liveChannel";
import { offlineQueue } from "./offline/queue";
import { getLanguagePreference, setLanguagePreference } from "./i18n/translations";
import { LanguageProvider, useLanguage } from "./i18n/LanguageContext";
import { Key, AlertTriangle, Users, X } from "lucide-react";
import { QUICK_LOGIN_ROLES, QuickLoginRole, SAMPLE_USERS_BY_ROLE as SAMPLE_USERS } from "./config/quickRoles";

export interface UserProfile {
  user_id: string;
  name: string;
  role_id: string;
  language: string;
  must_change_password?: boolean;
  active?: boolean;
  job_title?: string;
  cadre?: string;
  qualifications?: string;
  council_reg_number?: string;
}

export interface DeviceProfile {
  device_id: string;
  name: string;
  type: string;
  location: string;
}

export interface SessionProfile {
  session_id: string;
  idle_timeout_seconds: number;
  started: string;
}

function MainContent() {
  const { showToast } = useToast();
  const { tr } = useLanguage();

  const apiBase = (import.meta as any).env?.VITE_API_BASE_URL || "/api/v1";

  // PRD Section 9: Waiting-Room TV Wall-Screen Route (/display/opd-queue)
  const isTvDisplayRoute = typeof window !== "undefined" && window.location.pathname.startsWith("/display/opd-queue");
  if (isTvDisplayRoute) {
    const pathParts = window.location.pathname.split("/").filter(Boolean);
    const deptFromPath = pathParts[2] ? pathParts[2].toUpperCase() : "KAYACHIKITSA";
    return <OpdQueueTvScreen apiBase={apiBase} initialDept={deptFromPath} />;
  }

  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [, setCurrentDevice] = useState<DeviceProfile | null>(null);
  const [, setCurrentSession] = useState<SessionProfile | null>(null);

  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const { lang, setLang } = useLanguage();
  const [searchQuery, setSearchQuery] = useState("");

  // Live status & Offline queue
  const [liveStatus, setLiveStatus] = useState<ConnectionStatus>("connected");
  const [notSyncedCount, setNotSyncedCount] = useState<number>(0);

  // Presenter / Demo Mode (defaults on when server quick_login_allowed=true unless explicitly turned off)
  const [isPresenterMode, setIsPresenterMode] = useState<boolean>(() => {
    return localStorage.getItem("ayursutra_presenter_mode") !== "false";
  });
  const [serverQuickLoginAllowed, setServerQuickLoginAllowed] = useState<boolean>(false);

  useEffect(() => {
    fetch(`${apiBase}/health/mode`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d && typeof d.quick_login_allowed === "boolean") {
          setServerQuickLoginAllowed(d.quick_login_allowed);
        }
      })
      .catch(() => setServerQuickLoginAllowed(false));
  }, [apiBase]);

  const effectivePresenterQuickSwitch = isPresenterMode && serverQuickLoginAllowed;

  const deviceId = "DEV-DESK-01";
  const deviceToken = "dev_desk_secret_token_123";
  const deviceHeaders = useMemo(
    () => ({
      "X-Device-Id": deviceId,
      "X-Device-Token": deviceToken,
    }),
    [deviceId, deviceToken]
  );

  // Forced Password Change State (PRD Section 7.1)
  const [passwordChangeOldPin, setPasswordChangeOldPin] = useState("");
  const [passwordChangeNewPin, setPasswordChangeNewPin] = useState("");
  const [passwordChangeConfirmPin, setPasswordChangeConfirmPin] = useState("");
  const [passwordChangeError, setPasswordChangeError] = useState<string | null>(null);
  const [passwordChangeLoading, setPasswordChangeLoading] = useState(false);

  // Tablet Switch User Modal State (PRD Section 7.5)
  const [showSwitchUserModal, setShowSwitchUserModal] = useState(false);
  const [switchStaffId, setSwitchStaffId] = useState("");
  const [switchPin, setSwitchPin] = useState("");
  const [switchLoading, setSwitchLoading] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  // Inactivity / Idle Timeout State (PRD Section 7.5: 2 min tablet, 10 min desktop)
  const isTablet = deviceId.startsWith("DEV-TAB");
  const idleTimeoutLimitSeconds = isTablet ? 120 : 600;
  const [secondsUntilTimeout, setSecondsUntilTimeout] = useState<number>(idleTimeoutLimitSeconds);
  const [showInactivityWarning, setShowInactivityWarning] = useState(false);
  const lastActivityTimeRef = useRef<number>(Date.now());

  // Listen to Presenter Mode changes in storage & same-tab toggle event
  useEffect(() => {
    const handleStorage = () => {
      setIsPresenterMode(localStorage.getItem("ayursutra_presenter_mode") !== "false");
    };
    window.addEventListener("storage", handleStorage);
    window.addEventListener("ayursutra-presenter-change", handleStorage);
    return () => {
      window.removeEventListener("storage", handleStorage);
      window.removeEventListener("ayursutra-presenter-change", handleStorage);
    };
  }, []);

  const handleLanguageChange = (newLang: string) => {
    setLang(newLang);
  };

  const fetchProfile = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/auth/me`, {
        headers: {
          "X-Device-Id": deviceId,
          "X-Device-Token": deviceToken,
        },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        const matchedSample = SAMPLE_USERS[data.user.role_id];
        const enrichedUser: UserProfile = {
          ...data.user,
          job_title: data.user.job_title || matchedSample?.job_title || data.user.role_id,
        };
        setCurrentUser(enrichedUser);
        setCurrentDevice(data.device);
        setCurrentSession(data.session);
      } else {
        setCurrentUser(null);
      }
    } catch {
      setCurrentUser(null);
    }
  }, [apiBase]);

  // Check existing session on load
  useEffect(() => {
    fetchProfile();
  }, [fetchProfile]);

  // Connect live channel & offline queue quietly in background
  useEffect(() => {
    const unsubQueue = offlineQueue.subscribe((count) => {
      setNotSyncedCount(count);
    });
    const unsubStatus = liveChannel.subscribeStatus((st) => {
      setLiveStatus(st);
    });

    if (!currentUser) return;
    liveChannel.setDeviceHeaders({
      "X-Device-Id": deviceId,
      "X-Device-Token": deviceToken,
    });
    liveChannel.connect();

    return () => {
      unsubQueue();
      unsubStatus();
      liveChannel.disconnect();
    };
  }, [apiBase, currentUser]);

  // Reset inactivity on user interaction
  const recordUserActivity = useCallback(() => {
    lastActivityTimeRef.current = Date.now();
    setShowInactivityWarning(false);
  }, []);

  useEffect(() => {
    if (!currentUser) return;

    const events = ["pointermove", "keydown", "touchstart", "click"];
    events.forEach((ev) => window.addEventListener(ev, recordUserActivity));

    const interval = setInterval(() => {
      const elapsed = Math.floor((Date.now() - lastActivityTimeRef.current) / 1000);
      const remaining = Math.max(0, idleTimeoutLimitSeconds - elapsed);

      if (remaining <= 15 && remaining > 0) {
        setSecondsUntilTimeout(remaining);
        setShowInactivityWarning(true);
      } else if (remaining === 0) {
        setSecondsUntilTimeout(0);
        // Auto logout due to idle
        handleLogout();
        showToast("Signed out due to inactivity for patient privacy.", "info");
      }
    }, 5000);

    return () => {
      events.forEach((ev) => window.removeEventListener(ev, recordUserActivity));
      clearInterval(interval);
    };
  }, [currentUser, idleTimeoutLimitSeconds, recordUserActivity]);

  // Sign In Handler with plain language errors
  const handleSignIn = async (staffId: string, pin: string) => {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const res = await fetch(`${apiBase}/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Device-Id": deviceId,
          "X-Device-Token": deviceToken,
        },
        credentials: "include",
        body: JSON.stringify({ user_id: staffId, pin }),
      });

      const body = await res.json().catch(() => null);

      if (!res.ok) {
        if (res.status === 429 || body?.detail?.code === "LOCKED_OUT" || body?.remaining_attempts === 0) {
          throw new Error(
            "This terminal is temporarily locked due to too many failed attempts. Please try again in 10 minutes or contact your administrator."
          );
        }
        if (body?.remaining_attempts !== undefined) {
          throw new Error(
            `Staff ID or PIN is incorrect. You have ${body.remaining_attempts} attempt(s) remaining.`
          );
        }
        throw new Error("Staff ID or PIN is incorrect. Please check your credentials.");
      }

      const matchedSample = SAMPLE_USERS[body.user.role_id];
      const enrichedUser: UserProfile = {
        ...body.user,
        job_title: body.user.job_title || matchedSample?.job_title || body.user.role_id,
      };
      setCurrentUser(enrichedUser);
      lastActivityTimeRef.current = Date.now();
      showToast(`Welcome, ${enrichedUser.name}`, "success");
      await fetchProfile();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Unable to sign in. Please verify your credentials.";
      setAuthError(msg);
      showToast(msg, "error");
    } finally {
      setAuthLoading(false);
    }
  };

  // Sign Out Handler
  const handleLogout = async () => {
    setAuthLoading(true);
    try {
      await fetch(`${apiBase}/auth/logout`, {
        method: "POST",
        headers: {
          "X-Device-Id": deviceId,
          "X-Device-Token": deviceToken,
        },
        credentials: "include",
      });
    } catch {
      // Ignored
    } finally {
      setCurrentUser(null);
      setCurrentDevice(null);
      setCurrentSession(null);
      setAuthError(null);
      setAuthLoading(false);
      setShowInactivityWarning(false);
      showToast("Signed out safely", "info");
    }
  };

  // Forced Password Change Handler (PRD Section 7.1)
  const handleForcedPasswordChangeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordChangeError(null);

    if (passwordChangeNewPin !== passwordChangeConfirmPin) {
      setPasswordChangeError("New password and confirmation do not match.");
      return;
    }

    setPasswordChangeLoading(true);
    try {
      const res = await fetch(`${apiBase}/auth/change-password`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Device-Id": deviceId,
          "X-Device-Token": deviceToken,
        },
        credentials: "include",
        body: JSON.stringify({
          old_pin: passwordChangeOldPin,
          new_pin: passwordChangeNewPin,
        }),
      });

      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "Failed to update password.");
      }

      showToast("Password updated successfully.", "success");
      setCurrentUser((prev) => (prev ? { ...prev, must_change_password: false } : null));
      setPasswordChangeOldPin("");
      setPasswordChangeNewPin("");
      setPasswordChangeConfirmPin("");
    } catch (err: any) {
      setPasswordChangeError(err.message || "Failed to update password.");
    } finally {
      setPasswordChangeLoading(false);
    }
  };

  // Tablet Switch User PIN Pad Submit (PRD Section 7.5: < 5s target)
  const handleSwitchUserSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSwitchError(null);
    setSwitchLoading(true);
    try {
      const res = await fetch(`${apiBase}/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Device-Id": deviceId,
          "X-Device-Token": deviceToken,
        },
        credentials: "include",
        body: JSON.stringify({ user_id: switchStaffId.trim(), pin: switchPin }),
      });

      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "Invalid credentials for user switch.");
      }

      const matchedSample = SAMPLE_USERS[body.user.role_id];
      const enrichedUser: UserProfile = {
        ...body.user,
        job_title: body.user.job_title || matchedSample?.job_title || body.user.role_id,
      };
      setCurrentUser(enrichedUser);
      setShowSwitchUserModal(false);
      setSwitchStaffId("");
      setSwitchPin("");
      lastActivityTimeRef.current = Date.now();
      showToast(`Switched user to ${enrichedUser.name}`, "success");
      await fetchProfile();
    } catch (err: any) {
      setSwitchError(err.message || "User switch failed.");
    } finally {
      setSwitchLoading(false);
    }
  };

  // Quick Switch requires real backend authentication in Presenter/Demo environments
  const handleQuickSwitchAccount = async (role: QuickLoginRole) => {
    if (!effectivePresenterQuickSwitch) return;
    setShowSwitchUserModal(false);
    setSwitchError(null);
    await handleSignIn(role.user_id, role.pin);
  };

  const handlePatientSearch = (query: string) => {
    const trimmed = query.trim();
    setSearchQuery(trimmed);
    if (trimmed) {
      showToast(`Searching for patient "${trimmed}"…`, "info");
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[var(--color-page)] text-[var(--color-text)] transition-colors">
      {!currentUser ? (
        <SignInScreen
          onSignIn={handleSignIn}
          isLoading={authLoading}
          errorMessage={authError}
          selectedLang={lang}
          onLanguageChange={handleLanguageChange}
          hospitalName="AyurSutra"
          showQuickRoles={effectivePresenterQuickSwitch}
        />
      ) : (
        <>
          <TopBar
            currentUser={currentUser}
            selectedLang={lang}
            onLanguageChange={handleLanguageChange}
            onLogout={handleLogout}
            onPatientSearch={handlePatientSearch}
            isPresenterMode={effectivePresenterQuickSwitch}
            onQuickSwitchAccount={effectivePresenterQuickSwitch ? handleQuickSwitchAccount : undefined}
            liveStatus={liveStatus}
            notSyncedCount={notSyncedCount}
            hospitalName="AyurSutra"
          />

          {/* Quick User Switch Bar + Fast Switch Modal trigger: visible when server allows quick_login_allowed */}
          {effectivePresenterQuickSwitch && (
            <div className="max-w-7xl w-full mx-auto px-4 pt-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-muted)] mr-1">
                  {tr("auth.quick_switch", "Quick User Switch:")}
                </span>
                {QUICK_LOGIN_ROLES.map((role) => {
                  const isActive = currentUser.user_id === role.user_id;
                  return (
                    <button
                      key={role.role_id}
                      type="button"
                      disabled={authLoading || isActive}
                      onClick={() => void handleQuickSwitchAccount(role)}
                      title={`${role.name} (${role.user_id})`}
                      className={`text-[11px] font-bold px-2.5 py-1 rounded-lg border transition-all cursor-pointer ${
                        isActive
                          ? "bg-[var(--color-action)] text-[var(--color-action-text)] border-[var(--color-action)] cursor-default"
                          : "border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)] hover:border-[var(--color-action)]/60"
                      }`}
                    >
                      {tr(`role.${role.role_id}`, role.label)}
                    </button>
                  );
                })}
              </div>
              <button
                type="button"
                onClick={() => setShowSwitchUserModal(true)}
                className="text-[11px] font-bold px-2.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)] flex items-center gap-1 cursor-pointer transition-colors"
              >
                <Users className="w-3.5 h-3.5" />
                <span>{tr("auth.fast_switch_user", "Fast Switch / PIN")}</span>
              </button>
            </div>
          )}

          <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-4">
            <RoleHomeScreenRouter
              currentRole={currentUser.role_id}
              userId={currentUser.user_id}
              userName={currentUser.name}
              searchQuery={searchQuery}
              apiBase={apiBase}
              deviceHeaders={deviceHeaders}
            />
          </main>

          {/* Inactivity Warning Bar (PRD Section 7.5: 15s countdown before sign out) */}
          {showInactivityWarning && (
            <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-50 bg-amber-600 text-white px-5 py-3 rounded-2xl shadow-2xl flex items-center gap-4 text-xs font-semibold animate-bounce">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                You will be automatically signed out in <strong>{secondsUntilTimeout}s</strong> due to inactivity.
              </span>
              <button
                type="button"
                onClick={recordUserActivity}
                className="px-3 py-1 bg-white text-amber-900 rounded-xl font-bold hover:bg-amber-50 cursor-pointer shadow-xs"
              >
                Stay Signed In
              </button>
            </div>
          )}

          {/* Forced Password Change Modal (PRD Section 7.1) */}
          {currentUser.must_change_password && (
            <div className="fixed inset-0 bg-black/80 z-50 flex items-center justify-center p-4">
              <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
                <div className="text-center space-y-1">
                  <div className="w-12 h-12 rounded-2xl bg-[var(--color-raised)] flex items-center justify-center mx-auto text-[var(--color-action)] mb-2">
                    <Key className="w-6 h-6" />
                  </div>
                  <h3 className="font-bold text-base text-[var(--color-text)]">Set Your Private Password</h3>
                  <p className="text-xs text-[var(--color-muted)] leading-relaxed">
                    Hospital security policy requires all staff members to change their initial temporary credentials before accessing clinical systems.
                  </p>
                </div>

                {passwordChangeError && (
                  <div className="p-3 bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-xs rounded-xl flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>{passwordChangeError}</span>
                  </div>
                )}

                <form onSubmit={handleForcedPasswordChangeSubmit} className="space-y-3 text-xs">
                  <div>
                    <label className="block font-semibold mb-1">Current Temporary PIN/Password *</label>
                    <input
                      type="password"
                      required
                      value={passwordChangeOldPin}
                      onChange={(e) => setPasswordChangeOldPin(e.target.value)}
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                  </div>

                  <div>
                    <label className="block font-semibold mb-1">New Private Password *</label>
                    <input
                      type="password"
                      required
                      value={passwordChangeNewPin}
                      onChange={(e) => setPasswordChangeNewPin(e.target.value)}
                      placeholder={currentUser.role_id === "ADMIN" ? "Min 10 chars, uppercase, digit, symbol" : "Min 8 chars, uppercase, digit"}
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                    <p className="text-[10px] text-[var(--color-muted)] mt-1">
                      {currentUser.role_id === "ADMIN"
                        ? "Administrator standard: At least 10 characters with uppercase, lowercase, number, and symbol."
                        : "Staff standard: At least 8 characters with mixed case and at least one number."}
                    </p>
                  </div>

                  <div>
                    <label className="block font-semibold mb-1">Confirm New Password *</label>
                    <input
                      type="password"
                      required
                      value={passwordChangeConfirmPin}
                      onChange={(e) => setPasswordChangeConfirmPin(e.target.value)}
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                    />
                  </div>

                  <div className="pt-2 flex gap-2">
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-1/3 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] font-semibold hover:text-[var(--color-text)]"
                    >
                      Sign Out
                    </button>
                    <button
                      type="submit"
                      disabled={passwordChangeLoading}
                      className="w-2/3 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer disabled:opacity-50"
                    >
                      {passwordChangeLoading ? "Updating..." : "Save & Continue"}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* Fast Switch User Modal (Presenter Mode only) */}
          {effectivePresenterQuickSwitch && showSwitchUserModal && (
            <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
              <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-sm w-full p-6 shadow-2xl space-y-4">
                <div className="flex items-center justify-between pb-2 border-b border-[var(--color-border)]">
                  <div>
                    <h3 className="font-bold text-sm text-[var(--color-text)]">{tr("auth.fast_user_switch_title", "Fast User Switch")}</h3>
                    <p className="text-[11px] text-[var(--color-muted)]">{tr("auth.fast_user_switch_sub", "Room terminal quick switch under 5 seconds")}</p>
                  </div>
                  <button onClick={() => setShowSwitchUserModal(false)} className="p-1 rounded-lg text-[var(--color-muted)]">
                    <X className="w-4 h-4" />
                  </button>
                </div>

                {switchError && (
                  <div className="p-2.5 bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 text-xs rounded-xl">
                    {switchError}
                  </div>
                )}

                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-muted)]">
                    {tr("auth.one_click_switch", "One-Click Role Switch")}
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {QUICK_LOGIN_ROLES.map((role) => (
                      <button
                        key={role.role_id}
                        type="button"
                        disabled={switchLoading || authLoading}
                        onClick={() => void handleQuickSwitchAccount(role)}
                        className={`text-left px-2.5 py-2 rounded-xl border text-xs transition-all cursor-pointer last:col-span-2 ${
                          currentUser.role_id === role.role_id
                            ? "border-[var(--color-action)] bg-[var(--color-action)]/10 font-bold text-[var(--color-text)]"
                            : "border-[var(--color-border)] bg-[var(--color-raised)] hover:border-[var(--color-action)]/60 text-[var(--color-text)]"
                        }`}
                      >
                        <div className="font-bold">{tr(`role.${role.role_id}`, role.label)}</div>
                        <div className="text-[10px] text-[var(--color-muted)] truncate">{role.name}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <form onSubmit={handleSwitchUserSubmit} className="space-y-3 text-xs pt-2 border-t border-[var(--color-border)]">
                  <div>
                    <label className="block font-semibold mb-1">{tr("auth.staff_id", "Staff ID")}</label>
                    <input
                      type="text"
                      required
                      value={switchStaffId}
                      onChange={(e) => setSwitchStaffId(e.target.value)}
                      placeholder="e.g. therapist_01, doctor_02"
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono text-center font-bold"
                    />
                  </div>

                  <div>
                    <label className="block font-semibold mb-1">{tr("auth.pin_or_password", "PIN or Password")}</label>
                    <input
                      type="password"
                      required
                      value={switchPin}
                      onChange={(e) => setSwitchPin(e.target.value)}
                      placeholder="••••••••"
                      className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono text-center text-lg tracking-widest font-bold"
                    />
                  </div>

                  {/* Tablet Numeric PIN Pad for fast entry */}
                  <div className="grid grid-cols-3 gap-2 pt-1">
                    {[1, 2, 3, 4, 5, 6, 7, 8, 9, "C", 0, "⌫"].map((btn) => (
                      <button
                        key={String(btn)}
                        type="button"
                        onClick={() => {
                          if (btn === "C") setSwitchPin("");
                          else if (btn === "⌫") setSwitchPin((prev) => prev.slice(0, -1));
                          else setSwitchPin((prev) => prev + String(btn));
                        }}
                        className="p-3 text-sm font-bold rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] hover:bg-[var(--color-border)]/50 active:scale-95 transition-all cursor-pointer"
                      >
                        {btn}
                      </button>
                    ))}
                  </div>

                  <div className="pt-2 flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowSwitchUserModal(false)}
                      className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                    >
                      {tr("common.cancel", "Cancel")}
                    </button>
                    <button
                      type="submit"
                      disabled={switchLoading}
                      className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer disabled:opacity-50"
                    >
                      {switchLoading ? tr("auth.switching", "Switching...") : tr("auth.switch_user", "Switch User")}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function LanguageAwareApp() {
  const [lang, setLang] = useState<string>(getLanguagePreference());

  const handleLanguageChange = (newLang: string) => {
    setLanguagePreference(newLang);
    setLang(newLang);
  };

  return (
    <LanguageProvider lang={lang} onLanguageChange={handleLanguageChange}>
      <MainContent />
    </LanguageProvider>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <SizeClassProvider>
          <LanguageAwareApp />
        </SizeClassProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
