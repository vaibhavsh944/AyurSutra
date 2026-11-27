/**
 * AyurSutra Shared Multilingual Internationalization (i18n) Catalogs.
 *
 * Implements PRD Section 6.7, Section 8, and Section 12.1 (V2-WP3):
 * - 4 screen languages: English (en), Kannada (kn), Hindi (hi), Marathi (mr).
 * - Short sentences under 15 words for patient comprehension.
 * - Complete coverage for DPDP 4-choice consent, minor guardian flow, registration,
 *   audio mode prompts, and rights & grievances.
 */

export interface LanguageOption {
  code: "en" | "kn" | "hi" | "mr";
  name: string;
  nativeName: string;
}

export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: "en", name: "English", nativeName: "English" },
  { code: "kn", name: "Kannada", nativeName: "ಕನ್ನಡ" },
  { code: "hi", name: "Hindi", nativeName: "हिन्दी" },
  { code: "mr", name: "Marathi", nativeName: "मराठी" },
];

export const SHARED_TRANSLATIONS: Record<string, Record<string, string>> = {
  // Hospital Branding & Common
  "hospital.name": {
    en: "AyurSutra Ayurvedic Hospital",
    kn: "ಆಯುರ್‌ಸೂತ್ರ ಆಯುರ್ವೇದ ಆಸ್ಪತ್ರೆ",
    hi: "आयुर्सूत्र आयुर्वेदिक अस्पताल",
    mr: "आयुर्सूत्र आयुर्वेदिक रुग्णालय",
  },
  "hospital.tagline": {
    en: "Traditional Healing with Modern Clinical Safety",
    kn: "ಆಧುನಿಕ ಸುರಕ್ಷತೆಯೊಂದಿಗೆ ಸಾಂಪ್ರದಾಯಿಕ ಚಿಕಿತ್ಸೆ",
    hi: "आधुनिक सुरक्षा के साथ पारंपरिक उपचार",
    mr: "आधुनिक सुरक्षिततेसह पारंपारिक उपचार",
  },
  "common.language": {
    en: "Language",
    kn: "ಭಾಷೆ",
    hi: "भाषा",
    mr: "भाषा",
  },
  "common.audio_mode": {
    en: "Audio Mode (Pictures and Voice)",
    kn: "ಧ್ವನಿ ಮೋಡ್ (ಚಿತ್ರಗಳು ಮತ್ತು ಧ್ವನಿ)",
    hi: "ऑडियो मोड (चित्र और आवाज़)",
    mr: "ऑडिओ मोड (चित्रे आणि आवाज)",
  },
  "common.play_audio": {
    en: "Play Voice Guidance",
    kn: "ಧ್ವನಿ ಮಾರ್ಗದರ್ಶನ ಆಲಿಸಿ",
    hi: "ध्वनि मार्गदर्शन सुनें",
    mr: "आवाज मार्गदर्शन ऐका",
  },
  "common.next": {
    en: "Next",
    kn: "ಮುಂದೆ",
    hi: "आगे",
    mr: "पुढे",
  },
  "common.back": {
    en: "Back",
    kn: "ಹಿಂದೆ",
    hi: "पीछे",
    mr: "मागे",
  },
  "common.submit": {
    en: "Submit",
    kn: "ಸಲ್ಲಿಸಿ",
    hi: "जमा करें",
    mr: "सादर करा",
  },
  "common.cancel": {
    en: "Cancel",
    kn: "ರದ್ದುಮಾಡಿ",
    hi: "रद्द करें",
    mr: "रद्द करा",
  },
  "common.required": {
    en: "Required",
    kn: "ಅಗತ್ಯ",
    hi: "आवश्यक",
    mr: "आवश्यक",
  },
  "common.optional": {
    en: "Optional",
    kn: "ಐಚ್ಛಿಕ",
    hi: "वैकल्पिक",
    mr: "पर्यायी",
  },
  "common.loading": {
    en: "Updating...",
    kn: "ನವೀಕರಿಸಲಾಗುತ್ತಿದೆ...",
    hi: "अपडेट हो रहा है...",
    mr: "अपडेट होत आहे...",
  },

  // Auth & Family
  "auth.mobile_title": {
    en: "Patient Mobile Verification",
    kn: "ರೋಗಿಯ ಮೊಬೈಲ್ ಪರಿಶೀಲನೆ",
    hi: "मरीज़ मोबाइल सत्यापन",
    mr: "रुग्ण मोबाईल पडताळणी",
  },
  "auth.mobile_subtitle": {
    en: "Enter your 10-digit mobile number to begin",
    kn: "ಪ್ರಾರಂಭಿಸಲು ನಿಮ್ಮ ೧೦-ಅಂಕಿಯ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ನಮೂದಿಸಿ",
    hi: "आरंभ करने के लिए अपना १० अंकों का मोबाइल नंबर दर्ज करें",
    mr: "सुरू करण्यासाठी तुमचा १० अंकी मोबाईल नंबर प्रविष्ट करा",
  },
  "auth.mobile_label": {
    en: "Mobile Number",
    kn: "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
    hi: "मोबाइल नंबर",
    mr: "मोबाईल नंबर",
  },
  "auth.send_otp": {
    en: "Send OTP",
    kn: "ಒಟಿಪಿ ಕಳುಹಿಸಿ",
    hi: "ओटीपी भेजें",
    mr: "ओटीपी पाठवा",
  },
  "auth.otp_label": {
    en: "Enter 6-Digit OTP",
    kn: "೬-ಅಂಕಿಯ ಒಟಿಪಿ ನಮೂದಿಸಿ",
    hi: "६-अंकों का ओटीपी दर्ज करें",
    mr: "६-अंकी ओटीपी प्रविष्ट करा",
  },
  "auth.verify_otp": {
    en: "Verify & Enter",
    kn: "ಪರಿಶೀಲಿಸಿ ಪ್ರವೇಶಿಸಿ",
    hi: "सत्यापित करें और प्रवेश करें",
    mr: "सत्यापित करा आणि प्रवेश करा",
  },
  "auth.guest_kiosk": {
    en: "Lobby Kiosk Quick Start",
    kn: "ಲಾಬಿ ಕಿಯೋಸ್ಕ್ ತ್ವರಿತ ಆರಂಭ",
    hi: "लॉबी कियोस्क त्वरित शुरुआत",
    mr: "लॉबी किऑस्क त्वरित सुरुवात",
  },

  // Family Management
  "family.title": {
    en: "Select or Add Family Member",
    kn: "ಕುಟುಂಬದ ಸದಸ್ಯರನ್ನು ಆಯ್ಕೆಮಾಡಿ ಅಥವಾ ಸೇರಿಸಿ",
    hi: "परिवार के सदस्य को चुनें या जोड़ें",
    mr: "कुटुंबातील सदस्याची निवड करा किंवा जोडा",
  },
  "family.add_member": {
    en: "Register New Member",
    kn: "ಹೊಸ ಸದಸ್ಯರನ್ನು ನೋಂದಾಯಿಸಿ",
    hi: "नया सदस्य पंजीकृत करें",
    mr: "नवीन सदस्य नोंदणी करा",
  },
  "family.select_member": {
    en: "Book Visit for this Member",
    kn: "ಈ ಸದಸ್ಯರಿಗೆ ಭೇಟಿ ಕಾಯ್ದಿರಿಸಿ",
    hi: "इस सदस्य के लिए भेंट बुक करें",
    mr: "या सदस्यासाठी भेट बुक करा",
  },
  "family.self": {
    en: "Self",
    kn: "ಸ್ವತಃ",
    hi: "स्वयं",
    mr: "स्वतः",
  },
  "family.spouse": {
    en: "Spouse",
    kn: "ಪತಿ/ಪತ್ನಿ",
    hi: "पति/पत्नी",
    mr: "पती/पत्नी",
  },
  "family.child": {
    en: "Child",
    kn: "ಮಗು",
    hi: "बच्चा",
    mr: "मुलगा/मुलगी",
  },
  "family.parent": {
    en: "Parent",
    kn: "ತಂದೆ/ತಾಯಿ",
    hi: "माता/पिता",
    mr: "आई/वडील",
  },
  "family.other": {
    en: "Other",
    kn: "ಇತರ",
    hi: "अन्य",
    mr: "इतर",
  },

  // Self Registration Form
  "reg.full_name": {
    en: "Full Name (as pronounced)",
    kn: "ಪೂರ್ಣ ಹೆಸರು",
    hi: "पूरा नाम",
    mr: "पूर्ण नाव",
  },
  "reg.guardian_name_optional": {
    en: "Father or Husband Name (optional)",
    kn: "ತಂದೆ ಅಥವಾ ಪತಿಯ ಹೆಸರು (ಐಚ್ಛಿಕ)",
    hi: "पिता या पति का नाम (वैकल्पिक)",
    mr: "वडील किंवा पतीचे नाव (पर्यायी)",
  },
  "reg.gender": {
    en: "Gender",
    kn: "ಲಿಂಗ",
    hi: "लिंग",
    mr: "लिंग",
  },
  "reg.gender_male": {
    en: "Male",
    kn: "ಪುರುಷ",
    hi: "पुरुष",
    mr: "पुरुष",
  },
  "reg.gender_female": {
    en: "Female",
    kn: "ಮಹಿಳೆ",
    hi: "महिला",
    mr: "स्त्री",
  },
  "reg.gender_other": {
    en: "Other",
    kn: "ಇತರ",
    hi: "अन्य",
    mr: "इतर",
  },
  "reg.dob_or_age": {
    en: "Age in Years (0–120)",
    kn: "ವಯಸ್ಸು (ವರ್ಷಗಳು ೦–೧೨೦)",
    hi: "उम्र (०–१२० वर्ष)",
    mr: "वय (०–१२० वर्षे)",
  },
  "reg.state": {
    en: "State",
    kn: "ರಾಜ್ಯ",
    hi: "राज्य",
    mr: "राज्य",
  },
  "reg.district": {
    en: "District",
    kn: "ಜಿಲ್ಲೆ",
    hi: "ज़िला",
    mr: "जिल्हा",
  },
  "reg.taluka": {
    en: "Taluka / Tehsil",
    kn: "ತಾಲೂಕು",
    hi: "तहसील",
    mr: "तालुका",
  },
  "reg.village": {
    en: "Village or City",
    kn: "ಗ್ರಾಮ ಅಥವಾ ನಗರ",
    hi: "गाँव या शहर",
    mr: "गाव किंवा शहर",
  },
  "reg.attendant_header": {
    en: "Accompanying Attendant (Required under 18 or over 65)",
    kn: "ಜೊತೆಗಿರುವ ಸಹಾಯಕ (೧೮ ಕ್ಕಿಂತ ಕಡಿಮೆ ಅಥವಾ ೬೫ ಕ್ಕಿಂತ ಹೆಚ್ಚು ವಯಸ್ಸಿನವರಿಗೆ ಅಗತ್ಯ)",
    hi: "साथ आने वाले सहायक (१८ से कम या ६५ से अधिक आयु के लिए आवश्यक)",
    mr: "सोबत असणारे मदतनीस (१८ पेक्षा कमी किंवा ६५ पेक्षा जास्त वयासाठी आवश्यक)",
  },
  "reg.attendant_name": {
    en: "Attendant Name",
    kn: "ಸಹಾಯಕರ ಹೆಸರು",
    hi: "सहायक का नाम",
    mr: "मदतनीसाचे नाव",
  },
  "reg.attendant_relation": {
    en: "Relationship to Patient",
    kn: "ರೋಗಿಯೊಂದಿಗಿನ ಸಂಬಂಧ",
    hi: "मरीज़ से संबंध",
    mr: "रुग्णाशी नाते",
  },
  "reg.attendant_phone": {
    en: "Attendant Phone Number",
    kn: "ಸಹಾಯಕರ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
    hi: "सहायक का मोबाइल नंबर",
    mr: "मदतनीसाचा मोबाईल नंबर",
  },
  "reg.returning_patient": {
    en: "Returning Patient with UHID",
    kn: "ಆಸ್ಪತ್ರೆ ಸಂಖ್ಯೆ (UHID) ಹೊಂದಿರುವ ರೋಗಿ",
    hi: "अस्पताल संख्या (UHID) वाले मरीज़",
    mr: "रुग्णालय क्रमांक (UHID) असलेले रुग्ण",
  },
  "reg.enter_uhid": {
    en: "Enter Hospital UHID (e.g. AS-00000017)",
    kn: "ಯುಹೆಚ್‌ಐಡಿ ನಮೂದಿಸಿ (ಉದಾ: AS-00000017)",
    hi: "यूएचआईडी दर्ज करें (उदा: AS-00000017)",
    mr: "यूएचआयडी प्रविष्ट करा (उदा: AS-00000017)",
  },

  // DPDP Consent Itemised Notice (PRD Section 8.2)
  "dpdp.title": {
    en: "Digital Personal Data Protection (DPDP) Privacy Notice",
    kn: "ಡಿಜಿಟಲ್ ವೈಯಕ್ತಿಕ ದತ್ತಾಂಶ ರಕ್ಷಣೆ (DPDP) ಗೌಪ್ಯತಾ ಸೂಚನೆ",
    hi: "डिजिटल व्यक्तिगत डेटा संरक्षण (DPDP) गोपनीयता सूचना",
    mr: "डिजिटल वैयक्तिक डेटा संरक्षण (DPDP) गोपनीयता सूचना",
  },
  "dpdp.instruction": {
    en: "Please review and tick each choice below. Mandatory choices are required for treatment.",
    kn: "ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಆಯ್ಕೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ. ಚಿಕಿತ್ಸೆಗೆ ಕಡ್ಡಾಯ ಆಯ್ಕೆಗಳು ಅಗತ್ಯವಾಗಿವೆ.",
    hi: "कृपया नीचे दिए गए विकल्पों की समीक्षा करें। उपचार के लिए अनिवार्य विकल्प आवश्यक हैं।",
    mr: "कृपया खालील पर्यायांचे पुनरावलोकन करा. उपचारासाठी अनिवार्य पर्याय आवश्यक आहेत.",
  },
  "dpdp.c1_label": {
    en: "1. General Treatment Consent (Mandatory)",
    kn: "೧. ಸಾಮಾನ್ಯ ಚಿಕಿತ್ಸೆ ಸಮ್ಮತಿ (ಕಡ್ಡಾಯ)",
    hi: "१. सामान्य उपचार सहमति (अनिवार्य)",
    mr: "१. सामान्य उपचार संमती (अनिवार्य)",
  },
  "dpdp.c1_desc": {
    en: "I agree to receive Ayurvedic examination, pulse diagnosis, and recommended clinical care at this hospital.",
    kn: "ಈ ಆಸ್ಪತ್ರೆಯಲ್ಲಿ ಆಯುರ್ವೇದ ಪರೀಕ್ಷೆ, ನಾಡಿ ಪರೀಕ್ಷೆ ಮತ್ತು ಶಿಫಾರಸು ಮಾಡಿದ ಚಿಕಿತ್ಸೆಯನ್ನು ಪಡೆಯಲು ನಾನು ಒಪ್ಪುತ್ತೇನೆ.",
    hi: "मैं इस अस्पताल में आयुर्वेदिक परीक्षण, नाड़ी परीक्षा और अनुशंसित देखभाल प्राप्त करने के लिए सहमत हूँ।",
    mr: "मी या रुग्णालयात आयुर्वेदिक तपासणी, नाडी परीक्षा आणि शिफारस केलेले उपचार घेण्यास सहमत आहे.",
  },
  "dpdp.c2_label": {
    en: "2. Health Records Processing Notice (Mandatory)",
    kn: "೨. ಆರೋಗ್ಯ ದಾಖಲೆಗಳ ಪ್ರಕ್ರಿಯೆ ಸೂಚನೆ (ಕಡ್ಡಾಯ)",
    hi: "२. स्वास्थ्य रिकॉर्ड प्रसंस्करण सूचना (अनिवार्य)",
    mr: "२. आरोग्य नोंदी प्रक्रिया सूचना (अनिवार्य)",
  },
  "dpdp.c2_desc": {
    en: "I consent to the secure storage of my consultation records, vitals, and prescriptions for continuous healthcare.",
    kn: "ನಿರಂತರ ಆರೈಕೆಗಾಗಿ ನನ್ನ ಚಿಕಿತ್ಸಾ ದಾಖಲೆಗಳು, ನಾಡಿ ಮತ್ತು ಔಷಧಿ ಪಟ್ಟಿಗಳನ್ನು ಸುರಕ್ಷಿತವಾಗಿ ಸಂಗ್ರಹಿಸಲು ಒಪ್ಪುತ್ತೇನೆ.",
    hi: "निरंतर देखभाल के लिए मेरे परामर्श रिकॉर्ड, वाइटल्स और नुस्खों के सुरक्षित भंडारण की सहमति देता हूँ।",
    mr: "सतत उपचारासाठी माझ्या तपासणी नोंदी आणि औषधांच्या सुरक्षित साठवणुकीस मी संमती देतो.",
  },
  "dpdp.c3_label": {
    en: "3. Appointment Reminders via SMS/WhatsApp (Optional)",
    kn: "೩. ಎಸ್ಎಂಎಸ್/ವಾಟ್ಸಾಪ್ ಜ್ಞಾಪನೆಗಳು (ಐಚ್ಛಿಕ)",
    hi: "३. एसएमएस/व्हाट्सएप अनुस्मारक (वैकल्पिक)",
    mr: "३. एसएमएस/व्हॉट्सअॅप स्मरणपत्रे (पर्यायी)",
  },
  "dpdp.c3_desc": {
    en: "Send me timely reminders for upcoming therapy sessions and medicine refills.",
    kn: "ಮುಂದಿನ ಥೆರಪಿ ಮತ್ತು ಔಷಧಿ ನವೀಕರಣಕ್ಕಾಗಿ ನನಗೆ ಸಮಯೋಚಿತ ಜ್ಞಾಪನೆಗಳನ್ನು ಕಳುಹಿಸಿ.",
    hi: "आगामी थेरेपी सत्रों और दवा रीफिल के लिए मुझे समय पर अनुस्मारक भेजें।",
    mr: "पुढील थेरपी सत्रांसाठी आणि औषधांसाठी मला वेळेवर स्मरणपत्रे पाठवा.",
  },
  "dpdp.c4_label": {
    en: "4. Anonymized Research & AI Improvement (Optional)",
    kn: "೪. ಅನಾಮಧೇಯ ಸಂಶೋಧನೆ ಮತ್ತು ಎಐ ಸುಧಾರಣೆ (ಐಚ್ಛಿಕ)",
    hi: "४. अज्ञात अनुसंधान और एआई सुधार (वैकल्पिक)",
    mr: "४. निनावी संशोधन आणि एआय सुधारणा (पर्यायी)",
  },
  "dpdp.c4_desc": {
    en: "Use de-identified health data to improve treatments. Saying No does not affect your care in any way.",
    kn: "ಚಿಕಿತ್ಸೆ ಸುಧಾರಿಸಲು ಹೆಸರು ರಹಿತ ದತ್ತಾಂಶ ಬಳಸಬಹುದು. ಇಲ್ಲ ಎಂದು ಹೇಳುವುದು ನಿಮ್ಮ ಆರೈಕೆಯನ್ನು ಬಾಧಿಸುವುದಿಲ್ಲ.",
    hi: "उपचार सुधारने के लिए नाम-रहित डेटा का उपयोग करें। मना करने से आपकी देखभाल पर कोई असर नहीं पड़ेगा।",
    mr: "उपचार सुधारण्यासाठी नाव नसलेला डेटा वापरणे. नकार दिल्यास आपल्या उपचारावर कोणताही परिणाम होणार नाही.",
  },

  // Minor Guardian Section
  "dpdp.minor_heading": {
    en: "Guardian Declaration for Minor Patient (Under 18)",
    kn: "ಅಪ್ರಾಪ್ತ ರೋಗಿಗೆ ಪೋಷಕರ ಘೋಷಣೆ (೧೮ ಕ್ಕಿಂತ ಕಡಿಮೆ)",
    hi: "नाबालिग मरीज़ के लिए अभिभावक घोषणा (१८ वर्ष से कम)",
    mr: "अल्पवयीन रुग्णासाठी पालकांची घोषणा (१८ पेक्षा कमी)",
  },
  "dpdp.guardian_name": {
    en: "Guardian Full Name",
    kn: "ಪೋಷಕರ ಪೂರ್ಣ ಹೆಸರು",
    hi: "अभिभावक का पूरा नाम",
    mr: "पालकांचे पूर्ण नाव",
  },
  "dpdp.guardian_relation": {
    en: "Relationship to Minor",
    kn: "ಮಗುವಿನೊಂದಿಗಿನ ಸಂಬಂಧ",
    hi: "बच्चे से संबंध",
    mr: "मुलाशी नाते",
  },
  "dpdp.guardian_confirm": {
    en: "I confirm that I am the legal guardian and consent on behalf of the minor.",
    kn: "ನಾನು ಕಾನೂನುಬದ್ಧ ಪೋಷಕನಾಗಿದ್ದೇನೆ ಮತ್ತು ಮಗುವಿನ ಪರವಾಗಿ ಸಮ್ಮತಿಸುತ್ತೇನೆ.",
    hi: "मैं पुष्टि करता हूँ कि मैं कानूनी अभिभावक हूँ और बच्चे की ओर से सहमति देता हूँ।",
    mr: "मी पुष्टी करतो की मी कायदेशीर पालक आहे आणि मुलाच्या वतीने संमती देत आहे.",
  },

  // Visit Pre-booking
  "booking.title": {
    en: "Book OPD Consultation",
    kn: "ಒಪಿಡಿ ಸಮಾಲೋಚನೆ ಕಾಯ್ದಿರಿಸಿ",
    hi: "ओपीडी परामर्श बुक करें",
    mr: "ओपीडी सल्लामसलत बुक करा",
  },
  "booking.department": {
    en: "Select Clinical Department",
    kn: "ಕ್ಲಿನಿಕಲ್ ವಿಭಾಗವನ್ನು ಆಯ್ಕೆಮಾಡಿ",
    hi: "चिकित्सा विभाग चुनें",
    mr: "वैद्यकीय विभाग निवडा",
  },
  "booking.date": {
    en: "Preferred Date (Next 14 Days)",
    kn: "ಆದ್ಯತೆಯ ದಿನಾಂಕ (ಮುಂದಿನ ೧೪ ದಿನಗಳು)",
    hi: "पसंदीदा तारीख (अगले १४ दिन)",
    mr: "पसंतीची तारीख (पुढील १४ दिवस)",
  },
  "booking.symptom_category": {
    en: "Primary Health Concern (Optional)",
    kn: "ಮುಖ್ಯ ಆರೋಗ್ಯ ಸಮಸ್ಯೆ (ಐಚ್ಛಿಕ)",
    hi: "मुख्य स्वास्थ्य चिंता (वैकल्पिक)",
    mr: "मुख्य आरोग्य समस्या (पर्यायी)",
  },
  "booking.submit_and_pass": {
    en: "Confirm & Generate Intake Pass",
    kn: "ದೃಢೀಕರಿಸಿ ಮತ್ತು ಪಾಸ್ ಪಡೆಯಿರಿ",
    hi: "पुष्टि करें और इनटेक पास प्राप्त करें",
    mr: "निश्चित करा आणि इनटेक पास मिळवा",
  },

  // Zero-PII Digital Pass
  "pass.title": {
    en: "Hospital Check-In Pass",
    kn: "ಆಸ್ಪತ್ರೆ ಚೆಕ್-ಇನ್ ಪಾಸ್",
    hi: "अस्पताल चेक-इन पास",
    mr: "रुग्णालय चेक-इन पास",
  },
  "pass.booking_ref": {
    en: "Booking Reference",
    kn: "ಬುಕಿಂಗ್ ಉಲ್ಲೇಖ",
    hi: "बुकिंग संदर्भ",
    mr: "बुकिंग संदर्भ",
  },
  "pass.scan_instruction": {
    en: "Show this QR code at Hospital Reception for instant priority verification",
    kn: "ತ್ವರಿತ ಪರಿಶೀಲನೆಗಾಗಿ ಆಸ್ಪತ್ರೆಯ ಸ್ವಾಗತ ಕೌಂಟರ್‌ನಲ್ಲಿ ಈ ಕ್ಯೂಆರ್ ಕೋಡ್ ತೋರಿಸಿ",
    hi: "त्वरित सत्यापन के लिए अस्पताल के रिसेप्शन पर यह क्यूआर कोड दिखाएं",
    mr: "त्वरित पडताळणीसाठी रुग्णालयाच्या स्वागत कक्षात हा क्यूआर कोड दाखवा",
  },
  "pass.zero_pii_notice": {
    en: "Privacy Protected: This QR code contains zero personal or clinical data.",
    kn: "ಗೌಪ್ಯತೆ ರಕ್ಷಿತ: ಈ ಕ್ಯೂಆರ್ ಕೋಡ್ ಯಾವುದೇ ವೈಯಕ್ತಿಕ ಅಥವಾ ಕ್ಲಿನಿಕಲ್ ಡೇಟಾವನ್ನು ಒಳಗೊಂಡಿಲ್ಲ.",
    hi: "गोपनीयता सुरक्षित: इस क्यूआर कोड में कोई व्यक्तिगत या चिकित्सीय डेटा नहीं है।",
    mr: "गोपनीयता संरक्षित: या क्यूआर कोडमध्ये कोणताही वैयक्तिक किंवा वैद्यकीय डेटा नाही.",
  },

  // Live Token & Queue
  "token.title": {
    en: "Live Token Status",
    kn: "ಲೈವ್ ಟೋಕನ್ ಸ್ಥಿತಿ",
    hi: "लाइव टोकन स्थिति",
    mr: "थेट टोकन स्थिती",
  },
  "token.now_serving": {
    en: "Now Serving Token",
    kn: "ಈಗ ಸೇವೆ ಸಲ್ಲಿಸುತ್ತಿರುವ ಟೋಕನ್",
    hi: "वर्तमान सेवा टोकन",
    mr: "सध्या सेवा सुरू असलेला टोकन",
  },
  "token.patients_ahead": {
    en: "Patients Ahead of You",
    kn: "ನಿಮಗಿಂತ ಮುಂದಿರುವ ರೋಗಿಗಳು",
    hi: "आपसे आगे मरीज़",
    mr: "तुमच्या पुढे असलेले रुग्ण",
  },
  "token.room": {
    en: "Consultation Room",
    kn: "ಸಮಾಲೋಚನಾ ಕೊಠಡಿ",
    hi: "परामर्श कक्ष",
    mr: "सल्ला कक्ष",
  },

  // Rights & Grievance
  "rights.title": {
    en: "Patient Rights & Grievance Redressal",
    kn: "ರೋಗಿಗಳ ಹಕ್ಕುಗಳು ಮತ್ತು ಕುಂದುಕೊರತೆ ನಿವಾರಣೆ",
    hi: "मरीज़ के अधिकार एवं शिकायत निवारण",
    mr: "रुग्णांचे हक्क आणि तक्रार निवारण",
  },
  "rights.access_summary": {
    en: "Request Medical Records Summary",
    kn: "ವೈದ್ಯಕೀಯ ದಾಖಲೆಗಳ ಸಾರಾಂಶ ಕೋರಿಕೆ",
    hi: "चिकित्सा रिकॉर्ड सारांश का अनुरोध",
    mr: "वैद्यकीय नोंदी सारांश विनंती",
  },
  "rights.correction": {
    en: "Request Demographic Data Correction",
    kn: "ವೈಯಕ್ತಿಕ ಮಾಹಿತಿ ತಿದ್ದುಪಡಿ ಕೋರಿಕೆ",
    hi: "व्यक्तिगत डेटा सुधार का अनुरोध",
    mr: "वैयक्तिक माहिती दुरुस्ती विनंती",
  },
  "rights.withdraw_consent": {
    en: "Withdraw Optional Consent (Research/SMS)",
    kn: "ಐಚ್ಛಿಕ ಸಮ್ಮತಿ ಹಿಂಪಡೆಯಿರಿ (ಸಂಶೋಧನೆ/ಎಸ್ಎಂಎಸ್)",
    hi: "वैकल्पिक सहमति वापस लें (अनुसंधान/एसएमएस)",
    mr: "पर्यायी संमती मागे घ्या (संशोधन/एसएमएस)",
  },
  "rights.nominate": {
    en: "Nominate Health Representative",
    kn: "ಆರೋಗ್ಯ ಪ್ರತಿನಿಧಿಯನ್ನು ನಾಮನಿರ್ದೇಶನ ಮಾಡಿ",
    hi: "स्वास्थ्य प्रतिनिधि नामित करें",
    mr: "आरोग्य प्रतिनिधी नामनिर्देशित करा",
  },
  "rights.grievance": {
    en: "Submit Hospital Service Grievance",
    kn: "ಆಸ್ಪತ್ರೆ ಸೇವಾ ಕುಂದುಕೊರತೆ ಸಲ್ಲಿಸಿ",
    hi: "अस्पताल सेवा संबंधी शिकायत दर्ज करें",
    mr: "रुग्णालय सेवेविषयी तक्रार नोंदवा",
  },
  "rights.ticket_submitted": {
    en: "Ticket Submitted Successfully",
    kn: "ಟಿಕೆಟ್ ಯಶಸ್ವಿಯಾಗಿ ಸಲ್ಲಿಸಲಾಗಿದೆ",
    hi: "शिकायत टिकट सफलतापूर्वक दर्ज की गई",
    mr: "तक्रार तिकीट यशस्वीरित्या नोंदवले गेले",
  },
  "rights.sla_notice": {
    en: "Acknowledgment within 72 hours. Statutory resolution within 30 days under DPDP rules.",
    kn: "೭೨ ಗಂಟೆಗಳಲ್ಲಿ ಸ್ವೀಕೃತಿ. ಡಿಪಿಡಿಪಿ ನಿಯಮಗಳ ಅಡಿಯಲ್ಲಿ ೩೦ ದಿನಗಳಲ್ಲಿ ಶಾಸನಬದ್ಧ ಪರಿಹಾರ.",
    hi: "७२ घंटे में पावती। डीपीडीपी नियमों के तहत ३० दिनों के भीतर वैधानिक समाधान।",
    mr: "७२ तासांत पोहोच पावती. डीपीडीपी नियमांनुसार ३० दिवसांत कायदेशीर निराकरण.",
  },
  "rights.retention_notice": {
    en: "Note: Legally mandated clinical health records are retained per statutory medical council requirements.",
    kn: "ಗಮನಿಸಿ: ಶಾಸನಬದ್ಧ ವೈದ್ಯಕೀಯ ಮಂಡಳಿಯ ನಿಯಮಗಳ ಪ್ರಕಾರ ಕ್ಲಿನಿಕಲ್ ದಾಖಲೆಗಳನ್ನು ಸಂರಕ್ಷಿಸಲಾಗುತ್ತದೆ.",
    hi: "नोट: वैधानिक चिकित्सा परिषद की आवश्यकताओं के अनुसार क्लिनिकल स्वास्थ्य रिकॉर्ड सुरक्षित रखे जाते हैं।",
    mr: "टीप: वैधानिक वैद्यकीय परिषदेच्या नियमांनुसार क्लिनिकल आरोग्य नोंदी जतन केल्या जातात.",
  },
};

