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

  // Portal Shell & Auth
  'shell.cms_subtitle': {
    en: 'Clinical Management System',
    kn: 'ಕ್ಲಿನಿಕಲ್ ನಿರ್ವಹಣಾ ವ್ಯವಸ್ಥೆ',
    hi: 'क्लिनिकल प्रबंधन प्रणाली',
    mr: 'क्लिनिकल व्यवस्थापन प्रणाली',
  },
  'auth.staff_id': {
    en: 'Staff ID',
    kn: 'ಸಿಬ್ಬಂದಿ ಐಡಿ',
    hi: 'स्टाफ आईडी',
    mr: 'कर्मचारी आयडी',
  },
  'auth.pin_or_password': {
    en: 'PIN or password',
    kn: 'ಪಿನ್ ಅಥವಾ ಪಾಸ್‌ವರ್ಡ್',
    hi: 'पिन या पासवर्ड',
    mr: 'पिन किंवा पासवर्ड',
  },
  'auth.signing_in': {
    en: 'Signing in...',
    kn: 'ಲಾಗಿನ್ ಆಗುತ್ತಿದೆ...',
    hi: 'साइन इन हो रहा है...',
    mr: 'साइन इन होत आहे...',
  },
  'auth.quick_role_login': {
    en: 'Quick Role Login',
    kn: 'ತ್ವರಿತ ಪಾತ್ರ ಲಾಗಿನ್',
    hi: 'त्वरित भूमिका लॉगिन',
    mr: 'जलद भूमिका लॉगिन',
  },
  'auth.fast_switch_user': {
    en: 'Fast Switch User',
    kn: 'ತ್ವರಿತ ಬಳಕೆದಾರ ಬದಲಾವಣೆ',
    hi: 'त्वरित उपयोगकर्ता बदलें',
    mr: 'जलद वापरकर्ता बदला',
  },
  'auth.fast_user_switch_title': {
    en: 'Fast User Switch',
    kn: 'ತ್ವರಿತ ಬಳಕೆದಾರ ಬದಲಾವಣೆ',
    hi: 'त्वरित उपयोगकर्ता स्विच',
    mr: 'जलद वापरकर्ता स्विच',
  },
  'auth.fast_user_switch_sub': {
    en: 'Room terminal quick switch under 5 seconds',
    kn: '೫ ಸೆಕೆಂಡುಗಳಲ್ಲಿ ಕೊಠಡಿ ಟರ್ಮಿನಲ್ ಬದಲಾವಣೆ',
    hi: '५ सेकंड के भीतर रूम टर्मिनल त्वरित स्विच',
    mr: '५ सेकंदांत रूम टर्मिनल जलद स्विच',
  },
  'auth.one_click_switch': {
    en: 'One-Click Role Switch',
    kn: 'ಒಂದು-ಕ್ಲಿಕ್ ಪಾತ್ರ ಬದಲಾವಣೆ',
    hi: 'वन-क्लिक भूमिका स्विच',
    mr: 'वन-क्लिक भूमिका स्विच',
  },
  'auth.switch_role': {
    en: 'Switch Role',
    kn: 'ಪಾತ್ರ ಬದಲಿಸಿ',
    hi: 'भूमिका बदलें',
    mr: 'भूमिका बदला',
  },
  'auth.switching': {
    en: 'Switching...',
    kn: 'ಬದಲಾಯಿಸಲಾಗುತ್ತಿದೆ...',
    hi: 'बदल रहा है...',
    mr: 'बदलत आहे...',
  },
  'topbar.search_placeholder': {
    en: 'Find patient by name, phone or number...',
    kn: 'ಹೆಸರು, ಫೋನ್ ಅಥವಾ ಸಂಖ್ಯೆಯಿಂದ ರೋಗಿಯನ್ನು ಹುಡುಕಿ...',
    hi: 'नाम, फोन या नंबर से मरीज़ खोजें...',
    mr: 'नाव, फोन किंवा नंबरवरून रुग्ण शोधा...',
  },
  'topbar.reconnecting': {
    en: 'Reconnecting to hospital server…',
    kn: 'ಆಸ್ಪತ್ರೆಯ ಸರ್ವರ್‌ಗೆ ಮರುಸಂಪರ್ಕಿಸಲಾಗುತ್ತಿದೆ…',
    hi: 'अस्पताल सर्वर से पुनः जुड़ रहा है…',
    mr: 'रुग्णालय सर्व्हरशी पुन्हा जोडले जात आहे…',
  },

  // Roles
  'role.DOCTOR': {
    en: 'Doctor',
    kn: 'ವೈದ್ಯರು',
    hi: 'चिकित्सक (डॉक्टर)',
    mr: 'वैद्य (डॉक्टर)',
  },
  'role.RECEPTION': {
    en: 'Reception Desk',
    kn: 'ಸ್ವಾಗತ ಕೌಂಟರ್',
    hi: 'रिसेप्शन डेस्क',
    mr: 'स्वागत कक्ष',
  },
  'role.SUPERVISOR': {
    en: 'Panchakarma Supervisor',
    kn: 'ಪಂಚಕರ್ಮ ಮೇಲ್ವಿಚಾರಕರು',
    hi: 'पंचकर्म पर्यवेक्षक',
    mr: 'पंचकर्म पर्यवेक्षक',
  },
  'role.THERAPIST': {
    en: 'Therapist',
    kn: 'ಚಿಕಿತ್ಸಕರು',
    hi: 'थेरेपिस्ट',
    mr: 'थेरेपिस्ट',
  },
  'role.ADMIN': {
    en: 'Administrator',
    kn: 'ನಿರ್ವಾಹಕರು',
    hi: 'प्रशासक (एडमिन)',
    mr: 'प्रशासक (अॅडमिन)',
  },

  // Common UI actions
  'common.dismiss': {
    en: 'Dismiss',
    kn: 'ಮುಚ್ಚಿ',
    hi: 'बंद करें',
    mr: 'बंद करा',
  },
  'common.waiting': {
    en: 'Waiting',
    kn: 'ಕಾಯುತ್ತಿದ್ದಾರೆ',
    hi: 'प्रतीक्षारत',
    mr: 'प्रतीक्षेत',
  },
  'common.completed': {
    en: 'Completed',
    kn: 'ಪೂರ್ಣಗೊಂಡಿದೆ',
    hi: 'पूर्ण',
    mr: 'पूर्ण',
  },
  'common.status': {
    en: 'Status',
    kn: 'ಸ್ಥಿತಿ',
    hi: 'स्थिति',
    mr: 'स्थिती',
  },
  'common.actions': {
    en: 'Actions',
    kn: 'ಕ್ರಿಯೆಗಳು',
    hi: 'कार्रवाई',
    mr: 'कृती',
  },
  'common.yrs': {
    en: 'yrs',
    kn: 'ವರ್ಷ',
    hi: 'वर्ष',
    mr: 'वर्षे',
  },

  // Reception Desk Screen
  'reception.title': {
    en: 'Reception Desk & Patient Arrivals',
    kn: 'ಸ್ವಾಗತ ಕೌಂಟರ್ ಮತ್ತು ರೋಗಿಗಳ ಆಗಮನ',
    hi: 'रिसेप्शन डेस्क और मरीज़ आगमन',
    mr: 'स्वागत कक्ष आणि रुग्ण आगमन',
  },
  'reception.waiting': {
    en: 'Waiting',
    kn: 'ಕಾಯುತ್ತಿದ್ದಾರೆ',
    hi: 'प्रतीक्षारत',
    mr: 'प्रतीक्षेत',
  },
  'reception.seen_today': {
    en: 'Seen today',
    kn: 'ಇಂದು ನೋಡಿದವರು',
    hi: 'आज देखे गए',
    mr: 'आज तपासलेले',
  },
  'reception.new_patient': {
    en: 'New Patient',
    kn: 'ಹೊಸ ರೋಗಿ',
    hi: 'नया मरीज़',
    mr: 'नवीन रुग्ण',
  },
  'reception.check_in_patient': {
    en: 'Check In Patient',
    kn: 'ರೋಗಿ ಚೆಕ್-ಇನ್',
    hi: 'मरीज़ चेक-इन',
    mr: 'रुग्ण चेक-इन',
  },
  'reception.tab.queue': {
    en: "Today's Queue",
    kn: 'ಇಂದಿನ ಸರತಿ ಸಾಲು',
    hi: 'आज की कतार',
    mr: 'आजची रांग',
  },
  'reception.tab.online_arrivals': {
    en: 'Online Arrivals',
    kn: 'ಆನ್‌ಲೈನ್ ಆಗಮನ',
    hi: 'ऑनलाइन आगमन',
    mr: 'ऑनलाइन आगमन',
  },
  'reception.tab.register': {
    en: 'Register New Patient',
    kn: 'ಹೊಸ ರೋಗಿ ನೋಂದಣಿ',
    hi: 'नया मरीज़ पंजीकरण',
    mr: 'नवीन रुग्ण नोंदणी',
  },
  'reception.tab.find_patient': {
    en: 'Find Patient Records',
    kn: 'ರೋಗಿ ದಾಖಲೆಗಳನ್ನು ಹುಡುಕಿ',
    hi: 'मरीज़ रिकॉर्ड खोजें',
    mr: 'रुग्ण नोंदी शोधा',
  },
  'reception.scan_label': {
    en: 'Scan Pass / Booking Ref:',
    kn: 'ಪಾಸ್ / ಬುಕಿಂಗ್ ಸಂಖ್ಯೆ ಸ್ಕ್ಯಾನ್:',
    hi: 'पास / बुकिंग रेफ़रेंस स्कैन:',
    mr: 'पास / बुकिंग संदर्भ स्कॅन:',
  },
  'reception.scan_placeholder': {
    en: 'Scan QR or enter 6-char booking ref (e.g. 2JTG4X) or patient name...',
    kn: 'QR ಸ್ಕ್ಯಾನ್ ಮಾಡಿ ಅಥವಾ 6-ಅಕ್ಷರದ ಬುಕಿಂಗ್ ಕೋಡ್ / ರೋಗಿಯ ಹೆಸರು ನಮೂದಿಸಿ...',
    hi: 'QR स्कैन करें या 6-अक्षर बुकिंग कोड या मरीज़ का नाम दर्ज करें...',
    mr: 'QR स्कॅन करा किंवा 6-अक्षरी बुकिंग कोड किंवा रुग्णाचे नाव प्रविष्ट करा...',
  },
  'reception.find_verify_pass': {
    en: 'Find & Verify Pass',
    kn: 'ಪಾಸ್ ಹುಡುಕಿ ಮತ್ತು ಪರಿಶೀಲಿಸಿ',
    hi: 'पास खोजें और सत्यापित करें',
    mr: 'पास शोधा आणि पडताळा',
  },
  'reception.todays_queue_title': {
    en: "Today's Patient Queue",
    kn: 'ಇಂದಿನ ರೋಗಿಗಳ ಸರತಿ',
    hi: 'आज की मरीज़ कतार',
    mr: 'आजची रुग्ण रांग',
  },
  'reception.todays_queue_sub': {
    en: 'Patients checked in for OPD consultation and therapy procedures.',
    kn: 'ಒಪಿಡಿ ಸಮಾಲೋಚನೆ ಮತ್ತು ಚಿಕಿತ್ಸೆಗಾಗಿ ಚೆಕ್-ಇನ್ ಆದ ರೋಗಿಗಳು.',
    hi: 'ओपीडी परामर्श और थेरेपी के लिए चेक-इन किए गए मरीज़।',
    mr: 'ओपीडी सल्लामसलत आणि थेरपीसाठी चेक-इन केलेले रुग्ण.',
  },
  'reception.filter_queue_ph': {
    en: 'Filter by name or token...',
    kn: 'ಹೆಸರು ಅಥವಾ ಟೋಕನ್ ಮೂಲಕ ಹುಡುಕಿ...',
    hi: 'नाम या टोकन से फ़िल्टर करें...',
    mr: 'नाव किंवा टोकननुसार शोधा...',
  },
  'reception.col.token': {
    en: 'Token',
    kn: 'ಟೋಕನ್',
    hi: 'टोकन',
    mr: 'टोकन',
  },
  'reception.col.patient_name': {
    en: 'Patient Name',
    kn: 'ರೋಗಿಯ ಹೆಸರು',
    hi: 'मरीज़ का नाम',
    mr: 'रुग्णाचे नाव',
  },
  'reception.col.uhid': {
    en: 'UHID',
    kn: 'UHID',
    hi: 'UHID',
    mr: 'UHID',
  },
  'reception.col.age_gender': {
    en: 'Age / Gender',
    kn: 'ವಯಸ್ಸು / ಲಿಂಗ',
    hi: 'आयु / लिंग',
    mr: 'वय / लिंग',
  },
  'reception.col.doctor': {
    en: 'Assigned Doctor',
    kn: 'ನಿಯೋಜಿತ ವೈದ್ಯರು',
    hi: 'नियुक्त चिकित्सक',
    mr: 'नेमलेले डॉक्टर',
  },
  'reception.col.checkin_time': {
    en: 'Check-in Time',
    kn: 'ಚೆಕ್-ಇನ್ ಸಮಯ',
    hi: 'चेक-इन समय',
    mr: 'चेक-इन वेळ',
  },
  'reception.slip': {
    en: 'Slip',
    kn: 'ಸ್ಲಿಪ್',
    hi: 'पर्ची',
    mr: 'स्लिप',
  },
  'reception.directory_title': {
    en: 'Search Patient Hospital Directory',
    kn: 'ಆಸ್ಪತ್ರೆಯ ರೋಗಿಗಳ ಡೈರೆಕ್ಟರಿ ಹುಡುಕಿ',
    hi: 'अस्पताल मरीज़ निर्देशिका खोजें',
    mr: 'रुग्णालय रुग्ण निर्देशिका शोधा',
  },
  'reception.directory_sub': {
    en: 'Spelling-tolerant search across patient names, telephone numbers, and UHID codes.',
    kn: 'ರೋಗಿಯ ಹೆಸರು, ಫೋನ್ ಸಂಖ್ಯೆ ಮತ್ತು UHID ಕೋಡ್‌ಗಳ ಮೂಲಕ ಹುಡುಕಿ.',
    hi: 'मरीज़ के नाम, फ़ोन नंबर और UHID कोड से खोजें।',
    mr: 'रुग्णाचे नाव, फोन नंबर आणि UHID कोडद्वारे शोधा.',
  },
  'reception.directory_ph': {
    en: 'Type name, phone or UHID...',
    kn: 'ಹೆಸರು, ಫೋನ್ ಅಥವಾ UHID ನಮೂದಿಸಿ...',
    hi: 'नाम, फ़ोन या UHID लिखें...',
    mr: 'नाव, फोन किंवा UHID टाइप करा...',
  },
  'reception.checkin_for_consultation': {
    en: 'Check In for Consultation',
    kn: 'ಸಮಾಲೋಚನೆಗಾಗಿ ಚೆಕ್-ಇನ್ ಮಾಡಿ',
    hi: 'परामर्श के लिए चेक-इन करें',
    mr: 'सल्लामसलतीसाठी चेक-इन करा',
  },
  'reception.online_arrivals_title': {
    en: 'Online & Kiosk Arrivals Queue',
    kn: 'ಆನ್‌ಲೈನ್ ಮತ್ತು ಕಿಯೋಸ್ಕ್ ಆಗಮನ ಸರತಿ',
    hi: 'ऑनलाइन और कियोस्क आगमन कतार',
    mr: 'ऑनलाइन आणि किऑस्क आगमन रांग',
  },
  'reception.verify_checkin_btn': {
    en: 'Verify & Check In',
    kn: 'ಪರಿಶೀಲಿಸಿ ಚೆಕ್-ಇನ್ ಮಾಡಿ',
    hi: 'सत्यापित करें और चेक-इन करें',
    mr: 'पडताळून चेक-इन करा',
  },
  'reception.reg_title': {
    en: 'New Patient Registration & General Consent',
    kn: 'ಹೊಸ ರೋಗಿ ನೋಂದಣಿ ಮತ್ತು ಸಾಮಾನ್ಯ ಒಪ್ಪಿಗೆ',
    hi: 'नया मरीज़ पंजीकरण और सामान्य सहमति',
    mr: 'नवीन रुग्ण नोंदणी आणि सामान्य संमती',
  },
  'reception.complete_reg_btn': {
    en: 'Complete Registration & Issue Token',
    kn: 'ನೋಂದಣಿ ಪೂರ್ಣಗೊಳಿಸಿ ಟೋಕನ್ ನೀಡಿ',
    hi: 'पंजीकरण पूरा करें और टोकन जारी करें',
    mr: 'नोंदणी पूर्ण करा आणि टोकन द्या',
  },

  // Doctor Screen
  'doctor.title': {
    en: 'Doctor Consultation & Prescriptions',
    kn: 'ವೈದ್ಯರ ಸಮಾಲೋಚನೆ ಮತ್ತು ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್‌ಗಳು',
    hi: 'चिकित्सक परामर्श और नुस्खे',
    mr: 'डॉक्टर सल्लामसलत आणि औषधोपचार',
  },
  'doctor.subtitle': {
    en: 'Review waiting patients, record pulse examination, and prescribe Panchakarma regimens.',
    kn: 'ಕಾಯುತ್ತಿರುವ ರೋಗಿಗಳನ್ನು ಪರಿಶೀಲಿಸಿ, ನಾಡಿ ಪರೀಕ್ಷೆ ದಾಖಲಿಸಿ ಮತ್ತು ಪಂಚಕರ್ಮ ಚಿಕಿತ್ಸೆ ಸೂಚಿಸಿ.',
    hi: 'प्रतीक्षारत मरीज़ों की समीक्षा करें, नाड़ी परीक्षा दर्ज करें और पंचकर्म उपचार लिखें।',
    mr: 'प्रतीक्षेत असलेल्या रुग्णांची तपासणी करा, नाडी परीक्षण नोंदवा आणि पंचकर्म उपचार लिहा.',
  },
  'doctor.workstation': {
    en: 'Clinical Workstation',
    kn: 'ಕ್ಲಿನಿಕಲ್ ಕಾರ್ಯಸ್ಥಳ',
    hi: 'क्लिनिकल कार्यस्थल',
    mr: 'क्लिनिकल कार्यस्थळ',
  },
  'doctor.tab.my_patients': {
    en: 'My Patients & Consultation',
    kn: 'ನನ್ನ ರೋಗಿಗಳು ಮತ್ತು ಸಮಾಲೋಚನೆ',
    hi: 'मेरे मरीज़ और परामर्श',
    mr: 'माझे रुग्ण आणि सल्लामसलत',
  },
  'doctor.tab.to_sign': {
    en: 'Signed & To Sign',
    kn: 'ಸಹಿ ಮಾಡಿದವು ಮತ್ತು ಬಾಕಿ',
    hi: 'हस्ताक्षरित और लंबित',
    mr: 'स्वाक्षरी केलेले आणि प्रलंबित',
  },
  'doctor.tab.find_patient': {
    en: 'Find Patient Directory',
    kn: 'ರೋಗಿ ಡೈರೆಕ್ಟರಿ ಹುಡುಕಿ',
    hi: 'मरीज़ निर्देशिका खोजें',
    mr: 'रुग्ण निर्देशिका शोधा',
  },

  // Supervisor Screen
  'supervisor.title': {
    en: 'Panchakarma Scheduling & Unit Operations',
    kn: 'ಪಂಚಕರ್ಮ ವೇಳಾಪಟ್ಟಿ ಮತ್ತು ಘಟಕ ಕಾರ್ಯಾಚರಣೆ',
    hi: 'पंचकर्म समय-सारणी और इकाई संचालन',
    mr: 'पंचकर्म वेळापत्रक आणि युनिट कामकाज',
  },
  'supervisor.subtitle': {
    en: 'Manage room timelines, accept doctor therapy orders, and oversee the live floor board.',
    kn: 'ಕೊಠಡಿ ಸಮಯವನ್ನು ನಿರ್ವಹಿಸಿ, ವೈದ್ಯರ ಚಿಕಿತ್ಸಾ ಆದೇಶಗಳನ್ನು ಸ್ವೀಕರಿಸಿ ಮತ್ತು ಫ್ಲೋರ್ ಬೋರ್ಡ್ ಗಮನಿಸಿ.',
    hi: 'कक्ष समय प्रबंधित करें, चिकित्सक के थेरेपी आदेश स्वीकार करें और लाइव फ्लोर बोर्ड देखें।',
    mr: 'खोलीचे वेळापत्रक व्यवस्थापित करा, डॉक्टरांचे उपचार आदेश स्वीकारा आणि लाइव्ह फ्लोअर बोर्ड पहा.',
  },
  'supervisor.badge': {
    en: 'Supervisor Workstation',
    kn: 'ಮೇಲ್ವಿಚಾರಕರ ಕಾರ್ಯಸ್ಥಳ',
    hi: 'पर्यवेक्षक कार्यस्थल',
    mr: 'पर्यवेक्षक कार्यस्थळ',
  },
  'supervisor.tab.schedule': {
    en: "Today's Schedule & Timeline",
    kn: 'ಇಂದಿನ ವೇಳಾಪಟ್ಟಿ',
    hi: 'आज की समय-सारणी',
    mr: 'आजचे वेळापत्रक',
  },
  'supervisor.tab.needs_scheduling': {
    en: 'Needs Scheduling',
    kn: 'ವೇಳಾಪಟ್ಟಿ ಅಗತ್ಯವಿದೆ',
    hi: 'शेड्यूलिंग आवश्यक',
    mr: 'नियोजन आवश्यक',
  },
  'supervisor.tab.floor_board': {
    en: 'Live Floor Board',
    kn: 'ಲೈವ್ ಫ್ಲೋರ್ ಬೋರ್ಡ್',
    hi: 'लाइव फ्लोर बोर्ड',
    mr: 'लाइव्ह फ्लोअर बोर्ड',
  },

  // Therapist Screen
  'therapist.title': {
    en: 'Treatment Room Terminal',
    kn: 'ಚಿಕಿತ್ಸಾ ಕೊಠಡಿ ಟರ್ಮಿನಲ್',
    hi: 'उपचार कक्ष टर्मिनल',
    mr: 'उपचार कक्ष टर्मिनल',
  },
  'therapist.assigned_therapist': {
    en: 'Assigned therapist:',
    kn: 'ನಿಯೋಜಿತ ಚಿಕಿತ್ಸಕರು:',
    hi: 'नियुक्त थेरेपिस्ट:',
    mr: 'नेमलेले थेरेपिस्ट:',
  },
  'therapist.tab.touch': {
    en: 'Touch Terminal',
    kn: 'ಟಚ್ ಟರ್ಮಿನಲ್',
    hi: 'टच टर्मिनल',
    mr: 'टच टर्मिनल',
  },
  'therapist.tab.detailed': {
    en: 'Detailed Workflow',
    kn: 'ವಿವರವಾದ ಕಾರ್ಯವಿಧಾನ',
    hi: 'विस्तृत कार्यप्रवाह',
    mr: 'सविस्तर कार्यपद्धती',
  },
  'therapist.tab.roster': {
    en: 'Duty Roster',
    kn: 'ಕರ್ತವ್ಯ ವೇಳಾಪಟ್ಟಿ',
    hi: 'ड्यूटी रोस्टर',
    mr: 'ड्युटी रोस्टर',
  },
  'therapist.current_patient': {
    en: 'Current Patient In Room',
    kn: 'ಕೊಠಡಿಯಲ್ಲಿರುವ ಪ್ರಸ್ತುತ ರೋಗಿ',
    hi: 'कक्ष में वर्तमान मरीज़',
    mr: 'कक्षामधील सध्याचा रुग्ण',
  },

  // Admin Screen
  'admin.title': {
    en: 'Hospital Administration & Settings',
    kn: 'ಆಸ್ಪತ್ರೆ ಆಡಳಿತ ಮತ್ತು ಸೆಟ್ಟಿಂಗ್‌ಗಳು',
    hi: 'अस्पताल प्रशासन और सेटिंग्स',
    mr: 'रुग्णालय प्रशासन आणि सेटिंग्ज',
  },
  'admin.badge': {
    en: 'Administrator View',
    kn: 'ನಿರ್ವಾಹಕರ ನೋಟ',
    hi: 'प्रशासक दृश्य',
    mr: 'प्रशासक दृश्य',
  },
  'admin.tab.users': {
    en: 'Staff Accounts',
    kn: 'ಸಿಬ್ಬಂದಿ ಖಾತೆಗಳು',
    hi: 'स्टाफ खाते',
    mr: 'कर्मचारी खाती',
  },
  'admin.tab.devices': {
    en: 'Terminals & Tablets',
    kn: 'ಟರ್ಮಿನಲ್‌ಗಳು ಮತ್ತು ಟ್ಯಾಬ್ಲೆಟ್‌ಗಳು',
    hi: 'टर्मिनल और टैबलेट',
    mr: 'टर्मिनल्स आणि टॅब्लेट्स',
  },
  'admin.tab.settings': {
    en: 'Hospital Settings',
    kn: 'ಆಸ್ಪತ್ರೆ ಸೆಟ್ಟಿಂಗ್‌ಗಳು',
    hi: 'अस्पताल सेटिंग्स',
    mr: 'रुग्णालय सेटिंग्ज',
  },
  'admin.tab.activity': {
    en: 'Activity Log',
    kn: 'ಚಟುವಟಿಕೆ ಲಾಗ್',
    hi: 'गतिविधि लॉग',
    mr: 'क्रियाकलाप लॉग',
  },
  'admin.tab.system_status': {
    en: 'System Status & Diagnostics',
    kn: 'ಸಿಸ್ಟಮ್ ಸ್ಥಿತಿ ಮತ್ತು ರೋಗನಿರ್ಣಯ',
    hi: 'सिस्टम स्थिति और डायग्नोस्टिक्स',
    mr: 'सिस्टम स्थिती आणि निदान',
  },
  'admin.tab.ai_hub': {
    en: 'AI Model & Dataset Hub',
    kn: 'AI ಮಾದರಿ ಮತ್ತು ಡೇಟಾಸೆಟ್ ಹಬ್',
    hi: 'AI मॉडल और डेटासेट हब',
    mr: 'AI मॉडेल आणि डेटासेट हब',
  },
  'reception.online_arrivals_sub': {
    en: 'Pre-registrations submitted via Patient Mobile App, Kiosk, or Remote Relay (<2s LAN / <5s relay timing).',
    kn: 'ರೋಗಿ ಮೊಬೈಲ್ ಆ್ಯಪ್, ಕಿಯೋಸ್ಕ್ ಅಥವಾ ರಿಮೋಟ್ ರಿಲೇ ಮೂಲಕ ಸಲ್ಲಿಸಿದ ಪೂರ್ವ-ನೋಂದಣಿಗಳು.',
    hi: 'रोगी मोबाइल ऐप, कियोस्क या रिमोट रिले के माध्यम से प्रस्तुत पूर्व-पंजीकरण (<2s LAN / <5s रिले)।',
    mr: 'रुग्ण मोबाइल अ‍ॅप, किओस्क किंवा रिमोट रिले द्वारे सादर केलेली पूर्व-नोंदणी.',
  },
  'reception.refresh': {
    en: 'Refresh',
    kn: 'ರಿಫ್ರೆಶ್',
    hi: 'रीफ्रेश करें',
    mr: 'रिफ्रेश करा',
  },
  'reception.col.booking_ref': {
    en: 'Booking Ref',
    kn: 'ಬುಕಿಂಗ್ ರೆಫ್',
    hi: 'बुकिंग संदर्भ',
    mr: 'बुकिंग संदर्भ',
  },
  'reception.col.masked_phone': {
    en: 'Masked Phone',
    kn: 'ಮರೆಮಾಡಿದ ಫೋನ್',
    hi: 'मास्क किया गया फ़ोन',
    mr: 'मास्क केलेला फोन',
  },
  'reception.col.department': {
    en: 'Department',
    kn: 'ವಿಭಾಗ',
    hi: 'विभाग',
    mr: 'विभाग',
  },
  'reception.col.source_channel': {
    en: 'Source Channel',
    kn: 'ಮೂಲ ಚಾನಲ್',
    hi: 'स्रोत चैनल',
    mr: 'स्रोत चॅनेल',
  },
  'reception.col.arrival_time': {
    en: 'Arrival Time',
    kn: 'ಆಗಮನ ಸಮಯ',
    hi: 'आगमन समय',
    mr: 'आगमन वेळ',
  },
  'reception.verify_check_in': {
    en: 'Verify & Check In',
    kn: 'ಪರಿಶೀಲಿಸಿ ಮತ್ತು ಚೆಕ್ ಇನ್ ಮಾಡಿ',
    hi: 'सत्यापित करें और चेक-इन करें',
    mr: 'पडताळणी करा आणि चेक-इन करा',
  },
  'reception.no_queue_title': {
    en: 'No patients in queue',
    kn: 'ಸರದಿಯಲ್ಲಿ ರೋಗಿಗಳಿಲ್ಲ',
    hi: 'कतार में कोई मरीज़ नहीं है',
    mr: 'रांगेत कोणतेही रुग्ण नाहीत',
  },
  'reception.no_queue_desc': {
    en: 'No patients match your search. Check in a patient or register a new one.',
    kn: 'ನಿಮ್ಮ ಹುಡುಕಾಟಕ್ಕೆ ಯಾವುದೇ ರೋಗಿಗಳು ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ.',
    hi: 'आपकी खोज से कोई मरीज़ मेल नहीं खाता। मरीज़ को चेक-इन करें या नया पंजीकरण करें।',
    mr: 'तुमच्या शोधाशी जुळणारे रुग्ण नाहीत. रुग्णाची चेक-इन किंवा नवीन नोंदणी करा.',
  },
  'reception.no_arrivals_title': {
    en: 'No online arrivals pending',
    kn: 'ಯಾವುದೇ ಆನ್‌ಲೈನ್ ಆಗಮನಗಳು ಬಾಕಿ ಇಲ್ಲ',
    hi: 'कोई ऑनलाइन आगमन लंबित नहीं है',
    mr: 'कोणतेही ऑनलाइन आगमन प्रलंबित नाही',
  },
  'reception.no_arrivals_desc': {
    en: 'Patients who pre-register via mobile app, DMZ web relay, or lobby kiosk will appear here immediately.',
    kn: 'ಮೊಬೈಲ್ ಆ್ಯಪ್ ಅಥವಾ ಕಿಯೋಸ್ಕ್ ಮೂಲಕ ಪೂರ್ವ-ನೋಂದಣಿ ಮಾಡಿದ ರೋಗಿಗಳು ಇಲ್ಲಿ ಕಾಣಿಸಿಕೊಳ್ಳುತ್ತಾರೆ.',
    hi: 'मोबाइल ऐप या लॉबी कियोस्क से पूर्व-पंजीकरण करने वाले मरीज़ यहाँ तुरंत दिखाई देंगे।',
    mr: 'मोबाइल अ‍ॅप किंवा किओस्कद्वारे पूर्व-नोंदणी केलेले रुग्ण येथे त्वरित दिसतील.',
  },
  'doctor.waiting_title': {
    en: 'Waiting for Consultation',
    kn: 'ಸಮಾಲೋಚನೆಗಾಗಿ ಕಾಯುತ್ತಿದ್ದಾರೆ',
    hi: 'परामर्श के लिए प्रतीक्षारत',
    mr: 'सल्लामसलतीसाठी प्रतीक्षेत',
  },
  'doctor.waiting_sub': {
    en: 'Patients checked in at reception and assigned to your OPD room.',
    kn: 'ಸ್ವಾಗತ ಕೌಂಟರ್‌ನಲ್ಲಿ ಚೆಕ್ ಇನ್ ಆಗಿ ನಿಮ್ಮ ಒಪಿಡಿ ಕೊಠಡಿಗೆ ನಿಯೋಜಿಸಲಾದ ರೋಗಿಗಳು.',
    hi: 'रिसेप्शन पर चेक-इन किए गए और आपके ओपीडी कक्ष को सौंपे गए मरीज़।',
    mr: 'स्वागत कक्षात चेक-इन झालेले आणि तुमच्या ओपीडी कक्षाला नेमलेले रुग्ण.',
  },
  'doctor.no_waiting_title': {
    en: 'No patients waiting',
    kn: 'ಯಾವುದೇ ರೋಗಿಗಳು ಕಾಯುತ್ತಿಲ್ಲ',
    hi: 'कोई मरीज़ प्रतीक्षा में नहीं है',
    mr: 'कोणतेही रुग्ण प्रतीक्षेत नाहीत',
  },
  'doctor.no_waiting_desc': {
    en: 'All checked-in patients have been consulted. New arrivals will appear here.',
    kn: 'ಚೆಕ್ ಇನ್ ಆದ ಎಲ್ಲಾ ರೋಗಿಗಳ ಸಮಾಲೋಚನೆ ಪೂರ್ಣಗೊಂಡಿದೆ. ಹೊಸ ಆಗಮನಗಳು ಇಲ್ಲಿ ಕಾಣಿಸುತ್ತವೆ.',
    hi: 'सभी चेक-इन किए गए मरीजों का परामर्श पूरा हो चुका है। नए आगमन यहाँ दिखाई देंगे।',
    mr: 'सर्व चेक-इन झालेल्या रुग्णांचा सल्ला पूर्ण झाला आहे. नवीन रुग्ण येथे दिसतील.',
  },
  'doctor.call_next': {
    en: 'Call Next Patient',
    kn: 'ಮುಂದಿನ ರೋಗಿಯನ್ನು ಕರೆಯಿರಿ',
    hi: 'अगले मरीज़ को बुलाएँ',
    mr: 'पुढील रुग्णाला बोलवा',
  },
  'doctor.active_consult': {
    en: 'Active Consultation',
    kn: 'ಸಕ್ರಿಯ ಸಮಾಲೋಚನೆ',
    hi: 'सक्रिय परामर्श',
    mr: 'सक्रिय सल्लामसलत',
  },
  'doctor.section0_title': {
    en: '0. Pre-Visit Prakriti Intake & Patient Type (NIMHANS BPI)',
    kn: '0. ಭೇಟಿ-ಪೂರ್ವ ಪ್ರಕೃತಿ ಮಾಹಿತಿ ಮತ್ತು ರೋಗಿಯ ಪ್ರಕಾರ (NIMHANS BPI)',
    hi: '0. परामर्श-पूर्व प्रकृति विवरण और मरीज़ का प्रकार (NIMHANS BPI)',
    mr: '0. भेटीपूर्वीची प्रकृती माहिती आणि रुग्णाचा प्रकार (NIMHANS BPI)',
  },
  'doctor.classify_prakriti': {
    en: 'Classify Prakriti / Patient Type',
    kn: 'ಪ್ರಕೃತಿ / ರೋಗಿಯ ಪ್ರಕಾರ ವರ್ಗೀಕರಿಸಿ',
    hi: 'प्रकृति / मरीज़ का प्रकार वर्गीकृत करें',
    mr: 'प्रकृती / रुग्णाचा प्रकार वर्गीकृत करा',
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
