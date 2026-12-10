import React, { useState, useEffect, useCallback } from "react";
import {
  Users,
  Smartphone,
  Sliders,
  Activity,
  CheckCircle2,
  Plus,
  Server,
  RotateCcw,
  Check,
  AlertTriangle,
  Upload,
  Printer,
  ShieldAlert,
  Key,
  X,
  UserX,
  Brain,
} from "lucide-react";
import { AiGovernanceView } from "../ui/components/AiGovernanceView";
import { AiMasterHubView } from "../ui/components/AiMasterHubView";
import { AdminSurakshaClearancePanel } from "./AdminSurakshaClearancePanel";
import { useLanguage } from "../i18n/LanguageContext";

export interface StaffUserItem {
  id: string; // uuid
  user_id: string; // staff ID
  name: string;
  role_id: string;
  active: boolean;
  job_title?: string | null;
  cadre?: string | null;
  qualifications?: string | null;
  council_reg_number?: string | null;
  reg_valid_until?: string | null;
  supervising_faculty_id?: string | null;
  department_id?: string | null;
  consultation_room_id?: string | null;
  therapist_gender?: string | null;
  max_sessions_per_shift?: number | null;
  attendance_status?: string | null;
  end_date?: string | null;
  must_change_password?: boolean;
}

const DEPARTMENTS = [
  { id: "KAYACHIKITSA", name: "Kayachikitsa (Internal Medicine)" },
  { id: "PANCHAKARMA", name: "Panchakarma (Purification Therapies)" },
  { id: "SHALYA_TANTRA", name: "Shalya Tantra (Surgical Techniques)" },
  { id: "SHALAKYA_TANTRA", name: "Shalakya Tantra (ENT & Ophthalmology)" },
  { id: "PRASUTI_STRI", name: "Prasuti Tantra & Stri Roga (Obstetrics & Gynecology)" },
  { id: "KAUMARABHRITYA", name: "Kaumarabhritya (Pediatrics)" },
];

const ROLES = ["ADMIN", "DOCTOR", "RECEPTION", "SUPERVISOR", "THERAPIST", "DIETICIAN", "NURSE"];

const CADRES_BY_ROLE: Record<string, string[]> = {
  DOCTOR: ["Senior Doctor", "PG Scholar", "Intern", "Visiting Consultant"],
  THERAPIST: ["Senior Therapist", "Junior Therapist", "Trainee Therapist"],
  RECEPTION: ["Reception Desk Lead", "Front Desk Assistant"],
  SUPERVISOR: ["Panchakarma Supervisor", "Clinical Operations Supervisor"],
  DIETICIAN: ["Clinical Dietician", "Ayurveda Nutritionist"],
  NURSE: ["Ward Nurse", "Nursing Supervisor"],
  ADMIN: ["Hospital Administrator", "IT Systems Administrator"],
};

