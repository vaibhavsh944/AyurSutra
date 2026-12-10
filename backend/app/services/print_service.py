"""Print Framework and Document Rendering Service.

Implements PRD Section 6.9 (P0-PRINT-1 to P0-PRINT-3):
- P0-PRINT-1: Renders templates into thermal-slip layout (80 mm) and A4 PDF in
  English, Kannada, Hindi, and Marathi with bundled local fonts.
- P0-PRINT-2: Every print is logged. A reprint is prominently marked as a reprint.
- P0-PRINT-3: A test page prints Kannada, Hindi, Marathi and English lines and a QR
  from the Zero-PII QR codec to find printer and font problems now.
"""

import base64
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

import qrcode
from backend.app.core.qr_codec import encode_qr_payload
from backend.app.models.print_log import PrintLog
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))
ASSETS_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Register Bundled Local TrueType Fonts (Zero Runtime CDN)
FONTS_REGISTERED = False


def ensure_fonts_registered() -> None:
    """Register bundled Kannada, Devanagari, and Latin fonts with ReportLab."""
    global FONTS_REGISTERED
    if FONTS_REGISTERED:
        return

    latin_path = ASSETS_FONTS_DIR / "NotoSans-Regular.ttf"
    kannada_path = ASSETS_FONTS_DIR / "NotoSansKannada-Regular.ttf"
    devanagari_path = ASSETS_FONTS_DIR / "NotoSansDevanagari-Regular.ttf"

    if latin_path.exists():
        pdfmetrics.registerFont(TTFont("NotoSans", str(latin_path)))
    if kannada_path.exists():
        pdfmetrics.registerFont(TTFont("NotoSansKannada", str(kannada_path)))
    if devanagari_path.exists():
        pdfmetrics.registerFont(TTFont("NotoSansDevanagari", str(devanagari_path)))

    FONTS_REGISTERED = True


def get_font_for_language(lang: str) -> str:
    """Return registered font name for target language."""
    ensure_fonts_registered()
    if lang == "kn":
        return "NotoSansKannada"
    if lang in ("hi", "mr"):
        return "NotoSansDevanagari"
    return "NotoSans"


def generate_qr_image_reader(uhid: str, visit_id: str) -> tuple[ImageReader, str]:
    """Generate Zero-PII QR code image reader and payload (P0-ID-5 & P0-PRINT-3)."""
    payload = encode_qr_payload(uhid=uhid, visit_id=visit_id)
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=4,
        border=1,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf), payload


REPRINT_LABELS: dict[str, str] = {
    "en": "*** REPRINT ***",
    "kn": "*** ಮರುಮುದ್ರಣ ***",
    "hi": "*** पुनर्मुद्रण ***",
    "mr": "*** पुनर्मुद्रण ***",
}


