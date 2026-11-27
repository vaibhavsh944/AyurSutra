"""AyurSutra Pluggable SMS Adapter & DLT Compliance Engine.

PRD V2 Section 8.4 & Appendix B:
- Regulatory sender headers: Transactional and Service only. Promotional headers are strictly disabled.
- Template-driven messaging with typed variables.
- Quiet hours enforcement: 21:00 to 07:00 for non-OTP messages.
- Pluggable gateway interface with offline fallback.
- When messaging is disabled or gateway is offline, schedule disruptions and notifications
  route to Reception's 'Patients to inform' list.
"""

from datetime import datetime, time, timezone
from enum import Enum
from typing import Any
import re
import logging

logger = logging.getLogger("ayursutra.sms")


class SmsHeaderCategory(str, Enum):
    TRANSACTIONAL = "TRANSACTIONAL"
    SERVICE_IMPLICIT = "SERVICE_IMPLICIT"
    SERVICE_EXPLICIT = "SERVICE_EXPLICIT"
    # Note: PROMOTIONAL is strictly forbidden by PRD Section 8.4


class SmsDeliveryStatus(str, Enum):
    SENT = "SENT"
    QUEUED_OFFLINE = "QUEUED_OFFLINE"
    ROUTED_TO_RECEPTION = "ROUTED_TO_RECEPTION"
    BLOCKED_QUIET_HOURS = "BLOCKED_QUIET_HOURS"
    REJECTED = "REJECTED"


# Indian quiet hours: 21:00 (9 PM) to 07:00 (7 AM)
QUIET_HOURS_START = time(21, 0)
QUIET_HOURS_END = time(7, 0)


def is_in_quiet_hours(dt: datetime | None = None) -> bool:
    """Check if current time is within Indian statutory quiet hours (21:00 - 07:00)."""
    current_time = (dt or datetime.now()).time()
    if QUIET_HOURS_START <= current_time or current_time < QUIET_HOURS_END:
        return True
    return False


class DltTemplate:
    """Approved DLT Template registered with telecom authority."""

    def __init__(
        self,
        template_id: str,
        name: str,
        pattern: str,
        header: str,
        category: SmsHeaderCategory,
        is_otp: bool = False,
    ):
        self.template_id = template_id
        self.name = name
        self.pattern = pattern
        self.header = header
        self.category = category
        self.is_otp = is_otp

    def format_message(self, variables: dict[str, str]) -> str:
        msg = self.pattern
        for key, val in variables.items():
            msg = msg.replace(f"{{{key}}}", str(val))
        return msg


# Official AyurSutra DLT Templates
APPROVED_DLT_TEMPLATES: dict[str, DltTemplate] = {
    "OTP_LOGIN": DltTemplate(
        template_id="DLT-11071600001",
        name="Patient Portal OTP",
        pattern="Your AyurSutra login OTP is {otp}. Valid for 10 minutes. Do not share this with anyone. - AyurSutra Hospital",
        header="AYRSUT",
        category=SmsHeaderCategory.TRANSACTIONAL,
        is_otp=True,
    ),
    "BOOKING_CONFIRM": DltTemplate(
        template_id="DLT-11071600002",
        name="OPD Pre-Booking Confirmation",
        pattern="Namaste, your OPD consultation pre-booking reference is {booking_ref} for {department}. Please present your digital pass at Reception upon arrival. - AyurSutra Hospital",
        header="AYRSUT",
        category=SmsHeaderCategory.SERVICE_IMPLICIT,
        is_otp=False,
    ),
    "VISIT_CHECKIN": DltTemplate(
        template_id="DLT-11071600003",
        name="OPD Queue Check-in Token",
        pattern="Namaste, you are checked in for {department}. Your Token is {token}. Please check the waiting room TV. - AyurSutra Hospital",
        header="AYRSUT",
        category=SmsHeaderCategory.SERVICE_IMPLICIT,
        is_otp=False,
    ),
    "SCHEDULE_DISRUPTION": DltTemplate(
        template_id="DLT-11071600004",
        name="Panchakarma Schedule Adjustment",
        pattern="Important: Your Panchakarma session on {session_date} has been updated to {new_time}. Please contact Reception for details. - AyurSutra Hospital",
        header="AYRSUT",
        category=SmsHeaderCategory.SERVICE_IMPLICIT,
        is_otp=False,
    ),
}


class SmsGatewayAdapter:
    """Pluggable SMS Gateway Adapter with regulatory compliance and offline fallback."""

    def __init__(self, is_enabled: bool = False, provider_name: str = "mock"):
        self.is_enabled = is_enabled
        self.provider_name = provider_name
        self.sent_messages: list[dict[str, Any]] = []
        self.offline_queue: list[dict[str, Any]] = []
        self.reception_call_list: list[dict[str, Any]] = []

    def send_templated_sms(
        self,
        phone: str,
        template_key: str,
        variables: dict[str, str],
        force_urgent: bool = False,
        current_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Send compliant SMS or route to offline fallback (PRD Section 8.4)."""
        # Validate phone
        if not re.match(r"^[6-9][0-9]{9}$", phone.strip()):
            return {
                "success": False,
                "status": SmsDeliveryStatus.REJECTED,
                "reason": "Invalid Indian mobile number format",
            }

        template = APPROVED_DLT_TEMPLATES.get(template_key)
        if not template:
            return {
                "success": False,
                "status": SmsDeliveryStatus.REJECTED,
                "reason": f"Unregistered DLT template key: {template_key}",
            }

        message_text = template.format_message(variables)

        # Check if SMS module is offline or disabled (PRD Section 8.4)
        if not self.is_enabled:
            logger.warning(
                "SMS gateway disabled or offline. Routing schedule update to Reception 'Patients to inform' list."
            )
            reception_record = {
                "phone": phone,
                "template_key": template_key,
                "text": message_text,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "source": "SMS_GATEWAY_OFFLINE",
            }
            self.reception_call_list.append(reception_record)
            return {
                "success": True,
                "status": SmsDeliveryStatus.ROUTED_TO_RECEPTION,
                "message": "Routed to Reception Patients to Inform list",
            }

        # Check quiet hours (Only OTPs and explicit urgent notices bypass quiet hours)
        if is_in_quiet_hours(current_time) and not template.is_otp and not force_urgent:
            logger.info("Quiet hours active (21:00-07:00). Queuing non-urgent SMS for morning.")
            record = {
                "phone": phone,
                "template_key": template_key,
                "text": message_text,
                "queued_at": datetime.now(timezone.utc).isoformat(),
                "status": SmsDeliveryStatus.BLOCKED_QUIET_HOURS,
            }
            self.offline_queue.append(record)
            return {
                "success": True,
                "status": SmsDeliveryStatus.BLOCKED_QUIET_HOURS,
                "message": "Held for morning delivery outside quiet hours",
            }

        # If online and enabled:
        record = {
            "phone": phone,
            "header": template.header,
            "template_id": template.template_id,
            "text": message_text,
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "status": SmsDeliveryStatus.SENT,
        }
        self.sent_messages.append(record)
        return {
            "success": True,
            "status": SmsDeliveryStatus.SENT,
            "message": "Dispatched via telecom gateway",
            "message_id": f"SMS-{len(self.sent_messages):06d}",
        }


# Global singleton adapter instance
sms_adapter = SmsGatewayAdapter(is_enabled=False)
