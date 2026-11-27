import React, { useState } from "react";
import {
  CalendarDays,
  Clock,
  CheckCircle2,
  Layers,
  Check,
} from "lucide-react";
import { SampleBadge } from "../ui/components/SampleBadge";
import { DayPlannerTimelineScreen } from "./DayPlannerTimelineScreen";
import { WallBoardScreen } from "./WallBoardScreen";

export const SupervisorHomeScreen: React.FC = () => {
  const [activeTab, setActiveTab] = useState<"schedule" | "needs_scheduling" | "floor_board">("schedule");

  // Needs scheduling list (PRD Section 6.3 & Section 8)
  const [needsScheduling, setNeedsScheduling] = useState([
    {
      id: "ORD-01",
      patientName: "Sunita Deshmukh",
      uhid: "AS-2026-0042",
      procedure: "Kati Basti (7 sittings)",
      prescribingDoctor: "Dr. Anita Desai",
      proposedRoom: "Shirodhara Suite 1",
      proposedTherapist: "Deepa Hegde",
      proposedSlot: "Tomorrow, 09:30 - 10:15 AM",
      isSample: true,
      status: "PENDING",
    },
    {
      id: "ORD-02",
      patientName: "Mallikarjun Patil",
      uhid: "AS-2026-0043",
      procedure: "Janu Basti & Patra Pinda Sveda (7 sittings)",
      prescribingDoctor: "Dr. Sandeep Joshi",
      proposedRoom: "Panchakarma Therapy Room 1",
      proposedTherapist: "Ramesh Naik",
      proposedSlot: "Tomorrow, 10:30 - 11:30 AM",
      isSample: true,
      status: "PENDING",
    },
  ]);

  const [notification, setNotification] = useState<string | null>(null);
  const notify = (msg: string) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 3500);
  };

  const handleAcceptSchedule = (orderId: string) => {
    const target = needsScheduling.find((o) => o.id === orderId);
    if (!target) return;
    setNeedsScheduling((prev) => prev.filter((o) => o.id !== orderId));
    notify(`Accepted therapy schedule for ${target.patientName}. Sessions reserved on timeline.`);
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-[var(--color-raised)] border border-[var(--color-border)] flex items-center justify-center text-[var(--color-action)]">
              <CalendarDays className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-[var(--color-text)]">
                Panchakarma Scheduling & Unit Operations
              </h2>
              <p className="text-xs text-[var(--color-muted)] mt-0.5">
                Manage room timelines, accept doctor therapy orders, and oversee the live floor board.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="px-3 py-1 bg-[var(--color-raised)] border border-[var(--color-border)] text-[var(--color-muted)] rounded-full text-xs font-semibold">
              Supervisor Workstation
            </span>
          </div>
        </div>

        {/* Navigation Tabs (PRD Section 6.3) */}
        <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-[var(--color-border)] text-xs">
          {[
            { id: "schedule", label: "Today's Schedule & Timeline", icon: CalendarDays },
            { id: "needs_scheduling", label: `Needs Scheduling (${needsScheduling.length})`, icon: Layers },
            { id: "floor_board", label: "Live Floor Board", icon: Clock },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-2 rounded-xl font-bold flex items-center gap-1.5 transition-all cursor-pointer ${
                  isActive
                    ? "bg-[var(--color-action)] text-[var(--color-action-text)] shadow-xs"
                    : "bg-[var(--color-raised)] text-[var(--color-muted)] hover:text-[var(--color-text)]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {notification && (
        <div
          role="status"
          className="p-3 bg-[var(--color-raised)] border border-[var(--color-action)] text-[var(--color-text)] text-xs rounded-xl flex items-center justify-between shadow-xs animate-in fade-in"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[var(--color-action)] shrink-0" />
            <span>{notification}</span>
          </div>
          <button
            onClick={() => setNotification(null)}
            className="text-xs font-bold underline hover:opacity-80"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tab 1: Today's Schedule & Timeline */}
      {activeTab === "schedule" && (
        <div className="space-y-4">
          <DayPlannerTimelineScreen />
        </div>
      )}

      {/* Tab 2: Needs Scheduling (PRD Section 6.3 & Section 8) */}
      {activeTab === "needs_scheduling" && (
        <div className="rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-sm space-y-4">
          <div>
            <h3 className="font-bold text-sm text-[var(--color-text)]">
              Doctor Treatment Orders Awaiting Scheduling ({needsScheduling.length})
            </h3>
            <p className="text-xs text-[var(--color-muted)]">
              Review automated feasibility proposals and accept therapy slots with one click.
            </p>
          </div>

          {needsScheduling.length === 0 ? (
            <div className="p-12 text-center text-xs text-[var(--color-muted)]">
              All prescribed therapy courses have been scheduled.
            </div>
          ) : (
            <div className="space-y-3">
              {needsScheduling.map((item) => (
                <div
                  key={item.id}
                  className="p-4 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/40 flex flex-col md:flex-row md:items-center justify-between gap-4 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-[var(--color-text)]">{item.patientName}</span>
                      {item.isSample && <SampleBadge />}
                    </div>
                    <p className="font-semibold text-[var(--color-action)]">{item.procedure}</p>
                    <div className="text-[11px] text-[var(--color-muted)] space-x-2">
                      <span>Doctor: {item.prescribingDoctor}</span>
                      <span>·</span>
                      <span>Room: {item.proposedRoom}</span>
                      <span>·</span>
                      <span>Therapist: {item.proposedTherapist}</span>
                    </div>
                    <p className="text-[11px] text-[var(--color-text)] font-mono pt-0.5">
                      Proposed Slot: {item.proposedSlot}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleAcceptSchedule(item.id)}
                      className="px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] font-bold rounded-xl text-xs hover:brightness-95 transition-all shadow-xs flex items-center gap-1.5 cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Accept Proposed Schedule</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Live Floor Board */}
      {activeTab === "floor_board" && (
        <div className="space-y-4">
          <WallBoardScreen />
        </div>
      )}
    </div>
  );
};
