import { render, screen, act, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "../src/App";

describe("Doctor-Ready AyurSutra Root App Component", () => {
  let isAuthenticated = false;

  beforeEach(() => {
    isAuthenticated = false;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/auth/me")) {
          if (isAuthenticated) {
            return Promise.resolve({
              ok: true,
              status: 200,
              json: async () => ({
                user: {
                  user_id: "doctor_01",
                  name: "Dr. Anita Desai",
                  role_id: "DOCTOR",
                  language: "en",
                  job_title: "Senior Doctor · BAMS, MD",
                },
                device: { device_id: "DEV-DESK-01", name: "OPD 1 Desk", type: "DESKTOP", location: "OPD Room 1" },
                session: { session_id: "SES-TEST-01", idle_timeout_seconds: 900, started: new Date().toISOString() },
              }),
            });
          }
          return Promise.resolve({
            ok: false,
            status: 401,
            json: async () => ({ detail: "Not authenticated" }),
          });
        }
        if (url.includes("/auth/login")) {
          isAuthenticated = true;
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              user: {
                user_id: "doctor_01",
                name: "Dr. Anita Desai",
                role_id: "DOCTOR",
                language: "en",
                job_title: "Senior Doctor · BAMS, MD",
              },
              device: { device_id: "DEV-DESK-01", name: "OPD 1 Desk", type: "DESKTOP", location: "OPD Room 1" },
              session: { session_id: "SES-TEST-01", idle_timeout_seconds: 900, started: new Date().toISOString() },
            }),
          });
        }
        if (url.includes("/auth/logout")) {
          isAuthenticated = false;
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ message: "Logged out" }) });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: "healthy", service: "ayursutra-backend" }),
        });
      })
    );
  });

  it("renders clean Sign-In screen when logged out with hospital branding", async () => {
    await act(async () => {
      render(<App />);
    });
    expect(screen.getByText("AyurSutra")).toBeInTheDocument();
    expect(screen.getByText("Clinical Management System")).toBeInTheDocument();

    // Fields present
    expect(screen.getByLabelText(/Staff ID/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/PIN or password/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Language/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign in/i })).toBeInTheDocument();
  });

  it("switches language on Sign-In screen cleanly", async () => {
    await act(async () => {
      render(<App />);
    });

    const langSelect = screen.getByLabelText(/Language/i);
    await act(async () => {
      fireEvent.change(langSelect, { target: { value: "kn" } });
    });

    expect(screen.getByText(/ಕನ್ನಡ/i)).toBeInTheDocument();
  });

  it("authenticates staff member and renders doctor consultation desk", async () => {
    await act(async () => {
      render(<App />);
    });

    const staffIdInput = screen.getByLabelText(/Staff ID/i);
    const pinInput = screen.getByLabelText(/PIN or password/i);
    const submitBtn = screen.getByRole("button", { name: /Sign in/i });

    await act(async () => {
      fireEvent.change(staffIdInput, { target: { value: "doctor_01" } });
      fireEvent.change(pinInput, { target: { value: "Doctor@123" } });
      fireEvent.click(submitBtn);
    });

    // TopBar displays Doctor's name and title
    expect(screen.getByText("Dr. Anita Desai")).toBeInTheDocument();
    expect(screen.getByText(/Senior Doctor/i)).toBeInTheDocument();

    // Doctor Consultation Desk is mounted
    expect(screen.getByText(/Doctor Consultation & Prescriptions/i)).toBeInTheDocument();
  });

  it("logs out staff member and returns to clean Sign-In screen", async () => {
    await act(async () => {
      render(<App />);
    });

    // Login first
    await act(async () => {
      fireEvent.change(screen.getByLabelText(/Staff ID/i), { target: { value: "doctor_01" } });
      fireEvent.change(screen.getByLabelText(/PIN or password/i), { target: { value: "Doctor@123" } });
      fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));
    });

    // Open user menu
    const menuBtn = screen.getByRole("button", { name: /Dr\. Anita Desai/i });
    await act(async () => {
      fireEvent.click(menuBtn);
    });

    // Click Sign out
    const signOutBtn = screen.getByText(/Sign out/i);
    await act(async () => {
      fireEvent.click(signOutBtn);
    });

    // Back to Sign-In
    expect(screen.getByText("Clinical Management System")).toBeInTheDocument();
    expect(screen.getByLabelText(/Staff ID/i)).toBeInTheDocument();
  });
});
