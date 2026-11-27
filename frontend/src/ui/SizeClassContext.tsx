import React, { createContext, useContext, useEffect, useState } from "react";

export type SizeClass = "desk" | "tablet" | "therapist";

interface SizeClassContextType {
  sizeClass: SizeClass;
  setSizeClass: (size: SizeClass) => void;
  isLargeText: boolean;
  setIsLargeText: (large: boolean) => void;
  toggleLargeText: () => void;
  getButtonClass: (variant?: "primary" | "secondary" | "danger" | "warning") => string;
}

const SizeClassContext = createContext<SizeClassContextType | undefined>(undefined);

export const SizeClassProvider: React.FC<{
  children: React.ReactNode;
  initialRole?: string;
}> = ({ children, initialRole }) => {
  // Default to 'therapist' size if role is THERAPIST, otherwise 'desk' or detected
  const [sizeClass, setSizeClass] = useState<SizeClass>(() => {
    if (initialRole === "THERAPIST") return "therapist";
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("ayursutra_size_class") as SizeClass;
      if (saved && ["desk", "tablet", "therapist"].includes(saved)) {
        return saved;
      }
      if (window.innerWidth < 768) return "tablet";
    }
    return "desk";
  });

  const [isLargeText, setIsLargeText] = useState<boolean>(() => {
    if (typeof window !== "undefined") {
      return localStorage.getItem("ayursutra_large_text") === "true";
    }
    return false;
  });

  // Auto-switch to therapist size class if role changes to THERAPIST
  useEffect(() => {
    if (initialRole === "THERAPIST") {
      setSizeClass("therapist");
    }
  }, [initialRole]);

  const handleSetSizeClass = (newSize: SizeClass) => {
    setSizeClass(newSize);
    if (typeof window !== "undefined") {
      localStorage.setItem("ayursutra_size_class", newSize);
    }
  };

  const handleSetLargeText = (large: boolean) => {
    setIsLargeText(large);
    if (typeof window !== "undefined") {
      localStorage.setItem("ayursutra_large_text", String(large));
    }
  };

  const toggleLargeText = () => handleSetLargeText(!isLargeText);

  /**
   * Helper generating button classes based on size class (PRD Section 6.8: P0-UI-1)
   * - desk: standard (~40px height)
   * - tablet: large (~50px height)
   * - therapist: extra large (min-h-[64px], min-w-[64px], high contrast, text-lg/xl)
   */
  const getButtonClass = (variant: "primary" | "secondary" | "danger" | "warning" = "primary"): string => {
    let sizeStyle = "";
    if (sizeClass === "therapist") {
      sizeStyle = "min-h-[64px] min-w-[64px] px-6 py-4 text-lg font-bold rounded-2xl shadow-md border-2";
    } else if (sizeClass === "tablet") {
      sizeStyle = "min-h-[48px] px-5 py-3 text-base font-semibold rounded-xl shadow-sm border";
    } else {
      // desk
      sizeStyle = "min-h-[38px] px-4 py-2 text-sm font-medium rounded-lg border";
    }

    let colorStyle = "";
    if (variant === "primary") {
      colorStyle =
        sizeClass === "therapist"
          ? "bg-emerald-800 hover:bg-emerald-900 text-white border-emerald-950 active:bg-emerald-950"
          : "bg-emerald-700 hover:bg-emerald-800 text-white border-emerald-800 active:bg-emerald-900";
    } else if (variant === "secondary") {
      colorStyle =
        sizeClass === "therapist"
          ? "bg-slate-800 hover:bg-slate-900 text-white border-slate-950 active:bg-black"
          : "bg-slate-100 hover:bg-slate-200 text-slate-800 border-slate-300 active:bg-slate-300";
    } else if (variant === "danger") {
      colorStyle =
        sizeClass === "therapist"
          ? "bg-rose-800 hover:bg-rose-900 text-white border-rose-950 active:bg-rose-950"
          : "bg-rose-600 hover:bg-rose-700 text-white border-rose-700 active:bg-rose-800";
    } else if (variant === "warning") {
      colorStyle =
        sizeClass === "therapist"
          ? "bg-amber-600 hover:bg-amber-700 text-slate-950 border-amber-800 active:bg-amber-800"
          : "bg-amber-500 hover:bg-amber-600 text-slate-900 border-amber-600 active:bg-amber-700";
    }

    const textScale = isLargeText ? "text-scale-large font-bold" : "";

    return `inline-flex items-center justify-center gap-2.5 transition-all select-none cursor-pointer ${sizeStyle} ${colorStyle} ${textScale}`;
  };

  return (
    <SizeClassContext.Provider
      value={{
        sizeClass,
        setSizeClass: handleSetSizeClass,
        isLargeText,
        setIsLargeText: handleSetLargeText,
        toggleLargeText,
        getButtonClass,
      }}
    >
      <div
        className={`w-full min-h-screen ${
          isLargeText ? "text-lg leading-relaxed" : "text-base"
        } ${sizeClass === "therapist" ? "bg-slate-900 text-slate-50" : "bg-slate-50 text-slate-900"}`}
        data-size-class={sizeClass}
      >
        {children}
      </div>
    </SizeClassContext.Provider>
  );
};

export const useSizeClass = (): SizeClassContextType => {
  const context = useContext(SizeClassContext);
  if (!context) {
    throw new Error("useSizeClass must be used within a SizeClassProvider");
  }
  return context;
};
