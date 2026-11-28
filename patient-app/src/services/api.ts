/**
 * AyurSutra Patient App API Service.
 * Connects to /api/v1/patient-app endpoints.
 * Operates in Campus LAN mode or Local Proxy mode.
 */

export interface FamilyMember {
  id: string;
  name: string;
  native_name?: string;
  relationship: string;
  gender: string;
  age: number;
  dob?: string;
  uhid?: string;
  phone?: string;
  language: string;
  state?: string;
  district?: string;
  taluka?: string;
  village?: string;
  blood_group?: string;
  referral_source?: string;
  attendant_name?: string;
  attendant_phone?: string;
  attendant_relation?: string;
}

export interface PreregistrationResponse {
  prereg_id: string;
  booking_ref: string;
  status: string;
  qr_payload: {
    prereg_id: string;
    booking_ref: string;
    checksum: string;
  };
  requested_date: string;
  department_name: string;
}

export interface DpdpTicket {
  id: string;
  ticket_no: string;
  request_type: string;
  status: string;
  due_at: string;
  created_at: string;
  resolution_note?: string;
}

export interface DashboardData {
  uhid?: string;
  active_token?: {
    token_number: string;
    department_code: string;
    department_name: string;
    counter_name: string;
    now_serving: string;
    patients_ahead: number;
    color: string;
    symbol: string;
    status: string;
  } | null;
  upcoming_sittings?: Array<{
    sitting_date: string;
    procedure_name: string;
    room_number: string;
    status: string;
  }>;
  diet_guide?: {
    pathya_dos: string[];
    pathya_donts: string[];
  } | null;
}

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || "/api/v1/patient-app";

function extractErrorMessage(errData: any, fallback: string): string {
  const detail = errData?.detail;
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail.map((d) => d?.msg || JSON.stringify(d)).filter(Boolean);
    return msgs.length > 0 ? msgs.join("; ") : fallback;
  }
  if (typeof detail === "object") {
    return detail.message || detail.msg || JSON.stringify(detail);
  }
  return fallback;
}

class PatientApiService {
  private token: string | null = null;
  private familyAccountId: string | null = null;

  constructor() {
    this.token = localStorage.getItem("ayursutra_patient_token");
    this.familyAccountId = localStorage.getItem("ayursutra_family_id");
  }

  setSession(token: string, familyAccountId: string) {
    this.token = token;
    this.familyAccountId = familyAccountId;
    localStorage.setItem("ayursutra_patient_token", token);
    localStorage.setItem("ayursutra_family_id", familyAccountId);
  }

  clearSession() {
    this.token = null;
    this.familyAccountId = null;
    localStorage.removeItem("ayursutra_patient_token");
    localStorage.removeItem("ayursutra_family_id");
  }

  isAuthenticated(): boolean {
    return !!(this.token || localStorage.getItem("ayursutra_patient_token"));
  }

