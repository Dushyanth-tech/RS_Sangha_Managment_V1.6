const THEME_STORAGE_KEY = "rs_sangha_theme";

function normalizeTheme(value) {
  return value === "dark" ? "dark" : "light";
}

export function readSavedTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "dark" || saved === "light") return saved;
    const legacy = JSON.parse(localStorage.getItem("rs-sangha-settings") || "{}");
    return normalizeTheme(legacy.theme);
  } catch {
    return "light";
  }
}

export function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  document.documentElement.style.colorScheme = theme;
}

export function initializeTheme() {
  applyTheme(readSavedTheme());
}
