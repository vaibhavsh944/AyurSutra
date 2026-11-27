import React from "react";
import { RefreshCw, WifiOff } from "lucide-react";
import { ConnectionStatus } from "../../offline/liveChannel";

interface ReconnectingBarProps {
  status: ConnectionStatus;
  queuedCount?: number;
}

/**
 * Reconnecting Banner Component (PRD Section 6.8: P0-UI-2)
 *
 * Displays a non-intrusive alert when the network connection is lost or reconnecting.
 * Informs staff that actions are safely held on-device.
 */
export const ReconnectingBar: React.FC<ReconnectingBarProps> = ({ status, queuedCount = 0 }) => {
  if (status === "connected" || status === "polling") {
    return null;
  }

  return (
    <div
      role="alert"
      className="bg-amber-500 text-slate-950 font-semibold text-xs py-2 px-4 text-center flex items-center justify-center gap-2 shadow-sm border-b border-amber-600 animate-in fade-in"
    >
      {status === "reconnecting" ? (
        <RefreshCw className="w-4 h-4 animate-spin shrink-0 text-slate-900" aria-hidden="true" />
      ) : (
        <WifiOff className="w-4 h-4 shrink-0 text-slate-900" aria-hidden="true" />
      )}
      <span>
        {status === "reconnecting"
          ? "Reconnecting to hospital server..."
          : "Working offline."}{" "}
        Tablet queue is active{queuedCount > 0 ? ` (${queuedCount} actions pending)` : ""}. Data is
        safely stored locally and will sync automatically upon reconnection.
      </span>
    </div>
  );
};
