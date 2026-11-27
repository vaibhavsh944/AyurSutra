/**
 * Live Updates & Fallback Polling Channel (PRD Section 6.7a: P0-LIVE-1)
 *
 * Provides real-time event updates (<2s) via WebSocket with automatic
 * reconnection, heartbeat pings every 30s, and fallback 10s polling when WebSocket fails.
 */

export type ConnectionStatus = "connected" | "reconnecting" | "polling" | "offline";

export interface LiveEvent {
  event_id: string;
  chain_seq: number;
  event_type: string;
  source: string;
  created_at: string;
  payload: Record<string, unknown>;
}

type StatusListener = (status: ConnectionStatus) => void;
type EventListener = (event: LiveEvent) => void;

function getWsAndPollUrls(): { wsUrl: string; pollUrl: string } {
  let baseHttp = "http://localhost:4100/api/v1";
  if (typeof window !== "undefined") {
    const envApi = (import.meta as any)?.env?.VITE_API_BASE_URL;
    if (envApi && typeof envApi === "string") {
      baseHttp = envApi;
    } else {
      const isLocal =
        window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
      if (isLocal) {
        baseHttp = `http://${window.location.hostname}:4100/api/v1`;
      } else {
        baseHttp = `${window.location.protocol}//${window.location.host}/api/v1`;
      }
    }
  }

  try {
    const parsed = new URL(
      baseHttp,
      typeof window !== "undefined" ? window.location.href : "http://localhost:4100"
    );
    const wsProto = parsed.protocol === "https:" ? "wss:" : "ws:";
    const cleanPath = parsed.pathname.replace(/\/+$/, "");
    return {
      wsUrl: `${wsProto}//${parsed.host}${cleanPath}/live/ws`,
      pollUrl: `${parsed.protocol}//${parsed.host}${cleanPath}/live/poll`,
    };
  } catch {
    return {
      wsUrl: "ws://localhost:4100/api/v1/live/ws",
      pollUrl: "http://localhost:4100/api/v1/live/poll",
    };
  }
}

export class LiveChannelManager {
  private ws: WebSocket | null = null;
  private status: ConnectionStatus = "offline";
  private statusListeners: StatusListener[] = [];
  private eventListeners: EventListener[] = [];
  private pollTimer: number | null = null;
  private heartbeatTimer: number | null = null;
  private lastEventSeq: number = 0;
  private url: string = "";
  private pollUrl: string = "/api/v1/live/poll";
  private isExplicitlyClosed: boolean = false;

  constructor() {
    const urls = getWsAndPollUrls();
    this.url = urls.wsUrl;
    this.pollUrl = urls.pollUrl;
  }

  public getStatus(): ConnectionStatus {
    return this.status;
  }

  public subscribeStatus(listener: StatusListener): () => void {
    this.statusListeners.push(listener);
    listener(this.status);
    return () => {
      this.statusListeners = this.statusListeners.filter((l) => l !== listener);
    };
  }

  public subscribeEvents(listener: EventListener): () => void {
    this.eventListeners.push(listener);
    return () => {
      this.eventListeners = this.eventListeners.filter((l) => l !== listener);
    };
  }

  private setStatus(newStatus: ConnectionStatus): void {
    if (this.status !== newStatus) {
      this.status = newStatus;
      for (const listener of this.statusListeners) {
        listener(newStatus);
      }
    }
  }

  public connect(customWsUrl?: string, customPollUrl?: string): void {
    this.isExplicitlyClosed = false;
    const urls = getWsAndPollUrls();
    this.url = customWsUrl || this.url || urls.wsUrl;
    this.pollUrl = customPollUrl || this.pollUrl || urls.pollUrl;

    this.stopPolling();
    this.setStatus("reconnecting");

    try {
      if (typeof WebSocket === "undefined") {
        this.startFallbackPolling();
        return;
      }

      this.ws = new WebSocket(this.url);

      this.ws.onopen = () => {
        this.setStatus("connected");
        this.startHeartbeat();
      };

      this.ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "event" && msg.event) {
            const ev = msg.event as LiveEvent;
            if (ev.chain_seq > this.lastEventSeq) {
              this.lastEventSeq = ev.chain_seq;
            }
            for (const listener of this.eventListeners) {
              listener(ev);
            }
          }
        } catch {
          // ignore parse errors
        }
      };

      this.ws.onerror = () => {
        this.ws?.close();
      };

      this.ws.onclose = () => {
        this.stopHeartbeat();
        if (!this.isExplicitlyClosed) {
          this.setStatus("reconnecting");
          // Fall back to polling while trying to reconnect WS
          this.startFallbackPolling();
        } else {
          this.setStatus("offline");
        }
      };
    } catch {
      this.startFallbackPolling();
    }
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatTimer = window.setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }, 30000);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private startFallbackPolling(): void {
    if (this.pollTimer !== null) return;
    this.setStatus("polling");
    this.doPoll(); // immediate poll
    this.pollTimer = window.setInterval(() => {
      this.doPoll();
    }, 10000); // 10s fallback polling (P0-LIVE-1)
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  private async doPoll(): Promise<void> {
    try {
      const res = await fetch(`${this.pollUrl}?since_seq=${this.lastEventSeq}`);
      if (res.ok) {
        const data = await res.json();
        if (data.events && Array.isArray(data.events)) {
          for (const ev of data.events) {
            if (ev.chain_seq > this.lastEventSeq) {
              this.lastEventSeq = ev.chain_seq;
            }
            for (const listener of this.eventListeners) {
              listener(ev);
            }
          }
        }
      }
    } catch {
      this.setStatus("offline");
    }
  }

  public disconnect(): void {
    this.isExplicitlyClosed = true;
    this.stopHeartbeat();
    this.stopPolling();
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.setStatus("offline");
  }
}

export const liveChannel = new LiveChannelManager();
