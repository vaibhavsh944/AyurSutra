import React from "react";
import { Loader2 } from "lucide-react";

interface LoadingViewProps {
  message?: string;
  className?: string;
}

export const LoadingView: React.FC<LoadingViewProps> = ({
  message = "Loading information, please wait...",
  className = "p-12",
}) => {
  return (
    <div
      role="status"
      className={`flex flex-col items-center justify-center text-center space-y-3 ${className}`}
    >
      <Loader2
        className="w-8 h-8 animate-spin text-[var(--color-action)]"
        aria-hidden="true"
      />
      <p className="text-sm font-medium text-[var(--color-muted)]">
        {message}
      </p>
    </div>
  );
};
