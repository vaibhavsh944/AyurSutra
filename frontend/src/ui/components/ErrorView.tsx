import React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";

interface ErrorViewProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export const ErrorView: React.FC<ErrorViewProps> = ({
  title = "Unable to load information",
  message = "A temporary network issue occurred. Please try again.",
  onRetry,
  retryLabel = "Try again",
  className = "p-8",
}) => {
  return (
    <div
      role="alert"
      className={`rounded-2xl border border-[var(--color-danger)]/40 bg-[var(--color-card)] p-6 text-center space-y-3 max-w-lg mx-auto ${className}`}
    >
      <div className="w-10 h-10 mx-auto rounded-full bg-[var(--color-danger)]/15 text-[var(--color-danger)] flex items-center justify-center">
        <AlertCircle className="w-5 h-5" aria-hidden="true" />
      </div>
      <div className="space-y-1">
        <h4 className="text-sm font-bold text-[var(--color-text)]">{title}</h4>
        <p className="text-xs text-[var(--color-muted)] leading-relaxed">{message}</p>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl text-xs font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{retryLabel}</span>
        </button>
      )}
    </div>
  );
};
