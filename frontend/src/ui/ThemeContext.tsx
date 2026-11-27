import React, { createContext, useContext, useState, useEffect } from "react";

export type AppTheme = "dark" | "light" | "therapist";

interface ThemeContextType {
  theme: AppTheme;
  setTheme: (theme: AppTheme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextType>({
  theme: "dark",
  setTheme: () => {},
  toggleTheme: () => {},
});

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<AppTheme>(() => {
    const saved = localStorage.getItem("ayursutra_theme");
    return saved === "light" ? "light" : "dark"; // Default is Dark (PRD Section 5.1 & Section 14)
  });

  useEffect(() => {
    localStorage.setItem("ayursutra_theme", theme);
    const root = document.documentElement;
    root.classList.remove("theme-dark", "theme-light", "theme-therapist", "dark", "light");

    if (theme === "light") {
      root.classList.add("theme-light");
    } else if (theme === "therapist") {
      root.classList.add("theme-therapist", "dark");
    } else {
      root.classList.add("theme-dark", "dark");
    }
  }, [theme]);

  const setTheme = (t: AppTheme) => {
    setThemeState(t);
  };

  const toggleTheme = () => {
    setThemeState((prev) => (prev === "dark" ? "light" : "dark"));
  };

  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => useContext(ThemeContext);
