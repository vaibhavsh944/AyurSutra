import React, { useState, useMemo } from "react";
import { Calendar, CalendarOff, CalendarPlus, AlertTriangle, X, CheckCircle2 } from "lucide-react";

const WEEKDAY_CODES = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

interface UnavailableDatesPickerProps {
  blockedDates: string[];
  onChange: (nextDates: string[]) => void;
  availableDays?: string[];
  bookedDates?: string[];
  minDate?: string;
}

export const UnavailableDatesPicker: React.FC<UnavailableDatesPickerProps> = ({
  blockedDates,
  onChange,
  availableDays = [],
  bookedDates = [],
  minDate,
}) => {
  const todayIso = minDate || new Date().toISOString().split("T")[0];
  const [singleDate, setSingleDate] = useState<string>("");
  const [showRange, setShowRange] = useState<boolean>(false);
  const [rangeStart, setRangeStart] = useState<string>("");
  const [rangeEnd, setRangeEnd] = useState<string>("");
  const [localError, setLocalError] = useState<string | null>(null);

  const sortedDates = useMemo(
    () => Array.from(new Set(blockedDates.map((d) => d.trim()).filter(Boolean))).sort(),
    [blockedDates]
  );

  const formatChipLabel = (iso: string): string => {
    try {
      const [y, m, d] = iso.split("-").map(Number);
      const dt = new Date(Date.UTC(y, m - 1, d));
      return dt.toLocaleDateString("en-GB", {
        weekday: "short",
        day: "2-digit",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      });
    } catch {
      return iso;
    }
  };

  const handleAddSingleDate = (iso: string) => {
    setLocalError(null);
    if (!iso) return;
    if (sortedDates.includes(iso)) {
      setSingleDate("");
      return;
    }
    onChange([...sortedDates, iso].sort());
    setSingleDate("");
  };

  const handleAddRange = () => {
    setLocalError(null);
    if (!rangeStart || !rangeEnd) {
      setLocalError("Choose both From and To dates to block a range.");
      return;
    }
    if (rangeEnd < rangeStart) {
      setLocalError("End date must be on or after start date.");
      return;
    }
    const [sy, sm, sd] = rangeStart.split("-").map(Number);
    const [ey, em, ed] = rangeEnd.split("-").map(Number);
    const startUtc = Date.UTC(sy, sm - 1, sd);
    const endUtc = Date.UTC(ey, em - 1, ed);
    const diffDays = Math.round((endUtc - startUtc) / 86400000) + 1;
    if (diffDays > 31) {
      setLocalError("You can block up to 31 days at once with a range.");
      return;
    }
    const added: string[] = [];
    for (let i = 0; i < diffDays; i++) {
      const dt = new Date(startUtc + i * 86400000);
      added.push(dt.toISOString().split("T")[0]);
    }
    onChange(Array.from(new Set([...sortedDates, ...added])).sort());
    setRangeStart("");
    setRangeEnd("");
    setShowRange(false);
  };

  const nextMatchingPreview = useMemo(() => {
    if (!availableDays || availableDays.length === 0) return [];
    const allowed = new Set(availableDays.map((d) => d.toUpperCase()));
    const blockedSet = new Set(sortedDates);
    const matches: Array<{ date: string; label: string }> = [];
    const [ty, tm, td] = todayIso.split("-").map(Number);
    const baseUtc = Date.UTC(ty, tm - 1, td);
    for (let offset = 0; offset < 90; offset++) {
      const dt = new Date(baseUtc + offset * 86400000);
      const iso = dt.toISOString().split("T")[0];
      const wcode = WEEKDAY_CODES[dt.getUTCDay()];
      if (allowed.has(wcode) && !blockedSet.has(iso)) {
        matches.push({
          date: iso,
          label: dt.toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short", timeZone: "UTC" }),
        });
        if (matches.length >= 5) break;
      }
    }
    return matches;
  }, [availableDays, sortedDates, todayIso]);

  return (
    <div className="space-y-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold flex items-center gap-1.5 text-[var(--color-text)]">
          <CalendarOff className="w-3.5 h-3.5 text-amber-400" />
          <span>Unavailable Dates (Calendar Selector)</span>
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowRange((v) => !v)}
            className="px-2 py-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-raised)] text-sky-400 text-[11px] font-bold flex items-center gap-1 cursor-pointer"
          >
            <CalendarPlus className="w-3 h-3" />
            <span>{showRange ? "Hide Range" : "+ Date Range"}</span>
          </button>
          {sortedDates.length > 0 && (
            <button
              type="button"
              onClick={() => onChange([])}
              className="text-[11px] font-bold text-rose-400 hover:underline cursor-pointer"
            >
              Clear All ({sortedDates.length})
            </button>
          )}
        </div>
      </div>

      <div className="p-3 rounded-2xl border border-[var(--color-border)] bg-[var(--color-raised)]/50 space-y-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            min={todayIso}
            value={singleDate}
            onChange={(e) => {
              const val = e.target.value;
              setSingleDate(val);
              if (val) handleAddSingleDate(val);
            }}
            aria-label="Pick unavailable date"
            className="flex-1 min-w-[160px] px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
          />
          <button
            type="button"
            disabled={!singleDate}
            onClick={() => handleAddSingleDate(singleDate)}
            className="px-3 py-1.5 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold disabled:opacity-40 cursor-pointer"
          >
            + Add Date
          </button>
        </div>

        {showRange && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 border-t border-dashed border-[var(--color-border)]">
            <label className="space-y-0.5">
              <span className="text-[10px] font-bold uppercase text-[var(--color-muted)]">From</span>
              <input
                type="date"
                min={todayIso}
                value={rangeStart}
                onChange={(e) => setRangeStart(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
              />
            </label>
            <label className="space-y-0.5">
              <span className="text-[10px] font-bold uppercase text-[var(--color-muted)]">To</span>
              <input
                type="date"
                min={rangeStart || todayIso}
                value={rangeEnd}
                onChange={(e) => setRangeEnd(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-card)] text-[var(--color-text)]"
              />
            </label>
            <div className="flex items-end">
              <button
                type="button"
                onClick={handleAddRange}
                className="w-full px-3 py-1.5 rounded-xl bg-amber-600 text-white font-bold cursor-pointer"
              >
                Block Range
              </button>
            </div>
          </div>
        )}

        {localError && (
          <div className="text-[11px] text-rose-400 font-semibold flex items-center gap-1">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            <span>{localError}</span>
          </div>
        )}

        {sortedDates.length === 0 ? (
          <div className="text-[11px] text-[var(--color-muted)] italic">
            No unavailable dates selected — all occurrences of chosen weekdays remain open.
          </div>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {sortedDates.map((iso) => {
              const overlapsBooked = bookedDates.includes(iso);
              return (
                <span
                  key={iso}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${
                    overlapsBooked
                      ? "bg-rose-500/15 border-rose-500/50 text-rose-300"
                      : "bg-[var(--color-card)] border-[var(--color-border)] text-[var(--color-text)]"
                  }`}
                >
                  <Calendar className="w-3 h-3 opacity-70" />
                  <span>{formatChipLabel(iso)}</span>
                  {overlapsBooked && <span className="text-[9px] font-extrabold uppercase">(Booked)</span>}
                  <button
                    type="button"
                    onClick={() => onChange(sortedDates.filter((d) => d !== iso))}
                    className="hover:text-rose-400 cursor-pointer"
                    aria-label={`Remove ${iso}`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              );
            })}
          </div>
        )}

        {availableDays.length > 0 && (
          <div className="pt-1.5 border-t border-[var(--color-border)]/50 text-[11px] flex flex-wrap items-center gap-1.5">
            {nextMatchingPreview.length > 0 ? (
              <>
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                <span className="font-semibold text-emerald-400">Next available dates:</span>
                {nextMatchingPreview.map((m) => (
                  <span
                    key={m.date}
                    className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-semibold text-[10px]"
                  >
                    {m.label}
                  </span>
                ))}
              </>
            ) : (
              <span className="text-amber-400 font-semibold">
                Warning: All matching weekdays in the next 90 days are blocked.
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