  private async fetchWithAuth(url: string, options: RequestInit = {}) {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string> || {}),
    };
    const activeToken = this.token || localStorage.getItem("ayursutra_patient_token");
    if (activeToken) {
      headers["Authorization"] = `Bearer ${activeToken}`;
    }
    const res = await fetch(`${API_BASE}${url}`, {
      ...options,
      headers,
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(errData, `Request failed with status ${res.status}`));
    }
    return res.json();
  }

  async requestOtp(phone: string): Promise<{ success: boolean; message: string; otp_demo?: string }> {
    const res = await fetch(`${API_BASE}/auth/otp-request`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mobile_phone: phone }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err, "Failed to send OTP"));
    }
    const data = await res.json();
    return {
      success: data.status === "OTP_SENT" || Boolean(data.success),
      message: data.message || "OTP sent",
      otp_demo: data.demo_otp ?? data.otp_demo,
    };
  }

  async verifyOtp(phone: string, otp: string): Promise<{ access_token: string; family_account_id: string; members: FamilyMember[] }> {
    const res = await fetch(`${API_BASE}/auth/otp-verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mobile_phone: phone, otp }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err, "Invalid OTP"));
    }
    const data = await res.json();
    const familyAccountId = data.family_group_id ?? data.family_account_id ?? "";
    this.setSession(data.access_token, familyAccountId);
    let members: FamilyMember[] = data.members || [];
    if (!data.members) {
      try {
        members = await this.getFamilyMembers();
      } catch {
        members = [];
      }
    }
    return {
      access_token: data.access_token,
      family_account_id: familyAccountId,
      members,
    };
  }

  async verifyFirebaseToken(phone: string, idToken: string): Promise<{ access_token: string; family_account_id: string; members: FamilyMember[] }> {
    const res = await fetch(`${API_BASE}/auth/firebase-verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mobile_phone: phone, id_token: idToken }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err, "Firebase phone verification failed"));
    }
    const data = await res.json();
    const familyAccountId = data.family_group_id ?? data.family_account_id ?? "";
    this.setSession(data.access_token, familyAccountId);
    let members: FamilyMember[] = [];
    try {
      members = await this.getFamilyMembers();
    } catch {
      members = [];
    }
    return {
      access_token: data.access_token,
      family_account_id: familyAccountId,
      members,
    };
  }

  async getFamilyMembers(): Promise<FamilyMember[]> {
    const data = await this.fetchWithAuth("/family/members");
    const list = Array.isArray(data) ? data : data.members || [];
    return list.map((m: any) => ({
      ...m,
      name: m.name || m.full_name,
      age: m.age ?? m.age_years,
    }));
  }

  async addFamilyMember(member: Partial<FamilyMember>): Promise<FamilyMember> {
    const bodyPayload = {
      full_name: member.name || (member as any).full_name,
      relationship: (member.relationship || "SELF").toUpperCase(),
      age_years: member.age ?? (member as any).age_years ?? null,
      gender: (member.gender || "OTHER").toUpperCase(),
    };
    const data = await this.fetchWithAuth("/family/members", {
      method: "POST",
      body: JSON.stringify(bodyPayload),
    });
    const m = data.member || data;
    return {
      ...m,
      name: m.name || m.full_name,
      age: m.age ?? m.age_years,
    };
  }

  async submitPreregistration(payload: any): Promise<PreregistrationResponse> {
    const data = await this.fetchWithAuth("/preregistrations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    let parsedQr = data.qr_payload;
    if (typeof parsedQr === "string") {
      try {
        parsedQr = JSON.parse(parsedQr);
      } catch {
        parsedQr = {
          prereg_id: data.prereg_id || data.id || "",
          booking_ref: data.booking_ref || data.booking_reference || "",
          checksum: "",
        };
      }
    }
    return {
      ...data,
      prereg_id: data.prereg_id || data.id,
      booking_ref: data.booking_ref || data.booking_reference || parsedQr?.booking_ref || "",
      qr_payload: parsedQr,
      requested_date: data.requested_date || payload.requested_date || new Date().toISOString().split("T")[0],
      department_name: data.department_name || "OPD Consultation",
      status: data.status,
    };
  }

  async getPreregistration(id: string): Promise<PreregistrationResponse> {
    return this.fetchWithAuth(`/preregistrations/${id}`);
  }

  async getDashboard(): Promise<DashboardData> {
    return this.fetchWithAuth("/me/dashboard");
  }

  async submitDpdpRequest(request_type: string, description: string): Promise<DpdpTicket> {
    const data = await this.fetchWithAuth("/me/dpdp-requests", {
      method: "POST",
      body: JSON.stringify({ request_type, description }),
    });
    return data.ticket;
  }

  async getDpdpRequests(): Promise<DpdpTicket[]> {
    const data = await this.fetchWithAuth("/me/dpdp-requests");
    return data.requests || [];
  }

  async getDepartments(): Promise<Array<{ id: string; code: string; name: string }>> {
    const data = await this.fetchWithAuth("/reference/departments");
    return data.departments || [];
  }

  async getLocations(): Promise<any> {
    return this.fetchWithAuth("/reference/locations");
  }
}

export const patientApi = new PatientApiService();
