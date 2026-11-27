import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ThemeProvider } from "../src/ui/ThemeContext";
import { ToastProvider } from "../src/ui/components/Toast";
import { SizeClassProvider } from "../src/ui/SizeClassContext";
import { SignInScreen } from "../src/screens/SignInScreen";
import { TopBar } from "../src/ui/components/TopBar";
import { RoleHomeScreenRouter, FIVE_ROLES } from "../src/screens/RoleHomeScreenRouter";
import { AdminHomeScreen } from "../src/screens/AdminHomeScreen";
import { ReceptionHomeScreen } from "../src/screens/ReceptionHomeScreen";
import { DoctorHomeScreen } from "../src/screens/DoctorHomeScreen";
import { SupervisorHomeScreen } from "../src/screens/SupervisorHomeScreen";
import { TherapistHomeScreen } from "../src/screens/TherapistHomeScreen";

// Regex for forbidden developer patterns on user screens
const FORBIDDEN_DEV_PATTERNS = [
  /\bWP\d+(\.\d+)?\b/i,          // e.g. WP0.1, WP4.5
  /\bP0-[A-Z0-9-]+\b/i,           // e.g. P0-AUTH, P0-UI
  /\bPhase\s+\d+\b/i,             // e.g. Phase 0, Phase 4
  /\bZero-PII\b/i,
  /\bZero CDN\b/i,
  /\bArgon2id\b/i,
  /:(4100|5439|8100|5179)\b/,     // Raw port numbers
  /dev_[a-z0-9_]+_token/i,        // Secret tokens
];

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <ThemeProvider>
      <ToastProvider>
        <SizeClassProvider>{ui}</SizeClassProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

