import React from "react";
import { ShieldAlert } from "lucide-react";
import { AdminHomeScreen } from "./AdminHomeScreen";
import { DoctorHomeScreen } from "./DoctorHomeScreen";
import { SupervisorHomeScreen } from "./SupervisorHomeScreen";
import { TherapistHomeScreen } from "./TherapistHomeScreen";
import { ReceptionHomeScreen } from "./ReceptionHomeScreen";

export const FIVE_ROLES = [
  "ADMIN",
  "RECEPTION",
  "DOCTOR",
  "SUPERVISOR",
  "THERAPIST",
] as const;

export const ALL_ROLES = FIVE_ROLES;

export type SupportedRole = (typeof FIVE_ROLES)[number];

interface RoleHomeScreenRouterProps {
  currentRole: string;
  userName?: string;
  searchQuery?: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const RoleHomeScreenRouter: React.FC<RoleHomeScreenRouterProps> = ({
  currentRole,
  userName = "Staff Member",
  searchQuery,
  apiBase,
  deviceHeaders,
}) => {
  // Render authorized role screen
  switch (currentRole) {
    case "ADMIN":
      return <AdminHomeScreen />;
    case "DOCTOR":
      return <DoctorHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} searchQuery={searchQuery} />;
    case "SUPERVISOR":
      return <SupervisorHomeScreen />;
    case "THERAPIST":
      return <TherapistHomeScreen userName={userName} />;
    case "RECEPTION":
      return <ReceptionHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} searchQuery={searchQuery} />;
    default:
      return (
        <div className="p-8 max-w-md mx-auto rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] shadow-lg space-y-4 text-center mt-12">
          <div className="w-12 h-12 mx-auto rounded-2xl bg-[var(--color-danger)]/15 text-[var(--color-danger)] flex items-center justify-center">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[var(--color-text)]">
              Access Restricted
            </h3>
            <p className="text-xs text-[var(--color-muted)] mt-1 leading-relaxed">
              You do not have permission to view this workstation. Please sign in with an authorized account or contact your administrator.
            </p>
          </div>
        </div>
      );
  }
};
