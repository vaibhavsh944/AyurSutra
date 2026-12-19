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
  let baseHttp = "/api/v1";
  if (typeof window !== "undefined") {
    const envApi = (import.meta as any)?.env?.VITE_API_BASE_URL;
    if (envApi && typeof envApi === "string") {
      baseHttp = envApi;
    } else {
      baseHttp = `${window.location.protocol}//${window.location.host}/api/v1`;
    }
  }

  try {
    const parsed = new URL(
      baseHttp,
      typeof window !== "undefined" ? window.location.href : "http://127.0.0.1"
    );
    const wsProto = parsed.protocol === "https:" ? "wss:" : "ws:";
    const cleanPath = parsed.pathname.replace(/\/+$/, "");
    return {
      wsUrl: `${wsProto}//${parsed.host}${cleanPath}/live/ws`,
      pollUrl: `${parsed.protocol}//${parsed.host}${cleanPath}/live/poll`,
    };
  } catch {
    return {
      wsUrl: "/api/v1/live/ws",
      pollUrl: "/api/v1/live/poll",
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
  private deviceHeaders: Record<string, string> = {
    "X-Device-Id": "DEV-DESK-01",
    "X-Device-Token": "dev_desk_secret_token_123",
  };

  constructor() {
    const urls = getWsAndPollUrls();
    this.url = urls.wsUrl;
    this.pollUrl = urls.pollUrl;
  }

  public setDeviceHeaders(headers: Record<string, string>): void {
    this.deviceHeaders = { ...headers };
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

    // Cloud/serverless deployments (e.g. Vercel) do not support persistent WebSocket upgrades;
    // go straight to reliable HTTP polling without showing a false "Reconnecting" banner.
    const isLocalHost =
      typeof window !== "undefined" &&
      (window.location.hostname === "localhost" ||
        window.location.hostname === "127.0.0.1" ||
        window.location.hostname.endsWith(".local"));

    if (!isLocalHost && !customWsUrl) {
      this.startFallbackPolling();
      return;
    }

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
    if (typeof document !== "undefined" && document.hidden) return;
    try {
      const res = await fetch(`${this.pollUrl}?since_sequence=${this.lastEventSeq}`, {
        headers: this.deviceHeaders,
        credentials: "include",
      });
      if (res.status === 401 || res.status === 403) {
        this.stopPolling();
        return;
      }
      if (res.ok) {
        this.setStatus("polling");
        const data = await res.json();
        const items = Array.isArray(data) ? data : (Array.isArray(data?.events) ? data.events : []);
        for (const ev of items) {
          const seq = Number(ev.sequence_num ?? ev.chain_seq ?? 0);
          if (seq > this.lastEventSeq) {
            this.lastEventSeq = seq;
          }
          const normalized: LiveEvent = {
            event_id: String(ev.event_id ?? ""),
            chain_seq: seq,
            event_type: String(ev.action ?? ev.event_type ?? ""),
            source: String(ev.source ?? ""),
            created_at: String(ev.server_time ?? ev.created_at ?? ""),
            payload: ev.payload && typeof ev.payload === "object" ? ev.payload : ev,
          };
          for (const listener of this.eventListeners) {
            listener(normalized);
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
