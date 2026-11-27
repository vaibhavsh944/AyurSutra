import React from "react";
import { AlertCircle } from "lucide-react";

interface RequiredFieldMessageProps {
  message?: string;
  field?: string;
}

/**
 * Shared Required-Field Message (PRD Section 6.8: P0-UI-2 & P0-UI-5)
 * Displays red error styling with AlertCircle symbol so colour is never the only signal.
 */
export const RequiredFieldMessage: React.FC<RequiredFieldMessageProps> = ({
  message = "This field is mandatory",
  field,
}) => {
  return (
    <div
      role="alert"
      className="flex items-center gap-1.5 mt-1 text-xs font-semibold text-rose-600 bg-rose-50 px-2 py-1 rounded border border-rose-200"
    >
      <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" aria-hidden="true" />
      <span>
        {field ? `${field}: ` : ""}
        {message}
      </span>
    </div>
  );
};
