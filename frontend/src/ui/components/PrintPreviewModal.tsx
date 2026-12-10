import React from "react";
import { Printer, Download, X, FileCheck2, AlertTriangle } from "lucide-react";

export interface PrintedDocumentState {
  title: string;
  printId?: string;
  documentType: "a4_pdf" | "thermal_slip_80mm";
  isReprint: boolean;
  reprintCount: number;
  pdfBase64?: string | null;
  rawText?: string | null;
}

interface PrintPreviewModalProps {
  doc: PrintedDocumentState | null;
  onClose: () => void;
}

export const PrintPreviewModal: React.FC<PrintPreviewModalProps> = ({ doc, onClose }) => {
  if (!doc) return null;

  const pdfDataUrl = doc.pdfBase64 ? `data:application/pdf;base64,${doc.pdfBase64}` : null;

  const handleBrowserPrint = () => {
    if (pdfDataUrl) {
      const win = window.open("", "_blank", "width=850,height=700");
      if (win) {
        win.document.write(
          `<html><head><title>${doc.title}</title></head><body style="margin:0"><iframe src="${pdfDataUrl}" style="width:100%;height:100vh;border:none;" onload="setTimeout(()=>window.print(),300)"></iframe></body></html>`
        );
        win.document.close();
        return;
      }
    }
    window.print();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
      <div className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-3xl bg-[var(--color-card)] border border-[var(--color-border)] p-6 shadow-2xl gap-4">
        <div className="flex items-center justify-between gap-3 pb-3 border-b border-[var(--color-border)] shrink-0">
          <div className="flex items-center gap-2.5">
            <FileCheck2 className="w-5 h-5 text-[var(--color-action)]" />
            <div>
              <h3 className="font-bold text-base text-[var(--color-text)]">{doc.title}</h3>
              <p className="text-[11px] text-[var(--color-muted)]">
                Recorded in Official Print Audit Log {doc.printId ? `(${doc.printId.slice(0, 8)})` : ""} ·{" "}
                {doc.isReprint ? (
                  <span className="text-amber-500 font-bold">
                    REPRINT COPY #{doc.reprintCount}
                  </span>
                ) : (
                  <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
                    ORIGINAL PRINT
                  </span>
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl text-[var(--color-muted)] hover:text-[var(--color-text)] cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-3 min-h-0 pr-1">
          {doc.isReprint && (
            <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-800 dark:text-amber-200 text-xs flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
              <span>
                Official Reprint Notice: This document is marked <strong>*** REPRINT (Copy #{doc.reprintCount}) ***</strong> in the print audit trail.
              </span>
            </div>
          )}

          {pdfDataUrl ? (
            <div className="rounded-2xl overflow-hidden border border-[var(--color-border)] bg-slate-100 h-[360px]">
              <iframe
                title={doc.title}
                src={pdfDataUrl}
                className="w-full h-full border-0"
              />
            </div>
          ) : null}

          {doc.rawText && (
            <pre className="p-3 rounded-xl bg-slate-950 text-slate-100 text-[11px] font-mono overflow-x-auto max-h-40 border border-slate-800 whitespace-pre-wrap">
              {doc.rawText}
            </pre>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-[var(--color-border)] text-xs shrink-0">
          {pdfDataUrl && (
            <a
              href={pdfDataUrl}
              download={`${doc.title.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.pdf`}
              className="px-4 py-2 rounded-xl border border-[var(--color-border)] bg-[var(--color-raised)] text-[var(--color-text)] font-bold hover:bg-[var(--color-border)]/40 inline-flex items-center gap-1.5"
            >
              <Download className="w-4 h-4" />
              <span>Download PDF</span>
            </a>
          )}
          <button
            type="button"
            onClick={handleBrowserPrint}
            className="px-4 py-2 rounded-xl bg-[var(--color-action)] text-[var(--color-action-text)] font-bold hover:brightness-95 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Printer className="w-4 h-4" />
            <span>Print Document</span>
          </button>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl border border-[var(--color-border)] text-[var(--color-muted)] font-semibold cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
