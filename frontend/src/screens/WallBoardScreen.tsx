import React, { useState, useEffect } from "react";
import { Monitor, Clock, ShieldCheck, DoorOpen } from "lucide-react";

interface BoardSession {
  token: string;
  first_name: string; // Zero-PII: First Name Only!
  room_code: string;
  room_name: string;
  procedure_name: string;
  status: string; // WAITING, IN_PROGRESS, PASCHATKARMA, COMPLETED, HOLD
  time_slot: string;
}

interface WallBoardScreenProps {
  apiBase?: string;
}

export const WallBoardScreen: React.FC<WallBoardScreenProps> = () => {
  const [boardSessions] = useState<BoardSession[]>([
    {
      token: "T-01",
      first_name: "Ramesh",
      room_code: "ROOM-PANCH-01",
      room_name: "General Panchakarma Suite 1",
      procedure_name: "Sarvanga Abhyanga",
      status: "IN_PROGRESS",
      time_slot: "09:00 - 09:45",
    },
    {
      token: "T-07",
      first_name: "Sunita",
      room_code: "ROOM-SHIRO-01",
      room_name: "Shirodhara Suite",
      procedure_name: "Shirodhara",
      status: "WAITING",
      time_slot: "09:00 - 10:00",
    },
    {
      token: "T-03",
      first_name: "Anand",
      room_code: "ROOM-SHODH-01",
      room_name: "Shodhana Suite",
      procedure_name: "Vamana Karma",
      status: "PASCHATKARMA",
      time_slot: "06:30 - 08:00",
    },
    {
      token: "T-09",
      first_name: "Pooja",
      room_code: "ROOM-PANCH-02",
      room_name: "General Panchakarma Suite 2",
      procedure_name: "Kati Vasti",
      status: "COMPLETED",
      time_slot: "08:15 - 09:00",
    },
  ]);

  const [currentTime, setCurrentTime] = useState(new Date().toLocaleTimeString());

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date().toLocaleTimeString());
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-white p-6 md:p-8 space-y-6">
      {/* Wall Board Header */}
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
              <span>Strict Zero-PII Public Display: Token and First Name Only</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-6">
          <div className="text-right">
            <div className="text-2xl font-mono font-black text-amber-300">{currentTime}</div>
            <div className="text-xs text-slate-400">Live Hospital Floor Operations</div>
          </div>
        </div>
      </div>

      {/* Grid of Therapy Suites */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {boardSessions.map((session) => {
          const isCurrent = session.status === "IN_PROGRESS";
          const isHold = session.status === "HOLD";
          const isComplete = session.status === "COMPLETED";

          return (
            <div
              key={session.room_code}
              className={`p-6 rounded-3xl border-2 flex flex-col justify-between transition-all ${
                isCurrent
                  ? "bg-slate-900 border-emerald-500 shadow-xl ring-2 ring-emerald-500/20"
                  : isHold
                  ? "bg-rose-950/40 border-rose-500"
                  : isComplete
                  ? "bg-slate-900/60 border-slate-800 opacity-70"
                  : "bg-slate-900 border-slate-800"
              }`}
            >
              <div className="space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                  <div className="flex items-center gap-2">
                    <DoorOpen className="w-5 h-5 text-slate-400" />
                    <span className="font-mono text-sm font-bold text-slate-300">
                      {session.room_code}
                    </span>
                  </div>
                  <span
                    className={`px-3 py-1 rounded-full text-[11px] font-black uppercase tracking-wider ${
                      isCurrent
                        ? "bg-emerald-500 text-slate-950 animate-pulse"
                        : isHold
                        ? "bg-rose-600 text-white"
                        : isComplete
                        ? "bg-blue-600 text-white"
                        : "bg-amber-400 text-slate-950"
                    }`}
                  >
                    {session.status.replace("_", " ")}
                  </span>
                </div>

                {/* Patient Token & First Name Only */}
                <div>
                  <div className="text-xs text-slate-400 font-semibold uppercase tracking-wider">
                    Patient Token
                  </div>
                  <div className="text-4xl font-black text-white mt-1 flex items-baseline gap-3">
                    <span className="text-emerald-400">{session.token}</span>
                    <span className="text-xl font-bold text-slate-300">{session.first_name}</span>
                  </div>
                </div>

                {/* Therapy & Time */}
                <div className="space-y-1 text-xs">
                  <div className="font-bold text-amber-200 text-sm">{session.procedure_name}</div>
                  <div className="text-slate-400 font-mono flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5" />
                    <span>{session.time_slot}</span>
                  </div>
                </div>
              </div>

              <div className="mt-6 pt-4 border-t border-slate-800/80 text-[11px] text-slate-500 flex justify-between">
                <span>{session.room_name}</span>
                <span className="font-mono text-emerald-500">Live Sync</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
