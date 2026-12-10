import React, { createContext, useContext } from "react";
import { SUPPORTED_LANGUAGES, t } from "./translations";

interface LanguageContextValue {
  lang: string;
  setLang: (lang: string) => void;
  tr: (key: string, fallback?: string) => string;
}

const LanguageContext = createContext<LanguageContextValue>({
  lang: "en",
  setLang: () => {},
  tr: (key: string, fallback?: string) => {
    const res = t(key, "en");
    return res !== key ? res : fallback || key;
  },
});

export const LanguageProvider: React.FC<{
  lang: string;
  onLanguageChange: (lang: string) => void;
  children: React.ReactNode;
}> = ({ lang, onLanguageChange, children }) => {
  const safeLang = SUPPORTED_LANGUAGES.some((l) => l.code === lang) ? lang : "en";
  if (typeof document !== "undefined") {
    document.documentElement.lang = safeLang;
  }

  const tr = (key: string, fallback?: string): string => {
    const translated = t(key, safeLang);
    if (translated !== key) return translated;
    return fallback || key;
  };

  return (
    <LanguageContext.Provider value={{ lang: safeLang, setLang: onLanguageChange, tr }}>
      {children}
    </LanguageContext.Provider>
  );
};

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}
