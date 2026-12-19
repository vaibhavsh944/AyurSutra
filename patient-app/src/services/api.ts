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

export interface DashboardBooking {
  prereg_id: string;
  family_member_id?: string | null;
  booking_ref: string;
  qr_payload?: any;
  status: string;
  linked_uhid?: string | null;
  department_code?: string;
  patient_name?: string | null;
  requested_date: string;
  expires_at?: string | null;
  intake_submitted?: boolean;
}

export interface DashboardData {
  uhid?: string;
  recent_bookings?: DashboardBooking[];
  active_token?: {
    visit_id?: string;
    uhid?: string;
    prereg_id?: string | null;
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
  live_token?: DashboardData["active_token"];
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
  panchakarma_summary?: {
    active_courses: number;
    awaiting_availability: number;
    awaiting_confirmation: number;
    next_session?: {
      id: string;
      course_id: string;
      procedure_name: string;
      sitting_number: number;
      total_sittings: number;
      session_date: string;
      start_time: string;
      end_time: string;
      room_name: string;
      therapist_name: string;
      status: string;
      patient_acknowledged: boolean;
    } | null;
  };
  unread_notifications_count?: number;
  what_to_do_next?: {
    title: string;
    message: string;
    action_label: string;
    action_target: string;
    badge: string;
  } | null;
  updates?: Array<{
    id: string;
    notification_id?: string;
    kind: string;
    title: string;
    detail: string;
    is_read?: boolean;
    timestamp: string;
    action_target: "panchakarma_schedule" | "care_summary" | "live_token" | "direct_panchakarma";
  }>;
}

export interface DirectProcedureItem {
  code: string;
  name_en: string;
  name_kn?: string;
  name_hi?: string;
  name_mr?: string;
  therapy_minutes: number;
  bath_minutes: number;
  cleaning_minutes: number;
  allow_direct_booking: boolean;
  requires_doctor_exam: boolean;
}

export interface DirectSlotsResponse {
  date: string;
  date_matches_patient_availability?: boolean;
  availability_warning?: string | null;
  patient_availability?: {
    patient_uhid: string;
    available_days: string[];
    preferred_start_time: string;
    preferred_end_time: string;
    blocked_dates: string[];
    notes?: string | null;
  } | null;
  next_matching_dates?: Array<{ date: string; weekday: string; label: string }>;
  hospital_timings: {
    open_time: string;
    break_start: string | null;
    break_end: string | null;
    close_time: string;
    default_duration_minutes: number;
    fixed_cleaning_minutes: number;
    default_bath_minutes: number;
  };
  procedure: {
    code: string;
    name_en: string;
    allow_direct_booking: boolean;
    therapy_minutes: number;
    bath_minutes: number;
    cleaning_minutes: number;
    total_room_block_minutes: number;
  };
  summary: {
    total_rooms: number;
    compatible_rooms: number;
    theoretical_daily_capacity: number;
    booked_sessions_today: number;
    open_time_windows: number;
  };
  slots: Array<{
    start_time: string;
    end_time: string;
    room_block_end_time: string;
    period: "MORNING" | "AFTERNOON";
    matches_patient_pref?: boolean;
    available_room_count: number;
    available_therapist_count: number;
    sample_room_id: string;
    sample_room_name: string;
    sample_therapist_name: string;
  }>;
}

export interface PrakritiOptionItem {
  code: string;
  text_en: string;
  text_kn: string;
  text_hi: string;
  text_mr: string;
}

export interface PrakritiQuestionItem {
  id: string;
  category?: string;
  text_en: string;
  text_kn: string;
  text_hi: string;
  text_mr: string;
  options: PrakritiOptionItem[];
}

export interface FaqResponse {
  answer: string;
  citations: Array<{
    document_title: string;
    version: string;
    section?: string;
    chunk_id: string;
    passage_text: string;
    source_filename?: string;
    page_start?: number;
    page_end?: number;
    page_label?: string;
    clinical_domain?: string;
    authority_tier?: string;
  }>;
  is_fallback: boolean;
  degraded_mode: boolean;
  outcome: string;
  model_version: string;
  advisory_badge: boolean;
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

export interface EmailHistoryItem {
  id: string;
  email: string;
  provider: string;
  event_type: string;
  display_name?: string | null;
  created_at: string;
}

export interface PatientProfileData {
  family_group_id: string;
  primary_phone?: string | null;
  primary_email?: string | null;
  display_name?: string | null;
  last_login_provider?: string | null;
  last_login_at?: string | null;
  needs_phone: boolean;
  email_history: EmailHistoryItem[];
}

export interface GoogleAuthResult {
  access_token: string;
  family_account_id: string;
  needs_phone: boolean;
  primary_phone?: string | null;
  primary_email?: string | null;
  display_name?: string | null;
  members: FamilyMember[];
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
      const err: any = new Error(extractErrorMessage(errData, `Request failed with status ${res.status}`));
      err.status = res.status;
      throw err;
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

