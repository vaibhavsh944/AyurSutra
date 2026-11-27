import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { ReceptionHomeScreen } from "../src/screens/ReceptionHomeScreen";
import { OpdQueueTvScreen } from "../src/screens/OpdQueueTvScreen";

describe("AyurSutra V2-WP4 Frontend: Reception Online Arrivals & Waiting-Room TV", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("WP4.1: ReceptionHomeScreen renders Online Arrivals tab with unread count badge", async () => {
    // Mock online arrivals fetch
    const mockFetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/reception/online-arrivals")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            total_count: 2,
            unread_count: 2,
            items: [
              {
                prereg_id: "prereg-101",
                booking_ref: "T4MN9X",
                patient_name: "Anita Sharma",
                gender: "FEMALE",
                age: 32,
                phone_masked: "98XXXXXX11",
                source_channel: "LAN_KIOSK",
                department_code: "KAYACHIKITSA",
                department_name: "Kayachikitsa (General Medicine)",
                requested_date: "2026-11-26",
                status: "SUBMITTED",
                created_at: new Date().toISOString(),
                is_new: true,
              },
            ],
          }),
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });
    vi.stubGlobal("fetch", mockFetch);

    const { unmount } = render(<ReceptionHomeScreen />);

    // Check Online Arrivals tab is present
    const onlineTab = await screen.findByRole("button", { name: /Online Arrivals/i });
    expect(onlineTab).toBeDefined();

    // Click Online Arrivals tab
    fireEvent.click(onlineTab);

    // Verify arrival row details are visible
    expect(await screen.findByText("T4MN9X")).toBeDefined();
    expect(screen.getByText("Anita Sharma")).toBeDefined();
    expect(screen.getByText("98XXXXXX11")).toBeDefined();
    expect(screen.getByText("Kayachikitsa (General Medicine)")).toBeDefined();
    unmount();
  });

  it("WP4.2: PRD Section 8.3 Guard - Identity confirmed verbally tick is strictly required to enable Approve & Check In", async () => {
    const mockFetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/reception/online-arrivals")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            total_count: 1,
            unread_count: 1,
            items: [
              {
                prereg_id: "prereg-102",
                booking_ref: "V8PK4W",
                patient_name: "Pooja Patil",
                gender: "FEMALE",
                age: 28,
                phone_masked: "98XXXXXX01",
                source_channel: "LAN_KIOSK",
                department_code: "PANCHAKARMA",
                department_name: "Panchakarma (Detox & Rejuvenation)",
                requested_date: "2026-11-26",
                status: "SUBMITTED",
                created_at: new Date().toISOString(),
                is_new: true,
              },
            ],
          }),
        });
      }
      if (url.includes("/reception/screen-duplicate")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            highest_score: 20,
            is_blocking: false,
            has_warning: false,
            matches: [],
          }),
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });
    vi.stubGlobal("fetch", mockFetch);

    const { unmount } = render(<ReceptionHomeScreen />);

    // Open Online Arrivals tab
    const onlineTab = await screen.findByRole("button", { name: /Online Arrivals/i });
    fireEvent.click(onlineTab);

    // Click 'Verify & Check In'
    const verifyBtn = await screen.findByRole("button", { name: /Verify & Check In/i });
    fireEvent.click(verifyBtn);

    // Modal opens
    expect(await screen.findByText("Verify Online Arrival")).toBeDefined();

    // Check 'Approve & Check In' button is initially DISABLED
    const approveBtn = screen.getByRole("button", { name: /Approve & Check In/i });
    expect(approveBtn.hasAttribute("disabled")).toBe(true);

    // Find the verbal confirmation checkbox
    const verbalCheckbox = screen.getByRole("checkbox", { name: /Identity confirmed verbally by receptionist/i });
    expect(verbalCheckbox).toBeDefined();

    // Tick the verbal confirmation checkbox
    fireEvent.click(verbalCheckbox);

    // Approve button is now ENABLED
    expect(approveBtn.hasAttribute("disabled")).toBe(false);
    unmount();
  });

  it("WP4.3: Waiting-Room TV Screen renders Zero-PII public display with token, symbol, room, and 4-language prompts", async () => {
    const mockFetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/display/opd-queue")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            department_code: "KAYACHIKITSA",
            department_name: "Kayachikitsa (General Medicine)",
            now_serving: {
              token_number: 1,
              token_display: "T-001",
              token_colour: "Red",
              token_symbol: "Lotus",
              room_number: "Room 101",
              doctor_name: "Dr. Shweta Patil, BAMS, MD (Ayu)",
              wait_minutes: 5,
              timer_status: "NORMAL",
            },
            next_tokens: [
              {
                token_number: 2,
                token_display: "T-002",
                token_colour: "Blue",
                token_symbol: "Sun",
                room_number: "Room 101",
                doctor_name: "Dr. Shweta Patil, BAMS, MD (Ayu)",
                wait_minutes: 12,
                timer_status: "AMBER",
              },
            ],
            voice_prompts: {
              en: "Token number 1, Red Lotus, please proceed to Room 101 for Kayachikitsa.",
              kn: "ಟೋಕನ್ ಸಂಖ್ಯೆ 1, ಕೊಠಡಿ 101 ಕ್ಕೆ ದಯವಿಟ್ಟು ಬನ್ನಿ.",
              hi: "टोकन संख्या 1, कृपया कमरा 101 में आएं।",
              mr: "टोकन क्रमांक 1, कृपया रूम 101 मध्ये जावे.",
            },
            last_updated: new Date().toISOString(),
          }),
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });
    vi.stubGlobal("fetch", mockFetch);

    const { container, unmount } = render(<OpdQueueTvScreen initialDept="KAYACHIKITSA" />);

    // Verify Now Serving token display and symbol
    expect(await screen.findByText("T-001")).toBeDefined();
    expect(screen.getByText(/Red Series · Lotus/i)).toBeDefined();
    expect(screen.getAllByText("Room 101").length).toBeGreaterThanOrEqual(1);

    // Verify Next Tokens queue and wait timer
    expect(screen.getByText("T-002")).toBeDefined();
    expect(screen.getByText(/12m wait/i)).toBeDefined();

    // Verify 4-language voice prompt buttons
    expect(screen.getByRole("button", { name: /English/i })).toBeDefined();
    expect(screen.getByRole("button", { name: /ಕನ್ನಡ/i })).toBeDefined();
    expect(screen.getByRole("button", { name: /हिन्दी/i })).toBeDefined();
    expect(screen.getByRole("button", { name: /मराठी/i })).toBeDefined();

    // Gate G6 Privacy Certification: public wall-screen strictly contains NO personal identifiers
    const htmlLower = container.innerHTML.toLowerCase();
    expect(htmlLower).not.toContain("aadhaar");
    expect(htmlLower).not.toContain("caste");
    expect(htmlLower).not.toContain("religion");
    expect(htmlLower).not.toContain("phone");
    expect(htmlLower).not.toContain("email");
    unmount();
  });
});
