import { describe, it, expect } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { ThemeProvider } from "../src/ui/ThemeContext";
import { ToastProvider } from "../src/ui/components/Toast";
import { SizeClassProvider } from "../src/ui/SizeClassContext";
import { DoctorHomeScreen } from "../src/screens/DoctorHomeScreen";
import { DoctorConsultationScreen } from "../src/screens/DoctorConsultationScreen";

const FORBIDDEN_DEV_PATTERNS = [
  /\bWP\d+(\.\d+)?\b/i,
  /\bP0-[A-Z0-9-]+\b/i,
  /\bPhase\s+\d+\b/i,
  /\bZero-PII\b/i,
  /\bZero CDN\b/i,
  /\bArgon2id\b/i,
  /:(4100|5439|8100|5179)\b/,
  /dev_[a-z0-9_]+_token/i,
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

describe("V2-WP2: Clinical Safety Hardening (AUD-03 to AUD-08)", () => {
  // AUD-03: Verhoeff UHID Display
  it("AUD-03: renders Verhoeff UHID with distinct check-digit styling in waiting queue", () => {
    renderWithProviders(<DoctorHomeScreen />);
    // Patient Sunita Deshmukh has Verhoeff UHID AS-00000017
    const uhidPrefixes = screen.getAllByText("AS-0000001");
    expect(uhidPrefixes.length).toBeGreaterThan(0);
    const checkDigits = screen.getAllByTitle(/Verhoeff check digit: 7/i);
    expect(checkDigits.length).toBeGreaterThan(0);
  });

  // AUD-04: Numeric Split Vitals & Clinical Boundaries
  it("AUD-04: renders numeric split vitals with BMI calculation and amber alerts", async () => {
    renderWithProviders(<DoctorHomeScreen />);
    // Click "Examine" on first waiting patient
    const examineBtns = screen.getAllByRole("button", { name: /Examine/i });
    fireEvent.click(examineBtns[0]);

    // Active consultation workspace opened
    expect(screen.getByText("Active Consultation")).toBeInTheDocument();
    expect(screen.getByText(/1. Clinical Vitals & Metabolic Status/i)).toBeInTheDocument();

    // Check individual inputs for Systolic, Diastolic, Pulse, Temp, Weight, Height
    const systolicInput = screen.getByDisplayValue("120");
    const diastolicInput = screen.getByDisplayValue("80");
    expect(systolicInput).toBeInTheDocument();
    expect(diastolicInput).toBeInTheDocument();

    // Check adult BMI calculation (64kg / (1.65m)^2 = 23.5)
    expect(screen.getByText("23.5")).toBeInTheDocument();

    // Toggle temperature from Celsius to Fahrenheit
    const toggleTempBtn = screen.getByRole("button", { name: /Switch to °F/i });
    fireEvent.click(toggleTempBtn);
    expect(screen.getByRole("button", { name: /Switch to °C/i })).toBeInTheDocument();

    // Trigger systolic <= diastolic error alert
    fireEvent.change(systolicInput, { target: { value: "75" } });
    expect(screen.getByText(/Systolic must be strictly greater than Diastolic/i)).toBeInTheDocument();
  });

  // AUD-05: Tri-state Allergy & Pregnancy Status Controls
  it("AUD-05: enforces tri-state allergy and pregnancy status controls with contraindication alerts", () => {
    renderWithProviders(<DoctorHomeScreen />);
    const examineBtns = screen.getAllByRole("button", { name: /Examine/i });
    fireEvent.click(examineBtns[0]);

    // Allergy status tri-state buttons
    expect(screen.getByRole("button", { name: "No Known Allergies" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unknown (Incomplete)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recorded Allergies" })).toBeInTheDocument();

    // Switch to Unknown -> shows warning
    fireEvent.click(screen.getByRole("button", { name: "Unknown (Incomplete)" }));
    expect(screen.getByText(/Warning: Consultations cannot be sealed while allergy status is marked UNKNOWN/i)).toBeInTheDocument();

    // For female patient 38y -> Pregnancy status options visible
    expect(screen.getByRole("button", { name: "Not Pregnant" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pregnant" })).toBeInTheDocument();

    // Click Pregnant -> triggers contraindication active banner
    fireEvent.click(screen.getByRole("button", { name: "Pregnant" }));
    expect(screen.getByText(/Contraindication Active: Strong Shodhana therapies/i)).toBeInTheDocument();
  });

  // AUD-06: Coded Versioned Examination & Prior Visit Display
  it("AUD-06: renders coded examination fields and side-by-side prior visit findings", () => {
    renderWithProviders(<DoctorHomeScreen />);
    const examineBtns = screen.getAllByRole("button", { name: /Examine/i });
    fireEvent.click(examineBtns[0]);

    expect(screen.getByText(/Pariksha Panel v2.0/i)).toBeInTheDocument();
    expect(screen.getByText(/Prior Visit Findings \(Reference Only\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Historical visit findings from 14 days ago/i)).toBeInTheDocument();
  });

  // AUD-07: Validated Diagnosis Master
  it("AUD-07: provides master diagnosis selector and secondary diagnoses tags", () => {
    renderWithProviders(<DoctorHomeScreen />);
    const examineBtns = screen.getAllByRole("button", { name: /Examine/i });
    fireEvent.click(examineBtns[0]);

    // Primary diagnosis dropdown has master codes
    const select = screen.getByDisplayValue(/Katisula/i);
    expect(select).toBeInTheDocument();

    // Secondary diagnosis buttons
    expect(screen.getByRole("button", { name: /\+ Sandhivata/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /\+ Sandhivata/i }));
    expect(screen.getByRole("button", { name: /✓ Sandhivata/i })).toBeInTheDocument();
  });

  // AUD-08: Structured Prescriptions, Schedule E(1) Banner, and Reversal
  it("AUD-08: renders structured prescriptions with capitalized names and Schedule E(1) caution banner", () => {
    renderWithProviders(<DoctorHomeScreen />);
    const examineBtns = screen.getAllByRole("button", { name: /Examine/i });
    fireEvent.click(examineBtns[0]);

    // Capitalized medicine names
    expect(screen.getAllByText("YOGARAJA GUGGULU").length).toBeGreaterThan(0);
    expect(screen.getAllByText("MAHANARAYANA TAILA").length).toBeGreaterThan(0);

    // Add Schedule E(1) medicine
    const addMedSelect = screen.getByRole("combobox", { name: "Add Medication" });
    fireEvent.change(addMedSelect, { target: { value: "MED-E1-TEST" } });

    // Schedule E(1) Statutory Caution Banner rendered
    expect(screen.getByText(/SCHEDULE E\(1\) STATUTORY CAUTION/i)).toBeInTheDocument();
    expect(screen.getByText(/सावधानी: केवल आयुर्वेदिक चिकित्सा देखरेख में ही लें।/i)).toBeInTheDocument();

    // Reversal Button ("Not this patient")
    const reversalBtn = screen.getByRole("button", { name: /Not this patient/i });
    expect(reversalBtn).toBeInTheDocument();
    fireEvent.click(reversalBtn);

    // Returns to queue view
    expect(screen.queryByText("Active Consultation")).not.toBeInTheDocument();
    expect(screen.getByText(/Waiting for Consultation/i)).toBeInTheDocument();
  });

  // AUD-08: To Sign Tab & Faculty Co-Sign
  it("AUD-08: displays pending PG scholar notes with one-click Faculty Co-Sign in To Sign tab", async () => {
    renderWithProviders(<DoctorHomeScreen />);
    // Click "Signed & To Sign" tab
    const toSignTab = screen.getByRole("button", { name: /Signed & To Sign/i });
    fireEvent.click(toSignTab);

    // Pending PG scholar note visible
    expect(screen.getByText("Ramesh Kulkarni")).toBeInTheDocument();
    expect(screen.getByText("PENDING FACULTY CO-SIGN")).toBeInTheDocument();
    expect(screen.getByText(/Dr\. Sandeep Rao \(PG Scholar\)/i)).toBeInTheDocument();

    // One-click Faculty Co-Sign
    const coSignBtn = screen.getByRole("button", { name: /Faculty Co-Sign & Seal/i });
    expect(coSignBtn).toBeInTheDocument();
    fireEvent.click(coSignBtn);

    // Successfully co-signed and moved to signed archive
    await waitFor(() => {
      expect(screen.queryByText("PENDING FACULTY CO-SIGN")).not.toBeInTheDocument();
    });
    expect(screen.getByText("SIGNED")).toBeInTheDocument();
  });

  // DoctorConsultationScreen Safety Hardening
  it("DoctorConsultationScreen renders Verhoeff UHID, master diagnosis KATISULA and zero developer text", () => {
    const { container } = renderWithProviders(<DoctorConsultationScreen />);

    // Verhoeff UHID
    expect(screen.getByText("AS-00000017")).toBeInTheDocument();
    // Master diagnosis KATISULA
    expect(screen.getByText(/Katisula \(Lumbar Spondylosis\)/i)).toBeInTheDocument();
    // Reversal button
    expect(screen.getByRole("button", { name: /Not this patient/i })).toBeInTheDocument();

    // Zero developer text
    const text = container.textContent || "";
    for (const pattern of FORBIDDEN_DEV_PATTERNS) {
      expect(text).not.toMatch(pattern);
    }
  });
});