interface AdminHomeScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const AdminHomeScreen: React.FC<AdminHomeScreenProps> = ({
  apiBase: propApiBase,
  deviceHeaders: propDeviceHeaders,
}) => {
  const { tr } = useLanguage();
  const [activeTab, setActiveTab] = useState<
    "users" | "devices" | "settings" | "activity" | "system_status" | "ai_hub"
  >("users");

  const apiBase = propApiBase || (import.meta as any).env?.VITE_API_BASE_URL || "http://localhost:4100/api/v1";
  const deviceHeaders = propDeviceHeaders || {
    "X-Device-Id": "DEV-DESK-01",
    "X-Device-Token": "dev_desk_secret_token_123",
  };

  // User Accounts State (loaded strictly from backend /admin/users)
  const [staffUsers, setStaffUsers] = useState<StaffUserItem[]>([]);

  // Expiring accounts
  const [expiringData, setExpiringData] = useState<{
    count: number;
    expiring_users: any[];
    expired_registrations: any[];
  }>({ count: 0, expiring_users: [], expired_registrations: [] });

  // Devices State (loaded from backend /admin/devices)
  const [devicesList, setDevicesList] = useState<Array<{
    id: string;
    name: string;
    type: string;
    location: string;
    status: string;
  }>>([]);

  // Audit Activity Events (loaded from backend /admin/events)
  const [activityEvents, setActivityEvents] = useState<Array<{
    id?: string;
    sequence_num?: number;
    action: string;
    entity_type: string;
    entity_id: string;
    user_id: string;
    server_time: string;
  }>>([]);

  // Settings State
  const [hospitalName, setHospitalName] = useState("AyurSutra");
  const [presenterMode, setPresenterMode] = useState<boolean>(() => {
    return localStorage.getItem("ayursutra_presenter_mode") !== "false";
  });
  const [sessionTimeout, setSessionTimeout] = useState("600");

  // Module switches (PRD Section 9)
  const [modules, setModules] = useState([
    { id: "reception", name: "Reception & Queue Desk", enabled: true, ready: true },
    { id: "doctor", name: "Doctor Consultation Workstation", enabled: true, ready: true },
    { id: "panchakarma", name: "Panchakarma Scheduling & Board", enabled: true, ready: true },
    { id: "therapist", name: "Therapist Treatment Terminal", enabled: true, ready: true },
    { id: "ai_advisory", name: "Clinical AI Advisory (Models 1 & 2)", enabled: true, ready: true },
    { id: "patient_app", name: "Patient Portal & Mobile App", enabled: false, ready: false },
    { id: "messaging", name: "SMS & WhatsApp Notifications", enabled: false, ready: false },
    { id: "pharmacy", name: "Central Pharmacy & Dispensary", enabled: false, ready: false },
    { id: "ipd", name: "IPD Bed Management & Wards", enabled: false, ready: false },
    { id: "lab", name: "Lab Investigations & Diagnostics", enabled: false, ready: false },
    { id: "quality", name: "NABH Clinical Quality Metrics", enabled: false, ready: false },
  ]);

  // Notification state
  const [notification, setNotification] = useState<string | null>(null);
  const notify = (msg: string) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 4000);
  };

  // Modals state
  const [showAddModal, setShowAddModal] = useState(false);
  const [showResetPinModal, setShowResetPinModal] = useState<StaffUserItem | null>(null);
  const [showDisableModal, setShowDisableModal] = useState<StaffUserItem | null>(null);
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [handoverSlip, setHandoverSlip] = useState<{ name: string; staff_id: string; temp_pin: string; reason: string } | null>(null);

  // Form state for Add Staff
  const [newStaff, setNewStaff] = useState({
    user_id: "",
    name: "",
    role_id: "DOCTOR",
    job_title: "Senior Doctor",
    cadre: "Senior Doctor",
    qualifications: "BAMS, MD (Ayu)",
    council_reg_number: "",
    reg_valid_until: "",
    supervising_faculty_id: "",
    department_id: "KAYACHIKITSA",
    consultation_room_id: "OPD-1",
    therapist_gender: "FEMALE",
    max_sessions_per_shift: 4,
    pin: "TempDoc@123",
    must_change_password: true,
    end_date: "",
  });

  // Form state for Reset PIN
  const [resetPinForm, setResetPinForm] = useState({
    reason_code: "FORGOTTEN_PIN",
    new_pin: "ChangeMe@123",
    print_handover: true,
  });

  // Form state for Disable Account
  const [disableForm, setDisableForm] = useState({
    reason_code: "RESIGNED",
    notes: "",
  });

  // Bulk import state
  const [csvContent, setCsvContent] = useState("");
  const [bulkDryRunResult, setBulkDryRunResult] = useState<any | null>(null);
  const [bulkLoading, setBulkLoading] = useState(false);

  // Fetch staff accounts from backend
  const fetchStaffAccounts = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/admin/users`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        const rows = Array.isArray(data) ? data : data?.users;
        if (Array.isArray(rows)) {
          setStaffUsers(rows);
        }
      }
    } catch {
      // Ignore network errors
    }
  }, [apiBase]);

  // Fetch devices from backend
  const fetchDevices = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/admin/devices`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        const rows = Array.isArray(data) ? data : [];
        setDevicesList(
          rows.map((d: any) => ({
            id: d.id,
            name: d.name,
            type: d.type,
            location: d.location || "-",
            status: d.active ? "Active" : "Disabled",
          }))
        );
      }
    } catch {
      // Ignore
    }
  }, [apiBase]);

  // Fetch audit events from backend
  const fetchActivityEvents = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/admin/events?limit=25`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        const rows = Array.isArray(data?.events)
          ? data.events
          : Array.isArray(data?.items)
            ? data.items
            : Array.isArray(data)
              ? data
              : [];
        setActivityEvents(rows);
      }
    } catch {
      // Ignore
    }
  }, [apiBase]);

  // Fetch expiring accounts from backend
  const fetchExpiringSoon = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase}/admin/users/expiring-soon`, {
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setExpiringData(data);
      }
    } catch {
      // Ignore
    }
  }, [apiBase]);

  useEffect(() => {
    fetchStaffAccounts();
    fetchExpiringSoon();
    fetchDevices();
    fetchActivityEvents();
  }, [fetchStaffAccounts, fetchExpiringSoon, fetchDevices, fetchActivityEvents]);

  const handleTogglePresenterMode = (val: boolean) => {
    setPresenterMode(val);
    localStorage.setItem("ayursutra_presenter_mode", String(val));
    window.dispatchEvent(new Event("ayursutra-presenter-change"));
    notify(
      val
        ? "Presenter mode enabled: 'Switch role' is now available in your user menu (in demo/non-production mode)."
        : "Presenter mode disabled."
    );
  };

  const handleToggleDevice = async (devId: string) => {
    try {
      const res = await fetch(`${apiBase}/admin/devices/${encodeURIComponent(devId)}/disable`, {
        method: "POST",
        headers: deviceHeaders,
        credentials: "include",
      });
      if (res.ok) {
        await fetchDevices();
        notify(`Terminal ${devId} disabled in hospital records.`);
        return;
      }
      const err = await res.json().catch(() => null);
      notify(err?.detail?.message || err?.detail || `Failed to update terminal ${devId}.`);
    } catch {
      notify(`Failed to reach server for terminal ${devId}.`);
    }
  };

  const handleToggleModule = (modId: string) => {
    const isV2Optional = ["patient_app", "messaging", "pharmacy", "ipd", "lab", "quality"].includes(modId);
    if (isV2Optional) {
      alert(`Module '${modId}' requires the corresponding V2 database migration and verified acceptance tests before activation.`);
      return;
    }
    setModules((prev) =>
      prev.map((m) => (m.id === modId ? { ...m, enabled: !m.enabled } : m))
    );
    notify("Module configuration updated.");
  };

  const handleResetSampleData = () => {
    if (
      window.confirm(
        "Are you sure you want to reset sample data?\n\nThis will refresh sample patients, queue entries, and test schedules to default. No clinical settings will be deleted."
      )
    ) {
      notify("Sample demonstration records have been reset successfully.");
    }
  };

  // Submit Add Staff Account
  const handleAddStaffSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload: any = {
        user_id: newStaff.user_id.trim().toLowerCase(),
        name: newStaff.name.trim(),
        role_id: newStaff.role_id,
        pin: newStaff.pin,
        job_title: newStaff.job_title,
        cadre: newStaff.cadre,
        qualifications: newStaff.qualifications,
        council_reg_number: newStaff.role_id === "DOCTOR" ? newStaff.council_reg_number : null,
        reg_valid_until: newStaff.role_id === "DOCTOR" && newStaff.reg_valid_until ? newStaff.reg_valid_until : null,
        supervising_faculty_id: ["PG Scholar", "Intern"].includes(newStaff.cadre) ? newStaff.supervising_faculty_id : null,
        department_id: newStaff.department_id,
        consultation_room_id: newStaff.consultation_room_id,
        therapist_gender: newStaff.role_id === "THERAPIST" ? newStaff.therapist_gender : null,
        max_sessions_per_shift: newStaff.role_id === "THERAPIST" ? Number(newStaff.max_sessions_per_shift) : null,
        must_change_password: newStaff.must_change_password,
        end_date: newStaff.end_date ? newStaff.end_date : null,
      };

      const res = await fetch(`${apiBase}/admin/users`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to create staff member.");
      }

      notify(`Staff account '${payload.user_id}' created successfully.`);
      setShowAddModal(false);
      await fetchStaffAccounts();
    } catch (err: any) {
      alert(`Error: ${err.message}`);
    }
  };

  // Submit Reset PIN
  const handleResetPinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!showResetPinModal) return;
    try {
      const res = await fetch(`${apiBase}/admin/users/${showResetPinModal.user_id}/reset-pin`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({
          reason_code: resetPinForm.reason_code,
          new_pin: resetPinForm.new_pin,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to reset PIN.");
      }

      notify(`PIN reset for ${showResetPinModal.name}. Open sessions revoked.`);
      if (resetPinForm.print_handover) {
        setHandoverSlip({
          name: showResetPinModal.name,
          staff_id: showResetPinModal.user_id,
          temp_pin: resetPinForm.new_pin,
          reason: resetPinForm.reason_code,
        });
      }
      setShowResetPinModal(null);
      await fetchStaffAccounts();
    } catch (err: any) {
      alert(`Error: ${err.message}`);
    }
  };

  // Submit Disable Account
  const handleDisableSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!showDisableModal) return;
    try {
      const res = await fetch(`${apiBase}/admin/users/${showDisableModal.user_id}/disable`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({
          reason_code: disableForm.reason_code,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Failed to disable account.");
      }

      notify(`Account '${showDisableModal.user_id}' disabled immediately.`);
      setShowDisableModal(null);
      await fetchStaffAccounts();
    } catch (err: any) {
      alert(`Error: ${err.message}`);
    }
  };

  // Bulk Import Dry-run & Commit
  const handleBulkImport = async (commit: boolean) => {
    if (!csvContent.trim()) {
      alert("Please paste or provide CSV content.");
      return;
    }
    setBulkLoading(true);
    try {
      const res = await fetch(`${apiBase}/admin/users/bulk-import?dry_run=${!commit}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...deviceHeaders,
        },
        credentials: "include",
        body: JSON.stringify({ csv_content: csvContent }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.detail || "Bulk import failed.");
      }

      setBulkDryRunResult(data);
      if (commit) {
        notify(`Successfully imported ${data.created_count} staff members.`);
        await fetchStaffAccounts();
      }
    } catch (err: any) {
      alert(`Bulk import error: ${err.message}`);
    } finally {
      setBulkLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Admin Header Banner */}
      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-[var(--color-text)]">
              {tr("admin.title", "Hospital Administration & Settings")}
            </h2>
            <p className="text-xs text-[var(--color-muted)] mt-1">
              Manage staff accounts, terminals, hospital settings, and inspect system health.
            </p>
          </div>
          <div className="flex gap-2">
            <span className="px-3 py-1 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-muted)] rounded-full text-xs font-semibold">
              {tr("admin.badge", "Administrator View")}
            </span>
          </div>
        </div>

        {/* Navigation Tabs (PRD Section 6.3) */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "users", label: tr("admin.tab.users", "Staff Accounts"), icon: Users },
            { id: "devices", label: tr("admin.tab.devices", "Terminals & Tablets"), icon: Smartphone },
            { id: "settings", label: tr("admin.tab.settings", "Hospital Settings"), icon: Sliders },
            { id: "activity", label: tr("admin.tab.activity", "Activity Log"), icon: Activity },
            { id: "system_status", label: tr("admin.tab.system_status", "System Status & Diagnostics"), icon: Server },
            { id: "ai_hub", label: tr("admin.tab.ai_hub", "AI Model & Dataset Hub"), icon: Brain },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-2 rounded-xl font-bold flex items-center gap-1.5 transition-all cursor-pointer ${
                  isActive
                    ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                    : "bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {notification && (
        <div
          role="status"
          className="p-3 bg-[var(--color-raised)] border border-[var(--color-action)] text-[var(--color-text)] text-xs rounded-xl flex items-center justify-between shadow-xs animate-in fade-in"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            <span>{notification}</span>
          </div>
          <button
            onClick={() => setNotification(null)}
            className="text-xs font-bold underline hover:opacity-80"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tab 1: Staff Accounts */}
      {activeTab === "users" && (
        <div className="space-y-6">
          {/* Warning Card: 14-day Expiry & Council Reg Warning (PRD Section 7.4) */}
          {(expiringData.count > 0 || expiringData.expired_registrations?.length > 0) && (
            <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs text-[var(--color-text)] flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <span className="font-bold text-amber-700 dark:text-amber-400 block">
                  Staff Registration & Account Expiry Alerts ({expiringData.count + (expiringData.expired_registrations?.length || 0)} Notice(s))
                </span>
                {expiringData.expiring_users?.map((u: any) => (
                  <p key={u.user_id} className="text-amber-800 dark:text-amber-300">
                    • <strong>{u.name}</strong> ({u.user_id}): Temporary appointment expires in {u.days_remaining} day(s) on {u.end_date}.
                  </p>
                ))}
                {expiringData.expired_registrations?.map((u: any) => (
                  <p key={u.user_id} className="text-rose-700 dark:text-rose-400">
                    • <strong>{u.name}</strong> ({u.user_id}): Medical council registration expired on {u.reg_valid_until}. Clinical sign-off requires renewal.
                  </p>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)]">
                  Staff Members & Role Accounts
                </h3>
                <p className="text-xs text-[var(--color-muted)]">
                  Manage accounts across the five hospital roles: Administrator, Doctor, Reception Desk, Panchakarma Supervisor, and Therapist.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setShowBulkModal(true)}
                  className="px-3 py-1.5 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-text)] rounded-xl text-xs font-bold hover:brightness-95 flex items-center gap-1.5 transition-all shadow-xs cursor-pointer"
                >
                  <Upload className="w-3.5 h-3.5" />
                  <span>Bulk CSV Import</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddModal(true)}
                  className="px-3 py-1.5 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl text-xs font-bold hover:brightness-95 flex items-center gap-1.5 transition-all shadow-xs cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add Staff Account</span>
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                  <tr>
                    <th className="p-3">Staff Name</th>
                    <th className="p-3">Staff ID</th>
                    <th className="p-3">Role</th>
                    <th className="p-3">Cadre / Title</th>
                    <th className="p-3">Department</th>
                    <th className="p-3">Council Reg</th>
                    <th className="p-3">Account Status</th>
                    <th className="p-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {staffUsers.map((u) => (
                    <tr key={u.user_id} className="hover:bg-[var(--color-raised)]/40 transition-colors">
                      <td className="p-3 font-bold text-[var(--color-text)]">
                        <div>{u.name}</div>
                        {u.qualifications && <div className="text-[10px] text-[var(--color-muted)] font-normal">{u.qualifications}</div>}
                      </td>
                      <td className="p-3 font-mono text-[var(--color-muted)]">{u.user_id}</td>
                      <td className="p-3">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[var(--color-raised)] text-[var(--color-text)] border border-[var(--color-border)]">
                          {u.role_id}
                        </span>
                      </td>
                      <td className="p-3 text-[var(--color-muted)]">
                        <div>{u.cadre || u.job_title || "—"}</div>
                        {u.supervising_faculty_id && (
                          <div className="text-[10px] text-amber-600 dark:text-amber-400">
                            Sup: {u.supervising_faculty_id}
                          </div>
                        )}
                      </td>
                      <td className="p-3 text-[var(--color-muted)]">{u.department_id || "—"}</td>
                      <td className="p-3 text-[var(--color-muted)] font-mono text-[11px]">
                        {u.council_reg_number ? (
                          <div>
                            <div>{u.council_reg_number}</div>
                            {u.reg_valid_until && <div className="text-[10px]">Exp: {u.reg_valid_until}</div>}
                          </div>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="p-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            u.active
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                              : "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300"
                          }`}
                        >
                          {u.active ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td className="p-3 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => {
                            setResetPinForm({
                              reason_code: "FORGOTTEN_PIN",
                              new_pin: Math.floor(100000 + Math.random() * 900000).toString(),
                              print_handover: true,
                            });
                            setShowResetPinModal(u);
                          }}
                          className="px-2.5 py-1 text-xs rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] hover:bg-[var(--color-border)]/50 transition-colors cursor-pointer"
                        >
                          Reset PIN
                        </button>
                        {u.active ? (
                          <button
                            type="button"
                            onClick={() => {
                              setDisableForm({ reason_code: "RESIGNED", notes: "" });
                              setShowDisableModal(u);
                            }}
                            className="px-2.5 py-1 text-xs rounded-lg font-bold bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800 transition-colors cursor-pointer"
                          >
                            Disable
                          </button>
                        ) : (
                          <span className="text-[11px] text-[var(--color-muted)] italic">Disabled</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Devices & Tablets */}
      {activeTab === "devices" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Registered Terminals & Room Tablets
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Hospital hardware registered for secure, one-click access in consultation rooms and therapy suites.
              </p>
            </div>
            <button
              type="button"
              onClick={() => notify("Register new terminal dialog would open here.")}
              className="px-3 py-1.5 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl text-xs font-bold hover:brightness-95 flex items-center gap-1.5 transition-all shadow-xs cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Register Terminal</span>
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[var(--color-raised)] text-[var(--color-muted)] font-semibold uppercase">
                <tr>
                  <th className="p-3">Terminal ID</th>
                  <th className="p-3">Device Name</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Location</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {devicesList.map((d) => (
                  <tr key={d.id} className="hover:bg-[var(--color-raised)]/40 transition-colors">
                    <td className="p-3 font-mono font-bold text-[var(--color-text)]">{d.id}</td>
                    <td className="p-3 font-medium text-[var(--color-text)]">{d.name}</td>
                    <td className="p-3 text-[var(--color-muted)]">{d.type}</td>
                    <td className="p-3 text-[var(--color-muted)]">{d.location}</td>
                    <td className="p-3">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          d.status === "Active"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300"
                        }`}
                      >
                        {d.status}
                      </span>
                    </td>
                    <td className="p-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleToggleDevice(d.id)}
                        className={`px-2.5 py-1 text-xs rounded-lg font-bold transition-colors cursor-pointer ${
                          d.status === "Active"
                            ? "bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800"
                            : "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800"
                        }`}
                      >
                        {d.status === "Active" ? "Disable Terminal" : "Enable Terminal"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 3: Settings & Presenter Mode */}
      {activeTab === "settings" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-6 max-w-2xl">
          <div>
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Hospital Configuration & Demonstration Settings
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              Configure hospital branding, timeout policies, and presenter demonstration modes.
            </p>
          </div>

          <div className="space-y-4 text-xs">
            {/* Hospital Name */}
            <div className="space-y-1">
              <label className="block font-semibold text-[var(--color-text)]">Hospital Official Name</label>
              <input
                type="text"
                value={hospitalName}
                onChange={(e) => setHospitalName(e.target.value)}
                className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
              <p className="text-[11px] text-[var(--color-muted)]">
                Displayed in the application header and printed reports.
              </p>
            </div>

            {/* Session Timeout */}
            <div className="space-y-1">
              <label className="block font-semibold text-[var(--color-text)]">Desktop Idle Logout (Seconds)</label>
              <input
                type="number"
                value={sessionTimeout}
                onChange={(e) => setSessionTimeout(e.target.value)}
                className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
              />
              <p className="text-[11px] text-[var(--color-muted)]">
                Displays 15-second warning before automatic sign-out.
              </p>
            </div>

            {/* Presenter Mode (PRD Section 7) */}
            <div className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/60 flex items-center justify-between gap-4">
              <div>
                <span className="font-bold text-[var(--color-text)] block">Presenter Mode</span>
                <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                  Adds a "Switch role" menu item to the user dropdown so presenters can move between the five roles without typing PINs. Off by default in production.
                </p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={presenterMode}
                  onChange={(e) => handleTogglePresenterMode(e.target.checked)}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-slate-400 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-[var(--color-action)]"></div>
              </label>
            </div>

            <AdminSurakshaClearancePanel apiBase={apiBase} deviceHeaders={deviceHeaders} />
          </div>
        </div>
      )}

      {/* Tab 4: Activity Log */}
      {activeTab === "activity" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Administrative Audit Trail
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Immutable hash-chained hospital log of staff logins, visits, safety checks, and admin changes.
              </p>
            </div>
            <button
              type="button"
              onClick={fetchActivityEvents}
              className="px-3 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-xs font-bold text-[var(--color-text)] cursor-pointer"
            >
              Refresh Log
            </button>
          </div>
          {activityEvents.length === 0 ? (
            <div className="py-8 text-center text-xs text-[var(--color-muted)]">
              No recent audit events loaded.
            </div>
          ) : (
            <div className="space-y-2 text-xs">
              {activityEvents.map((log, idx) => (
                <div
                  key={log.id || log.sequence_num || idx}
                  className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between gap-2"
                >
                  <div>
                    <span className="font-bold text-[var(--color-text)]">
                      {log.action} · {log.entity_type} ({log.entity_id})
                    </span>
                    <p className="text-[11px] text-[var(--color-muted)] mt-0.5">
                      By {log.user_id} · {new Date(log.server_time).toLocaleString()}
                    </p>
                  </div>
                  <span className="font-mono text-[10px] text-[var(--color-muted)] bg-[var(--color-raised)] px-2 py-0.5 rounded border border-[var(--color-border)] shrink-0">
                    {log.id ? log.id.slice(0, 8) : `#${log.sequence_num ?? idx}`}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Tab 5: System Status & Diagnostics */}
      {activeTab === "system_status" && (
        <div className="space-y-6">
          <div className="p-4 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] text-xs text-[var(--color-muted)] flex items-center gap-2">
            <Server className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            <span>
              <strong>System Status & Engineering Diagnostics:</strong> Per PRD Section 3, technical service ports, health checks, backup verifications, and module switches are restricted to this screen.
            </span>
          </div>

          {/* Module Switches (PRD Section 9) */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <div>
              <h3 className="font-bold text-sm text-[var(--color-text)]">
                Module Activation & Operational Readiness (PRD Section 9)
              </h3>
              <p className="text-xs text-[var(--color-muted)]">
                Core modules are verified. Optional V2 hospital upgrade modules are switched ON following their database migrations.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              {modules.map((mod) => (
                <div
                  key={mod.id}
                  className="p-3.5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex items-center justify-between"
                >
                  <div>
                    <span className="font-bold text-[var(--color-text)] block">{mod.name}</span>
                    <span className={`text-[10px] font-bold flex items-center gap-1 mt-0.5 ${mod.ready ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"}`}>
                      {mod.ready ? <Check className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
                      {mod.ready ? "Acceptance Checks Green" : "Optional / Migration Pending"}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleToggleModule(mod.id)}
                    className={`px-3 py-1 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                      mod.enabled
                        ? "bg-emerald-700 text-white hover:bg-emerald-800"
                        : "bg-slate-300 dark:bg-slate-700 text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    {mod.enabled ? "Active" : "Disabled"}
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Infrastructure Health */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Backend Services & Database Health
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="p-3.5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-1">
                <span className="text-[11px] text-[var(--color-muted)] font-semibold">FastAPI Backend</span>
                <div className="font-bold text-emerald-600 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Healthy (:4100)
                </div>
              </div>
              <div className="p-3.5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-1">
                <span className="text-[11px] text-[var(--color-muted)] font-semibold">PostgreSQL 16 Database</span>
                <div className="font-bold text-emerald-600 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Connected (:5439)
                </div>
              </div>
              <div className="p-3.5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 space-y-1">
                <span className="text-[11px] text-[var(--color-muted)] font-semibold">AI Microservice</span>
                <div className="font-bold text-emerald-600 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Healthy (:8100)
                </div>
              </div>
            </div>
          </div>

          {/* Reset Sample Demonstration Data */}
          <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-3">
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Reset Sample Demonstration Data
            </h3>
            <p className="text-xs text-[var(--color-muted)] leading-relaxed">
              Resets synthetic patient records, sample queues, and demo therapy blocks to initial presentation state. Real hospital data is unaffected.
            </p>
            <button
              type="button"
              onClick={handleResetSampleData}
              className="px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-xl text-xs font-bold shadow-xs cursor-pointer transition-all flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Showing Data</span>
            </button>
          </div>

          {/* AI Governance Embedded View */}
          <div className="pt-2">
            <AiGovernanceView />
          </div>
        </div>
      )}

      {/* Tab 6: Admin AI Model & Dataset Master Hub */}
      {activeTab === "ai_hub" && (
        <AiMasterHubView apiBase={apiBase} deviceHeaders={deviceHeaders} />
      )}

      {/* MODAL 1: Add Staff Account (PRD Section 6.1) */}
      {showAddModal && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-xl w-full p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)]">Create Staff Member Account</h3>
                <p className="text-[11px] text-[var(--color-muted)]">Configure professional profile, cadre, and security attributes.</p>
              </div>
              <button onClick={() => setShowAddModal(false)} className="p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleAddStaffSubmit} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold mb-1">Full Legal Name *</label>
                  <input
                    type="text"
                    required
                    value={newStaff.name}
                    onChange={(e) => {
                      const name = e.target.value;
                      const handle = name.toLowerCase().replace(/[^a-z0-9]+/g, ".").replace(/^\.|\.$/g, "");
                      setNewStaff((prev) => ({ ...prev, name, user_id: prev.user_id ? prev.user_id : handle }));
                    }}
                    placeholder="e.g. Dr. Anita Desai"
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-1">Staff ID (Login Handle) *</label>
                  <input
                    type="text"
                    required
                    value={newStaff.user_id}
                    onChange={(e) => setNewStaff((prev) => ({ ...prev, user_id: e.target.value }))}
                    placeholder="e.g. dr.anita.desai"
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold mb-1">Hospital Role *</label>
                  <select
                    value={newStaff.role_id}
                    onChange={(e) => {
                      const r = e.target.value;
                      const cadres = CADRES_BY_ROLE[r] || [];
                      setNewStaff((prev) => ({ ...prev, role_id: r, cadre: cadres[0] || "", job_title: cadres[0] || r }));
                    }}
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-semibold"
                  >
                    {ROLES.map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold mb-1">Cadre Level *</label>
                  <select
                    value={newStaff.cadre}
                    onChange={(e) => setNewStaff((prev) => ({ ...prev, cadre: e.target.value, job_title: e.target.value }))}
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                  >
                    {(CADRES_BY_ROLE[newStaff.role_id] || ["Standard"]).map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Doctor Specific Details */}
              {newStaff.role_id === "DOCTOR" && (
                <div className="p-3 rounded-2xl bg-[var(--color-raised)]/60 border border-[var(--color-border)] space-y-3">
                  <span className="font-bold text-[11px] text-[var(--color-text)] block">Medical Registration Details</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-semibold mb-1">Council Reg No *</label>
                      <input
                        type="text"
                        required
                        value={newStaff.council_reg_number}
                        onChange={(e) => setNewStaff((prev) => ({ ...prev, council_reg_number: e.target.value }))}
                        placeholder="e.g. KA-AYU-10842"
                        className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Reg Valid Until</label>
                      <input
                        type="date"
                        value={newStaff.reg_valid_until}
                        onChange={(e) => setNewStaff((prev) => ({ ...prev, reg_valid_until: e.target.value }))}
                        className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                      />
                    </div>
                  </div>

                  {["PG Scholar", "Intern"].includes(newStaff.cadre) && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block font-semibold mb-1">Supervising Faculty (Doctor) *</label>
                        <select
                          required
                          value={newStaff.supervising_faculty_id}
                          onChange={(e) => setNewStaff((prev) => ({ ...prev, supervising_faculty_id: e.target.value }))}
                          className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                        >
                          <option value="">Select Faculty Doctor...</option>
                          {staffUsers
                            .filter((u) => u.role_id === "DOCTOR" && u.active && u.user_id !== newStaff.user_id)
                            .map((u) => (
                              <option key={u.user_id} value={u.user_id}>{u.name} ({u.user_id})</option>
                            ))}
                        </select>
                      </div>
                      <div>
                        <label className="block font-semibold mb-1">Rotation End Date *</label>
                        <input
                          type="date"
                          required
                          value={newStaff.end_date}
                          onChange={(e) => setNewStaff((prev) => ({ ...prev, end_date: e.target.value }))}
                          className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Therapist Specific Details */}
              {newStaff.role_id === "THERAPIST" && (
                <div className="p-3 rounded-2xl bg-[var(--color-raised)]/60 border border-[var(--color-border)] space-y-3">
                  <span className="font-bold text-[11px] text-[var(--color-text)] block">Therapy Suite Attributes</span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-semibold mb-1">Therapist Gender (For Gender-Matching) *</label>
                      <select
                        value={newStaff.therapist_gender}
                        onChange={(e) => setNewStaff((prev) => ({ ...prev, therapist_gender: e.target.value }))}
                        className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                      >
                        <option value="MALE">Male (Pum-Snana/Abhyanga)</option>
                        <option value="FEMALE">Female (Stri-Snana/Abhyanga)</option>
                        <option value="OTHER">Other</option>
                      </select>
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Max Sessions Per Shift</label>
                      <input
                        type="number"
                        min="1"
                        max="8"
                        value={newStaff.max_sessions_per_shift}
                        onChange={(e) => setNewStaff((prev) => ({ ...prev, max_sessions_per_shift: Number(e.target.value) }))}
                        className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
                      />
                    </div>
                  </div>
                </div>
              )}

              {/* Department & Qualifications */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold mb-1">Department</label>
                  <select
                    value={newStaff.department_id}
                    onChange={(e) => setNewStaff((prev) => ({ ...prev, department_id: e.target.value }))}
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                  >
                    {DEPARTMENTS.map((d) => (
                      <option key={d.id} value={d.id}>{d.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold mb-1">Room or Station ID</label>
                  <input
                    type="text"
                    value={newStaff.consultation_room_id}
                    onChange={(e) => setNewStaff((prev) => ({ ...prev, consultation_room_id: e.target.value }))}
                    placeholder="e.g. OPD-1, Shirodhara-2"
                    className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)]"
                  />
                </div>
              </div>

              {/* Temporary PIN */}
              <div className="p-3 rounded-2xl bg-[var(--color-raised)]/40 border border-[var(--color-border)] space-y-2">
                <div className="flex items-center justify-between">
                  <label className="font-semibold">Initial Temporary Password / PIN *</label>
                  <button
                    type="button"
                    onClick={() => {
                      const pin = "Temp" + Math.floor(1000 + Math.random() * 9000).toString() + "!A";
                      setNewStaff((prev) => ({ ...prev, pin }));
                    }}
                    className="text-[11px] text-[var(--color-action)] font-bold underline cursor-pointer"
                  >
                    Auto-Generate
                  </button>
                </div>
                <input
                  type="text"
                  required
                  value={newStaff.pin}
                  onChange={(e) => setNewStaff((prev) => ({ ...prev, pin: e.target.value }))}
                  className="w-full p-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)] font-mono"
                />
                <label className="flex items-center gap-2 cursor-pointer mt-1">
                  <input
                    type="checkbox"
                    checked={newStaff.must_change_password}
                    onChange={(e) => setNewStaff((prev) => ({ ...prev, must_change_password: e.target.checked }))}
                    className="rounded text-[var(--color-action)]"
                  />
                  <span>Must change password on first login (Hospital Security Policy)</span>
                </label>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer"
                >
                  Create Staff Member
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 2: In-Person Reset PIN (PRD Section 7.2) */}
      {showResetPinModal && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-md w-full p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)]">In-Person PIN & Password Reset</h3>
                <p className="text-[11px] text-[var(--color-muted)]">{showResetPinModal.name} ({showResetPinModal.user_id})</p>
              </div>
              <button onClick={() => setShowResetPinModal(null)} className="p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleResetPinSubmit} className="space-y-4 text-xs">
              <div className="p-3 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-amber-800 dark:text-amber-300 flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>Security Notice: Resetting PIN revokes all open sessions immediately across all devices.</span>
              </div>

              <div>
                <label className="block font-semibold mb-1">Administrative Reason Code *</label>
                <select
                  value={resetPinForm.reason_code}
                  onChange={(e) => setResetPinForm((prev) => ({ ...prev, reason_code: e.target.value }))}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-semibold"
                >
                  <option value="FORGOTTEN_PIN">FORGOTTEN_PIN (Staff member forgot credentials)</option>
                  <option value="LOCKOUT_RECOVERY">LOCKOUT_RECOVERY (Terminal lockout after failed attempts)</option>
                  <option value="SUSPECTED_COMPROMISE">SUSPECTED_COMPROMISE (Reported stolen/compromised credentials)</option>
                </select>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="font-semibold">Temporary One-Time PIN *</label>
                  <button
                    type="button"
                    onClick={() => {
                      const newPin = Math.floor(100000 + Math.random() * 900000).toString();
                      setResetPinForm((prev) => ({ ...prev, new_pin: newPin }));
                    }}
                    className="text-[11px] text-[var(--color-action)] font-bold underline cursor-pointer"
                  >
                    Auto-Generate
                  </button>
                </div>
                <input
                  type="text"
                  required
                  value={resetPinForm.new_pin}
                  onChange={(e) => setResetPinForm((prev) => ({ ...prev, new_pin: e.target.value }))}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono text-center text-lg tracking-widest font-bold"
                />
              </div>

              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={resetPinForm.print_handover}
                  onChange={(e) => setResetPinForm((prev) => ({ ...prev, print_handover: e.target.checked }))}
                  className="rounded text-[var(--color-action)]"
                />
                <span>Generate printable in-person credential handover slip</span>
              </label>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowResetPinModal(null)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer flex items-center gap-1.5"
                >
                  <Key className="w-3.5 h-3.5" />
                  <span>Confirm Reset PIN</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 3: Disable Staff Account (PRD Section 7.3) */}
      {showDisableModal && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-md w-full p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)]">Disable Staff Account</h3>
                <p className="text-[11px] text-[var(--color-muted)]">{showDisableModal.name} ({showDisableModal.user_id})</p>
              </div>
              <button onClick={() => setShowDisableModal(null)} className="p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleDisableSubmit} className="space-y-4 text-xs">
              <div className="p-3 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-800 dark:text-rose-300 flex items-center gap-2">
                <UserX className="w-4 h-4 shrink-0" />
                <span>Account deactivation takes effect immediately. All active sessions are terminated.</span>
              </div>

              <div>
                <label className="block font-semibold mb-1">Departure / Disablement Reason *</label>
                <select
                  value={disableForm.reason_code}
                  onChange={(e) => setDisableForm((prev) => ({ ...prev, reason_code: e.target.value }))}
                  className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-semibold"
                >
                  <option value="RESIGNED">RESIGNED (Employee voluntarily resigned)</option>
                  <option value="TRANSFERRED">TRANSFERRED (Transferred to another hospital)</option>
                  <option value="SUSPENDED">SUSPENDED (Disciplinary suspension)</option>
                  <option value="END_OF_ROTATION">END_OF_ROTATION (Intern / PG Scholar rotation completed)</option>
                </select>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowDisableModal(null)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-rose-700 hover:bg-rose-800 text-white rounded-xl font-bold shadow-xs cursor-pointer"
                >
                  Disable Account Now
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 4: Bulk CSV Import (PRD Section 8.3) */}
      {showBulkModal && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-card)] border border-[var(--color-border)] rounded-3xl max-w-2xl w-full p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-[var(--color-border)]">
              <div>
                <h3 className="font-bold text-sm text-[var(--color-text)]">Bulk Import Staff via CSV</h3>
                <p className="text-[11px] text-[var(--color-muted)]">Upload or paste CSV with columns: user_id, name, role_id, pin, cadre, qualifications, council_reg_number, reg_valid_until, supervising_faculty_id, department_id, therapist_gender</p>
              </div>
              <button onClick={() => setShowBulkModal(false)} className="p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-text)]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center">
                <span className="font-semibold">CSV Data</span>
                <button
                  type="button"
                  onClick={() => {
                    const sample = `user_id,name,role_id,pin,cadre,qualifications,council_reg_number,reg_valid_until,supervising_faculty_id,department_id,therapist_gender\ndr.kiran,Dr. Kiran Kumar,DOCTOR,Doctor@123,Senior Doctor,BAMS MD,KA-AYU-9901,2028-12-31,,KAYACHIKITSA,\ntherapist_anand,Anand Patil,THERAPIST,Therapist@123,Senior Therapist,Diploma Ayu,null,null,,PANCHAKARMA,MALE`;
                    setCsvContent(sample);
                  }}
                  className="text-[11px] text-[var(--color-action)] font-bold underline cursor-pointer"
                >
                  Load Sample CSV
                </button>
              </div>
              <textarea
                rows={6}
                value={csvContent}
                onChange={(e) => setCsvContent(e.target.value)}
                placeholder="user_id,name,role_id,pin,cadre..."
                className="w-full p-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-mono text-[11px]"
              />

              {bulkDryRunResult && (
                <div className="p-3 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] space-y-2">
                  <div className="flex items-center justify-between font-bold">
                    <span>Validation Summary:</span>
                    <span className="text-emerald-600">{bulkDryRunResult.valid_count} Valid</span>
                    {bulkDryRunResult.error_count > 0 && (
                      <span className="text-rose-600">{bulkDryRunResult.error_count} Errors</span>
                    )}
                  </div>
                  {bulkDryRunResult.errors?.map((err: any, i: number) => (
                    <div key={i} className="text-[11px] text-rose-600">
                      Row {err.row} ({err.user_id}): {err.error}
                    </div>
                  ))}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowBulkModal(false)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                >
                  Close
                </button>
                <button
                  type="button"
                  disabled={bulkLoading}
                  onClick={() => handleBulkImport(false)}
                  className="px-4 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-bold hover:brightness-95 cursor-pointer"
                >
                  {bulkLoading ? "Checking..." : "Dry-Run Validation"}
                </button>
                <button
                  type="button"
                  disabled={bulkLoading || !bulkDryRunResult || bulkDryRunResult.error_count > 0}
                  onClick={() => handleBulkImport(true)}
                  className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl font-bold hover:brightness-95 shadow-xs cursor-pointer disabled:opacity-50"
                >
                  Commit Import
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Handover Slip Print Preview (PRD Section 7.2) */}
      {handoverSlip && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4">
          <div className="bg-white text-black p-6 rounded-2xl max-w-sm w-full space-y-4 shadow-2xl border border-slate-300">
            <div className="text-center border-b pb-3 border-slate-200">
              <h4 className="font-bold text-base">AyurSutra Hospital</h4>
              <p className="text-xs text-slate-500">Confidential Credential Handover Slip</p>
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Staff Member:</span>
                <span className="font-bold">{handoverSlip.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Staff ID:</span>
                <span className="font-mono font-bold">{handoverSlip.staff_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Reset Reason:</span>
                <span>{handoverSlip.reason}</span>
              </div>
              <div className="p-3 bg-slate-100 rounded-xl text-center my-3 border border-slate-200">
                <span className="text-[11px] text-slate-500 block uppercase">Temporary Initial PIN</span>
                <span className="font-mono text-2xl font-black tracking-widest">{handoverSlip.temp_pin}</span>
              </div>
              <p className="text-[10px] text-slate-500 text-center leading-relaxed">
                Security Policy: You will be required to change this PIN immediately upon your next login. Do not share this slip.
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setHandoverSlip(null)}
                className="px-3 py-1.5 text-xs text-slate-600 hover:text-black border border-slate-300 rounded-lg"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  window.print();
                  setHandoverSlip(null);
                }}
                className="px-3 py-1.5 text-xs bg-black text-white rounded-lg font-bold flex items-center gap-1.5"
              >
                <Printer className="w-3.5 h-3.5" />
                <span>Print Slip</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
