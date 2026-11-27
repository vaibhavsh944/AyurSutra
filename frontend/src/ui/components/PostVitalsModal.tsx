import React, { useState } from "react";
import { X, Activity, AlertCircle } from "lucide-react";
import { useToast } from "./Toast";

interface PostVitalsModalProps {
  isOpen: boolean;
  onClose: () => void;
  sessionId: string;
  onSave: (vitals: {
    bp_systolic?: number;
    bp_diastolic?: number;
    pulse?: number;
    spo2?: number;
    temp_c?: number;
    therapist_notes?: string;
    post_chips: string[];
  }) => Promise<void>;
}

export const PostVitalsModal: React.FC<PostVitalsModalProps> = ({
  isOpen,
  onClose,
  sessionId,
  onSave,
}) => {
  const { showToast } = useToast();
  const [systolic, setSystolic] = useState<number>(120);
  const [diastolic, setDiastolic] = useState<number>(80);
  const [pulse, setPulse] = useState<number>(76);
  const [spo2, setSpo2] = useState<number>(98);
  const [notes, setNotes] = useState<string>("");
  const [selectedChips, setSelectedChips] = useState<string[]>([]);

  if (!isOpen) return null;

  const chipOptions = [
    { code: "normal_recovery", label: "Normal Recovery / Swastha" },
    { code: "giddiness", label: "Mild Giddiness" },
    { code: "weakness", label: "General Weakness / Klama" },
    { code: "sweating", label: "Profuse Sweating / Sveda" },
    { code: "shivering", label: "Shivering / Kampa" },
    { code: "thirst", label: "Excessive Thirst / Trishna" },
  ];

  const toggleChip = (code: string) => {
    setSelectedChips((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const isOutOfRange =
    systolic > 140 || systolic < 90 ||
    diastolic > 90 || diastolic < 60 ||
    pulse > 110 || pulse < 50 ||
    spo2 < 94;

  const handleSubmit = async () => {
    await onSave({
      bp_systolic: systolic,
      bp_diastolic: diastolic,
      pulse,
      spo2,
      therapist_notes: notes,
      post_chips: selectedChips,
    });
    if (isOutOfRange) {
      showToast("WARNING: Out-of-range post vitals detected! Automated DoctorAlert dispatched.", "warning");
    } else {
      showToast("Post-procedure vitals recorded successfully.", "success");
    }
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl max-w-lg w-full border border-slate-200 dark:border-slate-800 shadow-2xl p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
          <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
            <Activity className="w-5 h-5" />
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Post-Procedure Quick Vitals ({sessionId})
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {isOutOfRange && (
          <div className="p-3 bg-red-50 dark:bg-red-950/40 border border-red-300 dark:border-red-800 rounded-lg flex items-start gap-2.5 text-xs text-red-800 dark:text-red-300">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-600 mt-0.5" />
            <div>
              <p className="font-bold">Out-of-Range Threshold Exceeded</p>
              <p className="text-[11px] text-red-700 dark:text-red-400 mt-0.5">
                Saving will trigger an immediate high-priority DoctorAlert to the on-duty clinician.
              </p>
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1">
              BP Systolic (mmHg)
            </label>
            <input
              type="number"
              value={systolic}
              onChange={(e) => setSystolic(Number(e.target.value))}
              className={`w-full text-base font-bold p-2.5 rounded-lg border bg-white dark:bg-slate-800 ${
                systolic > 140 || systolic < 90 ? "border-red-500 text-red-600" : "border-slate-300 dark:border-slate-700"
              }`}
            />
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1">
              BP Diastolic (mmHg)
            </label>
            <input
              type="number"
              value={diastolic}
              onChange={(e) => setDiastolic(Number(e.target.value))}
              className={`w-full text-base font-bold p-2.5 rounded-lg border bg-white dark:bg-slate-800 ${
                diastolic > 90 || diastolic < 60 ? "border-red-500 text-red-600" : "border-slate-300 dark:border-slate-700"
              }`}
            />
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1">
              Pulse (bpm)
            </label>
            <input
              type="number"
              value={pulse}
              onChange={(e) => setPulse(Number(e.target.value))}
              className={`w-full text-base font-bold p-2.5 rounded-lg border bg-white dark:bg-slate-800 ${
                pulse > 110 || pulse < 50 ? "border-red-500 text-red-600" : "border-slate-300 dark:border-slate-700"
              }`}
            />
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1">
              SpO2 (%)
            </label>
            <input
              type="number"
              value={spo2}
              onChange={(e) => setSpo2(Number(e.target.value))}
              className={`w-full text-base font-bold p-2.5 rounded-lg border bg-white dark:bg-slate-800 ${
                spo2 < 94 ? "border-red-500 text-red-600" : "border-slate-300 dark:border-slate-700"
              }`}
            />
          </div>
        </div>

        <div>
          <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1.5">
            Post-Procedure Observation Chips
          </label>
          <div className="flex flex-wrap gap-1.5">
            {chipOptions.map((c) => {
              const sel = selectedChips.includes(c.code);
              return (
                <button
                  key={c.code}
                  type="button"
                  onClick={() => toggleChip(c.code)}
                  className={`px-2.5 py-1 text-xs rounded-md font-medium border cursor-pointer ${
                    sel
                      ? "bg-emerald-700 text-white border-emerald-800"
                      : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700"
                  }`}
                >
                  {c.label}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <label className="text-xs font-semibold text-slate-700 dark:text-slate-300 block mb-1">
            Therapist Remarks
          </label>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Patient rested quietly for 15 minutes post therapy."
            rows={2}
            className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSubmit}
            className="px-4 py-2 text-xs font-bold bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg shadow-xs cursor-pointer"
          >
            Save Vitals & Complete Sitting
          </button>
        </div>
      </div>
    </div>
  );
};
