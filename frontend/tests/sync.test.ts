import { describe, expect, it, vi, beforeEach } from "vitest";
import { offlineQueue } from "../src/offline/queue";
import { LiveChannelManager } from "../src/offline/liveChannel";

describe("Offline Queue & Live Channel (WP0.8: P0-LIVE-1 to P0-LIVE-3)", () => {
  beforeEach(() => {
    offlineQueue.clearQueue();
    vi.restoreAllMocks();
  });

  it("queues actions in order with device timestamps and generates unique idempotency keys", () => {
    expect(offlineQueue.getNotSyncedCount()).toBe(0);

    const item1 = offlineQueue.enqueue(
      "therapy_step_completed",
      "treatment_session",
      "SES-10042",
      1,
      { step: 1 }
    );
    const item2 = offlineQueue.enqueue(
      "therapy_step_completed",
      "treatment_session",
      "SES-10042",
      1,
      { step: 2 }
    );

    expect(offlineQueue.getNotSyncedCount()).toBe(2);
    expect(item1.idempotency_key).not.toBe(item2.idempotency_key);
    expect(item1.device_time).toBeDefined();

    const queue = offlineQueue.getQueue();
    expect(queue[0].payload).toEqual({ step: 1 });
    expect(queue[1].payload).toEqual({ step: 2 });
  });

  it("flushes queue to server and clears on success", async () => {
    for (let i = 1; i <= 10; i++) {
      offlineQueue.enqueue(
        "therapy_step_completed",
        "treatment_session",
        "SES-10042",
        1,
        { step: i }
      );
    }
    expect(offlineQueue.getNotSyncedCount()).toBe(10);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          processed_count: 10,
          duplicate_count: 0,
          conflict_count: 0,
          errors: [],
        }),
      })
    );

    const result = await offlineQueue.flush("/api/v1/sync/queue");
    expect(result.processed_count).toBe(10);
    expect(result.duplicate_count).toBe(0);
    expect(offlineQueue.getNotSyncedCount()).toBe(0);
  });

  it("notifies subscribers when items are enqueued or cleared", () => {
    const counts: number[] = [];
    const unsubscribe = offlineQueue.subscribe((count) => counts.push(count));

    offlineQueue.enqueue("tap", "entity", "E-1", 1, {});
    offlineQueue.enqueue("tap", "entity", "E-2", 1, {});
    offlineQueue.clearQueue();

    unsubscribe();
    expect(counts).toEqual([0, 1, 2, 0]);
  });

  it("falls back to polling when WebSocket is unavailable", async () => {
    const live = new LiveChannelManager();
    const statuses: string[] = [];
    const unsub = live.subscribeStatus((st) => statuses.push(st));

    live.connect("ws://localhost:9999/invalid/ws", "http://localhost:4100/api/v1/live/poll");
    
    // Status should transition through reconnecting/polling
    expect(statuses).toContain("reconnecting");
    unsub();
    live.disconnect();
  });
});