def render_thermal_slip_80mm(
    template_name: str,
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render 80mm thermal receipt slip into PDF bytes and raw ESC/POS text layout.

    Width: 80 mm (226.77 pt). Height: 160 mm (453.54 pt).
    """
    ensure_fonts_registered()
    width_pt = 80 * mm
    height_pt = 160 * mm

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=(width_pt, height_pt))

    y = height_pt - 10 * mm

    # 1. Reprint Banner (P0-PRINT-2)
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(5 * mm, y - 2 * mm, width_pt - 10 * mm, 7 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 10)
        label = f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})"
        c.drawCentredString(width_pt / 2.0, y, label)
        y -= 8 * mm

    # 2. Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 12)
    c.drawCentredString(width_pt / 2.0, y, "AyurSutra Hospital")
    y -= 4.5 * mm
    c.setFont("NotoSans", 8)
    c.drawCentredString(width_pt / 2.0, y, "Ayurvedic & Panchakarma Centre")
    y -= 5 * mm

    # Divider line
    c.setLineWidth(0.5)
    c.line(5 * mm, y, width_pt - 5 * mm, y)
    y -= 5 * mm

    # 3. Multilingual Test Lines (P0-PRINT-3)
    c.setFont("NotoSansKannada", 9)
    c.drawString(6 * mm, y, "ಕನ್ನಡ: ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ಪರೀಕ್ಷೆ")
    y -= 5 * mm

    c.setFont("NotoSansDevanagari", 9)
    c.drawString(6 * mm, y, "हिन्दी: आयुर्सूत्र अस्पताल परीक्षण")
    y -= 5 * mm

    c.setFont("NotoSansDevanagari", 9)
    c.drawString(6 * mm, y, "मराठी: आयुर्सूत्र रुग्णालय चाचणी")
    y -= 5 * mm

    c.setFont("NotoSans", 9)
    c.drawString(6 * mm, y, "English: Print Service Test Slip")
    y -= 6 * mm

    # Divider line
    c.line(5 * mm, y, width_pt - 5 * mm, y)
    y -= 5 * mm

    # 4. Context Details
    uhid = str(data.get("uhid", "100000000005"))
    visit_id = str(data.get("visit_id", "VIS-20261122-0042"))

    c.setFont("NotoSans", 8)
    c.drawString(6 * mm, y, f"UHID: {uhid}")
    y -= 4 * mm
    c.drawString(6 * mm, y, f"Visit ID: {visit_id}")
    y -= 4 * mm
    c.drawString(6 * mm, y, f"Device: {device_id} | Time: {timestamp_ist}")
    y -= 6 * mm

    # 5. Zero-PII QR Code (P0-ID-5)
    qr_reader, qr_payload = generate_qr_image_reader(uhid=uhid, visit_id=visit_id)
    qr_size = 28 * mm
    c.drawImage(qr_reader, (width_pt - qr_size) / 2.0, y - qr_size, width=qr_size, height=qr_size)
    y -= qr_size + 3 * mm

    # QR Caption
    c.setFont("NotoSans", 7)
    c.drawCentredString(width_pt / 2.0, y, "Scan for Zero-PII Token / Check-in")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()

    # Raw ESC/POS text representation (standard 48 columns)
    reprint_tag = f"[REPRINT #{reprint_count}] " if is_reprint else ""
    raw_thermal_text = (
        f"================================================\n"
        f"          {reprint_tag}AYURSUTRA HOSPITAL\n"
        f"       Panchakarma & Ayurvedic Medicine\n"
        f"================================================\n"
        f"ಕನ್ನಡ: ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ ಪರೀಕ್ಷೆ\n"
        f"हिन्दी: आयुर्सूत्र अस्पताल परीक्षण\n"
        f"मराठी: आयुर्सूत्र रुग्णालय चाचणी\n"
        f"English: Print Service Test Slip\n"
        f"------------------------------------------------\n"
        f"UHID:     {uhid}\n"
        f"Visit ID: {visit_id}\n"
        f"Device:   {device_id}\n"
        f"Printed:  {timestamp_ist}\n"
        f"------------------------------------------------\n"
        f"Zero-PII QR Payload:\n"
        f"{qr_payload}\n"
        f"================================================\n"
    )

    return pdf_bytes, raw_thermal_text


SLIP_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "hospital": "AyurSutra Ayurvedic Hospital",
        "subtitle": "Ayurvedic & Panchakarma Centre",
        "token": "TOKEN",
        "uhid": "UHID",
        "visit": "Visit ID",
        "patient": "Patient",
        "age_gender": "Age / Gender",
        "date_time": "Date / Time",
        "service": "Service",
        "next_place": "Next Place to Go",
        "symbol": "Symbol",
        "colour": "Colour",
        "tear_off": "--- PATIENT TEAR-OFF TOKEN SLIP ---",
    },
    "kn": {
        "hospital": "ಆಯುರ್‌ಸೂತ್ರ ಆಯುರ್ವೇದ ಆಸ್ಪತ್ರೆ",
        "subtitle": "ಆಯುರ್ವೇದ ಮತ್ತು ಪಂಚಕರ್ಮ ಕೇಂದ್ರ",
        "token": "ಟೋಕನ್",
        "uhid": "ಯುಎಚ್ಐಡಿ",
        "visit": "ಭೇಟಿ ಸಂಖ್ಯೆ",
        "patient": "ರೋಗಿ",
        "age_gender": "ವಯಸ್ಸು / ಲಿಂಗ",
        "date_time": "ದಿನಾಂಕ / ಸಮಯ",
        "service": "ವಿಭಾಗ",
        "next_place": "ಮುಂದೆ ಹೋಗಬೇಕಾದ ಸ್ಥಳ",
        "symbol": "ಚಿಹ್ನೆ",
        "colour": "ಬಣ್ಣ",
        "tear_off": "--- ರೋಗಿಯ ಟೋಕನ್ ಕಟ್-ಚೀಟಿ ---",
    },
    "hi": {
        "hospital": "आयुर्सूत्र आयुर्वेदिक अस्पताल",
        "subtitle": "आयुर्वेदिक एवं पंचकर्म केंद्र",
        "token": "टोकन",
        "uhid": "यूएचआईडी",
        "visit": "भेंट आईडी",
        "patient": "रोगी",
        "age_gender": "आयु / लिंग",
        "date_time": "दिनांक / समय",
        "service": "विभाग",
        "next_place": "आगे जाने का स्थान",
        "symbol": "प्रतीक",
        "colour": "रंग",
        "tear_off": "--- रोगी टोकन पर्ची ---",
    },
    "mr": {
        "hospital": "आयुर्सूत्र आयुर्वेदिक रुग्णालय",
        "subtitle": "आयुर्वेदिक आणि पंचकर्म केंद्र",
        "token": "टोकन",
        "uhid": "युएचआयडी",
        "visit": "भेट क्रमांक",
        "patient": "रुग्ण",
        "age_gender": "वय / लिंग",
        "date_time": "दिनांक / वेळ",
        "service": "विभाग",
        "next_place": "पुढे जाण्याचे ठिकाण",
        "symbol": "चिन्ह",
        "colour": "रंग",
        "tear_off": "--- रुग्ण टोकन पावती ---",
    },
}


def render_patient_visit_slip_80mm(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render 80mm patient thermal visit slip in patient's language.

    PRD Section 6.2 & Section 12:
    - 80 mm thermal, in patient's language (Kannada, English, Hindi, Marathi)
    - Hospital name, UHID, Visit ID, Token in very large type, Name, Age/Gender,
      Service, Next place to go, Symbol with Colour name in text, Zero-PII QR.
    - Second small tear-off carrying token, symbol, colour name.
    - Reprint prominently marked with reprint banner and copy count.
    """
    ensure_fonts_registered()
    font_name = get_font_for_language(language)
    labels = SLIP_LABELS.get(language, SLIP_LABELS["en"])

    width_pt = 80 * mm
    height_pt = 210 * mm

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=(width_pt, height_pt))

    y = height_pt - 8 * mm

    # 1. Reprint Banner (PRD Section 6.2 & Section 12)
    if is_reprint:
        c.setFillColorRGB(0.85, 0.1, 0.1)
        c.rect(4 * mm, y - 2 * mm, width_pt - 8 * mm, 7 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 9)
        c.drawCentredString(
            width_pt / 2.0,
            y,
            f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})",
        )
        y -= 9 * mm

    # 2. Hospital Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont(font_name, 11)
    c.drawCentredString(width_pt / 2.0, y, labels["hospital"])
    y -= 4 * mm
    c.setFont(font_name, 7.5)
    c.drawCentredString(width_pt / 2.0, y, labels["subtitle"])
    y -= 4 * mm

    # Divider
    c.setLineWidth(0.5)
    c.line(4 * mm, y, width_pt - 4 * mm, y)
    y -= 5 * mm

    # 3. Very Large Token (PRD Section 6.2)
    token_num = data.get("token_number", 1)
    token_series = data.get("token_series", "MAIN")
    token_str = f"{token_num:03d}" if token_series == "MAIN" else f"{token_series}-{token_num:03d}"

    c.setFont("NotoSans", 28)
    c.drawCentredString(width_pt / 2.0, y - 6 * mm, token_str)
    y -= 13 * mm

    # Symbol and Colour in Text (Thermal prints black only - PRD Section 6.1)
    token_symbol = data.get("token_symbol", "Lotus")
    token_colour = data.get("token_colour", "Red")
    c.setFont(font_name, 8.5)
    c.drawCentredString(
        width_pt / 2.0,
        y,
        f"{labels['symbol']}: {token_symbol}  |  {labels['colour']}: {token_colour}",
    )
    y -= 5 * mm

    c.line(4 * mm, y, width_pt - 4 * mm, y)
    y -= 5 * mm

    # 4. Patient Demographics & Visit Info
    name = str(data.get("name", "Unknown Patient"))
    age = data.get("age", "")
    gender = str(data.get("gender", ""))
    uhid = str(data.get("uhid", ""))
    visit_id = str(data.get("visit_id", ""))
    service_name = str(data.get("service_name", data.get("service", "")))
    next_place = str(data.get("next_place", "Consultation Room"))

    c.setFont(font_name, 8.5)
    c.drawString(5 * mm, y, f"{labels['patient']}: {name}")
    y -= 4.5 * mm
    c.drawString(5 * mm, y, f"{labels['age_gender']}: {age} yrs / {gender}")
    y -= 4.5 * mm
    c.drawString(5 * mm, y, f"{labels['uhid']}: {uhid}")
    y -= 4.5 * mm
    c.drawString(5 * mm, y, f"{labels['visit']}: {visit_id}")
    y -= 4.5 * mm
    c.drawString(5 * mm, y, f"{labels['date_time']}: {timestamp_ist}")
    y -= 5 * mm

    # Service & Next Place
    c.line(4 * mm, y, width_pt - 4 * mm, y)
    y -= 4.5 * mm
    c.drawString(5 * mm, y, f"{labels['service']}: {service_name}")
    y -= 4.5 * mm
    c.setFont(font_name, 8.5)
    c.drawString(5 * mm, y, f"{labels['next_place']}:")
    y -= 4 * mm
    c.setFont(font_name, 9)
    c.drawString(7 * mm, y, f"-> {next_place}")
    y -= 6 * mm

    # 5. Zero-PII QR Code (PRD Section 6.2 & Section 12)
    qr_reader, qr_payload = generate_qr_image_reader(uhid=uhid, visit_id=visit_id)
    qr_size = 26 * mm
    c.drawImage(qr_reader, (width_pt - qr_size) / 2.0, y - qr_size, width=qr_size, height=qr_size)
    y -= qr_size + 5 * mm

    # 6. Tear-off Line and Second Small Tear-off Token Slip (PRD Section 6.2)
    c.setDash(2, 2)
    c.line(4 * mm, y, width_pt - 4 * mm, y)
    c.setDash()  # reset solid
    y -= 4 * mm

    c.setFont(font_name, 7)
    c.drawCentredString(width_pt / 2.0, y, labels["tear_off"])
    y -= 7 * mm

    c.setFont("NotoSans", 18)
    c.drawCentredString(width_pt / 2.0, y, token_str)
    y -= 4.5 * mm

    c.setFont(font_name, 7.5)
    c.drawCentredString(
        width_pt / 2.0,
        y,
        f"{labels['symbol']}: {token_symbol}  |  {labels['colour']}: {token_colour}",
    )

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()

    reprint_tag = f"[REPRINT #{reprint_count}] " if is_reprint else ""
    raw_text = (
        f"================================================\n"
        f"          {reprint_tag}{labels['hospital']}\n"
        f"------------------------------------------------\n"
        f"                 TOKEN: {token_str}\n"
        f"       Symbol: {token_symbol} | Colour: {token_colour}\n"
        f"------------------------------------------------\n"
        f"UHID:        {uhid}\n"
        f"Visit ID:    {visit_id}\n"
        f"Patient:     {name}\n"
        f"Age/Gender:  {age} / {gender}\n"
        f"Time:        {timestamp_ist}\n"
        f"Service:     {service_name}\n"
        f"Next Place:  {next_place}\n"
        f"------------------------------------------------\n"
        f"Zero-PII QR: {qr_payload}\n"
        f"------------------ TEAR-OFF --------------------\n"
        f"TOKEN: {token_str} | {token_symbol} / {token_colour}\n"
        f"================================================\n"
    )

    return pdf_bytes, raw_text


