import React, { useState } from "react";
import { Activity, Search, RefreshCw } from "lucide-react";

export interface ColumnDef<T> {
  key: string;
  header: string;
  render?: (item: T) => React.ReactNode;
  align?: "left" | "center" | "right";
}

interface LiveTableProps<T> {
  title?: string;
  columns: ColumnDef<T>[];
  data: T[];
  keyField: keyof T;
  versionField?: keyof T;
  lastUpdatedKey?: string | null;
  emptyMessage?: string;
  onRefresh?: () => void;
  isLoading?: boolean;
}

/**
 * Reusable Live Table Component (PRD Section 6.8: P0-UI-2)
 *
 * Displays live data with row versioning and update animations.
 * Ensures accessibility and non-colour indicators (P0-UI-5).
 */
export function LiveTable<T extends Record<string, unknown>>({
  title,
  columns,
  data,
  keyField,
  versionField,
  lastUpdatedKey,
  emptyMessage = "No records found.",
  onRefresh,
  isLoading = false,
}: LiveTableProps<T>) {
  const [searchTerm, setSearchTerm] = useState("");

  const filteredData = data.filter((item) => {
    if (!searchTerm) return true;
    const term = searchTerm.toLowerCase();
    return Object.values(item).some(
      (val) => val !== null && val !== undefined && String(val).toLowerCase().includes(term)
    );
  });

  return (
    <div className="w-full bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm overflow-hidden">
      {/* Table Header / Toolbar */}
      <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-600 animate-pulse" aria-hidden="true" />
          <span className="font-semibold text-sm text-slate-800 dark:text-slate-100">
            {title || "Live Records"}
          </span>
          <span className="text-xs bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2 py-0.5 rounded-full font-mono">
            {filteredData.length} live rows
          </span>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search rows..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="text-xs pl-8 pr-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent focus:outline-none focus:ring-1 focus:ring-emerald-500 w-44"
            />
          </div>
          {onRefresh && (
            <button
              onClick={onRefresh}
              disabled={isLoading}
              aria-label="Refresh table data"
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 border border-slate-200 dark:border-slate-700"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
            </button>
          )}
        </div>
      </div>

      {/* Table Element */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
          <thead className="bg-slate-50 dark:bg-slate-800/60 uppercase font-semibold text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-700">
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`px-4 py-2.5 ${col.align === "right" ? "text-right" : col.align === "center" ? "text-center" : "text-left"}`}
                >
                  {col.header}
                </th>
              ))}
              {versionField && (
                <th scope="col" className="px-3 py-2.5 text-center">
                  Ver
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {filteredData.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length + (versionField ? 1 : 0)}
                  className="px-4 py-8 text-center text-slate-400"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              filteredData.map((row) => {
                const keyVal = String(row[keyField]);
                const isUpdated = lastUpdatedKey === keyVal;
                return (
                  <tr
                    key={keyVal}
                    className={`transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/40 ${
                      isUpdated ? "bg-emerald-50/70 dark:bg-emerald-950/40 animate-pulse" : ""
                    }`}
                  >
                    {columns.map((col) => (
                      <td
                        key={col.key}
                        className={`px-4 py-2.5 ${
                          col.align === "right"
                            ? "text-right"
                            : col.align === "center"
                            ? "text-center"
                            : "text-left"
                        }`}
                      >
                        {col.render ? col.render(row) : String(row[col.key] ?? "")}
                      </td>
                    ))}
                    {versionField && (
                      <td className="px-3 py-2.5 text-center font-mono text-[10px] text-slate-500">
                        v{String(row[versionField])}
                      </td>
                    )}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
