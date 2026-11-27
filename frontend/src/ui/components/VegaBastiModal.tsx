import React, { useState } from "react";
import {
  X,
  Droplet,
  Clock,
  AlertTriangle,
  Trash2,
} from "lucide-react";
import { useToast } from "./Toast";

export interface VegaItem {
  id: string;
  vega_number: number;
  quantity_ml: number;
  content_chips: string[];
  server_time: string;
  is_voided: boolean;
  void_reason?: string;
}

export interface BastiItem {
  id: string;
  basti_type: "ANUVASANA" | "NIRUHA";
  medicine_name: string;
  quantity_ml: number;
  given_at: string;
  evacuation_at?: string;
  retention_minutes?: number;
  evacuation_chips: string[];
  is_voided: boolean;
  void_reason?: string;
}

interface VegaBastiModalProps {
  isOpen: boolean;
  onClose: () => void;
  procedureType: "VAMANA" | "VIRECHANA" | "BASTI" | "OTHER";
  sessionId: string;
  vegas: VegaItem[];
  bastis: BastiItem[];
  onAddVega: (qty: number, chips: string[]) => Promise<void>;
  onVoidVega: (id: string, reason: string) => Promise<void>;
  onAddBasti: (bastiType: "ANUVASANA" | "NIRUHA", medicine: string, qty: number, givenAt: string, evacAt?: string, evacChips?: string[]) => Promise<void>;
  onVoidBasti: (id: string, reason: string) => Promise<void>;
}