def render_prescription_advice_sheet_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render official Prescription and Advice Sheet (PRD Section 6.5).

    Zero-PII QR code contains only Prescription ID and checksum.
    """
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 20 * mm

    # 1. Reprint Banner
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(15 * mm, y - 4 * mm, width - 30 * mm, 10 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 14)
        label = f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})"
        c.drawCentredString(width / 2.0, y - 1 * mm, label)
        y -= 16 * mm

    # 2. Header
    c.setFillColorRGB(0.08, 0.35, 0.22)  # Ayurvedic Forest Green
    c.setFont("NotoSans", 18)
    c.drawString(15 * mm, y, "AyurSutra Ayurvedic Hospital")
    y -= 5 * mm
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "Outpatient Department — Prescription & Clinical Advice Sheet")
    y -= 6 * mm
    c.setLineWidth(1)
    c.setStrokeColorRGB(0.08, 0.35, 0.22)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # 3. Patient & Prescription Meta
    rx_id = str(data.get("prescription_id", "RX-261122-0001"))
    uhid = str(data.get("uhid", "AS-01-000001-8"))
    patient_name = str(data.get("name", "Patient Name"))
    age = data.get("age", "--")
    gender = str(data.get("gender", "--"))
    doctor_name = str(data.get("doctor_name", "Doctor"))
    doctor_qualifications = data.get("doctor_qualifications") or ""
    doctor_reg_number = data.get("doctor_reg_number") or ""
    doc_details = f"Dr. {doctor_name}"
    if doctor_qualifications:
        doc_details += f" ({doctor_qualifications})"
    if doctor_reg_number:
        doc_details += f" [Reg: {doctor_reg_number}]"
    font_name = get_font_for_language(language)

    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, f"Rx ID: {rx_id}")
    c.drawString(80 * mm, y, f"UHID: {uhid}")
    c.drawString(140 * mm, y, f"Date: {timestamp_ist[:10]}")
    y -= 6 * mm

    c.setFont(font_name, 11)
    c.drawString(15 * mm, y, f"Patient: {patient_name} ({age}y / {gender})")
    c.setFont("NotoSans", 9)
    c.drawString(130 * mm, y, f"Doctor: {doc_details}")
    y -= 8 * mm

    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # 4. Diagnoses
    diagnoses = data.get("diagnoses", [])
    if diagnoses:
        c.setFont("NotoSans", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(15 * mm, y, "Diagnosis (Nidana):")
        y -= 6 * mm
        c.setFont(font_name, 10)
        for diag in diagnoses:
            diag_str = f"• {diag.get('code', '')}: {diag.get('name', '')} ({diag.get('type', 'Provisional')})"
            c.drawString(20 * mm, y, diag_str)
            y -= 5 * mm
        y -= 4 * mm

    # 5. Prescribed Medicines (Aushadhi)
    prescriptions = data.get("prescriptions", [])
    has_e1 = any(rx.get("is_schedule_e1") for rx in prescriptions)

    # Schedule E(1) Caution Banner (PRD Section 7.6)
    if has_e1:
        c.setFillColorRGB(0.85, 0.15, 0.1)
        c.rect(15 * mm, y - 8 * mm, width - 30 * mm, 11 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 8)
        c.drawString(18 * mm, y - 2 * mm, "SCHEDULE E(1) CAUTION: To be taken under medical supervision only.")
        c.setFont("NotoSansDevanagari", 7.5)
        c.drawString(18 * mm, y - 6 * mm, "अनुसूची ई(1) चेतावनी: केवल चिकित्सीय देखरेख में ही सेवन करें।")
        y -= 13 * mm

    c.setFont("NotoSans", 12)
    c.setFillColorRGB(0.08, 0.35, 0.22)
    c.drawString(15 * mm, y, "Prescribed Medicines (Aushadhi):")
    y -= 7 * mm

    # Table header
    c.setFillColorRGB(0.95, 0.95, 0.95)
    c.rect(15 * mm, y - 2 * mm, width - 30 * mm, 6 * mm, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 9)
    c.drawString(18 * mm, y, "Medicine / Formulation")
    c.drawString(75 * mm, y, "Dose, Unit & Timing")
    c.drawString(130 * mm, y, "Anupana (Vehicle)")
    c.drawString(170 * mm, y, "Duration")
    y -= 7 * mm

    for rx in prescriptions:
        c.setFont(font_name, 9)
        # Medicine name in CAPITAL LETTERS (PRD Section 7.6)
        med_cap_name = str(rx.get("medicine_name", rx.get("medicine_code", ""))).upper()
        if rx.get("is_schedule_e1"):
            med_cap_name += " [Sch E(1)]"
        c.drawString(18 * mm, y, med_cap_name)

        dose_unit = f"{rx.get('dose', '')} {rx.get('unit', '') or ''}".strip()
        timing_sk = rx.get("sevana_kala") or rx.get("timing") or ""
        c.drawString(75 * mm, y, f"{dose_unit} | {timing_sk}")
        c.drawString(130 * mm, y, str(rx.get("anupana", "")))
        c.drawString(170 * mm, y, f"{rx.get('duration_days', '')} days")
        y -= 6 * mm
    y -= 5 * mm

    # 6. Treatment Plan (Panchakarma / Procedures)
    plans = data.get("plans", [])
    if plans:
        c.setFont("NotoSans", 12)
        c.setFillColorRGB(0.08, 0.35, 0.22)
        c.drawString(15 * mm, y, "Panchakarma / Procedure Plan (Chikitsa):")
        y -= 6 * mm
        for pl in plans:
            c.setFont(font_name, 10)
            c.drawString(20 * mm, y, f"• {pl.get('procedure_name', pl.get('procedure_code', ''))} — {pl.get('sittings', 1)} sitting(s)")
            y -= 5 * mm
            if pl.get("instructions"):
                c.setFont(font_name, 8)
                c.drawString(25 * mm, y, f"Note: {pl.get('instructions')}")
                y -= 4 * mm
        y -= 5 * mm

    # 7. Advice & Follow Up
    advice = data.get("advice", "")
    if advice:
        c.setFont("NotoSans", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(15 * mm, y, "Advice & Pathya (Diet/Lifestyle):")
        y -= 5 * mm
        c.setFont(font_name, 9)
        c.drawString(20 * mm, y, str(advice))
        y -= 8 * mm

    follow_up = data.get("follow_up_date")
    if follow_up:
        c.setFont("NotoSans", 10)
        c.drawString(15 * mm, y, f"Follow-up Date: {follow_up}")
        y -= 10 * mm

    # 8. Zero-PII QR Code and Signatures (at bottom)
    qr_payload_rx = f"RX|{rx_id}|{hashlib.sha256(rx_id.encode()).hexdigest()[:16]}"
    qr_img = qrcode.make(qr_payload_rx, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr_buf = BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    qr_reader = ImageReader(qr_buf)

    c.drawImage(qr_reader, width - 45 * mm, 20 * mm, width=25 * mm, height=25 * mm)
    c.setFont("NotoSans", 7)
    c.drawString(width - 45 * mm, 16 * mm, "Zero-PII Rx QR")

    c.setFont("NotoSans", 8)
    c.drawString(15 * mm, 28 * mm, f"Prescription ID: {rx_id}   Checksum: {hashlib.sha256(rx_id.encode()).hexdigest()[:12]}")
    c.drawString(15 * mm, 22 * mm, f"Doctor Signature: {doc_details}")
    if data.get("faculty_cosigned_by"):
        c.drawString(15 * mm, 16 * mm, f"Faculty Cosigner: Dr. {data.get('faculty_cosigned_by')}")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()

    e1_text = "SCHEDULE E(1) CAUTION: To be taken under medical supervision only.\n" if has_e1 else ""
    raw_text = (
        f"PRESCRIPTION SHEET: {rx_id}\n"
        f"UHID: {uhid} | Doctor: {doc_details}\n"
        f"Medicines: {len(prescriptions)} | Plans: {len(plans)}\n"
        f"{e1_text}"
        f"QR: {qr_payload_rx}\n"
    )
    return pdf_bytes, raw_text


def render_daily_procedure_register_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render Daily Procedure Register A4 landscape (PRD Section 9.5 & Section 15).

    Lists every session of the day: date, token, name, UHID, procedure, room, therapist, start, end, state, adverse event flag.
    """
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=landscape(A4))
    width, height = landscape(A4)

    y = height - 15 * mm

    # Reprint banner
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(15 * mm, y - 4 * mm, width - 30 * mm, 8 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 11)
        c.drawCentredString(width / 2.0, y - 1 * mm, f"*** REPRINT (Copy #{reprint_count}) ***")
        y -= 12 * mm

    # Hospital Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 16)
    c.drawString(15 * mm, y, "KLE AYURVEDIC HOSPITAL & RESEARCH CENTRE")
    c.setFont("NotoSans", 10)
    c.drawString(width - 80 * mm, y, f"Date: {data.get('date', 'Today')}")
    y -= 6 * mm

    c.setFont("NotoSans", 12)
    c.drawString(15 * mm, y, "DAILY PANCHAKARMA PROCEDURE REGISTER")
    c.setFont("NotoSans", 8)
    c.drawString(width - 80 * mm, y, f"Printed: {timestamp_ist}")
    y -= 6 * mm

    c.setLineWidth(0.8)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # Table Header
    c.setFont("NotoSans", 9)
    c.setFillColorRGB(0.9, 0.9, 0.9)
    c.rect(15 * mm, y - 2 * mm, width - 30 * mm, 7 * mm, fill=1, stroke=1)
    c.setFillColorRGB(0, 0, 0)

    # Columns: Token (12mm), UHID (28mm), Name (45mm), Procedure (45mm), Room (30mm), Therapist (35mm), Start (18mm), End (18mm), State (22mm), AE (15mm)
    x = 17 * mm
    c.drawString(x, y, "Token")
    x += 16 * mm
    c.drawString(x, y, "UHID")
    x += 30 * mm
    c.drawString(x, y, "Patient Name")
    x += 48 * mm
    c.drawString(x, y, "Procedure")
    x += 48 * mm
    c.drawString(x, y, "Room")
    x += 32 * mm
    c.drawString(x, y, "Therapist")
    x += 38 * mm
    c.drawString(x, y, "Start")
    x += 20 * mm
    c.drawString(x, y, "End")
    x += 20 * mm
    c.drawString(x, y, "State")
    x += 24 * mm
    c.drawString(x, y, "AE Flag")
    y -= 8 * mm

    # Rows
    sessions_list = data.get("sessions", [])
    c.setFont("NotoSans", 8)
    for s in sessions_list:
        if y < 20 * mm:
            c.showPage()
            y = height - 20 * mm
            c.setFont("NotoSans", 8)

        x = 17 * mm
        c.drawString(x, y, str(s.get("token", "-")))
        x += 16 * mm
        c.drawString(x, y, str(s.get("uhid", "-")))
        x += 30 * mm
        c.drawString(x, y, str(s.get("patient_name", "-"))[:24])
        x += 48 * mm
        c.drawString(x, y, str(s.get("procedure", "-"))[:24])
        x += 48 * mm
        c.drawString(x, y, str(s.get("room", "-"))[:16])
        x += 32 * mm
        c.drawString(x, y, str(s.get("therapist", "-"))[:18])
        x += 38 * mm
        c.drawString(x, y, str(s.get("start", "-")))
        x += 20 * mm
        c.drawString(x, y, str(s.get("end", "-")))
        x += 20 * mm
        c.drawString(x, y, str(s.get("state", "-")))
        x += 24 * mm
        ae_flag = "YES" if s.get("has_ae") else "NO"
        if s.get("has_ae"):
            c.setFillColorRGB(0.8, 0, 0)
        c.drawString(x, y, ae_flag)
        c.setFillColorRGB(0, 0, 0)

        y -= 6 * mm

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    raw_text = f"DAILY PROCEDURE REGISTER: {data.get('date')} ({len(sessions_list)} sessions)"
    return pdf_bytes, raw_text


