export type NotificationCategory =
  | "urgent"
  | "queue"
  | "booking"
  | "availability"
  | "care"
  | "update";

export interface PortalUpdateLike {
  id: string;
  notification_id?: string;
  kind?: string;
  title: string;
  detail: string;
  is_read?: boolean;
  timestamp: string;
  action_target: string;
}

export interface NotificationSummary {
  category: NotificationCategory;
  label: string;
  title: string;
  subtitle?: string;
  detail: string;
  days?: string[];
  timeRange?: string;
  schedule?: string;
  nextDates?: string[];
  actionHint: string;
}

export interface OrganizedNotification<T extends PortalUpdateLike = PortalUpdateLike> {
  item: T;
  summary: NotificationSummary;
  /** All notification IDs represented by this card (grouped availability updates). */
  notificationIds: string[];
  groupCount: number;
  isUnread: boolean;
}

export interface OrganizedNotifications<T extends PortalUpdateLike = PortalUpdateLike> {
  items: OrganizedNotification<T>[];
  totalCount: number;
  /** Count of unread cards actually shown to the patient. */
  unreadDisplayedCount: number;
  /** Older availability updates merged into the latest availability card. */
  hiddenGroupedCount: number;
  /** Every unread notification ID, including hidden grouped updates. */
  allUnreadNotificationIds: string[];
}

const WEEKDAY_SHORT = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Formats an ISO date (YYYY-MM-DD) or ISO timestamp into a short, human-friendly label. */
export function formatFriendlyDate(iso?: string | null): string {
  if (!iso) return "";
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!dateOnly) return iso;
  const year = Number(dateOnly[1]);
  const month = Number(dateOnly[2]);
  const day = Number(dateOnly[3]);
  const dt = new Date(Date.UTC(year, month - 1, day));
  if (Number.isNaN(dt.getTime())) return iso;
  return `${WEEKDAY_SHORT[dt.getUTCDay()]}, ${day} ${MONTH_SHORT[month - 1]} ${year}`;
}

/** Lets date-only strings come through unchanged while normalising full timestamps too. */
export function formatShortDate(iso?: string | null): string {
  if (!iso) return "";
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!dateOnly) return iso;
  return `${Number(dateOnly[3])} ${MONTH_SHORT[Number(dateOnly[2]) - 1]}`;
}