export const VegaBastiModal: React.FC<VegaBastiModalProps> = ({
  isOpen,
  onClose,
  procedureType,
  sessionId,
  vegas,
  bastis,
  onAddVega,
  onVoidVega,
  onAddBasti,
  onVoidBasti,
}) => {
  const { showToast } = useToast();
  const [activeTab, setActiveTab] = useState<"vega" | "basti">(procedureType === "BASTI" ? "basti" : "vega");

  // Vega form state
  const [vegaQty, setVegaQty] = useState<number>(350);
  const [selectedChips, setSelectedChips] = useState<string[]>(["kapha"]);

  // Basti form state
  const [bastiType, setBastiType] = useState<"ANUVASANA" | "NIRUHA">("ANUVASANA");
  const [medicineName, setMedicineName] = useState<string>("Mahanarayana Taila");
  const [bastiQty, setBastiQty] = useState<number>(60);
  const [givenMinutesAgo, setGivenMinutesAgo] = useState<number>(45);
  const [evacChips, setEvacChips] = useState<string[]>(["satisfactory"]);

  // Void reason modal state
  const [voidTarget, setVoidTarget] = useState<{ type: "vega" | "basti"; id: string } | null>(null);
  const [voidReason, setVoidReason] = useState<string>("");

  if (!isOpen) return null;

  const contentChipOptions = [
    { code: "kapha", label: "Kapha (Mucus)" },
    { code: "pitta", label: "Pitta (Bile / Yellow)" },
    { code: "vata", label: "Vata (Frothy)" },
    { code: "aushadha", label: "Aushadha (Drug remnant)" },
    { code: "rakta", label: "Rakta (Reddish)" },
  ];

  const bastiEvacChipOptions = [
    { code: "satisfactory", label: "Satisfactory / Samyak" },
    { code: "no_flatus", label: "No Flatus" },
    { code: "pain", label: "Mild Abdominal Cramp" },
    { code: "delayed", label: "Delayed (>180 min)" },
  ];

  const handleToggleChip = (code: string) => {
    setSelectedChips((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleToggleEvacChip = (code: string) => {
    setEvacChips((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleSaveVega = async () => {
    if (vegaQty < 1 || vegaQty > 3000) {
      showToast("Quantity must be between 1 and 3000 ml (PRD Section 5.1).", "error");
      return;
    }
    await onAddVega(vegaQty, selectedChips);
    showToast(`Vega #${vegas.filter((v) => !v.is_voided).length + 1} recorded (${vegaQty} ml).`, "success");
  };

  const handleSaveBasti = async () => {
    if (bastiQty < 1 || bastiQty > 3000) {
      showToast("Basti volume must be between 1 and 3000 ml.", "error");
      return;
    }
    const now = new Date();
    const givenAt = new Date(now.getTime() - givenMinutesAgo * 60000).toISOString();
    const evacAt = now.toISOString();

    await onAddBasti(bastiType, medicineName, bastiQty, givenAt, evacAt, evacChips);
    showToast(`Basti recorded. Retention time: ${givenMinutesAgo} minutes.`, "success");
  };

  const handleConfirmVoid = async () => {
    if (!voidTarget || !voidReason.trim()) {
      showToast("Void reason is mandatory (PRD Section 13).", "error");
      return;
    }
    if (voidTarget.type === "vega") {
      await onVoidVega(voidTarget.id, voidReason);
      showToast("Vega entry voided. Original row preserved for clinical audit.", "info");
    } else {
      await onVoidBasti(voidTarget.id, voidReason);
      showToast("Basti entry voided with reason.", "info");
    }
    setVoidTarget(null);
    setVoidReason("");
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl max-w-2xl w-full border border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Droplet className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Floor Procedure Record · Session {sessionId}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab switch */}
        <div className="px-6 pt-3 flex gap-2 border-b border-slate-100 dark:border-slate-800">
          <button
            type="button"
            onClick={() => setActiveTab("vega")}
            className={`px-4 py-2 text-xs font-bold border-b-2 cursor-pointer transition-all ${
              activeTab === "vega"
                ? "border-emerald-600 text-emerald-700 dark:text-emerald-400"
                : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            }`}
          >
            Vega Entries (Vamana/Virechana)
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("basti")}
            className={`px-4 py-2 text-xs font-bold border-b-2 cursor-pointer transition-all ${
              activeTab === "basti"
                ? "border-emerald-600 text-emerald-700 dark:text-emerald-400"
                : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            }`}
          >
            Basti Entry & Retention Timer
          </button>
        </div>

        {/* Content body */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1">
          {activeTab === "vega" ? (
            <div className="space-y-5">
              {/* Add Vega Form */}
              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-800 dark:text-slate-200">
                    Next Vega #{vegas.filter((v) => !v.is_voided).length + 1}
                  </h4>
                  <span className="text-[10px] text-slate-500">Limits: 1 – 3000 ml</span>
                </div>

                <div className="flex items-center gap-3">
                  <div className="flex-1">
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1">
                      Quantity (ml)
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={3000}
                      value={vegaQty}
                      onChange={(e) => setVegaQty(Number(e.target.value))}
                      className="w-full text-base font-bold p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>

                  <div className="flex gap-1.5 self-end">
                    {[100, 250, 400, 500].map((quick) => (
                      <button
                        key={quick}
                        type="button"
                        onClick={() => setVegaQty(quick)}
                        className="px-2.5 py-2 text-xs font-semibold bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg hover:border-emerald-500 cursor-pointer"
                      >
                        {quick}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1.5">
                    Content Chips (Observation)
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {contentChipOptions.map((chip) => {
                      const isSel = selectedChips.includes(chip.code);
                      return (
                        <button
                          key={chip.code}
                          type="button"
                          onClick={() => handleToggleChip(chip.code)}
                          className={`px-2.5 py-1 text-xs rounded-md font-medium border cursor-pointer ${
                            isSel
                              ? "bg-emerald-700 text-white border-emerald-800"
                              : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700"
                          }`}
                        >
                          {chip.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleSaveVega}
                  className="w-full py-2.5 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-lg cursor-pointer shadow-xs"
                >
                  + Add Vega Entry
                </button>
              </div>

              {/* Vegas History List */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-700 dark:text-slate-300">
                  Recorded Vegas for this Session ({vegas.filter((v) => !v.is_voided).length} active)
                </h4>
                {vegas.length === 0 ? (
                  <p className="text-xs text-slate-400 italic">No vegas recorded yet.</p>
                ) : (
                  vegas.map((v) => (
                    <div
                      key={v.id}
                      className={`p-3 rounded-lg border flex items-center justify-between text-xs ${
                        v.is_voided
                          ? "bg-slate-100 dark:bg-slate-800/20 border-slate-200 dark:border-slate-800 text-slate-400 line-through"
                          : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <span className="font-mono font-bold text-slate-800 dark:text-slate-200">
                          Vega #{v.vega_number}
                        </span>
                        <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                          {v.quantity_ml} ml
                        </span>
                        <span className="text-[11px] text-slate-500">
                          [{v.content_chips.join(", ")}]
                        </span>
                        {v.is_voided && (
                          <span className="text-[10px] text-red-500 no-underline font-bold ml-2">
                            (VOIDED: {v.void_reason})
                          </span>
                        )}
                      </div>

                      {!v.is_voided && (
                        <button
                          type="button"
                          onClick={() => setVoidTarget({ type: "vega", id: v.id })}
                          className="text-red-500 hover:text-red-700 text-xs font-semibold flex items-center gap-1 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Undo / Void
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              {/* Add Basti Form */}
              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1">
                      Basti Type
                    </label>
                    <select
                      value={bastiType}
                      onChange={(e) => setBastiType(e.target.value as any)}
                      className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    >
                      <option value="ANUVASANA">Anuvasana (Oil / Unctuous)</option>
                      <option value="NIRUHA">Niruha (Decoction / Cleansing)</option>
                    </select>
                  </div>

                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1">
                      Medicine Name
                    </label>
                    <input
                      type="text"
                      value={medicineName}
                      onChange={(e) => setMedicineName(e.target.value)}
                      className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1">
                      Quantity (ml)
                    </label>
                    <input
                      type="number"
                      value={bastiQty}
                      onChange={(e) => setBastiQty(Number(e.target.value))}
                      className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>

                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1">
                      Retention Time (minutes)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={1440}
                      value={givenMinutesAgo}
                      onChange={(e) => setGivenMinutesAgo(Number(e.target.value))}
                      className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-400 block mb-1.5">
                    Evacuation Observation Chips
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {bastiEvacChipOptions.map((chip) => {
                      const isSel = evacChips.includes(chip.code);
                      return (
                        <button
                          key={chip.code}
                          type="button"
                          onClick={() => handleToggleEvacChip(chip.code)}
                          className={`px-2.5 py-1 text-xs rounded-md font-medium border cursor-pointer ${
                            isSel
                              ? "bg-emerald-700 text-white border-emerald-800"
                              : "bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700"
                          }`}
                        >
                          {chip.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleSaveBasti}
                  className="w-full py-2.5 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-lg cursor-pointer shadow-xs"
                >
                  Record Basti Administration
                </button>
              </div>

              {/* Basti History */}
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-700 dark:text-slate-300">
                  Recorded Basti Administrations
                </h4>
                {bastis.length === 0 ? (
                  <p className="text-xs text-slate-400 italic">No bastis recorded yet.</p>
                ) : (
                  bastis.map((b) => (
                    <div
                      key={b.id}
                      className={`p-3 rounded-lg border flex items-center justify-between text-xs ${
                        b.is_voided
                          ? "bg-slate-100 dark:bg-slate-800/20 border-slate-200 dark:border-slate-800 text-slate-400 line-through"
                          : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700"
                      }`}
                    >
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-emerald-800 dark:text-emerald-300">
                            {b.basti_type} ({b.medicine_name})
                          </span>
                          <span className="text-slate-500">· {b.quantity_ml} ml</span>
                        </div>
                        <div className="text-[11px] text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
                          <Clock className="w-3 h-3 text-emerald-600" />
                          Retention: <strong>{b.retention_minutes} min</strong> · [{b.evacuation_chips.join(", ")}]
                        </div>
                        {b.is_voided && (
                          <div className="text-[10px] text-red-500 no-underline font-bold">
                            VOIDED: {b.void_reason}
                          </div>
                        )}
                      </div>

                      {!b.is_voided && (
                        <button
                          type="button"
                          onClick={() => setVoidTarget({ type: "basti", id: b.id })}
                          className="text-red-500 hover:text-red-700 text-xs font-semibold flex items-center gap-1 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Void
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* Void Reason Modal */}
        {voidTarget && (
          <div className="fixed inset-0 z-60 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
            <div className="bg-white dark:bg-slate-900 rounded-xl max-w-md w-full p-5 border border-slate-200 dark:border-slate-800 shadow-xl space-y-4">
              <div className="flex items-center gap-2 text-red-600">
                <AlertTriangle className="w-5 h-5" />
                <h4 className="font-bold text-sm text-slate-900 dark:text-white">
                  Mandatory Reason to Void Procedure Entry
                </h4>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Procedure records are append-only. Voiding retains the original row for tamper-evident auditing (PRD Section 13).
              </p>
              <textarea
                value={voidReason}
                onChange={(e) => setVoidReason(e.target.value)}
                placeholder="e.g. Measured tare weight incorrectly, patient spilled collection bowl."
                rows={3}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setVoidTarget(null)}
                  className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={!voidReason.trim()}
                  onClick={handleConfirmVoid}
                  className="px-3 py-1.5 text-xs font-bold bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 cursor-pointer"
                >
                  Confirm Void
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
