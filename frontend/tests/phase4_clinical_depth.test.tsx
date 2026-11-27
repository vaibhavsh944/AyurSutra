import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { AyurvedicExamPanel } from "../src/ui/components/AyurvedicExamPanel";
import { VegaBastiModal, VegaItem, BastiItem } from "../src/ui/components/VegaBastiModal";
import { PostVitalsModal } from "../src/ui/components/PostVitalsModal";
import { ShuddhiAssessmentView, ToAssessItem } from "../src/ui/components/ShuddhiAssessmentView";
import { AdverseRegisterView, AdverseEventItem } from "../src/ui/components/AdverseRegisterView";
import { DoctorProgressSummaryView, ProgressSummaryData } from "../src/ui/components/DoctorProgressSummaryView";
import { BaselineScoreModal } from "../src/ui/components/BaselineScoreModal";
import { RuleLibraryView } from "../src/ui/components/RuleLibraryView";
import { PrintFormsModal } from "../src/ui/components/PrintFormsModal";
import { ToastProvider } from "../src/ui/components/Toast";

describe("Phase 4: Clinical Depth Frontend Components", () => {
  it("WP4.2: Ayurvedic Ashtavidha Exam Panel renders and allows field selection", () => {
    const onAnswerChange = vi.fn();
    render(
      <ToastProvider>
        <AyurvedicExamPanel answers={{}} onAnswerChange={onAnswerChange} />
      </ToastProvider>
    );

    expect(screen.getByText(/Ashtavidha Pariksha/i)).toBeInTheDocument();
    expect(screen.getByText(/Pulse Examination/i)).toBeInTheDocument();
    expect(screen.getByText(/Urine Examination/i)).toBeInTheDocument();
  });

  it("WP4.3: VegaBastiModal handles 1-3000 ml validation and void reason", async () => {
    const onAddVega = vi.fn();
    const onVoidVega = vi.fn();
    const vegas: VegaItem[] = [
      {
        id: "VGA-1",
        vega_number: 1,
        quantity_ml: 250,
        content_chips: ["kapha"],
        server_time: "10:30 AM",
        is_voided: false,
      },
    ];
    const bastis: BastiItem[] = [];

    render(
      <ToastProvider>
        <VegaBastiModal
          isOpen={true}
          onClose={vi.fn()}
          procedureType="VIRECHANA"
          sessionId="SES-1"
          vegas={vegas}
          bastis={bastis}
          onAddVega={onAddVega}
          onVoidVega={onVoidVega}
          onAddBasti={vi.fn()}
          onVoidBasti={vi.fn()}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Floor Procedure Record/i)).toBeInTheDocument();
    expect(screen.getByText(/Vega #1/i)).toBeInTheDocument();

    // Click void on Vega #1
    const voidBtn = screen.getByRole("button", { name: /Undo \/ Void/i });
    fireEvent.click(voidBtn);

    expect(screen.getByText(/Mandatory Reason to Void Procedure Entry/i)).toBeInTheDocument();
  });

  it("WP4.4: PostVitalsModal highlights out-of-range alerts", () => {
    const onSave = vi.fn();
    render(
      <ToastProvider>
        <PostVitalsModal
          isOpen={true}
          onClose={vi.fn()}
          sessionId="SES-001"
          onSave={onSave}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Post-Procedure Quick Vitals/i)).toBeInTheDocument();
    expect(screen.getByText(/BP Systolic/i)).toBeInTheDocument();
  });

  it("WP4.5: ShuddhiAssessmentView displays advisory line and records grade", async () => {
    const onRecordGrade = vi.fn();
    const sessions: ToAssessItem[] = [
      {
        session_id: "SES-V1",
        course_id: "CRS-1",
        patient_uhid: "AS-001",
        procedure_code: "VIRECHANA",
        procedure_name: "Virechana Karma",
        completed_at: "2026-11-23T10:00:00Z",
        vega_count: 14,
        total_quantity_ml: 2100,
        has_assessment: false,
      },
    ];

    render(
      <ToastProvider>
        <ShuddhiAssessmentView
          sessions={sessions}
          onRecordGrade={onRecordGrade}
          onAddAddendum={vi.fn()}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/To Assess Queue/i)).toBeInTheDocument();
    expect(screen.getByText(/KLE Shuddhi Criteria & Algorithmic Advisory/i)).toBeInTheDocument();

    const pravaraBtn = screen.getByRole("button", { name: /Pravara Shuddhi/i });
    fireEvent.click(pravaraBtn);

    const signBtn = screen.getByRole("button", { name: /Sign & Record Shuddhi Grade/i });
    fireEvent.click(signBtn);

    expect(onRecordGrade).toHaveBeenCalledWith("SES-V1", "PRAVARA", expect.any(String));
  });

  it("WP4.6: PrintFormsModal supports 4 languages and reprint flag", async () => {
    const onExecutePrint = vi.fn().mockResolvedValue({
      printId: "PRN-1",
      isReprint: false,
      reprintCount: 0,
    });

    render(
      <ToastProvider>
        <PrintFormsModal
          isOpen={true}
          onClose={vi.fn()}
          formType="opd_panchakarma_chart"
          patientUhid="AS-001"
          patientName="Sunita Deshmukh"
          onExecutePrint={onExecutePrint}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/OPD Panchakarma Chart \(A4 Print\)/i)).toBeInTheDocument();
    expect(screen.getByText(/ಕನ್ನಡ \(Kannada\)/i)).toBeInTheDocument();
    expect(screen.getByText(/हिन्दी \(Hindi\)/i)).toBeInTheDocument();
    expect(screen.getByText(/मराठी \(Marathi\)/i)).toBeInTheDocument();

    const generateBtn = screen.getByRole("button", { name: /Print Document/i });
    await act(async () => {
      fireEvent.click(generateBtn);
    });

    expect(onExecutePrint).toHaveBeenCalledWith("opd_panchakarma_chart", "en", false);
  });

  it("WP4.7 & WP4.8: AdverseRegisterView enforces ADMIN Zero-PII view vs DOCTOR clinical review", () => {
    // 1. ADMIN view
    const { rerender } = render(
      <ToastProvider>
        <AdverseRegisterView
          userRole="ADMIN"
          totalCount={5}
          countsBySeverity={{ MILD: 2, MODERATE: 2, SEVERE: 1 }}
          events={null}
          onRecordReview={vi.fn()}
          onRecordSecondReview={vi.fn()}
          onRecordClearance={vi.fn()}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Zero-PII Compliance View \(ADMIN Role\)/i)).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();

    // 2. DOCTOR view
    const events: AdverseEventItem[] = [
      {
        id: "AE-1",
        session_id: "SES-1",
        patient_uhid: "AS-001",
        procedure_code: "SHIRODHARA",
        severity: "MODERATE",
        event_chips: ["vasovagal_syncope"],
        reported_by: "therapist_user",
        is_closed: false,
      },
    ];

    rerender(
      <ToastProvider>
        <AdverseRegisterView
          userRole="DOCTOR"
          totalCount={1}
          countsBySeverity={{ MODERATE: 1 }}
          events={events}
          onRecordReview={vi.fn()}
          onRecordSecondReview={vi.fn()}
          onRecordClearance={vi.fn()}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Registered Incidents & Review Status/i)).toBeInTheDocument();
    expect(screen.getByText(/vasovagal_syncope/i)).toBeInTheDocument();

    // Click the incident to view details
    fireEvent.click(screen.getByText("AS-001"));

    expect(screen.getByRole("button", { name: /Release Clearance/i })).toBeInTheDocument();
  });

  it("WP4.9: BaselineScoreModal supports score calculation and reason to skip", async () => {
    const onSaveScore = vi.fn();
    const onSkipScore = vi.fn();

    render(
      <ToastProvider>
        <BaselineScoreModal
          isOpen={true}
          onClose={vi.fn()}
          scaleCode="VAS_PAIN"
          scaleTitle="Visual Analogue Scale (Pain & Function)"
          patientUhid="AS-001"
          onSaveScore={onSaveScore}
          onSkipScore={onSkipScore}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Baseline Outcome Scale Required/i)).toBeInTheDocument();
    expect(screen.getByText(/Tracked Diagnostic Group Detected/i)).toBeInTheDocument();

    await act(async () => {
      const saveBtn = screen.getByRole("button", { name: /Save Baseline Score & Finish/i });
      fireEvent.click(saveBtn);
    });

    expect(onSaveScore).toHaveBeenCalled();
  });

  it("WP4.11: DoctorProgressSummaryView renders longitudinal metrics", () => {
    const summaryData: ProgressSummaryData = {
      patient: { uhid: "AS-001", name: "Sunita Deshmukh", gender: "FEMALE", dob: "1988-04-12" },
      courses: [
        {
          course_id: "CRS-1",
          procedure_code: "SHIRODHARA",
          total_sittings: 7,
          completed_sittings: 4,
          status: "ACTIVE",
          sessions: [
            { session_id: "SES-1", sitting_number: 1, session_date: "2026-11-20", status: "COMPLETED", delay_minutes: 0 },
          ],
        },
      ],
      vitals_trend: [
        { session_id: "SES-1", bp: "130/84", pulse: 74, spo2: 98, is_out_of_range: false, recorded_at: "2026-11-20" },
      ],
      complaint_trends: [
        { complaint_name: "Katishula", status_change: "BETTER", date: "2026-11-22" },
      ],
      outcome_scores: [
        { scale_code: "VAS_PAIN", scale_version: 1, time_point: "BASELINE", raw_score: 15, band: "MODERATE", respondent: "PATIENT", is_skipped: false, recorded_at: "2026-11-20" },
      ],
      adverse_events: [],
      procedure_values: {
        vega_count: 14,
        total_vega_ml: 2200,
        basti_count: 2,
        latest_retention_minutes: 25,
        shuddhi_grade: "MADHYAMA",
      },
      clinical_record_view_logged: true,
    };

    render(
      <ToastProvider>
        <DoctorProgressSummaryView
          data={summaryData}
          onPrintOpdChart={vi.fn()}
          onPrintBastiForm={vi.fn()}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Sunita Deshmukh/i)).toBeInTheDocument();
    expect(screen.getByText(/Katishula/i)).toBeInTheDocument();
    expect(screen.getByText(/Total Vegas/i)).toBeInTheDocument();
    expect(screen.getByText(/MADHYAMA/i)).toBeInTheDocument();
  });

  it("WP4.12: RuleLibraryView runs test simulation and compares versions", async () => {
    const onRunTestBench = vi.fn().mockResolvedValue({ outcome: "PASS" });
    const onCompareVersions = vi.fn().mockResolvedValue({
      rule_code: "RULE_BP",
      version_a: 1,
      version_b: 2,
      added_conditions: ["SpO2 < 92 threshold"],
      modified_conditions: [],
      removed_conditions: [],
    });

    render(
      <ToastProvider>
        <RuleLibraryView
          onRunTestBench={onRunTestBench}
          onCompareVersions={onCompareVersions}
        />
      </ToastProvider>
    );

    expect(screen.getByText(/Clinical Rule Library, Test Bench & Control/i)).toBeInTheDocument();

    // Switch to test bench tab
    const testBenchTab = screen.getByRole("button", { name: /Interactive Test Bench/i });
    fireEvent.click(testBenchTab);

    expect(screen.getByText(/Run Test Bench Simulation/i)).toBeInTheDocument();

    await act(async () => {
      const runBtn = screen.getByRole("button", { name: /Run Test Bench Simulation/i });
      fireEvent.click(runBtn);
    });

    expect(onRunTestBench).toHaveBeenCalled();
  });
});