// Audio Transcripts for Spoken Instructions (under 15 words, PRD Section 8.2)
export const AUDIO_TRANSCRIPTS: Record<string, Record<string, string>> = {
  mobile_input: {
    en: "Please enter your ten digit mobile number and press send code.",
    kn: "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಹತ್ತು ಅಂಕಿಯ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ನಮೂದಿಸಿ ಕೋಡ್ ಕಳುಹಿಸಿ ಒತ್ತಿ.",
    hi: "कृपया अपना दस अंकों का मोबाइल नंबर दर्ज करें और कोड भेजें दबाएं।",
    mr: "कृपया तुमचा दहा अंकी मोबाईल नंबर प्रविष्ट करा आणि कोड पाठवा दाबा.",
  },
  otp_input: {
    en: "Please enter the six digit code received on your phone and press verify.",
    kn: "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಫೋನಿಗೆ ಬಂದ ಆರು ಅಂಕಿಯ ಕೋಡ್ ನಮೂದಿಸಿ ಪರಿಶೀಲಿಸಿ ಒತ್ತಿ.",
    hi: "कृपया अपने फोन पर प्राप्त छह अंकों का कोड दर्ज करें और सत्यापित करें।",
    mr: "कृपया आपल्या फोनवर मिळालेला सहा अंकी कोड प्रविष्ट करा आणि पडताळा.",
  },
  family_select: {
    en: "Tap your name to continue or add another family member here.",
    kn: "ಮುಂದುವರಿಯಲು ನಿಮ್ಮ ಹೆಸರನ್ನು ಒತ್ತಿ ಅಥವಾ ಇನ್ನೊಬ್ಬ ಕುಟುಂಬದ ಸದಸ್ಯರನ್ನು ಇಲ್ಲಿ ಸೇರಿಸಿ.",
    hi: "आगे बढ़ने के लिए अपना नाम चुनें या परिवार के अन्य सदस्य को जोड़ें।",
    mr: "पुढे जाण्यासाठी आपले नाव निवडा किंवा कुटुंबातील इतर सदस्य जोडा.",
  },
  dpdp_consent: {
    en: "Read the privacy terms carefully. Check the mandatory boxes to receive clinical care.",
    kn: "ಗೌಪ್ಯತಾ ನಿಯಮಗಳನ್ನು ಎಚ್ಚರಿಕೆಯಿಂದ ಓದಿ. ಚಿಕಿತ್ಸೆ ಪಡೆಯಲು ಕಡ್ಡಾಯ ಪೆಟ್ಟಿಗೆಗಳನ್ನು ಗುರುತಿಸಿ.",
    hi: "गोपनीयता शर्तों को ध्यान से पढ़ें। उपचार प्राप्त करने के लिए अनिवार्य बॉक्स चुनें।",
    mr: "गोपनीयता अटी काळजीपूर्वक वाचा. उपचार मिळवण्यासाठी अनिवार्य बॉक्स निवडा.",
  },
  pass_ready: {
    en: "Your check-in pass is ready. Show this code at the hospital reception.",
    kn: "ನಿಮ್ಮ ಚೆಕ್-ಇನ್ ಪಾಸ್ ಸಿದ್ಧವಾಗಿದೆ. ಆಸ್ಪತ್ರೆಯ ಸ್ವಾಗತ ಕೌಂಟರ್‌ನಲ್ಲಿ ಈ ಕೋಡ್ ತೋರಿಸಿ.",
    hi: "आपका चेक-इन पास तैयार है। अस्पताल के रिसेप्शन पर यह कोड दिखाएं।",
    mr: "आपला चेक-इन पास तयार आहे. रुग्णालयाच्या स्वागत कक्षात हा कोड दाखवा.",
  },
};

export function t(key: string, lang: string = "en"): string {
  const catalog = SHARED_TRANSLATIONS[key];
  if (!catalog) return key;
  return catalog[lang] || catalog["en"] || key;
}

export function getAudioTranscript(key: string, lang: string = "en"): string {
  const catalog = AUDIO_TRANSCRIPTS[key];
  if (!catalog) return "";
  return catalog[lang] || catalog["en"] || "";
}
