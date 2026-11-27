// Theme: dark by default, light via data-theme="light" on <html> (what wire.css expects).
// The choice is remembered in localStorage; storage access may throw (private mode, blocked site data).
import { useCallback, useState } from "react";

export type Theme = "dark" | "light";
const THEME_KEY = "iav.theme";

function storedTheme(): Theme | null {
  try {
    const t = window.localStorage.getItem(THEME_KEY);
    return t === "light" || t === "dark" ? t : null;
  } catch {
    return null;
  }
}

export function applyInitialTheme(): void {
  document.documentElement.setAttribute("data-theme", storedTheme() ?? "dark");
}

function currentTheme(): Theme {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  const toggle = useCallback(() => {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch {
      /* storage blocked: the theme still applies for this page */
    }
    setTheme(next);
  }, []);
  return [theme, toggle];
}
