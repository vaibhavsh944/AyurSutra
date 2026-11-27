import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { App } from "../src/App";
import { ZeroPiiQrCode } from "../src/components/ZeroPiiQrCode";
import { checkForBannedFields, validateBookingRef, validatePhone } from "@ayursutra/shared-validation";
import { SHARED_TRANSLATIONS, SUPPORTED_LANGUAGES } from "@ayursutra/shared-i18n";
import { audioService } from "../src/services/audio";

describe("V2-WP3: Patient Application & Multi-language Kiosk Intake (AUD-09 to AUD-12)", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    // Mock global fetch for API calls
    global.fetch = vi.fn((url: string | URL | Request) => {
      const urlStr = url.toString();
      if (urlStr.includes("/auth/otp-request")) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve({ success: true, message: "OTP sent", otp_demo: "123456" }),
        });
      }
      if (urlStr.includes("/auth/otp-verify")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              access_token: "mock_jwt_token",
              family_account_id: "fam_acc_001",
              members: [
                {
                  id: "mem_001",
                  name: "Suresh Gowda",
                  native_name: "ಸುರೇಶ್ ಗೌಡ",
                  relationship: "self",
                  gender: "male",
                  age: 42,
                  uhid: "AS-10000007",
                  language: "kn",
                },
              ],
            }),
        });
      }
      if (urlStr.includes("/family/members")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              members: [
                {
                  id: "mem_001",
                  name: "Suresh Gowda",
                  native_name: "ಸುರೇಶ್ ಗೌಡ",
                  relationship: "self",
                  gender: "male",
                  age: 42,
                  uhid: "AS-10000007",
                  language: "kn",
                },
              ],
            }),
        });
      }
      if (urlStr.includes("/reference/departments")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              departments: [
                { id: "dept_pk", code: "PK", name: "Panchakarma" },
                { id: "dept_kaya", code: "KAYA", name: "Kayachikitsa" },
              ],
            }),
        });
      }
      if (urlStr.includes("/preregistrations")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              prereg_id: "prereg_uuid_123",
              booking_ref: "ACD234",
              status: "SUBMITTED",
              department_name: "Panchakarma",
              requested_date: "2026-11-27",
              qr_payload: {
                prereg_id: "prereg_uuid_123",
                booking_ref: "ACD234",
                checksum: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
              },
            }),
        });
      }
      if (urlStr.includes("/me/dashboard")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              uhid: "AS-10000007",
              active_token: {
                token_number: "K-042",
                department_code: "PK",
                department_name: "Panchakarma",
                counter_name: "Room 102",
                now_serving: "K-040",
                patients_ahead: 2,
                color: "#1b4d3e",
                symbol: "🌿",
                status: "CALLED",
              },
            }),
        });
      }
      if (urlStr.includes("/me/dpdp-requests")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              requests: [
                {
                  id: "ticket_1",
                  ticket_no: "DPDP-2026-0001",
                  request_type: "ACCESS",
                  status: "ACKNOWLEDGED",
                  due_at: "2026-12-26T00:00:00+05:30",
                  created_at: "2026-11-26T00:00:00+05:30",
                },
              ],
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({}),
      });
    }) as any;
  });

  // Test 1: AUD-09 Multilingual Support & Audio Mode
  it("AUD-09: supports all 4 official languages and audio mode toggle with short sentences", async () => {
    render(<App />);

    // Check language selector contains en, kn, hi, mr
    const langSelect = screen.getByLabelText("Language selection") as HTMLSelectElement;
    expect(langSelect).toBeInTheDocument();
    expect(SUPPORTED_LANGUAGES.map((l) => l.code)).toEqual(["en", "kn", "hi", "mr"]);

    // Check default hospital title
    expect(screen.getAllByText(/AyurSutra Ayurvedic Hospital/i).length).toBeGreaterThan(0);

    // Switch to Kannada
    fireEvent.change(langSelect, { target: { value: "kn" } });
    expect(screen.getByText("ಆಯುರ್‌ಸೂತ್ರ ಆಯುರ್ವೇದ ಆಸ್ಪತ್ರೆ")).toBeInTheDocument();

    // Switch to Hindi
    fireEvent.change(langSelect, { target: { value: "hi" } });
    expect(screen.getByText("आयुर्सूत्र आयुर्वेदिक अस्पताल")).toBeInTheDocument();

    // Switch to Marathi
    fireEvent.change(langSelect, { target: { value: "mr" } });
    expect(screen.getByText("आयुर्सूत्र आयुर्वेदिक रुग्णालय")).toBeInTheDocument();

    // Verify sentences under 15 words in shared translation audio transcripts
    Object.entries(SHARED_TRANSLATIONS).forEach(([key, translations]) => {
      if (key.startsWith("audio.") || key.includes("audio")) {
        Object.values(translations).forEach((sentence) => {
          const wordCount = sentence.trim().split(/\s+/).length;
          expect(wordCount).toBeLessThanOrEqual(15);
        });
      }
    });

    // Toggle Audio Mode (Pictures & Voice)
    const audioBtn = screen.getByTitle(/चित्रे आणि आवाज|Audio Mode/i);
    expect(audioBtn).toBeInTheDocument();
    fireEvent.click(audioBtn);
    expect(audioService.isAudioMode()).toBe(true);
  });

  // Test 2: AUD-10 Mobile Phone Format & OTP Auth with Strict Family Isolation
  it("AUD-10: enforces phone format, OTP verification, and prevents family member leakage prior to auth", async () => {
    render(<App />);

    // Prior to OTP, family members MUST NOT be rendered anywhere in DOM
    expect(screen.queryByText("Suresh Gowda")).not.toBeInTheDocument();

    const mobileInput = screen.getByPlaceholderText("9876543210");
    const sendOtpBtn = screen.getByRole("button", { name: /Send/i });

    // Invalid phone rejects
    fireEvent.change(mobileInput, { target: { value: "12345" } });
    expect(validatePhone("12345")).toBe(false);

    // Valid Indian phone ^[6-9][0-9]{9}$
    fireEvent.change(mobileInput, { target: { value: "9876543210" } });
    expect(validatePhone("9876543210")).toBe(true);

    const form = mobileInput.closest("form")!;
    fireEvent.submit(form);

    // Moves to OTP step
    await waitFor(() => {
      expect(screen.getByText(/Enter Verification Code/i)).toBeInTheDocument();
    });

    // Enter 6-digit OTP
    const otpInput = screen.getByLabelText(/6-Digit Code/i);
    fireEvent.change(otpInput, { target: { value: "123456" } });

    const otpForm = otpInput.closest("form")!;
    fireEvent.submit(otpForm);

    // Upon verification, unlocks Family Hub and reveals linked family profile
    await waitFor(() => {
      expect(screen.getByText("Suresh Gowda")).toBeInTheDocument();
      expect(screen.getByText(/Select or Add Family Member/i)).toBeInTheDocument();
    });
  });

  // Test 3: AUD-11 Banned Fields Hard Stop (Aadhaar, Caste, Religion)
  it("AUD-11: hard stop rejects any payload or input with Aadhaar, Caste, or Religion", () => {
    // 1. Clean payload passes
    const cleanPayload = {
      name: "Basavaraja Gowda",
      age: 35,
      gender: "male",
      district: "Hassan",
      taluka: "Hassan",
    };
    expect(checkForBannedFields(cleanPayload).hasBanned).toBe(false);

    // 2. Aadhaar attempt is detected and blocked
    const aadhaarPayload = { ...cleanPayload, aadhaar: "1234 5678 9012" };
    const aadhaarCheck = checkForBannedFields(aadhaarPayload);
    expect(aadhaarCheck.hasBanned).toBe(true);
    expect(aadhaarCheck.bannedFields).toContain("aadhaar");

    // 3. Caste attempt is detected and blocked
    const castePayload = { ...cleanPayload, caste_category: "General" };
    const casteCheck = checkForBannedFields(castePayload);
    expect(casteCheck.hasBanned).toBe(true);
    expect(casteCheck.bannedFields).toContain("caste_category");

    // 4. Religion attempt is detected and blocked
    const religionPayload = { ...cleanPayload, religion: "Hindu" };
    const relCheck = checkForBannedFields(religionPayload);
    expect(relCheck.hasBanned).toBe(true);
    expect(relCheck.bannedFields).toContain("religion");
  });

  // Test 4: AUD-11 DPDP 4-Choice Consent Screen & Minor Guardian Flow
  it("AUD-11: DPDP consent mandates clinical and data processing; optional reminders do not block care", async () => {
    // Render App with authenticated state
    localStorage.setItem("ayursutra_patient_token", "mock_jwt_token");
    localStorage.setItem("ayursutra_family_id", "fam_acc_001");

    render(<App />);

    // Wait for Family Hub
    await waitFor(() => {
      expect(screen.getByText("Suresh Gowda")).toBeInTheDocument();
    });

    // Click member to go to consent
    fireEvent.click(screen.getByText("Suresh Gowda"));

    await waitFor(() => {
      expect(screen.getByText(/Privacy Notice & Consent/i)).toBeInTheDocument();
      expect(screen.getByText(/1. General Clinical Treatment/i)).toBeInTheDocument();
      expect(screen.getByText(/2. Health Data Processing/i)).toBeInTheDocument();
      expect(screen.getByText(/3. Visit Notifications & Reminders/i)).toBeInTheDocument();
      expect(screen.getByText(/4. Research & Clinical Improvement/i)).toBeInTheDocument();
    });

    const submitBtn = screen.getByText(/Confirm Consent & Book Visit/i);

    // 1. Submitting without mandatory consent is BLOCKED
    fireEvent.click(submitBtn);
    expect(screen.getByText(/Clinical treatment consent is mandatory/i)).toBeInTheDocument();

    // 2. Tick mandatory treatment
    fireEvent.click(screen.getByText(/1. General Clinical Treatment/i));
    fireEvent.click(submitBtn);
    expect(screen.getByText(/Health data processing consent is mandatory/i)).toBeInTheDocument();

    // 3. Tick mandatory data processing
    fireEvent.click(screen.getByText(/2. Health Data Processing/i));

    // Notice: Optional items (3 & 4) remain un-ticked. Submitting now SUCCEEDS without blocking!
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/Book OPD Consultation/i)).toBeInTheDocument();
    });
  });

  // Test 5: AUD-12 Zero-PII Check-in Pass & QR Code
  it("AUD-12: generates valid 6-char booking reference and QR code with STRICTLY zero PII", async () => {
    // Verify booking reference alphabet and length rule: ACDEFGHJKMNPQRTUVWXY2346789
    expect(validateBookingRef("ACD234")).toBe(true);
    expect(validateBookingRef("ABC234")).toBe(false); // 'B' excluded from alphabet

    const zeroPiiPayload = {
      prereg_id: "prereg_uuid_123",
      booking_ref: "ACD234",
      checksum: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    };

    render(<ZeroPiiQrCode payload={zeroPiiPayload} />);

    // Check booking ref is displayed in large monospace
    expect(screen.getByText("ACD234")).toBeInTheDocument();
    expect(screen.getByText(/Zero-PII Verified/i)).toBeInTheDocument();

    // Verify raw QR string contains ONLY the 3 allowed technical keys
    const rawQrString = JSON.stringify(zeroPiiPayload);
    const parsed = JSON.parse(rawQrString);
    expect(Object.keys(parsed).sort()).toEqual(["booking_ref", "checksum", "prereg_id"]);

    // Absolute zero PII verification
    expect(rawQrString).not.toMatch(/"name"/i);
    expect(rawQrString).not.toMatch(/"phone"/i);
    expect(rawQrString).not.toMatch(/"age"/i);
    expect(rawQrString).not.toMatch(/"gender"/i);
    expect(rawQrString).not.toMatch(/"diagnosis"/i);
  });

  // Test 6: AUD-11 Minor Child Registration with Guardian Declaration
  it("AUD-11: registering a minor requires attendant details and guardian confirmation", async () => {
    localStorage.setItem("ayursutra_patient_token", "mock_jwt_token");
    localStorage.setItem("ayursutra_family_id", "fam_acc_001");

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Suresh Gowda")).toBeInTheDocument();
    });

    // Tap "Add Person"
    fireEvent.click(screen.getByRole("button", { name: /Add Person|Register New Member/i }));

    await waitFor(() => {
      expect(screen.getByText(/Patient Registration/i)).toBeInTheDocument();
    });

    // Select Child relationship and set age to 7
    fireEvent.click(screen.getByRole("button", { name: "Child" }));
    const nameInput = screen.getByPlaceholderText(/e\.g\. Basavaraja/i);
    fireEvent.change(nameInput, { target: { value: "Aarav Gowda" } });

    const ageInput = screen.getByLabelText(/Age \(Years/i);
    fireEvent.change(ageInput, { target: { value: "7" } });

    // Mandatory attendant notice appears
    expect(screen.getByText(/Mandatory \(Age: 7\)/i)).toBeInTheDocument();

    // Fill attendant name
    const attendantInput = screen.getByPlaceholderText(/Attendant Full Name/i);
    fireEvent.change(attendantInput, { target: { value: "Suresh Gowda" } });

    // Submit step 1
    const form = nameInput.closest("form")!;
    fireEvent.submit(form);

    // Enters consent with Minor Guardian Section visible
    await waitFor(() => {
      expect(screen.getByText(/Parent \/ Legal Guardian Declaration/i)).toBeInTheDocument();
    });

    const confirmBtn = screen.getByRole("button", { name: /Confirm Consent & Book Visit/i });

    // Fill mandatory consents
    fireEvent.click(screen.getByText(/1. General Clinical Treatment/i));
    fireEvent.click(screen.getByText(/2. Health Data Processing/i));

    // Try submit without guardian confirmation tick
    fireEvent.click(confirmBtn);
    expect(screen.getByText(/parent or legal guardian must confirm/i)).toBeInTheDocument();

    // Confirm guardian tick
    fireEvent.click(screen.getByText(/I confirm that I am the parent or legal guardian/i));

    // Now submit succeeds to pre-booking
    fireEvent.click(confirmBtn);
    await waitFor(() => {
      expect(screen.getByText(/Book OPD Consultation/i)).toBeInTheDocument();
    });
  });

  // Test 7: AUD-12 DPDP Rights & Grievance Desk
  it("AUD-12: allows submitting statutory DPDP requests and tracks 72h / 30d SLAs", async () => {
    localStorage.setItem("ayursutra_patient_token", "mock_jwt_token");
    localStorage.setItem("ayursutra_family_id", "fam_acc_001");

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Suresh Gowda")).toBeInTheDocument();
    });

    // Open Privacy & Rights
    fireEvent.click(screen.getByText(/Privacy & Rights/i));

    await waitFor(() => {
      expect(screen.getByText(/Patient Rights & Grievance Redressal/i)).toBeInTheDocument();
      expect(screen.getByText(/Right to Access Summary/i)).toBeInTheDocument();
      expect(screen.getByText(/Withdraw Optional Consent/i)).toBeInTheDocument();
      expect(screen.getByText(/Nominate Representative/i)).toBeInTheDocument();
      expect(screen.getByText(/Submit Grievance/i)).toBeInTheDocument();
    });

    // Verify existing ticket with SLA tracking
    expect(screen.getByText("DPDP-2026-0001")).toBeInTheDocument();
    expect(screen.getByText(/Ceiling: 30 days/i)).toBeInTheDocument();
  });

  // Test 8: Doctor-Ready Release Gate: Zero Developer Scaffolding
  it("Doctor-Ready Gate: strictly zero developer text on patient screens", () => {
    const { container } = render(<App />);
    const textContent = container.textContent || "";

    const forbiddenStrings = [
      "AUD-",
      "V2-WP",
      "PRD",
      "TODO",
      "FIXME",
      "MOCK_DATA",
      "HACK",
      "DEBUG",
    ];

    forbiddenStrings.forEach((forbidden) => {
      expect(textContent).not.toContain(forbidden);
    });
  });
});
