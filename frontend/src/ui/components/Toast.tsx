import React, { createContext, useContext, useState } from "react";
import { CheckCircle, AlertTriangle, AlertCircle, Info, X } from "lucide-react";

export type ToastType = "success" | "warning" | "error" | "info";

export interface ToastItem {
  id: string;
  type: ToastType;
  message: string;
}

interface ToastContextType {
  showToast: (message: unknown, type?: ToastType) => void;
}

const ToastContext = createContext<ToastContextType | undefined>(undefined);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const showToast = (rawMessage: unknown, type: ToastType = "info") => {
    let msg = "Notification";
    if (typeof rawMessage === "string") {
      msg = rawMessage;
    } else if (rawMessage && typeof rawMessage === "object") {
      const obj = rawMessage as any;
      msg =
        obj.message ||
        obj.detail?.message ||
        (typeof obj.detail === "string" ? obj.detail : null) ||
        obj.code ||
        JSON.stringify(rawMessage);
      if (typeof msg !== "string") {
        msg = JSON.stringify(msg);
      }
    } else if (rawMessage !== undefined && rawMessage !== null) {
      msg = String(rawMessage);
    }

    const id = `toast_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
    const newToast: ToastItem = { id, type, message: msg };
    setToasts((prev) => [...prev, newToast]);

    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  };

  const removeToast = (id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  };

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      {/* Toast Render Container */}
      <div
        aria-live="polite"
        className="fixed bottom-5 right-5 z-50 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none"
      >
        {toasts.map((toast) => {
          let bg = "bg-slate-900 text-white border-slate-700";
          let Icon = Info;
          let label = "Info";

          if (toast.type === "success") {
            bg = "bg-emerald-900 text-white border-emerald-700";
            Icon = CheckCircle;
            label = "Success";
          } else if (toast.type === "warning") {
            bg = "bg-amber-900 text-amber-100 border-amber-700";
            Icon = AlertTriangle;
            label = "Warning";
          } else if (toast.type === "error") {
            bg = "bg-rose-900 text-rose-100 border-rose-700";
            Icon = AlertCircle;
            label = "Error";
          }

          return (
            <div
              key={toast.id}
              role="status"
              className={`pointer-events-auto p-3.5 rounded-xl border shadow-xl flex items-center justify-between gap-3 animate-in slide-in-from-bottom-2 ${bg}`}
            >
              <div className="flex items-center gap-2.5">
                <Icon className="w-5 h-5 shrink-0" aria-hidden="true" />
                <div className="text-xs font-semibold">
                  <span className="sr-only">{label}: </span>
                  {typeof toast.message === "string" ? toast.message : JSON.stringify(toast.message)}
                </div>
              </div>
              <button
                onClick={() => removeToast(toast.id)}
                aria-label="Dismiss notification"
                className="p-1 rounded text-white/60 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
};

export const useToast = (): ToastContextType => {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return context;
};