  async verifyGoogleToken(params: { idToken?: string; demoEmail?: string; demoName?: string }): Promise<GoogleAuthResult> {
    const res = await fetch(`${API_BASE}/auth/google-verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id_token: params.idToken || null,
        demo_email: params.demoEmail || null,
        demo_name: params.demoName || null,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err, "Google sign-in failed"));
    }
    const data = await res.json();
    const familyAccountId = data.family_group_id ?? data.family_account_id ?? "";
    this.setSession(data.access_token, familyAccountId);
    let members: FamilyMember[] = [];
    if (!data.needs_phone) {
      try {
        members = await this.getFamilyMembers();
      } catch {
        members = [];
      }
    }
    return {
      access_token: data.access_token,
      family_account_id: familyAccountId,
      needs_phone: Boolean(data.needs_phone),
      primary_phone: data.primary_phone ?? null,
      primary_email: data.primary_email ?? null,
      display_name: data.display_name ?? null,
      members,
    };
  }

  async linkPhoneNumber(phone: string, displayName?: string): Promise<GoogleAuthResult> {
    const data = await this.fetchWithAuth("/auth/link-phone", {
      method: "POST",
      body: JSON.stringify({ mobile_phone: phone, display_name: displayName || null }),
    });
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
      needs_phone: Boolean(data.needs_phone),
      primary_phone: data.primary_phone ?? null,
      primary_email: data.primary_email ?? null,
      display_name: data.display_name ?? null,
      members,
    };
  }

  async getMyProfile(): Promise<PatientProfileData> {
    return this.fetchWithAuth("/me/profile");
  }

  async linkEmailToken(params: { idToken?: string; demoEmail?: string; demoName?: string }): Promise<PatientProfileData> {
    return this.fetchWithAuth("/me/link-email", {
      method: "POST",
      body: JSON.stringify({
        id_token: params.idToken || null,
        demo_email: params.demoEmail || null,
        demo_name: params.demoName || null,
      }),
    });
  }

  async getFamilyMembers(): Promise<FamilyMember[]> {
    const data = await this.fetchWithAuth("/family/members");
    const list = Array.isArray(data) ? data : data.members || [];
    return list.map((m: any) => ({
      ...m,
      name: m.name || m.full_name,
      age: m.age ?? m.age_years,
      uhid: m.uhid || m.linked_uhid,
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
    const data = await this.fetchWithAuth(`/preregistrations/${id}`);
    let parsedQr = data.qr_payload;
    if (typeof parsedQr === "string") {
      try {
        parsedQr = JSON.parse(parsedQr);
      } catch {
        parsedQr = {
          prereg_id: data.prereg_id || id,
          booking_ref: data.booking_ref || "",
          checksum: "",
        };
      }
    }
    return {
      ...data,
      prereg_id: data.prereg_id || id,
      qr_payload: parsedQr,
      requested_date: data.requested_date || new Date().toISOString().split("T")[0],
      department_name: data.department_name || "OPD Consultation",
    };
  }

  async getPrakritiQuestions(language: string = "en"): Promise<{
    form_version: string;
    question_count: number;
    questions: PrakritiQuestionItem[];
  }> {
    return this.fetchWithAuth(`/prakriti/questions?language=${encodeURIComponent(language)}`);
  }

  async submitPrakritiIntake(payload: {
    prereg_id?: string | null;
    answers: Record<string, string>;
    who_answered: "PATIENT" | "ATTENDANT";
    acute_illness: boolean;
    language: string;
  }): Promise<{ intake_id: string; status: string; answered_count: number; message: string }> {
    return this.fetchWithAuth("/prakriti/intake", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getPrakritiIntakeStatus(preregId: string): Promise<{
    submitted: boolean;
    answered_count: number;
    answers?: Record<string, string>;
  }> {
    return this.fetchWithAuth(`/prakriti/intake-status?prereg_id=${encodeURIComponent(preregId)}`);
  }

  async askFaq(question: string, language: string = "en"): Promise<FaqResponse> {
    return this.fetchWithAuth("/assistant/faq", {
      method: "POST",
      body: JSON.stringify({ question, language }),
    });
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
    const rows = Array.isArray(data) ? data : data.departments || [];
    return rows.map((d: any) => ({
      id: String(d.id),
      code: d.code,
      name: d.name || d.names_i18n?.en || d.code,
    }));
  }

  async getLocations(): Promise<any> {
    return this.fetchWithAuth("/reference/locations");
  }

  async getPanchakarmaSchedule(): Promise<{
    uhids: string[];
    availability_conflicts_count?: number;
    matching_dates?: Array<{ date: string; weekday: string; label: string }>;
    courses: Array<{
      course_id: string;
      patient_uhid: string;
      patient_name: string;
      procedure_code: string;
      procedure_name: string;
      status: string;
      booking_source?: string;
      doctor_ordered_sittings?: number | null;
      availability_sync_status?: string;
      custom_duration_minutes?: number | null;
      latest_progress_note?: string | null;
      next_step_summary?: string | null;
      total_sittings: number;
      completed_sittings: number;
      prep_instructions: string;
      post_instructions: string;
      patient_acknowledged: boolean;
      sessions: Array<{
        id: string;
        session_id: string;
        sitting_number: number;
        session_date: string;
        weekday?: string;
        start_time: string;
        end_time: string;
        planned_duration_minutes?: number;
        planned_bath_minutes?: number;
        planned_cleaning_minutes?: number;
        bath_extended_minutes?: number;
        room_name: string;
        therapist_name: string;
        status: string;
        progress_rating?: string | null;
        therapist_progress_notes?: string | null;
        patient_next_step?: string | null;
        matches_patient_availability?: boolean;
        is_changed: boolean;
        patient_acknowledged: boolean;
      }>;
    }>;
    availability: {
      patient_uhid: string;
      available_days: string[];
      preferred_start_time: string;
      preferred_end_time: string;
      blocked_dates: string[];
      notes?: string | null;
      updated_at?: string | null;
    } | null;
    reschedule_requests: Array<{
      request_id: string;
      session_id: string;
      preferred_date?: string | null;
      preferred_window?: string | null;
      reason: string;
      status: string;
      review_notes?: string | null;
      created_at: string;
    }>;
  }> {
    return this.fetchWithAuth("/panchakarma/schedule");
  }

  async savePanchakarmaAvailability(payload: {
    patient_uhid?: string;
    available_days: string[];
    preferred_start_time: string;
    preferred_end_time: string;
    blocked_dates: string[];
    notes?: string;
  }): Promise<any> {
    return this.fetchWithAuth("/panchakarma/availability", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  async acknowledgePanchakarmaSession(sessionId: string): Promise<any> {
    return this.fetchWithAuth(`/panchakarma/sessions/${sessionId}/acknowledge`, {
      method: "POST",
    });
  }

  async submitRescheduleRequest(
    sessionId: string,
    payload: { preferred_date?: string; preferred_window?: string; reason: string }
  ): Promise<any> {
    return this.fetchWithAuth(`/panchakarma/sessions/${sessionId}/reschedule-request`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getCareSummary(): Promise<{
    diet_plans: Array<{
      plan_id: string;
      patient_uhid: string;
      patient_name: string;
      plan_type: string;
      shuddhi_grade?: string | null;
      duration_days: number;
      annakala_count: number;
      start_date: string;
      meals: Array<{ day: number; stage: string; morning: string; evening: string; hydration?: string }>;
      restrictions?: string | null;
      notes?: string | null;
      status: string;
    }>;
    ipd_admissions: Array<{
      admission_id: string;
      patient_uhid: string;
      patient_name: string;
      bed_code?: string | null;
      ward_name?: string | null;
      admission_date: string;
      discharged_at?: string | null;
      status: string;
      reason: string;
    }>;
    discharge_summaries: Array<{
      discharge_id: string;
      patient_uhid: string;
      patient_name: string;
      doctor_name: string;
      finalized_at?: string | null;
      diagnosis_summary: string;
      treatment_given: string;
      panchakarma_summary?: string | null;
      diet_advice?: string | null;
      followup_date?: string | null;
      followup_instructions?: string | null;
    }>;
    followups: Array<{
      followup_id: string;
      patient_uhid: string;
      patient_name: string;
      recommended_date: string;
      department_code: string;
      doctor_name?: string | null;
      notes?: string | null;
      status: string;
    }>;
  }> {
    return this.fetchWithAuth("/care-summary");
  }

  async downloadDischargePdf(dischargeId: string): Promise<void> {
    const token = this.token || localStorage.getItem("ayursutra_patient_token");
    const res = await fetch(`${API_BASE}/discharge/${encodeURIComponent(dischargeId)}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: "include",
    });
    if (!res.ok) throw new Error("Unable to download discharge PDF.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${dischargeId}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async getDirectProcedures(): Promise<{
    hospital_timings: DirectSlotsResponse["hospital_timings"];
    procedures: DirectProcedureItem[];
  }> {
    return this.fetchWithAuth("/panchakarma/procedures");
  }

