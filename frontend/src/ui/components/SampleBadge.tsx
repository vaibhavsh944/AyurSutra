import React from "react";

interface SampleBadgeProps {
  className?: string;
}

export const SampleBadge: React.FC<SampleBadgeProps> = ({ className = "" }) => {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold tracking-wide bg-[var(--color-raised)] text-[var(--color-muted)] border border-[var(--color-border)] select-none uppercase ${className}`}
      title="Sample Demonstration Record (Invented Data)"
    >
      Sample
    </span>
  );
};
