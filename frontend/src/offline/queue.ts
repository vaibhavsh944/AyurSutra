/**
 * Offline Queue Framework (PRD Section 6.7a: P0-LIVE-2, P0-LIVE-3)
 *
 * Ensures in-order queuing on tablets with device timestamps,
 * UUID idempotency keys, duplicate retry protection, and local 'not synced' counter.
 */

export interface QueueItem {
  idempotency_key: string;
  device_time: string;
  action_type: string;
  entity_type: string;
  entity_id: string;
  expected_version: number;
  payload: Record<string, unknown>;
}

export interface SyncResult {
  processed_count: number;
  duplicate_count: number;
  conflict_count: number;
  errors: string[];
}

const STORAGE_KEY = "ayursutra_offline_queue";

class OfflineQueueManager {
  private queue: QueueItem[] = [];
  private listeners: Array<(count: number) => void> = [];

  constructor() {
    this.loadFromStorage();
  }

  private loadFromStorage(): void {
    try {
      const data = localStorage.getItem(STORAGE_KEY);
      if (data) {
        this.queue = JSON.parse(data);
      }
    } catch {
      this.queue = [];
    }
  }

  private saveToStorage(): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.queue));
    } catch {
      // Storage error fallback
    }
    this.notify();
  }

  private notify(): void {
    const count = this.queue.length;
    for (const listener of this.listeners) {
      listener(count);
    }
  }

  public subscribe(listener: (count: number) => void): () => void {
    this.listeners.push(listener);
    listener(this.queue.length);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  public enqueue(
    actionType: string,
    entityType: string,
    entityId: string,
    expectedVersion: number,
    payload: Record<string, unknown>,
  ): QueueItem {
    const item: QueueItem = {
      idempotency_key: `tap_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`,
      device_time: new Date().toISOString(),
      action_type: actionType,
      entity_type: entityType,
      entity_id: entityId,
      expected_version: expectedVersion,
      payload,
    };
    this.queue.push(item);
    this.saveToStorage();
    return item;
  }

  public getQueue(): QueueItem[] {
    return [...this.queue];
  }

  public getNotSyncedCount(): number {
    return this.queue.length;
  }

  public clearQueue(): void {
    this.queue = [];
    this.saveToStorage();
  }

  public async flush(syncEndpoint: string = "/api/v1/sync/queue"): Promise<SyncResult> {
    if (this.queue.length === 0) {
      return { processed_count: 0, duplicate_count: 0, conflict_count: 0, errors: [] };
    }

    const payload = {
      items: [...this.queue],
    };

    try {
      const res = await fetch(syncEndpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        throw new Error(`Sync failed with status ${res.status}`);
      }

      const result: SyncResult = await res.json();
      // On success (or duplicate accepted), clear queue
      this.clearQueue();
      return result;
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : String(err);
      return {
        processed_count: 0,
        duplicate_count: 0,
        conflict_count: 0,
        errors: [errorMsg],
      };
    }
  }
}

export const offlineQueue = new OfflineQueueManager();