export function formatNotificationTime(timestamp?: string | null): string {
  if (!timestamp) return "";
  const dt = new Date(timestamp);
  if (Number.isNaN(dt.getTime())) return "";
  const now = new Date();
  const sameDay = dt.toDateString() === now.toDateString();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay) {
    return `Today · ${dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  }
  if (dt.toDateString() === yesterday.toDateString()) {
    return "Yesterday";
  }
  return `${dt.getDate()} ${MONTH_SHORT[dt.getMonth()]}`;
}

function resolveActionHint(actionTarget?: string): string {
  switch (actionTarget) {
    case "panchakarma_schedule":
      return "Open therapy schedule";
    case "direct_panchakarma":
      return "Book a slot";
    case "care_summary":
      return "Open care plan";
    case "live_token":
      return "View live queue";
    default:
      return "Open";
  }
}

function firstSentence(text: string): string {
  const cleaned = (text || "").replace(/\s+/g, " ").trim();
  if (!cleaned) return "";
  const match = cleaned.match(/^(.+?[.!?])(?:\s|$)/);
  return (match ? match[1] : cleaned).slice(0, 170);
}

function extractMatchingDates(detail: string): string[] {
  const match = (detail || "").match(/Next (?:open )?matching dates:\s*([^.]+)/i);
  if (!match) return [];
  const labels = match[1].match(/[A-Z][a-z]{2},\s*\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}/g) || [];
  return labels.map((label) =>
    label
      .replace(/^([A-Z][a-z]{2}),\s*/, "$1 ")
      .replace(/\s+\d{4}$/, "")
      .replace(/\s+/g, " ")
      .trim()
  );
}

function summarizeAvailabilityDetail(detail: string): string {
  const text = detail || "";
  const conflictCount = text.match(/(\d+)\s+(?:existing\s+)?booked sitting/i)?.[1];
  if (conflictCount) {
    return `Supervisor alerted to reschedule ${conflictCount} booked sitting${conflictCount === "1" ? "" : "s"}.`;
  }
  if (/existing booked sitting|booked sitting/i.test(text)) {
    return "Supervisor alerted to reschedule your booked sittings.";
  }
  if (/pending sitting dates were updated|updated cleanly/i.test(text)) {
    return "Pending sitting dates were updated to match your availability.";
  }
  if (/no sittings fit|adjust sittings or duration/i.test(text)) {
    return "Supervisor will review and adjust sittings to fit your chosen window.";
  }
  if (/is active and visible|was shared with|was received by/i.test(text)) {
    return "Active and visible to the Panchakarma Supervisor.";
  }
  return firstSentence(text);
}

function resolveCategory(update: PortalUpdateLike): NotificationCategory {
  const kind = (update.kind || "").toUpperCase();
  const title = (update.title || "").toLowerCase();

  if (kind === "AVAILABILITY_UPDATED" || title.startsWith("availability saved") || title.startsWith("availability updated")) {
    return "availability";
  }
  if (kind === "OPD_WAIT_SHIFTED" || kind.includes("QUEUE") || kind.includes("TOKEN") || /\bqueue\b|token/.test(title)) {
    return "queue";
  }
  if (
    kind === "SCHEDULE_DELAYED" ||
    kind.includes("URGENT") ||
    kind.includes("EMERGENCY") ||
    /urgent|emergency|delayed/.test(title)
  ) {
    return "urgent";
  }
  if (
    kind === "BOOKING_CONFIRMED" ||
    kind === "RESCHEDULE_DECISION" ||
    kind === "PROPOSAL_UPDATED" ||
    kind === "THERAPY_PRESCRIBED" ||
    kind === "SCHEDULE_READY" ||
    kind === "SESSION_TODAY" ||
    kind === "SESSION_HOLD" ||
    kind === "SESSION_COMPLETED" ||
    kind === "NEXT_STEP" ||
    kind === "ROOM_READY_NEXT" ||
    kind === "YOUR_TURN_ROOM_READY" ||
    /slot booked|schedule ready|schedule confirmed|schedule updated|reschedule|prescribed|sitting|therapy/.test(title)
  ) {
    return "booking";
  }
  if (
    kind === "DIET_READY" ||
    kind === "FOLLOWUP_DUE" ||
    /diet plan|follow-?up|care plan|discharge/.test(title)
  ) {
    return "care";
  }
  return "update";
}

function resolveLabel(update: PortalUpdateLike, category: NotificationCategory): string {
  const kind = (update.kind || "").toUpperCase();
  const title = (update.title || "").toLowerCase();
  switch (category) {
    case "availability":
      return "Availability";
    case "queue":
      return "Queue";
    case "urgent":
      return "Alert";
    case "care":
      return "Care";
    case "booking":
      if (kind === "RESCHEDULE_DECISION" || title.includes("reschedule")) return "Reschedule";
      if (kind === "THERAPY_PRESCRIBED" || kind === "SESSION_COMPLETED" || kind === "NEXT_STEP") return "Therapy";
      return "Booking";
    default:
      return "Update";
  }
}

export function summarizeNotification(update: PortalUpdateLike): NotificationSummary {
  const rawTitle = (update.title || "").trim();
  const rawDetail = (update.detail || "").trim();
  const category = resolveCategory(update);
  const label = resolveLabel(update, category);
  const actionHint = resolveActionHint(update.action_target);

  if (category === "availability") {
    const cleanTitle = rawTitle.replace(/^Availability\s+(?:Saved|Updated):\s*/i, "").trim();
    const separatorIndex = cleanTitle.lastIndexOf("·");
    const daysPart = (separatorIndex >= 0 ? cleanTitle.slice(0, separatorIndex) : cleanTitle).trim();
    const timeRange = separatorIndex >= 0 ? cleanTitle.slice(separatorIndex + 1).trim() || undefined : undefined;
    const days = daysPart
      ? daysPart
          .split(",")
          .map((d) => d.trim().toUpperCase())
          .filter(Boolean)
      : [];
    return {
      category,
      label,
      title: "Availability updated",
      detail: summarizeAvailabilityDetail(rawDetail),
      days,
      timeRange,
      nextDates: extractMatchingDates(rawDetail),
      actionHint,
    };
  }

  const slotBooked = /^Slot Booked:\s*(.+?)\s*\((\d{4}-\d{2}-\d{2})\s*·\s*([^)]+)\)\s*$/i.exec(rawTitle);
  if (slotBooked) {
    return {
      category,
      label,
      title: "Slot booked",
      subtitle: slotBooked[1].trim(),
      schedule: `${formatFriendlyDate(slotBooked[2])} · ${slotBooked[3].trim()}`,
      detail: firstSentence(rawDetail),
      actionHint,
    };
  }

  const directBooked = /^Direct Slot Booked:\s*(.+?)\s*(?:\(([^)]+)\))?\s*$/i.exec(rawTitle);
  if (directBooked) {
    return {
      category,
      label,
      title: "Direct slot booked",
      subtitle: [directBooked[1]?.trim(), directBooked[2]?.trim()].filter(Boolean).join(" · "),
      detail: firstSentence(rawDetail),
      actionHint,
    };
  }

  return {
    category,
    label,
    title: rawTitle || "Care update",
    detail: rawDetail,
    actionHint,
  };
}

/**
 * Sorts updates newest-first and condenses repeated availability saves into a
 * single "latest availability" card so the list stays short and readable.
 */
export function organizePortalUpdates<T extends PortalUpdateLike>(updates: T[]): OrganizedNotifications<T> {
  const sorted = [...updates].sort((a, b) => {
    const ta = Date.parse(a.timestamp || "");
    const tb = Date.parse(b.timestamp || "");
    if (Number.isNaN(ta) && Number.isNaN(tb)) return 0;
    if (Number.isNaN(ta)) return 1;
    if (Number.isNaN(tb)) return -1;
    return tb - ta;
  });

  const items: OrganizedNotification<T>[] = [];
  let availabilityEntry: OrganizedNotification<T> | null = null;
  let hiddenGroupedCount = 0;
  const allUnreadNotificationIds: string[] = [];

  for (const update of sorted) {
    if (update.notification_id && update.is_read === false) {
      allUnreadNotificationIds.push(update.notification_id);
    }
    const summary = summarizeNotification(update);
    const notificationIds = update.notification_id ? [update.notification_id] : [];
    const isUnread = update.is_read === false;

    if (summary.category === "availability") {
      if (availabilityEntry) {
        availabilityEntry.groupCount += 1;
        availabilityEntry.notificationIds.push(...notificationIds);
        availabilityEntry.isUnread = availabilityEntry.isUnread || isUnread;
        hiddenGroupedCount += 1;
        continue;
      }
      const entry: OrganizedNotification<T> = {
        item: update,
        summary,
        notificationIds,
        groupCount: 1,
        isUnread,
      };
      items.push(entry);
      availabilityEntry = entry;
      continue;
    }

    items.push({
      item: update,
      summary,
      notificationIds,
      groupCount: 1,
      isUnread,
    });
  }

  return {
    items,
    totalCount: updates.length,
    unreadDisplayedCount: items.filter((entry) => entry.isUnread).length,
    hiddenGroupedCount,
    allUnreadNotificationIds,
  };
}
