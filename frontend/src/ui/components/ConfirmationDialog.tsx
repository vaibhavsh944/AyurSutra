import React, { useState } from "react";
import { AlertTriangle, Check, X } from "lucide-react";
import { useSizeClass } from "../SizeClassContext";

export interface ReasonChip {
  code: string;
  label: string;
  description?: string;
}

export const DEFAULT_REASONS: ReasonChip[] = [
  { code: "DATA_ENTRY_ERROR", label: "Data Entry Error" },
  { code: "PATIENT_REQUEST", label: "Patient Request" },
  { code: "CLINICAL_CONTRAINDICATION", label: "Clinical Contraindication" },
  { code: "PATIENT_ABSENT_OR_LATE", label: "Patient Absent / Late" },
  { code: "TECHNICAL_FAILURE", label: "Equipment / Tech Failure" },
  { code: "DOCTOR_OVERRIDE", label: "Authorized Doctor Override" },
];

interface ConfirmationDialogProps {
  isOpen: boolean;
  title: string;
  message: string;
  reasons?: ReasonChip[];
  confirmLabel?: string;
  cancelLabel?: string;
  onConfirm: (reasonCode: string, notes?: string) => void;
  onCancel: () => void;
}

/**
 * Confirmation Dialog with Reason Chip List (PRD Section 6.8: P0-UI-2)
 *
 * Enforces mandatory reason selection before confirmation.
 * Accessible with symbol and text (P0-UI-5).
 */
export const ConfirmationDialog: React.FC<ConfirmationDialogProps> = ({
  isOpen,
  title,
  message,
  reasons = DEFAULT_REASONS,
  confirmLabel = "Confirm Action",
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
}) => {
  const { sizeClass, getButtonClass } = useSizeClass();
  const [selectedReason, setSelectedReason] = useState<string | null>(null);
  const [notes, setNotes] = useState<string>("");

  if (!isOpen) return null;

  const handleConfirm = () => {
    if (!selectedReason) return;
    onConfirm(selectedReason, notes.trim() || undefined);
    setSelectedReason(null);
    setNotes("");
  };

  const handleClose = () => {
    setSelectedReason(null);
    setNotes("");
    onCancel();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-xs"
    >
      <div
        className={`w-full max-w-lg rounded-2xl shadow-2xl border ${
          sizeClass === "therapist"
            ? "bg-slate-900 border-slate-700 text-white p-6"
            : "bg-white border-slate-200 text-slate-900 p-6"
        } animate-in fade-in zoom-in-95 duration-150`}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 pb-3 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-amber-100 text-amber-700 border border-amber-300">
              <AlertTriangle className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="dialog-title" className="text-lg font-bold leading-tight">
                {title}
              </h3>
              <span className="text-xs text-amber-600 font-semibold flex items-center gap-1 mt-0.5">
                <span>Reason selection mandatory</span>
              </span>
            </div>
          </div>
          <button
            onClick={handleClose}
            aria-label="Close dialog"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="py-4 space-y-4">
          <p className="text-sm opacity-90">{message}</p>

          {/* Reason Chip List */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider mb-2 opacity-80">
              Select Justification Reason *
            </label>
            <div className="flex flex-wrap gap-2">
              {reasons.map((r) => {
                const isSelected = selectedReason === r.code;
                return (
                  <button
                    key={r.code}
                    type="button"
                    onClick={() => setSelectedReason(r.code)}
                    className={`px-3 py-2 rounded-xl text-xs font-semibold transition-all border flex items-center gap-1.5 cursor-pointer ${
                      isSelected
                        ? "bg-emerald-600 text-white border-emerald-700 ring-2 ring-emerald-400/50 shadow-sm"
                        : sizeClass === "therapist"
                        ? "bg-slate-800 text-slate-200 border-slate-700 hover:bg-slate-700"
                        : "bg-slate-100 text-slate-700 border-slate-200 hover:bg-slate-200"
                    }`}
                  >
                    {isSelected && <Check className="w-3.5 h-3.5" />}
                    <span>{r.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Optional Notes (only on desk/tablet, not on therapist where text entry is prohibited) */}
          {sizeClass !== "therapist" && (
            <div>
              <label htmlFor="confirm-notes" className="block text-xs font-semibold uppercase tracking-wider mb-1 opacity-80">
                Additional Notes (Optional)
              </label>
              <textarea
                id="confirm-notes"
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional clinical / administrative context..."
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent focus:ring-2 focus:ring-emerald-500 focus:outline-none"
              />
            </div>
          )}
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-200 dark:border-slate-800">
          <button
            type="button"
            onClick={handleClose}
            className={getButtonClass("secondary")}
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={!selectedReason}
            className={`${getButtonClass("danger")} ${
              !selectedReason ? "opacity-50 cursor-not-allowed pointer-events-none" : ""
            }`}
          >
            <Check className="w-4 h-4" />
            <span>{confirmLabel}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