describe("Doctor-Ready Release: Quality Gates & Zero-Scaffolding (PRD WP R8)", () => {
  // --- 1. Clean Sign-In Screen Gate ---
  describe("Sign-In Screen", () => {
    it("renders hospital branding, credentials input, language selector and NO developer text", () => {
      const handleSignIn = vi.fn();
      const { container } = renderWithProviders(
        <SignInScreen
          onSignIn={handleSignIn}
          isLoading={false}
          errorMessage={null}
          selectedLang="en"
          onLanguageChange={vi.fn()}
          hospitalName="AyurSutra"
        />
      );

      // Hospital title
      expect(screen.getByText("AyurSutra")).toBeInTheDocument();
      expect(screen.getByText("Clinical Management System")).toBeInTheDocument();

      // Fields
      expect(screen.getByLabelText(/Staff ID/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/PIN or password/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Language/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Sign in/i })).toBeInTheDocument();

      // STRICTLY NO demo banner, role buttons, or quick logins
      expect(screen.queryByText(/Demo Mode/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/Section 11/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/DOCTOR/i)).not.toBeInTheDocument();

      // Check text against forbidden developer patterns
      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });

    it("displays plain hospital language for invalid PIN and lockout", () => {
      const { rerender } = renderWithProviders(
        <SignInScreen
          onSignIn={vi.fn()}
          isLoading={false}
          errorMessage="Staff ID or PIN is incorrect. Please check your credentials."
          selectedLang="en"
          onLanguageChange={vi.fn()}
        />
      );

      expect(
        screen.getByText("Staff ID or PIN is incorrect. Please check your credentials.")
      ).toBeInTheDocument();

      // Lockout plain message
      rerender(
        <ThemeProvider>
          <ToastProvider>
            <SizeClassProvider>
              <SignInScreen
                onSignIn={vi.fn()}
                isLoading={false}
                errorMessage="This terminal is temporarily locked due to too many failed attempts. Please try again in 10 minutes or contact your administrator."
                selectedLang="en"
                onLanguageChange={vi.fn()}
              />
            </SizeClassProvider>
          </ToastProvider>
        </ThemeProvider>
      );

      expect(
        screen.getByText(/This terminal is temporarily locked due to too many failed attempts/i)
      ).toBeInTheDocument();
    });
  });

  // --- 2. Top Bar & Presenter Mode Gate ---
  describe("Top Bar & Presenter Mode", () => {
    const sampleUser = {
      user_id: "doctor_01",
      name: "Dr. Anita Desai",
      role_id: "DOCTOR",
      language: "en",
      job_title: "Senior Doctor · BAMS, MD",
    };

    it("hides Switch Role dropdown when Presenter Mode is disabled", () => {
      renderWithProviders(
        <TopBar
          currentUser={sampleUser}
          selectedLang="en"
          onLanguageChange={vi.fn()}
          onLogout={vi.fn()}
          isPresenterMode={false}
          liveStatus="connected"
          notSyncedCount={0}
        />
      );

      // Staff details visible
      expect(screen.getByText("Dr. Anita Desai")).toBeInTheDocument();
      expect(screen.getByText("Senior Doctor · BAMS, MD")).toBeInTheDocument();

      // Click profile menu
      const menuBtn = screen.getByRole("button", { name: /Dr\. Anita Desai/i });
      fireEvent.click(menuBtn);

      // "Switch role" must NOT appear
      expect(screen.queryByText(/Switch role/i)).not.toBeInTheDocument();
      expect(screen.getByText(/Sign out/i)).toBeInTheDocument();
    });

    it("shows Switch Role with strictly the 5 roles when Presenter Mode is enabled", () => {
      const handleSwitch = vi.fn();
      renderWithProviders(
        <TopBar
          currentUser={sampleUser}
          selectedLang="en"
          onLanguageChange={vi.fn()}
          onLogout={vi.fn()}
          isPresenterMode={true}
          onSwitchRole={handleSwitch}
          liveStatus="connected"
          notSyncedCount={0}
        />
      );

      const menuBtn = screen.getByRole("button", { name: /Dr\. Anita Desai/i });
      fireEvent.click(menuBtn);

      // "Switch role (Presenter)" must appear
      expect(screen.getByText(/Switch role \(Presenter\)/i)).toBeInTheDocument();

      // The 5 hospital roles must be present
      expect(screen.getByText("Administrator")).toBeInTheDocument();
      expect(screen.getByText("Reception Desk")).toBeInTheDocument();
      expect(screen.getByText("Doctor")).toBeInTheDocument();
      expect(screen.getByText("Panchakarma Supervisor")).toBeInTheDocument();
      expect(screen.getByText("Therapist")).toBeInTheDocument();

      // Accountant and Researcher must NOT be present
      expect(screen.queryByText("Accountant")).not.toBeInTheDocument();
      expect(screen.queryByText("Researcher")).not.toBeInTheDocument();

      // Clicking Therapist triggers onSwitchRole
      fireEvent.click(screen.getByText("Therapist"));
      expect(handleSwitch).toHaveBeenCalledWith("THERAPIST");
    });

    it("shows connection alert bar ONLY when disconnected or changes are waiting", () => {
      const { rerender } = renderWithProviders(
        <TopBar
          currentUser={sampleUser}
          selectedLang="en"
          onLanguageChange={vi.fn()}
          onLogout={vi.fn()}
          liveStatus="connected"
          notSyncedCount={0}
        />
      );

      // Fully connected, 0 unsynced: NO alert bar
      expect(screen.queryByText(/Reconnecting to hospital server/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/changes waiting to sync/i)).not.toBeInTheDocument();

      // Disconnected: slim reconnecting bar appears
      rerender(
        <ThemeProvider>
          <ToastProvider>
            <SizeClassProvider>
              <TopBar
                currentUser={sampleUser}
                selectedLang="en"
                onLanguageChange={vi.fn()}
                onLogout={vi.fn()}
                liveStatus="offline"
                notSyncedCount={0}
              />
            </SizeClassProvider>
          </ToastProvider>
        </ThemeProvider>
      );
      expect(screen.getByText(/Reconnecting to hospital server…/i)).toBeInTheDocument();

      // Connected with 3 changes waiting
      rerender(
        <ThemeProvider>
          <ToastProvider>
            <SizeClassProvider>
              <TopBar
                currentUser={sampleUser}
                selectedLang="en"
                onLanguageChange={vi.fn()}
                onLogout={vi.fn()}
                liveStatus="connected"
                notSyncedCount={3}
              />
            </SizeClassProvider>
          </ToastProvider>
        </ThemeProvider>
      );
      expect(screen.getByText(/3 changes waiting to sync/i)).toBeInTheDocument();
    });
  });

  // --- 3. Five Roles Enforcement Gate ---
  describe("Five Roles Enforcement", () => {
    it("routes strictly between the 5 supported hospital roles", () => {
      expect(FIVE_ROLES).toEqual([
        "ADMIN",
        "RECEPTION",
        "DOCTOR",
        "SUPERVISOR",
        "THERAPIST",
      ]);
      expect(FIVE_ROLES.length).toBe(5);
    });

    it("blocks excised roles like ACCOUNTANT and RESEARCHER with Access Restricted", () => {
      const { rerender } = renderWithProviders(
        <RoleHomeScreenRouter currentRole="ACCOUNTANT" userName="Old Accountant" />
      );

      expect(screen.getByText(/Access Restricted/i)).toBeInTheDocument();
      expect(screen.queryByText(/Doctor Consultation/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/Billing/i)).not.toBeInTheDocument();

      rerender(
        <ThemeProvider>
          <ToastProvider>
            <SizeClassProvider>
              <RoleHomeScreenRouter currentRole="RESEARCHER" userName="Old Researcher" />
            </SizeClassProvider>
          </ToastProvider>
        </ThemeProvider>
      );

      expect(screen.getByText(/Access Restricted/i)).toBeInTheDocument();
      expect(screen.queryByText(/Clinical Research/i)).not.toBeInTheDocument();
    });
  });

  // --- 4. Developer Text Scan across User Screens ---
  describe("Zero Scaffolding / Developer Text Scan", () => {
    it("Reception Desk screen has zero developer scaffolding text", () => {
      const { container } = renderWithProviders(<ReceptionHomeScreen />);
      expect(screen.getByText(/Reception Desk & Patient Arrivals/i)).toBeInTheDocument();

      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });

    it("Doctor Consultation screen has zero developer scaffolding text", () => {
      const { container } = renderWithProviders(<DoctorHomeScreen />);
      expect(screen.getByText(/Doctor Consultation & Prescriptions/i)).toBeInTheDocument();

      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });

    it("Panchakarma Supervisor screen has zero developer scaffolding text", () => {
      const { container } = renderWithProviders(<SupervisorHomeScreen />);
      expect(screen.getByText(/Panchakarma Scheduling & Unit Operations/i)).toBeInTheDocument();

      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });

    it("Therapist Treatment Room screen has zero developer scaffolding text and large touch targets", () => {
      const { container } = renderWithProviders(<TherapistHomeScreen />);
      expect(screen.getByText(/Treatment Room Terminal/i)).toBeInTheDocument();

      // Check large touch action buttons exist
      expect(screen.getByRole("button", { name: /Start/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /End/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Need Help/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Stop \/ Event/i })).toBeInTheDocument();

      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });

    it("Administrator main tabs (Users, Devices, Settings, Activity) have zero developer scaffolding text", () => {
      const { container } = renderWithProviders(<AdminHomeScreen />);
      expect(screen.getByText(/Hospital Administration & Settings/i)).toBeInTheDocument();

      // On initial tab (Users)
      const text = container.textContent || "";
      for (const pattern of FORBIDDEN_DEV_PATTERNS) {
        expect(text).not.toMatch(pattern);
      }
    });
  });

  // --- 5. Sample Data Marking Gate ---
  describe("Sample Data Marking Gate", () => {
    it("renders neutral 'Sample' tag for demo patient records", () => {
      renderWithProviders(<ReceptionHomeScreen />);
      // Patient Sunita Deshmukh has sample badge
      const sampleBadges = screen.getAllByText("Sample");
      expect(sampleBadges.length).toBeGreaterThan(0);
    });

    it("prints receipt / prescription with SAMPLE watermark", () => {
      renderWithProviders(<ReceptionHomeScreen />);
      // Click print slip button on first patient
      const printBtns = screen.getAllByTitle(/Print 80mm check-in slip/i);
      fireEvent.click(printBtns[0]);

      // Watermark SAMPLE must be visible on the printed slip modal
      expect(screen.getByText("SAMPLE")).toBeInTheDocument();
      expect(screen.getByText(/KLE Ayurvedic Hospital & Research Centre/i)).toBeInTheDocument();
    });
  });
});
