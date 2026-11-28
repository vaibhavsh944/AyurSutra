import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PrakritiAssessmentTab } from "../src/screens/PrakritiAssessmentTab";
import { AssistantDrawer } from "../src/ui/components/AssistantDrawer";
import { AiGovernanceView } from "../src/ui/components/AiGovernanceView";
import { AiMasterHubView } from "../src/ui/components/AiMasterHubView";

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

  describe("Admin AI Training & Dataset Master Hub", () => {
    it("hydrates live master-hub data with 132 CSIR traits and 128->64 MLP spec", async () => {
      mockFetch.mockImplementation(async (url: string) => {
        if (url.includes("/ai/governance/master-hub")) {
          return {
            ok: true,
            json: async () => ({
              governance: { is_active: true, ethics_approval_ref: "IEC/KLE/2026/042" },
              kpis: {
                imported_clinical_samples: 1027,
                catalog_total_rows: 2846,
                primary_macro_f1: 1.0,
                primary_ece: 0.0001,
                primary_temperature: 0.4,
                rag_total_chunks: 404,
                rag_active_docs: 6,
                rag_citation_validity_rate: 1.0,
                rag_oos_passed: 10,
                rag_oos_total: 10,
              },
              datasets: [
                {
                  id: "nimhans_880",
                  name: "NIMHANS BPI Dominant",
                  form_version: "NIMHANS_BPI_V1",
                  provenance: "NIMHANS Bengaluru",
                  row_count: 880,
                  question_count: 21,
                  feature_range: "q001..q021",
                  class_balance: { KAPHA: 339, VATA: 327, PITTA: 214 },
                  gate_compliance: "PASS (>=300)",
                },
                {
                  id: "csir_147",
                  name: "CSIR-IGIB Phenotypes",
                  form_version: "CSIR_PRAKRITI_V1",
                  provenance: "CSIR-IGIB",
                  row_count: 147,
                  question_count: 132,
                  feature_range: "q001..q132",
                  class_balance: { VATA: 66, KAPHA: 46, PITTA: 35 },
                  gate_compliance: "BENCHMARK (--min-rows 100)",
                },
              ],
              models: [
                {
                  name: "prakriti_ann",
                  version: "v1.0.0-nimhans",
                  status: "SHADOW",
                  sha256_hash: "8a1b8f",
                  allow_list_count: 22,
                  temperature: 0.4,
                  device_name: "NVIDIA GeForce RTX 3050 6GB Laptop GPU",
                  cuda_version: "13.2",
                  baselines: {
                    majority_class: { accuracy: 0.3864, macro_f1: 0.1858, ece: 0.6136, confusion_matrix: [] },
                    logistic_regression: { accuracy: 1.0, macro_f1: 1.0, ece: 0.0673, confusion_matrix: [] },
                  },
                  ann_calibrated: { accuracy: 1.0, macro_f1: 1.0, ece: 0.0001, confusion_matrix: [] },
                  beats_best_baseline: false,
                  f1_delta_vs_best_baseline: 0.0,
                  ece_improvement_vs_best_baseline: 0.0672,
                  sample_attributions: [],
                },
              ],
              rag_corpus: {
                documents: [{ id: "1", title: "CCRAS Practical Handbook of Panchakarma Procedures", doc_type: "SOP", approved_by: "doctor_01", chunk_count: 33 }],
                total_chunks: 404,
                embedding_dim: 1024,
                embed_model: "qwen3-embedding:0.6b",
                chat_model: "gemma4:e4b",
                eval_summary: {
                  citation_validity_rate: 1.0,
                  retrieval_hit_rate: 0.8333,
                  retrieval_expected_doc_hits: 25,
                  in_scope_total: 30,
                  out_of_scope_passed: 10,
                  out_of_scope_total: 10,
                  adversarial_passed: 6,
                  adversarial_total: 6,
                  all_queries_median_latency_ms: 2340.2,
                  all_queries_p95_latency_ms: 10644.4,
                },
              },
              safety: { recent_events: [], latest_drill: { fallback_verified: true } },
              architecture: {
                model1: {
                  type: "2-Hidden-Layer PyTorch MLP (128 -> 64 -> 3) + ReLU + Dropout (0.25)",
                  calibration: "Validation temperature scaling",
                  explainability: "Gradient x Input top-3",
                  abstention_and_dual: "Dual-dosha flagged within 10pp gap",
                },
                model2: {
                  vector_db: "PostgreSQL 16 + pgvector (1024 dimensions)",
                  embed_model: "qwen3-embedding:0.6b",
                  chat_model: "gemma4:e4b (Thinking mode disabled)",
                  guardrails: "HTTP 422 PII + strict citations",
                  fallback: "Not covered in KLE's approved guidelines — consult the duty physician.",
                },
              },
            }),
          };
        }
        return { ok: false, status: 404 };
      });

      render(<AiMasterHubView />);
      await waitFor(() => {
        expect(screen.getByText("NIMHANS BPI Dominant")).toBeInTheDocument();
        expect(screen.getByText(/q001\.\.q132/)).toBeInTheDocument();
        expect(screen.getByText(/128 -> 64 -> 3/)).toBeInTheDocument();
        expect(screen.getByText(/404 Chunks/)).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("Model 1 Evaluation & Attributions"));
      expect(screen.getByText(/Calibrated ANN \(T=0\.4\)/)).toBeInTheDocument();

      fireEvent.click(screen.getByText("Model 2 RAG Corpus & Verification"));
      expect(screen.getByText(/CCRAS Practical Handbook of Panchakarma Procedures/)).toBeInTheDocument();
    });
  });
});
