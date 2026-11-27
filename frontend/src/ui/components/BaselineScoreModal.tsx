import React, { useState } from "react";
import { X, Award, AlertCircle } from "lucide-react";
import { useToast } from "./Toast";

interface BaselineScoreModalProps {
  isOpen: boolean;
  onClose: () => void;
  scaleCode: string;
  scaleTitle: string;
  patientUhid: string;
  onSaveScore: (answers: Record<string, number>, respondent: "PATIENT" | "ATTENDANT") => Promise<void>;
  onSkipScore: (reason: string, respondent: "PATIENT" | "ATTENDANT") => Promise<void>;
}

export const BaselineScoreModal: React.FC<BaselineScoreModalProps> = ({
  isOpen,
  onClose,
  scaleCode,
  scaleTitle,
  patientUhid,
  onSaveScore,
  onSkipScore,
}) => {
  const { showToast } = useToast();
  const [respondent, setRespondent] = useState<"PATIENT" | "ATTENDANT">("PATIENT");
  const [painScore, setPainScore] = useState<number>(5);
  const [stiffnessScore, setStiffnessScore] = useState<number>(4);
  const [functionScore, setFunctionScore] = useState<number>(6);
  const [isSkipping, setIsSkipping] = useState<boolean>(false);
  const [skipReason, setSkipReason] = useState<string>("");

  if (!isOpen) return null;

  const totalScore = painScore + stiffnessScore + functionScore;
  let band = "MILD";
  if (totalScore >= 21) band = "SEVERE";
  else if (totalScore >= 11) band = "MODERATE";

  const handleSave = async () => {
    await onSaveScore(
      { pain: painScore, stiffness: stiffnessScore, function: functionScore },
      respondent
    );
    showToast(`Baseline ${scaleCode} score saved: ${totalScore} pts (${band}).`, "success");
    onClose();
  };

  const handleConfirmSkip = async () => {
    if (!skipReason.trim()) {
      showToast("Skip reason is required (PRD Section 7).", "error");
      return;
    }
    await onSkipScore(skipReason, respondent);
    showToast("Baseline score skipped with recorded reason.", "info");
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl max-w-lg w-full border border-slate-200 dark:border-slate-800 shadow-2xl p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
          <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
            <Award className="w-5 h-5" />
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Baseline Outcome Scale Required
            </h3>
          </div>
          <button type="button" onClick={onClose} className="p-1 text-slate-400 hover:text-slate-600 cursor-pointer">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 rounded-lg text-xs space-y-1 border border-emerald-200 dark:border-emerald-800">
          <div className="font-bold text-emerald-900 dark:text-emerald-200">
            Tracked Diagnostic Group Detected ({scaleTitle}) · Patient: {patientUhid}
          </div>
          <p className="text-emerald-800 dark:text-emerald-300 text-[11px]">
            PRD Section 7: Signing a tracked condition triggers mandatory baseline scoring before consultation completion.
          </p>
        </div>

        {/* Respondent Toggle */}
        <div>
          <label className="text-xs font-bold text-slate-700 dark:text-slate-300 block mb-1">
            Who is answering?
          </label>
          <div className="grid grid-cols-2 gap-2">
            {[
              { id: "PATIENT", label: "Patient" },
              { id: "ATTENDANT", label: "Attendant / Caregiver" },
            ].map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setRespondent(r.id as any)}
                className={`py-2 text-xs font-bold rounded-lg border cursor-pointer ${
                  respondent === r.id
                    ? "bg-emerald-700 text-white border-emerald-800"
                    : "bg-slate-50 text-slate-700 border-slate-200"
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>

        {!isSkipping ? (
          <div className="space-y-4">
            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                <span>Pain Intensity (0 - 10):</span>
                <span className="font-bold text-emerald-600">{painScore} / 10</span>
              </div>
              <input
                type="range"
                min={0}
                max={10}
                value={painScore}
                onChange={(e) => setPainScore(Number(e.target.value))}
                className="w-full accent-emerald-600"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                <span>Stiffness Severity (0 - 10):</span>
                <span className="font-bold text-emerald-600">{stiffnessScore} / 10</span>
              </div>
              <input
                type="range"
                min={0}
                max={10}
                value={stiffnessScore}
                onChange={(e) => setStiffnessScore(Number(e.target.value))}
                className="w-full accent-emerald-600"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                <span>Physical Function Impairment (0 - 10):</span>
                <span className="font-bold text-emerald-600">{functionScore} / 10</span>
              </div>
              <input
                type="range"
                min={0}
                max={10}
                value={functionScore}
                onChange={(e) => setFunctionScore(Number(e.target.value))}
                className="w-full accent-emerald-600"
              />
            </div>

            <div className="p-3 bg-slate-50 dark:bg-slate-800 rounded-lg flex items-center justify-between text-xs font-bold">
              <span>Deterministic Computed Score:</span>
              <span className="text-emerald-700 dark:text-emerald-400">
                {totalScore} pts ({band})
              </span>
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() => setIsSkipping(true)}
                className="text-xs text-slate-500 hover:text-slate-700 underline cursor-pointer"
              >
                Skip scale with reason
              </button>

              <button
                type="button"
                onClick={handleSave}
                className="px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-lg cursor-pointer shadow-xs"
              >
                Save Baseline Score & Finish
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-amber-600 text-xs font-bold">
              <AlertCircle className="w-4 h-4" />
              <span>Mandatory Reason to Skip Tracked Baseline Scale</span>
            </div>
            <textarea
              value={skipReason}
              onChange={(e) => setSkipReason(e.target.value)}
              placeholder="e.g. Patient acute pain exacerbation; unable to complete questionnaire."
              rows={3}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setIsSkipping(false)}
                className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
              >
                Back to Scoring
              </button>
              <button
                type="button"
                disabled={!skipReason.trim()}
                onClick={handleConfirmSkip}
                className="px-4 py-1.5 text-xs font-bold bg-amber-600 hover:bg-amber-700 text-white rounded-lg disabled:opacity-50 cursor-pointer"
              >
                Confirm Skip & Finish
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
