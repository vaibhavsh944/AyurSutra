import React from "react";
import { Inbox } from "lucide-react";

interface EmptyViewProps {
  title?: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  icon?: React.ReactNode;
  className?: string;
}

export const EmptyView: React.FC<EmptyViewProps> = ({
  title = "No patients waiting right now",
  description = "New check-ins will appear here as soon as they arrive at the reception desk.",
  actionLabel,
  onAction,
  icon,
  className = "p-12",
}) => {
  return (
    <div
      className={`flex flex-col items-center justify-center text-center space-y-3 ${className}`}
    >
      <div className="w-12 h-12 rounded-full bg-[var(--color-raised)] flex items-center justify-center text-[var(--color-muted)] border border-[var(--color-border)]">
        {icon || <Inbox className="w-6 h-6" aria-hidden="true" />}
      </div>
      <div className="max-w-md space-y-1">
        <h4 className="text-base font-bold text-[var(--color-text)]">{title}</h4>
        <p className="text-xs text-[var(--color-muted)] leading-relaxed">{description}</p>
      </div>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-2 px-4 py-2 bg-[var(--color-action)] text-[var(--color-action-text)] rounded-xl text-xs font-bold hover:brightness-95 transition-all shadow-xs cursor-pointer"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
};