def render_schedule_card_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render Panchakarma Treatment Schedule Card A4 portrait (PRD Section 8.3 #6)."""
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 20 * mm

    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(15 * mm, y - 4 * mm, width - 30 * mm, 8 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 11)
        c.drawCentredString(width / 2.0, y - 1 * mm, f"*** REPRINT (Copy #{reprint_count}) ***")
        y -= 12 * mm

    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 16)
    c.drawString(15 * mm, y, "KLE AYURVEDIC HOSPITAL & RESEARCH CENTRE")
    y -= 6 * mm
    c.setFont("NotoSans", 13)
    c.drawString(15 * mm, y, "TREATMENT SCHEDULE CARD / ಚಿಕಿತ್ಸಾ ವೇಳಾಪಟ್ಟಿ")
    y -= 6 * mm

    c.setLineWidth(0.8)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # Patient info box
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, f"Course ID: {data.get('course_id', '-')}")
    c.drawString(100 * mm, y, f"UHID: {data.get('uhid', '-')}")
    y -= 6 * mm
    c.drawString(15 * mm, y, f"Patient Name: {data.get('patient_name', '-')}")
    c.drawString(100 * mm, y, f"Gender: {data.get('patient_gender', '-')}")
    y -= 6 * mm
    c.drawString(15 * mm, y, f"Procedure: {data.get('procedure_name', '-')}")
    c.drawString(100 * mm, y, f"Total Sittings: {data.get('total_sittings', '-')}")
    y -= 10 * mm

    # Sittings table
    c.setFont("NotoSans", 9)
    c.setFillColorRGB(0.9, 0.9, 0.9)
    c.rect(15 * mm, y - 2 * mm, width - 30 * mm, 6 * mm, fill=1, stroke=1)
    c.setFillColorRGB(0, 0, 0)

    x = 18 * mm
    c.drawString(x, y, "Sitting #")
    x += 24 * mm
    c.drawString(x, y, "Date")
    x += 32 * mm
    c.drawString(x, y, "Time Window")
    x += 42 * mm
    c.drawString(x, y, "Room")
    x += 42 * mm
    c.drawString(x, y, "Therapist")
    y -= 7 * mm

    c.setFont("NotoSans", 8.5)
    for s in data.get("sessions", []):
        x = 18 * mm
        c.drawString(x, y, str(s.get("sitting_number", "-")))
        x += 24 * mm
        c.drawString(x, y, str(s.get("date", "-")))
        x += 32 * mm
        c.drawString(x, y, f"{s.get('start_time', '-')} - {s.get('end_time', '-')}")
        x += 42 * mm
        c.drawString(x, y, str(s.get("room_name", "-"))[:20])
        x += 42 * mm
        c.drawString(x, y, str(s.get("therapist_name", "-"))[:20])
        y -= 6 * mm

    y -= 6 * mm
    # Preparation instructions
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "Preparation & Diet Instructions / ಸೂಚನೆಗಳು:")
    y -= 6 * mm
    c.setFont("NotoSans", 8.5)
    instructions = data.get("instructions") or (
        "1. Arrive 15 minutes before the scheduled time.\n"
        "2. Consume light warm diet at least 2 hours prior to the procedure.\n"
        "3. Avoid cold drinks, direct breeze and heavy exertion after the therapy.\n"
        "4. Follow the specific pathya prescribed by your treating Ayurvedic physician."
    )
    for line in instructions.split("\n"):
        c.drawString(18 * mm, y, line)
        y -= 5 * mm

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    raw_text = f"SCHEDULE CARD: {data.get('course_id')} | UHID: {data.get('uhid')}"
    return pdf_bytes, raw_text


