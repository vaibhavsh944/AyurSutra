import { describe, it, expect } from "vitest";
import {
  formatFriendlyDate,
  organizePortalUpdates,
  summarizeNotification,
  type PortalUpdateLike,
} from "../src/utils/notificationOrganizer";

const makeUpdate = (overrides: Partial<PortalUpdateLike>): PortalUpdateLike => ({
  id: "u1",
  kind: "BOOKING_CONFIRMED",
  title: "Slot Booked: Abhyanga (Therapeutic Body Massage) (2026-12-19 · 14:00)",
  detail: "Next: Visit PK-01 · Abhyanga & Basti Suite on 2026-12-19 at 14:00 for Abhyanga (Sitting #1).",
  timestamp: "2026-12-18T10:00:00Z",
  is_read: false,
  action_target: "panchakarma_schedule",
  ...overrides,
});

describe("notification organizer", () => {
  it("condenses repeated availability saves into the latest one", () => {
    const updates = [
      makeUpdate({
        id: "avail-old",
        notification_id: "n-avail-1",
        kind: "AVAILABILITY_UPDATED",
        title: "Availability Saved: MON, TUE, WED · 08:00–10:30",
        detail:
          "Your therapy availability (MON, TUE, WED, 08:00–10:30) is active and visible to the Panchakarma Supervisor. Next matching dates: Sun, 20 Dec 2026, Mon, 21 Dec 2026.",
        timestamp: "2026-12-19T08:00:00Z",
        is_read: true,
      }),
      makeUpdate({
        id: "avail-mid",
        notification_id: "n-avail-2",
        kind: "AVAILABILITY_UPDATED",
        title: "Availability Saved: SAT, SUN · 11:00–15:00",
        detail:
          "Your therapy availability (SAT, SUN, 11:00–15:00) is active and visible to the Panchakarma Supervisor. Next matching dates: Sat, 26 Dec 2026, Sun, 27 Dec 2026.",
        timestamp: "2026-12-19T09:00:00Z",
        is_read: false,
      }),
      makeUpdate({
        id: "avail-new",
        notification_id: "n-avail-3",
        kind: "AVAILABILITY_UPDATED",
        title: "Availability Saved: SAT, SUN · 11:00–15:00",
        detail:
          "Your therapy availability (SAT, SUN, 11:00–15:00) is active and visible to the Panchakarma Supervisor. Next matching dates: Sat, 26 Dec 2026, Sun, 27 Dec 2026.",
        timestamp: "2026-12-19T10:00:00Z",
        is_read: false,
      }),
      makeUpdate({ id: "slot", notification_id: "n-slot", timestamp: "2026-12-18T09:00:00Z" }),
    ];

    const organized = organizePortalUpdates(updates);

    expect(organized.totalCount).toBe(4);
    expect(organized.items).toHaveLength(2);
    expect(organized.hiddenGroupedCount).toBe(2);
    // Newest item first: latest availability update
    expect(organized.items[0].item.id).toBe("avail-new");
    expect(organized.items[0].groupCount).toBe(3);
    expect(organized.items[0].notificationIds).toEqual(["n-avail-3", "n-avail-2", "n-avail-1"]);
    expect(organized.items[0].isUnread).toBe(true);
    // Unread cards shown: availability + slot
    expect(organized.unreadDisplayedCount).toBe(2);
    // Mark-all only considers previously unread notification IDs
    expect(organized.allUnreadNotificationIds.sort()).toEqual(["n-avail-2", "n-avail-3", "n-slot"]);
  });

  it("summarizes availability notifications with day chips, time range and compact next dates", () => {
    const summary = summarizeNotification(
      makeUpdate({
        kind: "AVAILABILITY_UPDATED",
        title: "Availability Saved: MON, TUE, WED, THU, FRI, SUN · 08:00–10:30",
        detail:
          "Your therapy availability (MON, TUE, WED, THU, FRI, SUN, 08:00–10:30) is active and visible to the Panchakarma Supervisor. Next matching dates: Sun, 20 Dec 2026, Mon, 21 Dec 2026, Wed, 23 Dec 2026.",
      })
    );

    expect(summary.category).toBe("availability");
    expect(summary.label).toBe("Availability");
    expect(summary.title).toBe("Availability updated");
    expect(summary.days).toEqual(["MON", "TUE", "WED", "THU", "FRI", "SUN"]);
    expect(summary.timeRange).toBe("08:00–10:30");
    expect(summary.detail).toBe("Active and visible to the Panchakarma Supervisor.");
    expect(summary.nextDates).toEqual(["Sun 20 Dec", "Mon 21 Dec", "Wed 23 Dec"]);
  });

  it("summarizes availability conflict and no-fit messages concisely", () => {
    expect(
      summarizeNotification(
        makeUpdate({
          kind: "AVAILABILITY_UPDATED",
          title: "Availability Saved: SAT, SUN · 11:00–15:00",
          detail:
            "Your preferred schedule (SAT, SUN, 11:00–15:00) was sent to the Panchakarma Supervisor. 2 existing booked sitting(s) fall outside your updated availability.",
        })
      ).detail
    ).toBe("Supervisor alerted to reschedule 2 booked sittings.");

    expect(
      summarizeNotification(
        makeUpdate({
          kind: "AVAILABILITY_UPDATED",
          title: "Availability Saved: SAT, SUN · 11:00–15:00",
          detail:
            "Your availability (SAT, SUN, 11:00–15:00) was shared with the Panchakarma Supervisor. Because no sittings fit inside that window yet, the Supervisor will review and adjust sittings or duration.",
        })
      ).detail
    ).toBe("Supervisor will review and adjust sittings to fit your chosen window.");
  });

  it("turns long slot-booked titles into a clean booking summary", () => {
    const summary = summarizeNotification(
      makeUpdate({
        title: "Slot Booked: Abhyanga (Therapeutic Body Massage) (2026-12-19 · 14:00)",
      })
    );

    expect(summary.category).toBe("booking");
    expect(summary.label).toBe("Booking");
    expect(summary.title).toBe("Slot booked");
    expect(summary.subtitle).toBe("Abhyanga (Therapeutic Body Massage)");
    expect(summary.schedule).toBe("Sat, 19 Dec 2026 · 14:00");
    expect(summary.actionHint).toBe("Open therapy schedule");
  });

  it("formats ISO dates into patient-friendly labels", () => {
    expect(formatFriendlyDate("2027-01-06")).toBe("Wed, 6 Jan 2027");
    expect(formatFriendlyDate("not-a-date")).toBe("not-a-date");
  });
});
