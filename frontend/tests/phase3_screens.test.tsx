import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SizeClassProvider } from "../src/ui/SizeClassContext";
import { ToastProvider } from "../src/ui/components/Toast";
import { DayPlannerTimelineScreen } from "../src/screens/DayPlannerTimelineScreen";
import { PatientsToInformScreen } from "../src/screens/PatientsToInformScreen";
import { TherapistRosterScreen } from "../src/screens/TherapistRosterScreen";

describe("Phase 3 Frontend Screens: Day Planner Timeline, Inform Queue, and Therapist Roster", () => {
  // Test 1: DayPlannerTimelineScreen
  it("renders DayPlannerTimelineScreen with rooms, segments, and side lists", async () => {
    render(
      <SizeClassProvider>
        <ToastProvider>
          <DayPlannerTimelineScreen />
        </ToastProvider>
      </SizeClassProvider>
    );

    // Header check
    expect(screen.getByText(/Supervisor Day Planner Timeline/i)).toBeInTheDocument();

    // Roster publish button
    const publishBtn = screen.getByRole("button", { name: /Publish Roster|Roster Locked/i });
    expect(publishBtn).toBeInTheDocument();

    // Check side lists
    expect(screen.getByText(/Needs Decision/i)).toBeInTheDocument();
    expect(screen.getByText(/Patients to Inform/i)).toBeInTheDocument();

    // Check emergency VIP button and open modal
    const vipBtn = screen.getByRole("button", { name: /Emergency \/ VIP Insert/i });
    expect(vipBtn).toBeInTheDocument();
    fireEvent.click(vipBtn);

    expect(screen.getByText(/VIP \/ Emergency Insertion/i)).toBeInTheDocument();

    // Enter patient UHID and preview options
    const uhidInput = screen.getByPlaceholderText(/e.g. AS-261123-0042/i);
    fireEvent.change(uhidInput, { target: { value: "AS-261123-0099" } });

    const previewBtn = screen.getByRole("button", { name: /Preview Ranked Options/i });
    fireEvent.click(previewBtn);

    // Verify cost-ranked cards rendered
    await waitFor(() => {
      expect(screen.getByText(/Candidate Solutions \(Cheapest First/i)).toBeInTheDocument();
      expect(screen.getByText(/Option #1/i)).toBeInTheDocument();
    });
  });

  // Test 2: PatientsToInformScreen
  it("renders PatientsToInformScreen with unmasked phone for Reception and red alert for >60m", async () => {
    render(
      <SizeClassProvider>
        <ToastProvider>
          <PatientsToInformScreen userRole="RECEPTION" />
        </ToastProvider>
      </SizeClassProvider>
    );

    // Check title
    expect(screen.getByText(/Patients to Inform Queue/i)).toBeInTheDocument();

    // Verify unmasked phone number (+919845012345) for reception role
    await waitFor(() => {
      expect(screen.getByText("+919845012345")).toBeInTheDocument();
      expect(screen.getByText(/CRITICAL DELAY ALERT/i)).toBeInTheDocument();
    });

    // Verify action buttons
    const informedBtn = screen.getAllByRole("button", { name: /Informed/i })[0];
    expect(informedBtn).toBeInTheDocument();
    fireEvent.click(informedBtn);
  });

  // Test 3: PatientsToInformScreen masks phone for non-reception roles
  it("masks phone numbers when viewed by non-reception roles", async () => {
    render(
      <SizeClassProvider>
        <ToastProvider>
          <PatientsToInformScreen userRole="SUPERVISOR" />
        </ToastProvider>
      </SizeClassProvider>
    );

    // Verify masked phone number
    await waitFor(() => {
      expect(screen.getByText("+91 98**** 2345")).toBeInTheDocument();
      expect(screen.queryByText("+919845012345")).not.toBeInTheDocument();
    });
  });

  // Test 4: TherapistRosterScreen
  it("renders TherapistRosterScreen with CHANGED badge post-publish", async () => {
    render(
      <SizeClassProvider>
        <ToastProvider>
          <TherapistRosterScreen />
        </ToastProvider>
      </SizeClassProvider>
    );

    // Check title
    expect(screen.getByText(/Therapist Duty Roster/i)).toBeInTheDocument();

    // Check locked banner
    expect(screen.getByText(/Roster Snapshot Published/i)).toBeInTheDocument();

    // Check CHANGED badge
    await waitFor(() => {
      expect(screen.getByText(/CHANGED POST-ROSTER/i)).toBeInTheDocument();
      expect(screen.getByText(/Rescheduled \+60m to accommodate VIP Emergency/i)).toBeInTheDocument();
    });
  });
});