def render_opd_panchakarma_chart_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render OPD Panchakarma Chart (A4 PDF) in en, kn, hi, mr with bundled fonts."""
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    font_name = get_font_for_language(language)

    y = height - 20 * mm

    # Reprint Banner
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(15 * mm, y - 4 * mm, width - 30 * mm, 9 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 12)
        label = f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})"
        c.drawCentredString(width / 2.0, y - 1 * mm, label)
        y -= 14 * mm

    # Hospital Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 16)
    c.drawString(15 * mm, y, "AyurSutra Hospital Management System")
    y -= 5 * mm
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "KLE Ayurvedic Hospital & Research Centre — Panchakarma Unit")
    y -= 7 * mm

    c.setLineWidth(1)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # Document Title in 4 languages
    titles = {
        "en": "OPD Panchakarma Examination and Procedure Chart",
        "kn": "ಒಪಿಡಿ ಪಂಚಕರ್ಮ ತಪಾಸಣೆ ಮತ್ತು ಚಿಕಿತ್ಸಾ ಪಟ್ಟಿ",
        "hi": "ओपीडी पंचकर्म परीक्षण एवं प्रक्रिया चार्ट",
        "mr": "ओपीडी पंचकर्म तपासणी व उपचार तक्ता",
    }
    c.setFont(font_name, 13)
    c.drawString(15 * mm, y, titles.get(language, titles["en"]))
    y -= 8 * mm

    # Zero-PII QR code
    uhid = data.get("uhid", "UHID-DEMO-001")
    visit_id = data.get("visit_id", "VISIT-001")
    qr_img, qr_payload = generate_qr_image_reader(uhid=uhid, visit_id=visit_id)
    c.drawImage(qr_img, width - 45 * mm, y - 25 * mm, width=28 * mm, height=28 * mm)

    # Patient Details Box
    c.setFont("NotoSans", 9)
    c.drawString(15 * mm, y, f"UHID: {uhid}")
    c.drawString(70 * mm, y, f"Patient: {data.get('patient_name', 'Patient')}")
    y -= 5 * mm
    c.drawString(15 * mm, y, f"Age/Gender: {data.get('age', '45')} / {data.get('gender', 'M')}")
    c.drawString(70 * mm, y, f"Consulting Doctor: {data.get('doctor_name', 'Dr. Faculty')}")
    y -= 5 * mm
    c.drawString(15 * mm, y, f"Date: {data.get('date', timestamp_ist)}")
    y -= 10 * mm

    # Examination Section
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "AYURVEDIC EXAMINATION (PARIKSHA)")
    y -= 3 * mm
    c.setLineWidth(0.5)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    exam_answers = data.get("exam_answers", {})
    c.setFont("NotoSans", 8.5)
    exam_fields = [
        ("Nadi (Pulse)", exam_answers.get("nadi", "Vata-Pitta")),
        ("Mutra (Urine)", exam_answers.get("mutra", "Prakrita")),
        ("Mala (Stool)", exam_answers.get("mala", "Sama / Vibandha")),
        ("Jihva (Tongue)", exam_answers.get("jihva", "Sama (Coated)")),
        ("Shabda (Voice)", exam_answers.get("shabda", "Prakrita")),
        ("Sparsha (Skin)", exam_answers.get("sparsha", "Ruksha")),
        ("Drik (Eyes)", exam_answers.get("drik", "Prakrita")),
        ("Akriti (Build)", exam_answers.get("akriti", "Madhyama")),
        ("Agni (Digestion)", exam_answers.get("agni", "Mandagni")),
        ("Koshtha (Bowel)", exam_answers.get("koshtha", "Krura")),
    ]
    for idx, (label, val) in enumerate(exam_fields):
        col_x = 15 * mm if (idx % 2 == 0) else 105 * mm
        c.drawString(col_x, y, f"{label}: {val}")
        if idx % 2 == 1:
            y -= 4.5 * mm
    if len(exam_fields) % 2 != 0:
        y -= 4.5 * mm
    y -= 5 * mm

    # Treatment Course Plan
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "PANCHAKARMA TREATMENT PLAN")
    y -= 3 * mm
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    procedures = data.get("procedures", [{"name": "Sarvanga Abhyanga", "days": "7 days", "medicine": "Mahanarayana Taila"}])
    c.setFont("NotoSans", 8.5)
    for p in procedures:
        c.drawString(15 * mm, y, f"• {p.get('name')}: {p.get('days')} ({p.get('medicine', 'Standard Taila')})")
        y -= 4.5 * mm
    y -= 5 * mm

    # Shuddhi Assessment / Clinical Notes
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "SHUDDHI ASSESSMENT & CLINICAL NOTES")
    y -= 3 * mm
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    shuddhi_grade = data.get("shuddhi_grade", "PRAVARA")
    c.setFont("NotoSans", 8.5)
    c.drawString(15 * mm, y, f"Shuddhi Grade: {shuddhi_grade}")
    y -= 4.5 * mm
    c.drawString(15 * mm, y, f"Notes: {data.get('notes', 'Course progressing favorably. Pathya advised.')}")
    y -= 15 * mm

    # Signatures
    c.drawString(15 * mm, y, "Doctor Signature: _______________________")
    c.drawString(110 * mm, y, "Panchakarma Supervisor: _______________________")
    y -= 10 * mm

    # Footer
    c.setFont("NotoSans", 7)
    c.drawString(15 * mm, 12 * mm, f"AyurSutra System Print | Timestamp: {timestamp_ist} | Device: {device_id}")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    raw_text = f"OPD PANCHAKARMA CHART: UHID {uhid}"
    return pdf_bytes, raw_text


def render_basti_fitness_form_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render Basti Pre-Procedure Fitness & Administration Form (A4 PDF) in 4 languages."""
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    font_name = get_font_for_language(language)

    y = height - 20 * mm

    # Reprint Banner
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(15 * mm, y - 4 * mm, width - 30 * mm, 9 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 12)
        label = f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})"
        c.drawCentredString(width / 2.0, y - 1 * mm, label)
        y -= 14 * mm

    # Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 16)
    c.drawString(15 * mm, y, "AyurSutra Hospital Management System")
    y -= 5 * mm
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "KLE Ayurvedic Hospital & Research Centre — Panchakarma Department")
    y -= 7 * mm

    c.setLineWidth(1)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 8 * mm

    # Title
    titles = {
        "en": "Basti Pre-Procedure Fitness & Administration Form",
        "kn": "ಬಸ್ತಿ ಪೂರ್ವ ಸಾಮರ್ಥ್ಯ ಮತ್ತು ಆಡಳಿತ ನಮೂನೆ",
        "hi": "बस्ति पूर्व योग्यता एवं प्रशासन प्रपत्र",
        "mr": "बस्ती पूर्व पात्रता व प्रशासन नमुना",
    }
    c.setFont(font_name, 13)
    c.drawString(15 * mm, y, titles.get(language, titles["en"]))
    y -= 8 * mm

    uhid = data.get("uhid", "UHID-DEMO-001")
    visit_id = data.get("visit_id", "VISIT-001")
    qr_img, qr_payload = generate_qr_image_reader(uhid=uhid, visit_id=visit_id)
    c.drawImage(qr_img, width - 45 * mm, y - 25 * mm, width=28 * mm, height=28 * mm)

    c.setFont("NotoSans", 9)
    c.drawString(15 * mm, y, f"UHID: {uhid}")
    c.drawString(70 * mm, y, f"Patient: {data.get('patient_name', 'Patient')}")
    y -= 5 * mm
    c.drawString(15 * mm, y, f"Age/Gender: {data.get('age', '45')} / {data.get('gender', 'M')}")
    c.drawString(70 * mm, y, f"Treating Doctor: {data.get('doctor_name', 'Dr. Faculty')}")
    y -= 5 * mm
    c.drawString(15 * mm, y, f"Scheduled Date: {data.get('date', timestamp_ist)}")
    y -= 10 * mm

    # Basti Prescription Details
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "BASTI PRESCRIPTION & DOSAGE")
    y -= 3 * mm
    c.setLineWidth(0.5)
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    c.setFont("NotoSans", 8.5)
    c.drawString(15 * mm, y, f"Basti Type: {data.get('basti_type', 'ANUVASANA')} Basti")
    c.drawString(70 * mm, y, f"Medicine / Taila: {data.get('medicine_name', 'Ksheerabala 101')}")
    c.drawString(140 * mm, y, f"Planned Volume: {data.get('quantity_ml', 60)} ml")
    y -= 8 * mm

    # Pre-procedure Fitness Checklist
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "PRE-PROCEDURE FITNESS CHECKLIST")
    y -= 3 * mm
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    checklist = data.get("checklist_items", [
        ("Vitals (BP, Pulse, Temp, SpO2) within limits", "PASSED"),
        ("Bladder emptied prior to procedure (Mutrautsarga)", "YES"),
        ("Bowel evacuated (Malotsarga completed)", "YES"),
        ("Appropriate light diet taken 2-3 hours prior (for Anuvasana)", "CONFIRMED"),
        ("No fever, acute indigestion, or acute diarrhea present", "FIT"),
    ])
    c.setFont("NotoSans", 8.5)
    for q, ans in checklist:
        c.drawString(15 * mm, y, f"• {q}")
        c.drawRightString(width - 20 * mm, y, f"[ {ans} ]")
        y -= 4.5 * mm
    y -= 6 * mm

    # Administration & Retention Record
    c.setFont("NotoSans", 10)
    c.drawString(15 * mm, y, "ADMINISTRATION & RETENTION TIME")
    y -= 3 * mm
    c.line(15 * mm, y, width - 15 * mm, y)
    y -= 6 * mm

    c.setFont("NotoSans", 8.5)
    c.drawString(15 * mm, y, f"Given Time: {data.get('given_time', '10:00 AM')}")
    c.drawString(70 * mm, y, f"Evacuation Time: {data.get('evacuation_time', '01:30 PM')}")
    c.drawString(140 * mm, y, f"Retention Time: {data.get('retention_minutes', 210)} min")
    y -= 5 * mm
    c.drawString(15 * mm, y, f"Evacuation Response: {data.get('evacuation_notes', 'Natural urge, no discomfort')}")
    y -= 15 * mm

    # Verification Signatures
    c.drawString(15 * mm, y, "Doctor Clearance: _______________________")
    c.drawString(110 * mm, y, "Therapist Sign: _______________________")

    # Footer
    c.setFont("NotoSans", 7)
    c.drawString(15 * mm, 12 * mm, f"AyurSutra Basti Record | Timestamp: {timestamp_ist} | Device: {device_id}")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    raw_text = f"BASTI FITNESS FORM: UHID {uhid}"
    return pdf_bytes, raw_text


