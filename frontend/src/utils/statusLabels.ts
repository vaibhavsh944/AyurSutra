const STATUS_LABEL_MAP: Record<string, string> = {
  CHECKED_IN: "Checked In",
  WAITING: "Waiting",
  CALLED: "Called to Room",
  IN_CONSULTATION: "With Doctor",
  CONSULT_DONE: "Consultation Done",
  PROPOSED: "Awaiting Schedule",
  PARTIAL: "Partially Scheduled",
  CLARIFICATION_REQUESTED: "Needs Doctor Clarification",
  SCHEDULED: "Scheduled",
  CONFIRMED: "Confirmed",
  ARRIVED: "Patient Arrived",
  PRECHECK_PENDING: "Safety Check Pending",
  READY: "Ready for Therapy",
  IN_PROCEDURE: "Therapy in Progress",
  WASHROOM: "Washroom Break",
  CLEANING: "Room Cleaning",
  ROOM_READY: "Room Ready",
  COMPLETED: "Completed",
  MISSED: "Missed",
  CANCELLED: "Cancelled",
  HOLD: "Paused for Doctor Review",
  NO_KNOWN_ALLERGIES: "No Known Allergies",
  RECORDED_LIST: "Confirmed Allergies",
  NOT_ASSESSED: "Not Yet Assessed",
  UNKNOWN: "Unable to Confirm",
};

export function formatHospitalStatus(status?: string | null): string {
  if (!status) return "";
  const key = status.toUpperCase().trim();
  if (STATUS_LABEL_MAP[key]) return STATUS_LABEL_MAP[key];
  return status
    .toLowerCase()
    .split("_")
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ""))
    .join(" ");
}
