/**
 * AyurSutra Shared Validation Package.
 *
 * Implements PRD Section 8, Section 12.1 (V2-WP3):
 * - Indian mobile phone format: ^[6-9][0-9]{9}$
 * - Verhoeff check-digit generation and validation.
 * - UHID validation (AS-XXXXXXXC).
 * - Banned demographic fields detector (Aadhaar, caste, religion).
 * - 6-character booking reference validator (alphabet: ACDEFGHJKMNPQRTUVWXY2346789).
 * - Zero-PII QR code payload generator and validator.
 * - Split numeric vitals bounds table.
 * - Age bounds (0 to 120).
 */

// 1. Phone validation
export const PHONE_REGEX = /^[6-9][0-9]{9}$/;

export function validatePhone(phone: string): boolean {
  if (!phone || typeof phone !== "string") return false;
  const cleaned = phone.replace(/[\s-]/g, "");
  return PHONE_REGEX.test(cleaned);
}

// 2. Booking reference alphabet (PRD Section 6.5 & Section 8.2)
export const BOOKING_REF_ALPHABET = "ACDEFGHJKMNPQRTUVWXY2346789";
export const BOOKING_REF_REGEX = /^[ACDEFGHJKMNPQRTUVWXY2346789]{6}$/;

export function validateBookingRef(ref: string): boolean {
  if (!ref || typeof ref !== "string") return false;
  return BOOKING_REF_REGEX.test(ref.trim().toUpperCase());
}

export function generateBookingReference(): string {
  let result = "";
  for (let i = 0; i < 6; i++) {
    const randomIndex = Math.floor(Math.random() * BOOKING_REF_ALPHABET.length);
    result += BOOKING_REF_ALPHABET[randomIndex];
  }
  return result;
}