  async getDirectSlots(params: {
    procedure_code: string;
    target_date: string;
    duration_minutes?: number;
    therapist_gender_pref?: string;
    family_member_id?: string;
  }): Promise<DirectSlotsResponse> {
    const qs = new URLSearchParams({
      procedure_code: params.procedure_code,
      target_date: params.target_date,
    });
    if (params.duration_minutes) qs.set("duration_minutes", String(params.duration_minutes));
    if (params.therapist_gender_pref) qs.set("therapist_gender_pref", params.therapist_gender_pref);
    if (params.family_member_id) qs.set("family_member_id", params.family_member_id);
    return this.fetchWithAuth(`/panchakarma/slots?${qs.toString()}`);
  }

  async bookDirectPanchakarma(payload: {
    family_member_id?: string;
    procedure_code: string;
    session_date: string;
    start_time: string;
    sittings_count: number;
    therapist_gender_pref?: string;
    course_id?: string;
    notes?: string;
  }): Promise<any> {
    return this.fetchWithAuth("/panchakarma/direct-book", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async markNotificationRead(notificationId: string): Promise<any> {
    return this.fetchWithAuth(`/notifications/${encodeURIComponent(notificationId)}/read`, {
      method: "POST",
    });
  }
}

export const patientApi = new PatientApiService();
