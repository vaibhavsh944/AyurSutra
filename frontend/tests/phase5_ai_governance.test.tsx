import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PrakritiAssessmentTab } from "../src/screens/PrakritiAssessmentTab";
import { AssistantDrawer } from "../src/ui/components/AssistantDrawer";
import { AiGovernanceView } from "../src/ui/components/AiGovernanceView";

// Mock fetch globally
const mockFetch = vi.fn();
global.fetch = mockFetch;

describe("Phase 5: AI on Real Data & Governance Frontend Components", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("WP5.1: PrakritiAssessmentTab - Doctor-First Mode & Label Source", () => {
    it("renders Doctor-First Mode toggle and masks AI suggestion until clinical assessment is recorded", async () => {
      // Mock questions endpoint
      mockFetch.mockImplementation(async (url: string) => {
        if (url.includes("/ai/prakriti/questions")) {
          return {
            ok: true,
            json: async () => [
              {
                id: "Q1",
                category: "Sharirika",
                text_en: "Body Frame?",
                text_kn: "ದೇಹ ರಚನೆ?",
                text_hi: "शरीर की बनावट?",
                text_mr: "शरीराची रचना?",
                options: [
                  { code: "V", text_en: "Thin/slender", text_kn: "ತೆಳ್ಳಗೆ", text_hi: "पतला", text_mr: "बारीक" },
                  { code: "P", text_en: "Medium", text_kn: "ಮಧ್ಯಮ", text_hi: "मध्यम", text_mr: "मध्यम" },
                  { code: "K", text_en: "Broad/heavy", text_kn: "ದಪ್ಪ", text_hi: "भारी", text_mr: "जाड" },
                ],
              },
            ],
          };
        }
        if (url.includes("/ai/prakriti/assessments") && !url.includes("/verify")) {
          return {
            ok: true,
            json: async () => ({
              assessment_id: "ass-1234",
              ai_suggestion: {
                leading_dosha: "VATA",
                vata_prob: 0.75,
                pitta_prob: 0.15,
                kapha_prob: 0.10,
                is_dual_type: false,
                secondary_dosha: null,
                top_contributing_questions: ["Q1"],
                advisory_flag: true,
                is_demo_model: false,
              },
              status: "AI_SUGGESTED_UNVERIFIED",
            }),
          };
        }
        if (url.includes("/verify")) {
          return {
            ok: true,
            json: async () => ({
              assessment_id: "ass-1234",
              status: "DOCTOR_VERIFIED",
              verified_dosha_primary: "VATA",
              verified_dosha_secondary: null,
              label_source: "DOCTOR_FIRST",
            }),
          };
        }
        return { ok: false, status: 404 };
      });

      render(<PrakritiAssessmentTab patientUhid="AYUR-2026-0001" />);

      // Wait for questions to load
      await waitFor(() => {
        expect(screen.getByText("Body Frame?")).toBeInTheDocument();
      });

      // Doctor-First Mode toggle is active
      expect(screen.getByText("Doctor-First Mode (WP5.1)")).toBeInTheDocument();
      expect(screen.getByText("ACTIVE")).toBeInTheDocument();

      // Trigger Neural Inference
      const predictBtn = screen.getByText("Run Neural Inference (Model 1)");
      fireEvent.click(predictBtn);

      // AI suggestion is masked, showing doctor-first gate
      await waitFor(() => {
        expect(screen.getByText("Doctor-First Clinical Mode Active (PRD Section 6.1)")).toBeInTheDocument();
        expect(screen.getByText("AI Suggestion Masked")).toBeInTheDocument();
      });

      // Record assessment
      const recordBtn = screen.getByText("Record My Assessment & Reveal AI Suggestion");
      fireEvent.click(recordBtn);

      // AI suggestion unmasked
      await waitFor(() => {
        expect(screen.getByText(/AI Suggestion: VATA/)).toBeInTheDocument();
      });

      // Doctor accepts suggestion
      const acceptBtn = screen.getByText("Accept Suggestion as Verified");
      fireEvent.click(acceptBtn);

      // Check verify call sent DOCTOR_FIRST label source
      await waitFor(() => {
        const verifyCall = mockFetch.mock.calls.find((call) =>
          call[0].includes("/verify")
        );
        expect(verifyCall).toBeDefined();
        const payload = JSON.parse(verifyCall![1].body);
        expect(payload.label_source).toBe("DOCTOR_FIRST");
        expect(payload.doctor_first_value).toEqual({ primary: "VATA", secondary: null });
      });
    });
  });

  describe("WP5.8 / WP5.14: AssistantDrawer - PII Guard & 2-Tap Incident Reporting", () => {
    it("rejects phone numbers and UHIDs before query dispatch", async () => {
      render(<AssistantDrawer isOpen={true} onClose={() => {}} />);

      const input = screen.getByPlaceholderText(/Ask about SOP, temperature/);
      const askBtn = screen.getByText("Ask");

      // Enter query with phone number
      fireEvent.change(input, { target: { value: "Call patient at 9876543210 about basti" } });
      fireEvent.click(askBtn);

      expect(
        screen.getByText(/Forbidden: Queries containing patient phone numbers are strictly rejected./)
      ).toBeInTheDocument();

      // Enter query with UHID
      fireEvent.change(input, { target: { value: "Lookup records for AYUR-2026-9999" } });
      fireEvent.click(askBtn);

      expect(
        screen.getByText(/Forbidden: Queries containing patient UHID or record numbers are strictly rejected./)
      ).toBeInTheDocument();
    });

    it("opens 2-tap incident reporting modal and logs incident", async () => {
      mockFetch.mockImplementation(async (url: string) => {
        if (url.includes("/ai/assistant/query")) {
          return {
            ok: true,
            json: async () => ({
              answer: "Recommended temperature is 38-40C for Shirodhara taila.",
              citations: [
                {
                  document_title: "KLE Shirodhara SOP",
                  version: "1.0",
                  section: "4.2",
                  chunk_id: "chk-01",
                  passage_text: "Maintain continuous stream at sukhoshna 38C.",
                },
              ],
              is_fallback: false,
              degraded_mode: false,
              outcome: "CITATIONS_VERIFIED",
              model_version: "1.0.0",
              advisory_badge: true,
            }),
          };
        }
        if (url.includes("/ai/governance/incidents")) {
          return {
            ok: true,
            json: async () => ({
              incident_id: "INC-2026-9876",
              status: "LOGGED",
            }),
          };
        }
        return { ok: false, status: 404 };
      });

      render(<AssistantDrawer isOpen={true} onClose={() => {}} />);

      const input = screen.getByPlaceholderText(/Ask about SOP, temperature/);
      fireEvent.change(input, { target: { value: "What is oil temperature for Shirodhara?" } });
      fireEvent.click(screen.getByText("Ask"));

      await waitFor(() => {
        expect(screen.getByText(/Recommended temperature is 38-40C/)).toBeInTheDocument();
      });

      // Tap 1: Click "Report AI Issue"
      const reportBtn = screen.getByText("Report AI Issue");
      fireEvent.click(reportBtn);

      expect(screen.getByText("Two-Tap Incident Report (PRD WP5.14)")).toBeInTheDocument();

      // Tap 2: Click "Submit Incident"
      const submitBtn = screen.getByText("Submit Incident");
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(
          screen.getByText(/Incident reported to AI Safety Custodian \(Ref: INC-2026-9876\)/)
        ).toBeInTheDocument();
      });
    });
  });

  describe("WP5.1 - WP5.15: AiGovernanceView - Governance & Safety Dashboard", () => {
    it("renders IEC ethics status, baseline comparison table, and triggers kill-switch drill", async () => {
      render(<AiGovernanceView />);

      // Tab 1: Governance
      expect(screen.getByText("Institutional Ethics Committee (IEC) Validation")).toBeInTheDocument();
      expect(screen.getByText("IEC-KLE-2026-AYUR-042")).toBeInTheDocument();
      expect(screen.getByText(/Legitimate Ayurvedic Clinical Research/)).toBeInTheDocument();

      // Tab 3: Model 1 Baselines
      const model1Tab = screen.getByText("Model 1: ANN vs Baselines");
      fireEvent.click(model1Tab);

      expect(screen.getByText("73.4%")).toBeInTheDocument(); // ANN
      expect(screen.getByText("68.1%")).toBeInTheDocument(); // Operational Rules
      expect(screen.getByText("64.5%")).toBeInTheDocument(); // Logistic Regression
      expect(screen.getByText("+5.3% Margin")).toBeInTheDocument();

      // Tab 5: Safety Controls & Kill Switch
      const safetyTab = screen.getByText("Safety Controls & Kill Switch");
      fireEvent.click(safetyTab);

      expect(screen.getByText("Quarterly Kill-Switch Drill Runner (WP5.15)")).toBeInTheDocument();
      const drillBtn = screen.getByText("Trigger Quarterly Kill-Switch Drill");
      fireEvent.click(drillBtn);

      expect(screen.getByText("Executing Drill Simulation...")).toBeInTheDocument();

      await waitFor(
        () => {
          expect(
            screen.getByText(/Quarterly Kill-Switch Drill PASSED!/)
          ).toBeInTheDocument();
        },
        { timeout: 3000 }
      );
    });
  });
});
