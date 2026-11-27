"""AyurSutra Translation and Internationalization Service.

Implements PRD Section 6.7:
- P0-LANG-1: Four screen languages: English (en), Kannada (kn), Hindi (hi), Marathi (mr).
- P0-LANG-2: A missing translation shows English, never blank. A report lists untranslated keys.
"""

from typing import Any

from backend.app.models.code_system import Code, CodeSystem, CodeTranslation
from backend.app.models.reason_code import ReasonCode
from sqlalchemy import select
from sqlalchemy.orm import Session

SUPPORTED_LANGUAGES = ["en", "kn", "hi", "mr"]

# UI Translation catalog
UI_TRANSLATIONS: dict[str, dict[str, str]] = {
    "app.title": {
        "en": "AyurSutra Hospital System",
        "kn": "ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ವ್ಯವಸ್ಥೆ",
        "hi": "आयुर्सूत्र अस्पताल प्रणाली",
        "mr": "आयुर्सूत्र रुग्णालय प्रणाली",
    },
    "app.tagline": {
        "en": "LAN-First Ayurvedic & Panchakarma Management",
        "kn": "ಲ್ಯಾನ್-ಪ್ರಥಮ ಆಯುರ್ವೇದ ಮತ್ತು ಪಂಚಕರ್ಮ ನಿರ್ವಹಣೆ",
        "hi": "लैन-प्रथम आयुर्वेदिक और पंचकर्म प्रबंधन",
        "mr": "लॅन-प्रथम आयुर्वेदिक आणि पंचकर्म व्यवस्थापन",
    },
    "auth.pin": {
        "en": "Enter PIN",
        "kn": "ಪಿನ್ ನಮೂದಿಸಿ",
        "hi": "पिन दर्ज करें",
        "mr": "पिन प्रविष्ट करा",
    },
    "auth.login": {
        "en": "Sign In",
        "kn": "ಲಾಗಿನ್",
        "hi": "लॉग इन",
        "mr": "लॉग इन",
    },
    "auth.logout": {
        "en": "Sign Out",
        "kn": "ಲಾಗ್ ಔಟ್",
        "hi": "लॉग आउट",
        "mr": "लॉग आउट",
    },
    "auth.switch_user": {
        "en": "Switch User",
        "kn": "ಬಳಕೆದಾರರನ್ನು ಬದಲಿಸಿ",
        "hi": "उपयोगकर्ता बदलें",
        "mr": "वापरकर्ता बदला",
    },
    "common.cancel": {
        "en": "Cancel",
        "kn": "ರದ್ದುಮಾಡಿ",
        "hi": "रद्द करें",
        "mr": "रद्द करा",
    },
    "common.confirm": {
        "en": "Confirm",
        "kn": "ಖಚಿತಪಡಿಸಿ",
        "hi": "पुष्टि करें",
        "mr": "निश्चित करा",
    },
    "common.save": {
        "en": "Save",
        "kn": "ಉಳಿಸಿ",
        "hi": "सहेजें",
        "mr": "जतन करा",
    },
    "common.emergency": {
        "en": "Emergency Access (Break-Glass)",
        "kn": "ತುರ್ತು ಪ್ರವೇಶ (ಬ್ರೇಕ್-ಗ್ಲಾಸ್)",
        "hi": "आपातकालीन पहुंच (ब्रेक-ग्लास)",
        "mr": "तातडीचा प्रवेश (ब्रेक-ग्लास)",
    },
    "common.sync_status": {
        "en": "Sync Status",
        "kn": "ಸಿಂಕ್ ಸ್ಥಿತಿ",
        "hi": "सिंक स्थिति",
        "mr": "समक्रमण स्थिती",
    },
    "common.synced": {
        "en": "All changes synced",
        "kn": "ಎಲ್ಲಾ ಬದಲಾವಣೆಗಳನ್ನು ಸಿಂಕ್ ಮಾಡಲಾಗಿದೆ",
        "hi": "सभी परिवर्तन सिंक हो गए",
        "mr": "सर्व बदल समक्रमित झाले",
    },
    "common.not_synced": {
        "en": "Not synced",
        "kn": "ಸಿಂಕ್ ಆಗಿಲ್ಲ",
        "hi": "सिंक नहीं हुआ",
        "mr": "समक्रमित नाही",
    },
    "common.reconnecting": {
        "en": "Reconnecting to server...",
        "kn": "ಸರ್ವರ್‌ಗೆ ಮರುಸಂಪರ್ಕಿಸಲಾಗುತ್ತಿದೆ...",
        "hi": "सर्वर से पुनः जुड़ रहे हैं...",
        "mr": "सर्व्हरशी पुन्हा जोडत आहे...",
    },
    # Intentionally missing in some languages for testing untranslated report & fallback
    "feature.advanced_telemetry": {
        "en": "Advanced Telemetry",
        "kn": "ಸುಧಾರಿತ ಟೆಲಿಮೆಟ್ರಿ",
        # hi and mr missing to test P0-LANG-2 fallback and report
    },
}


