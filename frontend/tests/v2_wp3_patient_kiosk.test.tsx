import { describe, it, expect } from "vitest";
import {
  validatePhone,
  validateBookingRef,
  generateBookingReference,
  validateUhid,
  checkForBannedFields,
  validateAge,
  createZeroPiiQrPayload,
  parseAndValidateZeroPiiQr,
} from "../../packages/shared-validation/src/index";
import {
  SUPPORTED_LANGUAGES,
  SHARED_TRANSLATIONS,
} from "../../packages/shared-i18n/src/index";

describe("V2-WP3: Patient Application & Multi-language Kiosk Intake (Frontend Test Suite)", () => {
  // 1. AUD-09: 4 Languages & Audio transcripts under 15 words
  it("AUD-09: verifies all 4 supported languages and audio prompts under 15 words", () => {
    const langCodes = SUPPORTED_LANGUAGES.map((l) => l.code);
    expect(langCodes).toEqual(["en", "kn", "hi", "mr"]);

    // Check hospital title in all 4 languages
    expect(SHARED_TRANSLATIONS["hospital.name"]["en"]).toBe("AyurSutra Ayurvedic Hospital");
    expect(SHARED_TRANSLATIONS["hospital.name"]["kn"]).toBe("ಆಯುರ್‌ಸೂತ್ರ ಆಯುರ್ವೇದ ಆಸ್ಪತ್ರೆ");
    expect(SHARED_TRANSLATIONS["hospital.name"]["hi"]).toBe("आयुर्सूत्र आयुर्वेदिक अस्पताल");
    expect(SHARED_TRANSLATIONS["hospital.name"]["mr"]).toBe("आयुर्सूत्र आयुर्वेदिक रुग्णालय");

    // Check audio prompts length constraint (< 15 words)
    const audioKeys = Object.keys(SHARED_TRANSLATIONS).filter(
      (k) => k.startsWith("audio.") || k.includes("audio")
    );
    expect(audioKeys.length).toBeGreaterThan(0);

    audioKeys.forEach((k) => {
      SUPPORTED_LANGUAGES.forEach((lang) => {
        const text = SHARED_TRANSLATIONS[k]?.[lang.code];
        if (text) {
          const wordCount = text.trim().split(/\s+/).length;
          expect(wordCount).toBeLessThanOrEqual(15);
        }
      });
    });
  });

  // 2. AUD-10: Phone number regex ^[6-9][0-9]{9}$
  it("AUD-10: Indian mobile phone regex strictly validates 10 digits starting with 6-9", () => {
    expect(validatePhone("9876543210")).toBe(true);
    expect(validatePhone("8123456789")).toBe(true);
    expect(validatePhone("7000000001")).toBe(true);
    expect(validatePhone("6999999999")).toBe(true);

    // Invalid numbers
    expect(validatePhone("5999999999")).toBe(false); // starts with 5
    expect(validatePhone("0987654321")).toBe(false); // starts with 0
    expect(validatePhone("987654321")).toBe(false); // 9 digits
    expect(validatePhone("98765432101")).toBe(false); // 11 digits
    expect(validatePhone("98765abcde")).toBe(false); // non-numeric
  });

  // 3. AUD-11: Banned Demographic Fields Hard Stop
  it("AUD-11: detector catches Aadhaar, caste, or religion anywhere in object hierarchy", () => {
    // Valid demographic payload
    const validData = {
      name: "Basavaraja Gowda",
      age: 45,
      gender: "male",
      address: {
        state: "Karnataka",
        district: "Hassan",
        taluka: "Hassan",
        village: "Alur",
      },
    };
    expect(checkForBannedFields(validData).hasBanned).toBe(false);

    // Banned variations
    expect(checkForBannedFields({ ...validData, aadhaar: "1234 5678 9012" }).hasBanned).toBe(true);
    expect(checkForBannedFields({ ...validData, aadhar: "1234 5678 9012" }).hasBanned).toBe(true);
    expect(checkForBannedFields({ ...validData, caste: "General" }).hasBanned).toBe(true);
    expect(checkForBannedFields({ ...validData, caste_category: "OBC" }).hasBanned).toBe(true);
    expect(checkForBannedFields({ ...validData, religion: "Hindu" }).hasBanned).toBe(true);
    expect(checkForBannedFields({ ...validData, uidai_number: "123456789012" }).hasBanned).toBe(true);

    // Nested banned field
    const nestedBanned = {
      patient: {
        demographics: {
          religious_belief: "None",
        },
      },
    };
    expect(checkForBannedFields(nestedBanned).hasBanned).toBe(true);
  });

  // 4. AUD-12: Booking Reference Format & Generation
  it("AUD-12: validates 6-character booking reference alphabet ACDEFGHJKMNPQRTUVWXY2346789", () => {
    // Allowed characters (31 alphabet: includes 2,3,4,6,7,8,9 and excludes B,I,L,O,S,Z,0,1,5)
    expect(validateBookingRef("ACD234")).toBe(true);
    expect(validateBookingRef("WXY678")).toBe(true); // '8' is in alphabet
    expect(validateBookingRef("WXY679")).toBe(true);

    // Excluded letters: B, I, L, O, S, Z, 0, 1, 5
    expect(validateBookingRef("ABC234")).toBe(false); // 'B'
    expect(validateBookingRef("AIC234")).toBe(false); // 'I'
    expect(validateBookingRef("ALC234")).toBe(false); // 'L'
    expect(validateBookingRef("AOC234")).toBe(false); // 'O'
    expect(validateBookingRef("ASC234")).toBe(false); // 'S'
    expect(validateBookingRef("AZC234")).toBe(false); // 'Z'
    expect(validateBookingRef("ACD034")).toBe(false); // '0'
    expect(validateBookingRef("ACD134")).toBe(false); // '1'
    expect(validateBookingRef("ACD534")).toBe(false); // '5'

    // Generated booking references always pass validation
    for (let i = 0; i < 20; i++) {
      const generated = generateBookingReference();
      expect(generated).toHaveLength(6);
      expect(validateBookingRef(generated)).toBe(true);
    }
  });

  // 5. AUD-12: Zero-PII QR Code Payload Verification
  it("AUD-12: QR payload contains strictly prereg_id, booking_ref, checksum, and zero PII", () => {
    const preregId = "550e8400-e29b-41d4-a716-446655440000";
    const bookingRef = "ACD234";

    const qrPayload = createZeroPiiQrPayload(preregId, bookingRef);
    expect(qrPayload.prereg_id).toBe(preregId);
    expect(qrPayload.booking_ref).toBe(bookingRef);
    expect(qrPayload.checksum).toBeDefined();

    // Verify parser
    const parsed = parseAndValidateZeroPiiQr(JSON.stringify(qrPayload));
    expect(parsed.valid).toBe(true);
    expect(parsed.payload?.prereg_id).toBe(preregId);
    expect(parsed.payload?.booking_ref).toBe(bookingRef);

    // Strict PII absence check
    const rawString = JSON.stringify(qrPayload);
    expect(rawString).not.toContain("name");
    expect(rawString).not.toContain("phone");
    expect(rawString).not.toContain("age");
    expect(rawString).not.toContain("gender");
    expect(rawString).not.toContain("diagnosis");
    expect(rawString).not.toContain("uhid");
  });

  // 6. Age bounds (0 to 120)
  it("validates age bounds strictly between 0 and 120", () => {
    expect(validateAge(0)).toBe(true);
    expect(validateAge(45)).toBe(true);
    expect(validateAge(120)).toBe(true);
    expect(validateAge(-1)).toBe(false);
    expect(validateAge(121)).toBe(false);
    expect(validateAge(NaN)).toBe(false);
  });

  // 7. Verhoeff UHID integration
  it("validates Verhoeff check-digit on UHID AS-XXXXXXXC", () => {
    expect(validateUhid("AS-00000017")).toBe(true);
    expect(validateUhid("AS-10000006")).toBe(true);
    expect(validateUhid("AS-00000018")).toBe(false); // Invalid check digit
    expect(validateUhid("AS-12345674")).toBe(false);
  });
});