// 3. Verhoeff algorithm
const D_TABLE: number[][] = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
  [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
  [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
  [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
  [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
  [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
  [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
  [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
  [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
];

const P_TABLE: number[][] = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
  [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
  [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
  [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
  [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
  [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
  [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
];

const INV_TABLE: number[] = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9];

export function computeVerhoeff(digits: string): number {
  if (!digits || !/^\d+$/.test(digits)) {
    throw new Error(`Verhoeff input must consist of digits only: '${digits}'`);
  }
  let c = 0;
  const len = digits.length;
  for (let i = 0; i < len; i++) {
    const char = digits[len - 1 - i];
    const val = parseInt(char, 10);
    c = D_TABLE[c][P_TABLE[(i + 1) % 8][val]];
  }
  return INV_TABLE[c];
}

export function validateVerhoeff(numberWithCheck: string): boolean {
  if (!numberWithCheck || !/^\d+$/.test(numberWithCheck)) return false;
  let c = 0;
  const len = numberWithCheck.length;
  for (let i = 0; i < len; i++) {
    const char = numberWithCheck[len - 1 - i];
    const val = parseInt(char, 10);
    c = D_TABLE[c][P_TABLE[i % 8][val]];
  }
  return c === 0;
}

export function validateUhid(uhid: string, expectedPrefix = "AS-"): boolean {
  if (!uhid || typeof uhid !== "string") return false;
  if (!uhid.startsWith(expectedPrefix)) return false;
  const suffix = uhid.slice(expectedPrefix.length);
  if (!/^\d{8}$/.test(suffix)) return false;
  return validateVerhoeff(suffix);
}

// 4. Age validation
export function validateAge(age: number): boolean {
  if (typeof age !== "number" || isNaN(age)) return false;
  return age >= 0 && age <= 120;
}

// 5. Banned Demographic Fields Detection (PRD Section 8.2 & Phase 1)
export const BANNED_FIELD_NAMES = [
  "aadhaar",
  "aadhar",
  "caste",
  "religion",
  "uidai",
  "uid",
  "caste_category",
  "religious_belief",
];

export function checkForBannedFields(data: any): { hasBanned: boolean; bannedFields: string[] } {
  const found: string[] = [];
  const normalizedBanned = BANNED_FIELD_NAMES.map((b) => b.toLowerCase().replace(/[-_]/g, ""));

  function inspect(obj: any) {
    if (!obj || typeof obj !== "object") return;
    if (Array.isArray(obj)) {
      for (const item of obj) inspect(item);
      return;
    }
    for (const key of Object.keys(obj)) {
      const lowerKey = key.toLowerCase().replace(/[-_]/g, "");
      for (const banned of normalizedBanned) {
        if (lowerKey === banned || lowerKey.includes(banned)) {
          found.push(key);
        }
      }
      inspect(obj[key]);
    }
  }

  inspect(data);
  return { hasBanned: found.length > 0, bannedFields: Array.from(new Set(found)) };
}

// 6. Zero-PII QR Code Generator & Parser (PRD Section 8.2, Gate G6)
export interface ZeroPiiQrPayload {
  prereg_id: string;
  booking_ref: string;
  checksum: string;
}

export function createZeroPiiQrPayload(
  preregId: string,
  bookingRef: string,
  checksum?: string,
): ZeroPiiQrPayload {
  const cs =
    checksum ||
    (preregId.slice(0, 4) + bookingRef.slice(0, 4)).toUpperCase();
  return {
    prereg_id: preregId,
    booking_ref: bookingRef,
    checksum: cs,
  };
}

export function generateZeroPiiQrPayload(
  preregId: string,
  bookingRef: string,
  checksum?: string,
): string {
  const payload = createZeroPiiQrPayload(preregId, bookingRef, checksum);
  return JSON.stringify(payload);
}

export function parseZeroPiiQrPayload(raw: string): ZeroPiiQrPayload | null {
  try {
    const parsed = JSON.parse(raw);
    if (parsed && parsed.prereg_id && parsed.booking_ref && parsed.checksum) {
      // Gate G6 Verification: strictly ensure no name, phone, age, or clinical fields exist
      const keys = Object.keys(parsed);
      const allowedKeys = new Set(["prereg_id", "booking_ref", "checksum"]);
      for (const k of keys) {
        if (!allowedKeys.has(k)) return null;
      }
      return parsed as ZeroPiiQrPayload;
    }
    return null;
  } catch {
    return null;
  }
}

export function parseAndValidateZeroPiiQr(raw: string): { valid: boolean; payload?: ZeroPiiQrPayload } {
  const payload = parseZeroPiiQrPayload(raw);
  return { valid: !!payload, payload: payload || undefined };
}

// 7. Split Numeric Vitals Bounds Table (PRD Section 7.2)
export const VITALS_BOUNDS = {
  systolic_bp: { min: 70, max: 220, unit: "mmHg", label: "Systolic BP" },
  diastolic_bp: { min: 40, max: 130, unit: "mmHg", label: "Diastolic BP" },
  pulse_bpm: { min: 40, max: 180, unit: "bpm", label: "Pulse" },
  temperature_c: { min: 35.0, max: 42.0, unit: "°C", label: "Temperature" },
  spo2_percent: { min: 70, max: 100, unit: "%", label: "SpO2" },
  weight_kg: { min: 2.0, max: 300.0, unit: "kg", label: "Weight" },
  height_cm: { min: 40.0, max: 250.0, unit: "cm", label: "Height" },
  random_blood_sugar_mg_dl: { min: 40, max: 600, unit: "mg/dL", label: "RBS" },
};

export function validateVitals(
  vitals: Record<string, number | null | undefined>,
): { isValid: boolean; errors: Record<string, string> } {
  const errors: Record<string, string> = {};

  if (vitals.systolic_bp != null && vitals.diastolic_bp != null) {
    if (vitals.systolic_bp <= vitals.diastolic_bp) {
      errors.bp_logic = "Systolic BP must be greater than diastolic BP";
    }
  }

  for (const [key, bounds] of Object.entries(VITALS_BOUNDS)) {
    const val = vitals[key];
    if (val != null) {
      if (val < bounds.min || val > bounds.max) {
        errors[key] = `${bounds.label} must be between ${bounds.min} and ${bounds.max} ${bounds.unit}`;
      }
    }
  }

  return { isValid: Object.keys(errors).length === 0, errors };
}
