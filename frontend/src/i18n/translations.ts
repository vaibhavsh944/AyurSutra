/**
 * AyurSutra Multilingual Internationalization (i18n) Module.
 *
 * Implements PRD Section 6.7:
 * - P0-LANG-1: Four screen languages: English, Kannada, Hindi, Marathi. Staff choose at login and it is remembered.
 * - P0-LANG-2: A missing translation shows English, never blank.
 */

export interface LanguageOption {
  code: string;
  name: string;
  nativeName: string;
}

export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: 'en', name: 'English', nativeName: 'English' },
  { code: 'kn', name: 'Kannada', nativeName: 'ಕನ್ನಡ' },
  { code: 'hi', name: 'Hindi', nativeName: 'हिन्दी' },
  { code: 'mr', name: 'Marathi', nativeName: 'मराठी' },
];

export const LANGUAGE_STORAGE_KEY = 'ayursutra_staff_language';

export const TRANSLATIONS: Record<string, Record<string, string>> = {
  'app.title': {
    en: 'AyurSutra Hospital System',
    kn: 'ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ವ್ಯವಸ್ಥೆ',
    hi: 'आयुर्सूत्र अस्पताल प्रणाली',
    mr: 'आयुर्सूत्र रुग्णालय प्रणाली',
  },
  'app.tagline': {
    en: 'LAN-First Ayurvedic & Panchakarma Management',
    kn: 'ಲ್ಯಾನ್-ಪ್ರಥಮ ಆಯುರ್ವೇದ ಮತ್ತು ಪಂಚಕರ್ಮ ನಿರ್ವಹಣೆ',
    hi: 'लैन-प्रथम आयुर्वेदिक और पंचकर्म प्रबंधन',
    mr: 'लॅन-प्रथम आयुर्वेदिक आणि पंचकर्म व्यवस्थापन',
  },
  'auth.pin': {
    en: 'Enter 6-Digit PIN',
    kn: '೬-ಅಂಕಿಯ ಪಿನ್ ನಮೂದಿಸಿ',
    hi: '६-अंकों का पिन दर्ज करें',
    mr: '६-अंकी पिन प्रविष्ट करा',
  },
  'auth.login': {
    en: 'Sign In',
    kn: 'ಲಾಗಿನ್',
    hi: 'लॉग इन',
    mr: 'लॉग इन',
  },
  'auth.logout': {
    en: 'Sign Out',
    kn: 'ಲಾಗ್ ಔಟ್',
    hi: 'लॉग आउट',
    mr: 'लॉग आउट',
  },
  'auth.switch_user': {
    en: 'Switch User',
    kn: 'ಬಳಕೆದಾರರನ್ನು ಬದಲಿಸಿ',
    hi: 'उपयोगकर्ता बदलें',
    mr: 'वापरकर्ता बदला',
  },
  'auth.device': {
    en: 'Device',
    kn: 'ಸಾಧನ',
    hi: 'उपकरण',
    mr: 'साधन',
  },
  'auth.role': {
    en: 'Role',
    kn: 'ಪಾತ್ರ',
    hi: 'भूमिका',
    mr: 'भूमिका',
  },
  'common.cancel': {
    en: 'Cancel',
    kn: 'ರದ್ದುಮಾಡಿ',
    hi: 'रद्द करें',
    mr: 'रद्द करा',
  },
  'common.confirm': {
    en: 'Confirm',
    kn: 'ಖಚಿತಪಡಿಸಿ',
    hi: 'पुष्टि करें',
    mr: 'निश्चित करा',
  },
  'common.save': {
    en: 'Save',
    kn: 'ಉಳಿಸಿ',
    hi: 'सहेजें',
    mr: 'जतन करा',
  },
  'common.emergency': {
    en: 'Emergency Access (Break-Glass)',
    kn: 'ತುರ್ತು ಪ್ರವೇಶ (ಬ್ರೇಕ್-ಗ್ಲಾಸ್)',
    hi: 'आपातकालीन पहुंच (ब्रेक-ग्लास)',
    mr: 'तातडीचा प्रवेश (ब्रेक-ग्लास)',
  },
  'common.language': {
    en: 'Language',
    kn: 'ಭಾಷೆ',
    hi: 'भाषा',
    mr: 'भाषा',
  },
  'common.sync_status': {
    en: 'Sync Status',
    kn: 'ಸಿಂಕ್ ಸ್ಥಿತಿ',
    hi: 'सिंक स्थिति',
    mr: 'समक्रमण स्थिती',
  },
  'common.synced': {
    en: 'All changes synced',
    kn: 'ಎಲ್ಲಾ ಬದಲಾವಣೆಗಳು ಸಿಂಕ್ ಆಗಿವೆ',
    hi: 'सभी परिवर्तन सिंक हैं',
    mr: 'सर्व बदल समक्रमित आहेत',
  },
  'common.not_synced': {
    en: 'Not synced',
    kn: 'ಸಿಂಕ್ ಆಗಿಲ್ಲ',
    hi: 'सिंक नहीं हुआ',
    mr: 'समक्रमित नाही',
  },
  'clinical.amavata': {
    en: 'Amavata (Rheumatoid Arthritis)',
    kn: 'ಆಮವಾತ',
    hi: 'आमवात',
    mr: 'आमवात',
  },
  'clinical.abhyanga': {
    en: 'Sarvanga Abhyanga',
    kn: 'ಸರ್ವಾಂಗ ಅಭ್ಯಂಗ',
    hi: 'सर्वांग अभ्यंग',
    mr: 'सर्वांग अभ्यंग',
  },
  'clinical.mahanarayana': {
    en: 'Mahanarayana Taila',
    kn: 'ಮಹಾನಾರಾಯಣ ತೈಲ',
    hi: 'महानारायण तैल',
    mr: 'महानारायण तेल',
  },
  'feature.advanced_telemetry': {
    en: 'Advanced Telemetry',
    kn: 'ಸುಧಾರಿತ ಟೆಲಿಮೆಟ್ರಿ',
  },
  'sync.not_synced': {
    en: 'Not synced',
    kn: 'ಸಿಂಕ್ ಆಗಿಲ್ಲ',
    hi: 'सिंक नहीं हुआ',
    mr: 'सिंक झाले नाही',
  },
  'sync.synced': {
    en: 'All Synced',
    kn: 'ಎಲ್ಲವೂ ಸಿಂಕ್ ಆಗಿದೆ',
    hi: 'सभी सिंक हो गए',
    mr: 'सर्व सिंक झाले',
  },
  'sync.reconnecting': {
    en: 'Reconnecting...',
    kn: 'ಮರುಸಂಪರ್ಕಿಸಲಾಗುತ್ತಿದೆ...',
    hi: 'पुनः कनेक्ट हो रहा है...',
    mr: 'पुन्हा कनेक्ट करत आहे...',
  },
  'sync.offline': {
    en: 'Offline',
    kn: 'ಆಫ್‌ಲೈನ್',
    hi: 'ऑफ़लाइन',
    mr: 'ऑफलाइन',
  },
  'sync.connected': {
    en: 'Connected',
    kn: 'ಸಂಪರ್ಕಗೊಂಡಿದೆ',
    hi: 'कनेक्ट किया गया',
    mr: 'कनेक्ट केले',
  },
  'sync.flush_queue': {
    en: 'Sync Now',
    kn: 'ಈಗ ಸಿಂಕ್ ಮಾಡಿ',
    hi: 'अभी सिंक करें',
    mr: 'आता सिंक करा',
  },
  'sync.conflicts': {
    en: 'Sync Conflicts',
    kn: 'ಸಿಂಕ್ ಸಂಘರ್ಷಗಳು',
    hi: 'सिंक संघर्ष',
    mr: 'सिंक संघर्ष',
  },
};

/**
 * Get preferred staff language from localStorage or default to English.
 */
export function getLanguagePreference(): string {
  if (typeof window !== 'undefined' && window.localStorage) {
    const saved = localStorage.getItem(LANGUAGE_STORAGE_KEY);
    if (saved && SUPPORTED_LANGUAGES.some((l) => l.code === saved)) {
      return saved;
    }
  }
  return 'en';
}

/**
 * Persist staff language choice in localStorage.
 */
export function setLanguagePreference(langCode: string): void {
  if (typeof window !== 'undefined' && window.localStorage) {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, langCode);
  }
}

/**
 * Translate a key into the target language.
 * PRD Section 6.7 (P0-LANG-2): 'A missing translation shows English, never blank.'
 */
export function t(key: string, lang: string = 'en'): string {
  const entry = TRANSLATIONS[key];
  if (!entry) {
    return key;
  }
  const target = entry[lang];
  if (target && target.trim().length > 0) {
    return target;
  }
  // Fall back to English
  const fallback = entry['en'];
  if (fallback && fallback.trim().length > 0) {
    return fallback;
  }
  return key;
}
