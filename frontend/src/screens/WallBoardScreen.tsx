import React, { useState, useEffect, useCallback } from "react";
import { Monitor, Clock, ShieldCheck, DoorOpen, RefreshCw, AlertTriangle } from "lucide-react";

interface BoardTile {
  room_id?: string;
  room_code: string;
  room_name: string;
  status: string;
  elapsed_minutes?: number | null;
  therapy_remaining_seconds?: number | null;
  cleaning_remaining_seconds?: number | null;
  current_token?: number | null;
  current_patient_first_name?: string | null;
  procedure_name?: string | null;
  therapist_name?: string | null;
  has_adverse_event: boolean;
  next_session_id?: string | null;
  next_patient_token?: number | null;
  next_patient_first_name?: string | null;
  next_patient_time?: string | null;
}

const formatCountdown = (seconds?: number | null): string | null => {
  if (seconds == null) return null;
  const s = Math.max(0, Math.round(seconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}m ${String(rem).padStart(2, "0")}s`;
};

interface WallBoardScreenProps {
  apiBase?: string;
  deviceHeaders?: Record<string, string>;
}

export const WallBoardScreen: React.FC<WallBoardScreenProps> = ({
  apiBase = "/api/v1",
  deviceHeaders = {},
}) => {
  const [tiles, setTiles] = useState<BoardTile[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [currentTime, setCurrentTime] = useState(new Date().toLocaleTimeString());

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date().toLocaleTimeString());
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const fetchBoard = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${apiBase}/floor/board`, {
        headers: { ...deviceHeaders },
        credentials: "include",
      });
      if (res.ok) {
        const data = await res.json();
        setTiles(Array.isArray(data) ? data : []);
        setErrorMsg(null);
      } else {
        setErrorMsg("Unable to load live floor board right now.");
      }
    } catch {
      setErrorMsg("Unable to connect to floor board service.");
    } finally {
      setLoading(false);
    }
  }, [apiBase, deviceHeaders]);

  useEffect(() => {
    fetchBoard();
    const poll = setInterval(() => {
      if (typeof document !== "undefined" && document.hidden) return;
      fetchBoard();
    }, 15000);
    return () => clearInterval(poll);
  }, [fetchBoard]);

  return (
    <div className="min-h-[60vh] bg-slate-950 text-white p-6 md:p-8 rounded-3xl space-y-6 border border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-emerald-600 flex items-center justify-center text-white">
            <Monitor className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-black tracking-tight text-white">
              AyurSutra · KLE Panchakarma Live Floor Board
            </h1>
            <div className="flex items-center gap-2 text-xs text-slate-400 mt-1">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              <span>Strict Zero-PII Display: Token Number &amp; First Name Only</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={fetchBoard}
            className="p-2.5 rounded-xl bg-slate-900 border border-slate-700 text-slate-300 hover:bg-slate-800 cursor-pointer"
            title="Refresh Floor Board"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-emerald-400" : ""}`} />
          </button>
          <div className="text-right">
            <div className="text-2xl font-mono font-black text-amber-300">{currentTime}</div>
            <div className="text-xs text-slate-400">Live Hospital Floor Operations</div>
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-950/60 border border-rose-700 text-rose-200 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {tiles.length === 0 ? (
        <div className="p-12 rounded-3xl border border-slate-800 bg-slate-900/60 text-center text-sm text-slate-400">
          No Panchakarma therapy rooms configured or active on the floor right now.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {tiles.map((tile) => {
            const isInProc = tile.status === "IN_PROCEDURE";
            const isHold = tile.status === "HOLD" || tile.has_adverse_event;
            return (
              <div
                key={tile.room_code}
                className={`rounded-3xl p-6 border-2 transition-all flex flex-col justify-between shadow-xl ${
                  isHold
                    ? "bg-rose-950/40 border-rose-500"
                    : isInProc
                      ? "bg-emerald-950/40 border-emerald-500"
                      : tile.status === "CLEANING"
                        ? "bg-amber-950/30 border-amber-500/70"
                        : "bg-slate-900 border-slate-800"
                }`}
              >
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-slate-800 text-slate-200 flex items-center gap-1.5">
                      <DoorOpen className="w-3.5 h-3.5 text-emerald-400" />
                      {tile.room_name}
                    </span>
                    <span
                      className={`text-[10px] font-bold px-2.5 py-1 rounded-full uppercase tracking-wider ${
                        isHold
                          ? "bg-rose-500 text-white"
                          : isInProc
                            ? "bg-emerald-500 text-white animate-pulse"
                            : tile.status === "CLEANING"
                              ? "bg-amber-500 text-slate-950"
                              : "bg-slate-800 text-slate-300"
                      }`}
                    >
                      {tile.status.replace("_", " ")}
                    </span>
                  </div>

                  {tile.current_patient_first_name || tile.current_token != null ? (
                    <div>
                      <div className="text-xs text-slate-400 font-semibold uppercase tracking-wider">
                        Current Token
                      </div>
                      <div className="text-3xl font-black text-white mt-1 flex items-baseline gap-2.5">
                        <span className="text-emerald-400">
                          {tile.current_token != null ? `PK-${tile.current_token}` : "Active"}
                        </span>
                        <span className="text-xl font-bold text-slate-200">
                          {tile.current_patient_first_name || ""}
                        </span>
                      </div>
                      {tile.procedure_name && (
                        <div className="text-sm font-bold text-amber-200 mt-2">{tile.procedure_name}</div>
                      )}
                      {tile.therapist_name && (
                        <div className="text-xs text-slate-400 mt-0.5">Therapist: {tile.therapist_name}</div>
                      )}
                      {tile.elapsed_minutes != null && (
                        <div className="text-xs text-slate-300 font-mono flex items-center gap-1.5 mt-1">
                          <Clock className="w-3.5 h-3.5" />
                          <span>Elapsed: {tile.elapsed_minutes}m</span>
                        </div>
                      )}
                      {tile.therapy_remaining_seconds != null && tile.status === "IN_PROCEDURE" && (
                        <div
                          className={`text-xs font-mono font-bold mt-1 ${
                            tile.therapy_remaining_seconds === 0 ? "text-amber-300" : "text-emerald-300"
                          }`}
                        >
                          {tile.therapy_remaining_seconds === 0
                            ? "Therapy Time Done — Transition Pending"
                            : `Therapy Remaining: ${formatCountdown(tile.therapy_remaining_seconds)}`}
                        </div>
                      )}
                      {tile.cleaning_remaining_seconds != null && tile.status === "CLEANING" && (
                        <div
                          className={`text-xs font-mono font-bold mt-1 ${
                            tile.cleaning_remaining_seconds === 0 ? "text-emerald-300" : "text-amber-300"
                          }`}
                        >
                          {tile.cleaning_remaining_seconds === 0
                            ? "10m Cleaning Complete — Queue Next Patient!"
                            : `Sanitization Countdown: ${formatCountdown(tile.cleaning_remaining_seconds)}`}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="py-4 text-xs space-y-1">
                      <div className="text-slate-400 italic">
                        {tile.status === "READY"
                          ? "Room sanitized & READY for next patient"
                          : tile.status === "CLEANING"
                            ? "Sanitization in progress..."
                            : "Room open — awaiting next scheduled patient"}
                      </div>
                      {tile.cleaning_remaining_seconds != null && tile.status === "CLEANING" && (
                        <div
                          className={`font-mono font-bold ${
                            tile.cleaning_remaining_seconds === 0 ? "text-emerald-300" : "text-amber-300"
                          }`}
                        >
                          {tile.cleaning_remaining_seconds === 0
                            ? "10m Cleaning Complete — Ready to Queue Next!"
                            : `Sanitization: ${formatCountdown(tile.cleaning_remaining_seconds)} left`}
                        </div>
                      )}
                    </div>
                  )}

                  {tile.has_adverse_event && (
                    <div className="px-3 py-1.5 rounded-xl bg-rose-900/70 border border-rose-500 text-[11px] font-bold text-rose-100">
                      Safety Hold — Physician Review Required
                    </div>
                  )}
                </div>

                <div className="mt-6 pt-4 border-t border-slate-800/80 text-[11px] text-slate-400 flex justify-between">
                  <span>{tile.room_code}</span>
                  {tile.next_patient_first_name || tile.next_patient_token != null ? (
                    <span className="font-mono text-sky-400">
                      Next{tile.next_patient_time ? ` (${tile.next_patient_time})` : ""}:{" "}
                      {tile.next_patient_token != null ? `#${tile.next_patient_token} ` : ""}
                      {tile.next_patient_first_name || ""}
                    </span>
                  ) : (
                    <span className="font-mono text-emerald-500">Live Sync</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
