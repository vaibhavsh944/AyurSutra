import React from "react";
import { ShieldAlert } from "lucide-react";
import { AdminHomeScreen } from "./AdminHomeScreen";
import { DoctorHomeScreen } from "./DoctorHomeScreen";
import { SupervisorHomeScreen } from "./SupervisorHomeScreen";
import { TherapistHomeScreen } from "./TherapistHomeScreen";
import { ReceptionHomeScreen } from "./ReceptionHomeScreen";
import { DieticianHomeScreen } from "./DieticianHomeScreen";
import { NurseHomeScreen } from "./NurseHomeScreen";

export const FIVE_ROLES = [
  "ADMIN",
  "RECEPTION",
  "DOCTOR",
  "SUPERVISOR",
  "THERAPIST",
  "DIETICIAN",
  "NURSE",
] as const;

export const ALL_ROLES = FIVE_ROLES;

export type SupportedRole = (typeof FIVE_ROLES)[number];

interface RoleHomeScreenRouterProps {
  currentRole: string;
  userId?: string;
  userName?: string;
  searchQuery?: string;
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const RoleHomeScreenRouter: React.FC<RoleHomeScreenRouterProps> = ({
  currentRole,
  userId = "",
  userName = "Staff Member",
  searchQuery,
  apiBase = "/api/v1",
  deviceHeaders = {},
}) => {
  // Render authorized role screen
  switch (currentRole) {
    case "ADMIN":
      return <AdminHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} />;
    case "DOCTOR":
      return <DoctorHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} searchQuery={searchQuery} userId={userId} userName={userName} />;
    case "SUPERVISOR":
      return <SupervisorHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} />;
    case "THERAPIST":
      return <TherapistHomeScreen userName={userName} userId={userId} apiBase={apiBase} deviceHeaders={deviceHeaders} />;
    case "RECEPTION":
      return <ReceptionHomeScreen apiBase={apiBase} deviceHeaders={deviceHeaders} searchQuery={searchQuery} />;
    case "DIETICIAN":
      return <DieticianHomeScreen userName={userName} userId={userId} apiBase={apiBase} deviceHeaders={deviceHeaders} />;
    case "NURSE":
      return <NurseHomeScreen userName={userName} userId={userId} apiBase={apiBase} deviceHeaders={deviceHeaders} />;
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
