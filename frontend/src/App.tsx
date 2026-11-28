import { useEffect, useState, useCallback, useRef } from "react";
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
import { Key, AlertTriangle, Users, X } from "lucide-react";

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

const SAMPLE_USERS: Record<string, { user_id: string; name: string; role_id: string; job_title: string }> = {
  ADMIN: {
    user_id: "admin",
    name: "Suresh Hegde",
    role_id: "ADMIN",
    job_title: "System Administrator",
  },
  RECEPTION: {
    user_id: "reception_01",
    name: "Pooja Kulkarni",
    role_id: "RECEPTION",
    job_title: "Reception Desk Lead",
  },
  DOCTOR: {
    user_id: "doctor_01",
    name: "Dr. Anita Desai",
    role_id: "DOCTOR",
    job_title: "Senior Doctor · BAMS, MD",
  },
  SUPERVISOR: {
    user_id: "supervisor_01",
    name: "Dr. Sandeep Joshi",
    role_id: "SUPERVISOR",
    job_title: "Panchakarma Supervisor",
  },
  THERAPIST: {
    user_id: "therapist_01",
    name: "Ramesh Naik",
    role_id: "THERAPIST",
    job_title: "Senior Panchakarma Therapist",
  },
};

function MainContent() {
  const { showToast } = useToast();

  const apiBase = (import.meta as any).env?.VITE_API_BASE_URL || "http://localhost:4100/api/v1";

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
  const [lang, setLang] = useState<string>(getLanguagePreference());
  const [searchQuery, setSearchQuery] = useState("");

  // Live status & Offline queue
  const [liveStatus, setLiveStatus] = useState<ConnectionStatus>("connected");
  const [notSyncedCount, setNotSyncedCount] = useState<number>(0);

  // Presenter Mode
  const [isPresenterMode, setIsPresenterMode] = useState<boolean>(() => {
    return localStorage.getItem("ayursutra_presenter_mode") === "true";
  });

  const deviceId = "DEV-DESK-01";
  const deviceToken = "dev_desk_secret_token_123";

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

  // Listen to Presenter Mode changes in storage
  useEffect(() => {
    const handleStorage = () => {
      setIsPresenterMode(localStorage.getItem("ayursutra_presenter_mode") === "true");
    };
    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, []);

  const handleLanguageChange = (newLang: string) => {
    setLanguagePreference(newLang);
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

    const wsUrl = apiBase.replace(/^http/, "ws") + "/live/ws";
    const pollUrl = `${apiBase}/live/poll`;
    liveChannel.connect(wsUrl, pollUrl);

    return () => {
      unsubQueue();
      unsubStatus();
      liveChannel.disconnect();
    };
  }, [apiBase]);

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
      setSecondsUntilTimeout(remaining);

      if (remaining <= 15 && remaining > 0) {
        setShowInactivityWarning(true);
      } else if (remaining === 0) {
        // Auto logout due to idle
        handleLogout();
        showToast("Signed out due to inactivity for patient privacy.", "info");
      }
    }, 1000);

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

  // Presenter Mode Role Switcher
  const handleSwitchRole = (newRole: string) => {
    if (!isPresenterMode) return;
    const target = SAMPLE_USERS[newRole];
    if (target && currentUser) {
      setCurrentUser({
        ...currentUser,
        user_id: target.user_id,
        name: target.name,
        role_id: target.role_id,
        job_title: target.job_title,
      });
      showToast(`Switched view to ${target.name} (${target.job_title})`, "info");
    }
  };

  const handlePatientSearch = (query: string) => {
    setSearchQuery(query);
    showToast(`Searching for patient "${query}"…`, "info");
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
        />
      ) : (
        <>
          <TopBar
            currentUser={currentUser}
            selectedLang={lang}
            onLanguageChange={handleLanguageChange}
            onLogout={handleLogout}
            onPatientSearch={handlePatientSearch}
            isPresenterMode={isPresenterMode}
            onSwitchRole={handleSwitchRole}
            liveStatus={liveStatus}
            notSyncedCount={notSyncedCount}
            hospitalName="AyurSutra"
          />

          {/* Quick Switch User Button on Tablets */}
          <div className="max-w-7xl w-full mx-auto px-4 pt-2 flex justify-end">
            <button
              type="button"
              onClick={() => setShowSwitchUserModal(true)}
              className="text-[11px] font-bold px-2.5 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)] flex items-center gap-1 cursor-pointer transition-colors"
            >
              <Users className="w-3.5 h-3.5" />
              <span>Fast Switch User</span>
            </button>
          </div>

          <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-4">
            <RoleHomeScreenRouter
              currentRole={currentUser.role_id}
              userName={currentUser.name}
              searchQuery={searchQuery}
              apiBase={apiBase}
              deviceHeaders={{
                "X-Device-Id": deviceId,
                "X-Device-Token": deviceToken,
              }}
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

          {/* Fast Switch User Modal on Tablets (PRD Section 7.5: Large PIN pad, < 5s) */}
          {showSwitchUserModal && (
            <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
              <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-sm w-full p-6 shadow-2xl space-y-4">
                <div className="flex items-center justify-between pb-2 border-b border-[var(--color-border)]">
                  <div>
                    <h3 className="font-bold text-sm text-[var(--color-text)]">Fast User Switch</h3>
                    <p className="text-[11px] text-[var(--color-muted)]">Room terminal quick switch under 5 seconds</p>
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

                <form onSubmit={handleSwitchUserSubmit} className="space-y-3 text-xs">
                  <div>
                    <label className="block font-semibold mb-1">Staff ID</label>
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
                    <label className="block font-semibold mb-1">PIN or Password</label>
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
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={switchLoading}
                      className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer disabled:opacity-50"
                    >
                      {switchLoading ? "Switching..." : "Switch User"}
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

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <SizeClassProvider>
          <MainContent />
        </SizeClassProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
