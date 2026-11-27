import React from "react";
import { AlertCircle, UserCheck } from "lucide-react";

export interface DemoUser {
  userId: string;
  name: string;
  role: string;
  roleId: string;
  pin: string;
  description: string;
}

export const DEMO_USERS: DemoUser[] = [
  {
    userId: "admin",
    name: "System Administrator",
    role: "Admin",
    roleId: "ADMIN",
    pin: "Admin@123",
    description: "System Administrator - Full system configuration & management",
  },
  {
    userId: "doc_faculty",
    name: "Dr. Anita Desai (Faculty)",
    role: "Senior Doctor",
    roleId: "DOCTOR",
    pin: "123456",
    description: "Faculty OPD Doctor - Full clinical sign-off authority",
  },
  {
    userId: "doc_pg",
    name: "Dr. Rohan Patil (PG Scholar)",
    role: "PG Scholar",
    roleId: "DOCTOR",
    pin: "123456",
    description: "Postgraduate Scholar - Clinical entry requiring faculty sign-off",
  },
  {
    userId: "sup_floor",
    name: "Kavita Rao (Supervisor)",
    role: "Unit Supervisor",
    roleId: "SUPERVISOR",
    pin: "123456",
    description: "Panchakarma Supervisor - 15-min scheduling & conflict review",
  },
  {
    userId: "therapist_1",
    name: "Meena Sharma (Therapist)",
    role: "Therapist",
    roleId: "THERAPIST",
    pin: "123456",
    description: "Panchakarma Senior Therapist - Touch tablet terminal",
  },
  {
    userId: "rec_front",
    name: "Sunil Nayak (Reception)",
    role: "Reception Desk",
    roleId: "RECEPTION",
    pin: "123456",
    description: "Front Desk Reception - Patient check-in and queuing",
  },
];

interface DemoBannerProps {
  onQuickLogin: (user: DemoUser) => void;
  currentUserId?: string;
  isDemoMode?: boolean;
}

export const DemoBanner: React.FC<DemoBannerProps> = ({
  onQuickLogin,
  currentUserId,
  isDemoMode = true,
}) => {
  if (!isDemoMode) return null;

  return (
    <div className="bg-amber-400 text-slate-950 px-4 py-2 text-xs font-semibold border-b-2 border-amber-500 shadow-xs flex flex-wrap items-center justify-between gap-2 z-50">
      <div className="flex items-center gap-2">
        <span className="p-1 bg-amber-500 rounded text-slate-950 font-black">
          <AlertCircle className="w-4 h-4" />
        </span>
        <span className="font-bold tracking-tight text-sm">
          DEMO MODE — Sample Data — Reset from admin console
        </span>
      </div>

      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-[11px] font-bold text-slate-800 uppercase tracking-wider mr-1 flex items-center gap-1">
          <UserCheck className="w-3.5 h-3.5" /> Quick Demo Logins:
        </span>
        {DEMO_USERS.map((u) => {
          const isActive = currentUserId === u.userId;
          return (
            <button
              key={u.userId}
              type="button"
              onClick={() => onQuickLogin(u)}
              title={u.description}
              className={`px-2.5 py-1 rounded-md text-xs font-bold transition-all border cursor-pointer ${
                isActive
                  ? "bg-slate-950 text-amber-300 border-slate-950 ring-2 ring-slate-900 shadow-sm"
                  : "bg-amber-100 hover:bg-white text-slate-900 border-amber-300 shadow-xs"
              }`}
            >
              {isActive ? `✓ ${u.role}` : u.role}
            </button>
          );
        })}
      </div>
    </div>
  );
};