def render_a4_pdf(
    template_name: str,
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render standard A4 document layout (210 x 297 mm) with ReportLab."""
    ensure_fonts_registered()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 25 * mm

    # 1. Reprint Banner
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(20 * mm, y - 4 * mm, width - 40 * mm, 10 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 14)
        label = f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})"
        c.drawCentredString(width / 2.0, y - 1 * mm, label)
        y -= 16 * mm

    # 2. Hospital Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("NotoSans", 18)
    c.drawString(20 * mm, y, "AyurSutra Hospital Management System")
    y -= 6 * mm
    c.setFont("NotoSans", 11)
    c.drawString(20 * mm, y, "KLE Ayurvedic Hospital & Research Centre")
    y -= 8 * mm

    c.setLineWidth(1)
    c.line(20 * mm, y, width - 20 * mm, y)
    y -= 10 * mm

    # 3. Document Title
    doc_font = get_font_for_language(language)
    c.setFont(doc_font, 14)
    title = data.get("title", "Clinical Document / Test Report")
    c.drawString(20 * mm, y, str(title))
    y -= 12 * mm

    # 4. Multilingual Section (P0-PRINT-3)
    c.setFont("NotoSansKannada", 12)
    c.drawString(20 * mm, y, "ಕನ್ನಡ: ಆಯುರ್‌ಸೂತ್ರ ಆಸ್ಪತ್ರೆ - ಪರಿಶೀಲನಾ ವರದಿ ಮತ್ತು ಪರೀಕ್ಷಾ ಮುದ್ರಣ")
    y -= 8 * mm

    c.setFont("NotoSansDevanagari", 12)
    c.drawString(20 * mm, y, "हिन्दी: आयुर्सूत्र अस्पताल - सत्यापन प्रतिवेदन एवं परीक्षण मुद्रण")
    y -= 8 * mm

    c.setFont("NotoSansDevanagari", 12)
    c.drawString(20 * mm, y, "मराठी: आयुर्सूत्र रुग्णालय - पडताळणी अहवाल आणि चाचणी मुद्रण")
    y -= 8 * mm

    c.setFont("NotoSans", 12)
    c.drawString(20 * mm, y, "English: Official AyurSutra Hospital Verification Document")
    y -= 14 * mm

    # 5. Patient & Visit Information Box
    uhid = str(data.get("uhid", "100000000005"))
    visit_id = str(data.get("visit_id", "VIS-20261122-0042"))

    c.setLineWidth(0.5)
    c.rect(20 * mm, y - 35 * mm, width - 40 * mm, 35 * mm, stroke=1, fill=0)

    c.setFont("NotoSans", 10)
    c.drawString(25 * mm, y - 8 * mm, f"UHID: {uhid}")
    c.drawString(25 * mm, y - 16 * mm, f"Visit Identifier: {visit_id}")
    c.drawString(25 * mm, y - 24 * mm, f"Printed By Device: {device_id}")
    c.drawString(25 * mm, y - 32 * mm, f"Timestamp (IST): {timestamp_ist}")

    # QR Code inside box on the right
    qr_reader, qr_payload = generate_qr_image_reader(uhid=uhid, visit_id=visit_id)
    c.drawImage(qr_reader, width - 52 * mm, y - 33 * mm, width=30 * mm, height=30 * mm)

    y -= 45 * mm

    # 6. Footer Notes
    c.setFont("NotoSans", 9)
    c.drawString(20 * mm, y, "Zero Personal Identifiable Information (PII) QR Codec Verification:")
    y -= 5 * mm
    c.setFont("NotoSans", 8)
    c.drawString(20 * mm, y, f"Encrypted QR Payload: {qr_payload}")
    y -= 15 * mm

    c.drawString(20 * mm, y, "Clinician Signature: _______________________      Date: ____________")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()

    raw_text = (
        f"A4 DOCUMENT: {title}\n"
        f"UHID: {uhid} | Visit: {visit_id}\n"
        f"Reprint: {is_reprint} (#{reprint_count})\n"
        f"Payload: {qr_payload}\n"
    )

    return pdf_bytes, raw_text


@dataclass(frozen=True)
class PrintResult:
    """A rendered print job: its audit record plus the generated artifacts."""

    print_log: PrintLog
    pdf_bytes: bytes
    raw_text: str

    @property
    def pdf_base64(self) -> str:
        return base64.b64encode(self.pdf_bytes).decode()


def render_visit_summary_a4(
    language: str,
    is_reprint: bool,
    reprint_count: int,
    data: dict[str, Any],
    timestamp_ist: str,
    device_id: str,
) -> tuple[bytes, str]:
    """Render comprehensive A4 Patient Visit Summary (demographics, vitals, allergies, diagnoses, Rx, plans, follow-up)."""
    ensure_fonts_registered()
    font_name = get_font_for_language(language)
    width_pt, height_pt = A4
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)

    y = height_pt - 18 * mm
    if is_reprint:
        c.setFillColorRGB(0.8, 0, 0)
        c.rect(18 * mm, y - 2 * mm, width_pt - 36 * mm, 8 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("NotoSans", 11)
        c.drawCentredString(width_pt / 2.0, y + 0.5 * mm, f"{REPRINT_LABELS.get(language, '*** REPRINT ***')} (Copy #{reprint_count})")
        y -= 12 * mm

    c.setFillColorRGB(0.1, 0.25, 0.15)
    c.setFont(font_name, 16)
    c.drawString(18 * mm, y, "AyurSutra Ayurvedic Hospital — Patient Visit Summary")
    y -= 6 * mm
    c.setFillColorRGB(0.3, 0.3, 0.3)
    c.setFont("NotoSans", 9)
    c.drawString(
        18 * mm,
        y,
        f"Visit ID: {data.get('visit_id', '-')}  |  UHID: {data.get('uhid', '-')}  |  Status: {data.get('consultation_status', data.get('visit_status', '-'))}",
    )
    y -= 4 * mm
    c.line(18 * mm, y, width_pt - 18 * mm, y)
    y -= 7 * mm

    c.setFillColorRGB(0, 0, 0)
    c.setFont(font_name, 10)
    c.drawString(18 * mm, y, f"Patient: {data.get('name', '-')}   ({data.get('age', '-')} yrs / {data.get('gender', '-')})")
    y -= 5 * mm
    c.drawString(18 * mm, y, f"Consulting Physician: {data.get('doctor_name', '-')}   |   Department: {data.get('department_code', 'KAYACHIKITSA')}")
    y -= 6 * mm

    if data.get("vitals"):
        vit = data["vitals"]
        c.setFont("NotoSans", 9)
        c.drawString(
            18 * mm,
            y,
            f"Vitals: BP {vit.get('systolic_bp','-')}/{vit.get('diastolic_bp','-')} mmHg | Pulse {vit.get('pulse_bpm','-')} bpm | Temp {vit.get('temperature_c','-')}°C | SpO2 {vit.get('spo2_percent','-')}% | Wt {vit.get('weight_kg','-')} kg | BMI {vit.get('bmi','-')}",
        )
        y -= 6 * mm

    c.setFont("NotoSans", 9)
    c.drawString(18 * mm, y, f"Allergy Status: {data.get('allergy_summary', 'Assessed')}")
    y -= 6 * mm

    if data.get("diagnoses"):
        dx_str = ", ".join(f"{d.get('code')} ({'Primary' if d.get('is_primary') else 'Secondary'})" for d in data["diagnoses"])
        c.drawString(18 * mm, y, f"Diagnosis: {dx_str}")
        y -= 6 * mm

    if data.get("examination_notes"):
        c.drawString(18 * mm, y, "Examination Notes:")
        y -= 4.5 * mm
        for line in str(data["examination_notes"]).splitlines()[:6]:
            c.drawString(22 * mm, y, line[:105])
            y -= 4.2 * mm
        y -= 2 * mm

    if data.get("prescriptions"):
        c.drawString(18 * mm, y, "Prescribed Medications:")
        y -= 4.5 * mm
        for idx, rx in enumerate(data["prescriptions"][:10], start=1):
            c.drawString(
                22 * mm,
                y,
                f"{idx}. {rx.get('medicine_name', rx.get('medicine_code'))} — {rx.get('dose')} {rx.get('unit') or ''} | {rx.get('sevana_kala') or rx.get('timing')} | {rx.get('anupana')} | {rx.get('duration_days')} days",
            )
            y -= 4.5 * mm
        y -= 2 * mm

    if data.get("plans"):
        c.drawString(18 * mm, y, "Panchakarma Therapy Plans:")
        y -= 4.5 * mm
        for pl in data["plans"][:6]:
            c.drawString(22 * mm, y, f"- {pl.get('procedure_code')} ({pl.get('sittings')} sittings): {pl.get('instructions') or ''}"[:105])
            y -= 4.5 * mm
        y -= 2 * mm

    if data.get("follow_up_date"):
        c.drawString(18 * mm, y, f"Recommended Follow-Up Date: {data['follow_up_date']}")
        y -= 6 * mm

    y = max(y, 28 * mm)
    c.setFillColorRGB(0.35, 0.35, 0.35)
    c.setFont("NotoSans", 8)
    c.drawString(18 * mm, 18 * mm, f"Generated: {timestamp_ist} | Device: {device_id} | Approval: {data.get('approval_label', 'Signed Clinical Record')}")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    raw_text = (
        f"VISIT SUMMARY | Visit: {data.get('visit_id')} | UHID: {data.get('uhid')} | Patient: {data.get('name')}\n"
        f"Doctor: {data.get('doctor_name')} | Status: {data.get('consultation_status')}\n"
    )
    return pdf_bytes, raw_text


def execute_print(
    session: Session,
    user: AppUser,
    device_id: str,
    template_name: str,
    document_type: str,
    language: str,
    context_reference: str,
    data: dict[str, Any],
    is_reprint_requested: bool = False,
) -> PrintResult:
    """Execute document rendering, enforce reprint detection, and log to print_log and event_log.

    PRD Section 6.9:
    - P0-PRINT-1: Thermal-slip (80mm) or A4 PDF in en, kn, hi, mr.
    - P0-PRINT-2: Every print logged in print_log; reprints marked.
    """
    now_utc = datetime.now(UTC)
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

    # Check for existing print of this context_reference (P0-PRINT-2)
    stmt = (
        select(PrintLog)
        .where(
            PrintLog.context_reference == context_reference,
            PrintLog.voided_at.is_(None),
        )
        .order_by(PrintLog.created_at.desc())
    )
    previous_print = session.scalars(stmt).first()

    is_reprint = False
    reprint_count = 0
    original_id = None

    if previous_print or is_reprint_requested:
        is_reprint = True
        reprint_count = (previous_print.reprint_count + 1) if previous_print else 1
        original_id = (
            previous_print.original_print_id or previous_print.id if previous_print else None
        )

    # Render Document
    if template_name == "patient_visit_slip":
        document_type = "thermal_slip_80mm"
        pdf_bytes, raw_text = render_patient_visit_slip_80mm(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "daily_procedure_register":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_daily_procedure_register_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "treatment_schedule_card":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_schedule_card_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "prescription_advice_sheet":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_prescription_advice_sheet_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "opd_panchakarma_chart":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_opd_panchakarma_chart_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "basti_fitness_form":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_basti_fitness_form_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif template_name == "visit_summary":
        document_type = "a4_pdf"
        pdf_bytes, raw_text = render_visit_summary_a4(
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    elif document_type == "a4_pdf":
        pdf_bytes, raw_text = render_a4_pdf(
            template_name=template_name,
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )
    else:
        document_type = "thermal_slip_80mm"
        pdf_bytes, raw_text = render_thermal_slip_80mm(
            template_name=template_name,
            language=language,
            is_reprint=is_reprint,
            reprint_count=reprint_count,
            data=data,
            timestamp_ist=now_ist,
            device_id=device_id,
        )

    checksum = hashlib.sha256(pdf_bytes).hexdigest()

    # Create PrintLog record (P0-PRINT-2)
    print_log_entry = PrintLog(
        template_name=template_name,
        document_type=document_type,
        language=language,
        is_reprint=is_reprint,
        reprint_count=reprint_count,
        original_print_id=original_id,
        context_reference=context_reference,
        content_checksum=checksum,
        created_at=now_utc,
        created_by=user.user_id,
        created_device=device_id,
        updated_at=now_utc,
        updated_by=user.user_id,
        version=1,
    )
    session.add(print_log_entry)
    session.commit()
    session.refresh(print_log_entry)

    # Append to append-only tamper-evident audit log (P0-LOG-1)
    sync_log_event(
        session=session,
        entity_type="print_log",
        entity_id=str(print_log_entry.id),
        action="PRINT",
        user_id=user.user_id,
        device_id=device_id,
        old_value=None,
        new_value={
            "template_name": template_name,
            "document_type": document_type,
            "language": language,
            "is_reprint": is_reprint,
            "reprint_count": reprint_count,
            "context_reference": context_reference,
            "content_checksum": checksum,
        },
        source="live",
    )

    # Attach generated bytes and text for the controller response (not persisted)
    return PrintResult(print_log=print_log_entry, pdf_bytes=pdf_bytes, raw_text=raw_text)


def get_print_logs(session: Session, limit: int = 50) -> list[PrintLog]:
    """Retrieve recent print events."""
    stmt = select(PrintLog).order_by(PrintLog.created_at.desc()).limit(limit)
    return list(session.scalars(stmt).all())
