import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SizeClassProvider, useSizeClass } from "../src/ui/SizeClassContext";
import { ToastProvider } from "../src/ui/components/Toast";
import { RequiredFieldMessage } from "../src/ui/components/RequiredFieldMessage";
import { ConfirmationDialog } from "../src/ui/components/ConfirmationDialog";
import { AdvisoryBadge } from "../src/ui/components/AdvisoryBadge";
import { LiveTable } from "../src/ui/components/LiveTable";
import { RoleHomeScreenRouter, ALL_ROLES } from "../src/screens/RoleHomeScreenRouter";

describe("Work Package 0.9: Interface Foundation & Role Home Screens (P0-UI-1 to P0-UI-5)", () => {
  // --- 1. Three Size Classes (P0-UI-1) ---
  it("enforces three size classes: desk, tablet, and therapist with >=64px buttons", () => {
    function DummyButtons() {
      const { sizeClass, setSizeClass, getButtonClass } = useSizeClass();
      return (
        <div>
          <span data-testid="current-size">{sizeClass}</span>
          <button data-testid="btn-desk" onClick={() => setSizeClass("desk")}>
            Set Desk
          </button>
          <button data-testid="btn-tablet" onClick={() => setSizeClass("tablet")}>
            Set Tablet
          </button>
          <button data-testid="btn-therapist" onClick={() => setSizeClass("therapist")}>
            Set Therapist
          </button>
          <button data-testid="action-btn" className={getButtonClass("primary")}>
            Tap Action
          </button>
        </div>
      );
    }

    render(
      <SizeClassProvider>
        <DummyButtons />
      </SizeClassProvider>
    );

    const actionBtn = screen.getByTestId("action-btn");

    // Default is desk (standard)
    expect(screen.getByTestId("current-size").textContent).toBe("desk");
    expect(actionBtn.className).toContain("min-h-[38px]");

    // Switch to tablet (large)
    fireEvent.click(screen.getByTestId("btn-tablet"));
    expect(screen.getByTestId("current-size").textContent).toBe("tablet");
    expect(actionBtn.className).toContain("min-h-[48px]");

    // Switch to therapist (extra large: min 64px touch targets, high contrast)
    fireEvent.click(screen.getByTestId("btn-therapist"));
    expect(screen.getByTestId("current-size").textContent).toBe("therapist");
    expect(actionBtn.className).toContain("min-h-[64px]");
    expect(actionBtn.className).toContain("min-w-[64px]");
  });

  // --- 2. Shared Component: Required-Field Message (P0-UI-2 & P0-UI-5) ---
  it("renders red required-field message with symbol (never color alone)", () => {
    render(<RequiredFieldMessage message="Mandatory consultation chief complaint" />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(
      screen.getByText("Mandatory consultation chief complaint")
    ).toBeInTheDocument();
    expect(screen.getByRole("alert").className).toContain("text-rose-600");
  });

  // --- 3. Shared Component: Confirmation Dialog with Reason Chip List (P0-UI-2) ---
  it("requires selecting a reason chip before enabling confirmation", () => {
    const onConfirmMock = vi.fn();
    const onCancelMock = vi.fn();

    render(
      <SizeClassProvider>
        <ConfirmationDialog
          isOpen={true}
          title="Void Treatment Record"
          message="Reason required before voiding."
          reasons={[
            { code: "DATA_ENTRY_ERROR", label: "Data Entry Error" },
            { code: "PATIENT_REQUEST", label: "Patient Request" },
          ]}
          onConfirm={onConfirmMock}
          onCancel={onCancelMock}
        />
      </SizeClassProvider>
    );

    expect(screen.getByText("Void Treatment Record")).toBeInTheDocument();
    const confirmBtn = screen.getByRole("button", { name: /Confirm Action/i });
    expect(confirmBtn).toBeDisabled();

    // Select reason chip
    const chip = screen.getByRole("button", { name: /Data Entry Error/i });
    fireEvent.click(chip);

    // Confirm button now enabled
    expect(confirmBtn).not.toBeDisabled();
    fireEvent.click(confirmBtn);

    expect(onConfirmMock).toHaveBeenCalledWith("DATA_ENTRY_ERROR", undefined);
  });

  // --- 4. Shared Component: AdvisoryBadge (P0-AI-7) ---
  it("renders advisory badge with icon and label beside color", () => {
    render(<AdvisoryBadge modelName="DoshaNet" version="0.1.0" />);
    expect(screen.getByRole("note")).toBeInTheDocument();
    expect(screen.getByText("Advisory")).toBeInTheDocument();
    expect(screen.getByText("(DoshaNet)")).toBeInTheDocument();
  });

  // --- 5. Shared Component: LiveTable (P0-UI-2) ---
  it("renders live table with row updates and search filter", () => {
    const data = [
      { id: "1", room: "Room 101", status: "Occupied" },
      { id: "2", room: "Room 102", status: "Available" },
    ];

    render(
      <LiveTable
        title="Live Rooms"
        columns={[
          { key: "room", header: "Room" },
          { key: "status", header: "Status" },
        ]}
        data={data}
        keyField="id"
      />
    );

    expect(screen.getByText("Room 101")).toBeInTheDocument();
    expect(screen.getByText("Room 102")).toBeInTheDocument();
    expect(screen.getByText("2 live rows")).toBeInTheDocument();

    // Test filter
    const searchInput = screen.getByPlaceholderText("Search rows...");
    fireEvent.change(searchInput, { target: { value: "101" } });
    expect(screen.getByText("Room 101")).toBeInTheDocument();
    expect(screen.queryByText("Room 102")).not.toBeInTheDocument();
  });

  // --- 6. Role Home Screen Routing (Doctor-Ready 5 Roles) ---
  const roleTitles: Record<string, RegExp> = {
    ADMIN: /Hospital Administration/i,
    RECEPTION: /Reception Desk/i,
    DOCTOR: /Doctor Consultation/i,
    SUPERVISOR: /Panchakarma Scheduling/i,
    THERAPIST: /Treatment Room Terminal/i,
  };

  it.each([...ALL_ROLES])(
    "lands role %s strictly on its own home screen",
    (role: string) => {
      render(
        <SizeClassProvider initialRole={role}>
          <ToastProvider>
            <RoleHomeScreenRouter currentRole={role} userName={`Test ${role}`} />
          </ToastProvider>
        </SizeClassProvider>
      );

      // Verify header matches specific role
      expect(screen.getByText(roleTitles[role])).toBeInTheDocument();
    }
  );

  // --- 7. Cross-Role Isolation: Unauthorized Role Block ---
  it("prohibits unauthorized roles (e.g. ACCOUNTANT) from accessing hospital screens", () => {
    render(
      <SizeClassProvider initialRole="ACCOUNTANT">
        <ToastProvider>
          <RoleHomeScreenRouter currentRole="ACCOUNTANT" userName="Unauthorized User" />
        </ToastProvider>
      </SizeClassProvider>
    );

    // Must block with Access Restricted
    expect(screen.getByText(/Access Restricted/i)).toBeInTheDocument();
    expect(
      screen.getByText(/You do not have permission to view this workstation/i)
    ).toBeInTheDocument();
    expect(screen.queryByText(/Doctor Consultation/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/System Administration/i)).not.toBeInTheDocument();
  });
});
