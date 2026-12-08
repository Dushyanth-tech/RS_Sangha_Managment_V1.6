import { useCallback, useLayoutEffect, useState } from "react";
import { ThemeContext } from "./themeContext";
import { applyTheme, readSavedTheme } from "./themeUtils";

function normalizeTheme(value) {
  return value === "dark" ? "dark" : "light";
}

export function ThemeProvider({ children }) {
  const [theme, setThemeState] = useState(readSavedTheme);

  useLayoutEffect(() => {
    applyTheme(theme);
    try {
      localStorage.setItem("rs_sangha_theme", theme);
    } catch {
      // Keep the current session themed when storage is unavailable.
    }
  }, [theme]);

  const setTheme = useCallback((nextTheme) => {
    setThemeState(normalizeTheme(nextTheme));
  }, []);

  return (
    <ThemeContext.Provider value={{ theme, setTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}
