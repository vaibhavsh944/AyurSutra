import React from "react";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { TherapyScheduleScreen } from "../src/screens/TherapyScheduleScreen";
import { patientApi } from "../src/services/api";

const scheduleResponse = {
  uhids: ["AS-00000029"],
  availability_conflicts_count: 0,
  matching_dates: [
    { date: "2026-12-26", weekday: "SAT", label: "Sat, 26 Dec 2026" },
    { date: "2026-12-27", weekday: "SUN", label: "Sun, 27 Dec 2026" },
  ],
  availability: {
    patient_uhid: "AS-00000029",
    available_days: ["SAT", "SUN"],
    preferred_start_time: "11:00",
    preferred_end_time: "15:00",
    blocked_dates: ["2026-12-19", "2026-12-20"],
    notes: "Prefer morning transport",
  },
  courses: [
    {
      course_id: "CRS-1",
      patient_uhid: "AS-00000029",
      patient_name: "saishhhh",
      procedure_code: "KATI_BASTI",
      procedure_name: "Kati Basti (Lumbar Oil Pooling)",
      status: "SCHEDULED",
      booking_source: "DOCTOR_ORDERED",
      availability_sync_status: "SYNCED",
      latest_progress_note: "No stiffness reported after session 1.",
      next_step_summary: "Arrive 10 minutes early for Sitting #2.",
      total_sittings: 10,
      completed_sittings: 1,
      prep_instructions: "Light meal before therapy.",
      post_instructions: "Keep the lower back warm.",
      patient_acknowledged: true,
      sessions: [
        {
          id: "ses-1",
          session_id: "ses-1",
          sitting_number: 1,
          session_date: "2026-12-18",
          start_time: "11:00",
          end_time: "12:00",
          planned_duration_minutes: 40,
          planned_bath_minutes: 0,
          planned_cleaning_minutes: 10,
          room_name: "Kati Suite",
          therapist_name: "Dr. Meera",
          status: "COMPLETED",
          is_changed: false,
          patient_acknowledged: true,
          matches_patient_availability: true,
        },
        {
          id: "ses-2",
          session_id: "ses-2",
          sitting_number: 2,
          session_date: "2026-12-26",
          start_time: "11:00",
          end_time: "12:00",
          planned_duration_minutes: 40,
          planned_bath_minutes: 0,
          planned_cleaning_minutes: 10,
          room_name: "Kati Suite",
          therapist_name: "Dr. Meera",
          status: "SCHEDULED",
          is_changed: false,
          patient_acknowledged: false,
          matches_patient_availability: true,
        },
        {
          id: "ses-3",
          session_id: "ses-3",
          sitting_number: 3,
          session_date: "2026-12-27",
          start_time: "11:00",
          end_time: "12:00",
          planned_duration_minutes: 40,
          planned_bath_minutes: 0,
          planned_cleaning_minutes: 10,
          room_name: "Kati Suite",
          therapist_name: "Dr. Meera",
          status: "SCHEDULED",
          is_changed: false,
          patient_acknowledged: false,
          matches_patient_availability: true,
        },
      ],
    },
  ],
  reschedule_requests: [],
};

describe("TherapyScheduleScreen", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a clean availability summary, next step, and organized sittings", async () => {
    vi.spyOn(patientApi, "getPanchakarmaSchedule").mockResolvedValue(scheduleResponse as any);
    const acknowledgeSpy = vi.spyOn(patientApi, "acknowledgePanchakarmaSession").mockResolvedValue({} as any);

    render(
      <TherapyScheduleScreen
        currentLang="en"
        onBack={vi.fn()}
        onBookDirectSlot={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("My Therapy Schedule")).toBeInTheDocument();
    });

    expect(screen.getByText("My Active Availability")).toBeInTheDocument();
    expect(screen.getByText(/Next matching dates:/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Sat, 26 Dec 2026/).length).toBeGreaterThan(0);
    expect(screen.getByText("Kati Basti (Lumbar Oil Pooling)")).toBeInTheDocument();
    expect(screen.getByText("What to do next")).toBeInTheDocument();
    expect(screen.getByText("Upcoming Sittings (2)")).toBeInTheDocument();
    expect(screen.getByText("Past & Closed Sittings (1)")).toBeInTheDocument();
    expect(screen.getByText("Progress Graph")).toBeInTheDocument();
    expect(screen.getByText("Preparation & Post-Care Guidelines")).toBeInTheDocument();

    // The next sitting is expanded with attendance actions; past sitting has no actions
    const confirmButtons = screen.getAllByRole("button", { name: "Confirm Attendance" });
    expect(confirmButtons).toHaveLength(2);
    fireEvent.click(confirmButtons[0]);
    await waitFor(() => {
      expect(acknowledgeSpy).toHaveBeenCalledWith("ses-2");
    });
  });
});