def get_ui_text(key: str, lang: str = "en") -> str:
    """Return localized UI text for a key, strictly falling back to English if missing or blank."""
    if lang not in SUPPORTED_LANGUAGES:
        lang = "en"

    entry = UI_TRANSLATIONS.get(key)
    if not entry:
        return key

    val = entry.get(lang)
    if val and val.strip():
        return val

    # P0-LANG-2: Missing translation shows English, never blank
    en_val = entry.get("en")
    if en_val and en_val.strip():
        return en_val

    return key


def get_untranslated_report() -> dict[str, Any]:
    """Inspect all UI translation keys and report untranslated keys by language.

    Implements P0-LANG-2: 'A report lists untranslated keys.'
    """
    report: dict[str, list[str]] = {lang: [] for lang in SUPPORTED_LANGUAGES if lang != "en"}

    for key, translations in UI_TRANSLATIONS.items():
        for lang in report:
            val = translations.get(lang)
            if not val or not val.strip():
                report[lang].append(key)

    total_keys = len(UI_TRANSLATIONS)
    summary = {
        "total_keys": total_keys,
        "missing_by_language": report,
        "is_complete": all(len(missing) == 0 for missing in report.values()),
    }
    return summary


def get_localized_codes(
    db: Session,
    system_code: str | None = None,
    category: str | None = None,
    lang: str = "en",
) -> list[dict[str, Any]]:
    """Retrieve codes with localized translation for the requested language.

    Falls back to English display name if translation is absent.
    """
    stmt = (
        select(Code, CodeSystem.system_code)
        .join(CodeSystem, Code.system_id == CodeSystem.id)
        .where(Code.is_active.is_(True))
    )
    if system_code:
        stmt = stmt.where(CodeSystem.system_code == system_code)
    if category:
        stmt = stmt.where(Code.category == category)

    results = db.execute(stmt).all()
    output: list[dict[str, Any]] = []

    for code_obj, sys_code in results:
        # Check translation
        trans_stmt = select(CodeTranslation).where(
            CodeTranslation.code_id == code_obj.id,
            CodeTranslation.language == lang,
        )
        trans = db.scalars(trans_stmt).first()

        display_text = (
            trans.translated_text if trans and trans.translated_text else code_obj.display_en
        )
        review_status = trans.review_status if trans else "default_en"

        output.append(
            {
                "code_id": str(code_obj.id),
                "system_code": sys_code,
                "code": code_obj.code,
                "category": code_obj.category,
                "display_name": display_text,
                "display_en": code_obj.display_en,
                "language": lang,
                "review_status": review_status,
            }
        )

    return output


def get_localized_reasons(
    db: Session,
    category: str | None = None,
    lang: str = "en",
) -> list[dict[str, Any]]:
    """Retrieve reason codes with localized display text."""
    stmt = select(ReasonCode)
    if category:
        stmt = stmt.where(ReasonCode.list == category)

    reasons = db.scalars(stmt).all()
    output: list[dict[str, Any]] = []

    for r in reasons:
        display = r.description or r.code
        if lang != "en" and r.translations and isinstance(r.translations, dict):
            trans_val = r.translations.get(lang)
            if trans_val and trans_val.strip():
                display = trans_val

        output.append(
            {
                "id": str(r.id),
                "category": r.list,
                "code": r.code,
                "display_text": display,
                "description_en": r.description,
                "language": lang,
            }
        )

    return output
