export interface QuickLoginRole {
  role_id: "DOCTOR" | "RECEPTION" | "SUPERVISOR" | "THERAPIST" | "DIETICIAN" | "NURSE" | "ADMIN";
  label: string;
  user_id: string;
  name: string;
  job_title: string;
  pin: string;
}

export const QUICK_LOGIN_ROLES: QuickLoginRole[] = [
  {
    role_id: "DOCTOR",
    label: "Doctor",
    user_id: "doctor_01",
    name: "Dr. Anita Desai",
    job_title: "Senior Doctor · BAMS, MD",
    pin: "Test@123",
  },
  {
    role_id: "RECEPTION",
    label: "Reception",
    user_id: "reception_01",
    name: "Pooja Kulkarni",
    job_title: "Reception Desk Lead",
    pin: "Test@123",
  },
  {
    role_id: "SUPERVISOR",
    label: "Supervisor",
    user_id: "supervisor_01",
    name: "Dr. Sandeep Joshi",
    job_title: "Panchakarma Supervisor",
    pin: "Test@123",
  },
  {
    role_id: "THERAPIST",
    label: "Therapist",
    user_id: "therapist_01",
    name: "Ramesh Naik",
    job_title: "Senior Panchakarma Therapist",
    pin: "Test@123",
  },
  {
    role_id: "DIETICIAN",
    label: "Dietician",
    user_id: "dietician_01",
    name: "Dr. Kavita Rao",
    job_title: "Clinical Dietician · Samsarjana Krama",
    pin: "Test@123",
  },
  {
    role_id: "NURSE",
    label: "Nurse",
    user_id: "nurse_01",
    name: "Sister Meenakshi",
    job_title: "IPD Ward Nurse",
    pin: "Test@123",
  },
  {
    role_id: "ADMIN",
    label: "Admin",
    user_id: "admin",
    name: "System Administrator",
    job_title: "System Administrator",
    pin: "Admin@123",
  },
];

export const SAMPLE_USERS_BY_ROLE: Record<string, QuickLoginRole> = Object.fromEntries(
  QUICK_LOGIN_ROLES.map((role) => [role.role_id, role])
);
