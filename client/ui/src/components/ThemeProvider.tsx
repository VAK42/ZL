"use client";
import React, { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
type Theme = "light" | "dark" | "system";
type ResolvedTheme = "light" | "dark";
interface ThemeProviderProps {
  children: React.ReactNode;
  attribute?: string;
  defaultTheme?: Theme;
  enableSystem?: boolean;
  disableTransitionOnChange?: boolean;
}
interface ThemeContextValue {
  theme: Theme;
  resolvedTheme: ResolvedTheme;
  setTheme: (theme: Theme) => void;
}
const storageKey = "theme";
const listeners = new Set<() => void>();
function notifyThemeListeners() {
  listeners.forEach((cb) => cb());
}
function subscribeTheme(cb: () => void) {
  listeners.add(cb);
  const onStorage = (e: StorageEvent) => {
    if (e.key === storageKey) cb();
  };
  const mq =
    typeof window !== "undefined" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  window.addEventListener("storage", onStorage);
  mq?.addEventListener("change", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", onStorage);
    mq?.removeEventListener("change", cb);
  };
}
function applyHtmlClass(resolved: ResolvedTheme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
}
const ThemeContext = createContext<ThemeContextValue>({
  theme: "light",
  resolvedTheme: "light",
  setTheme: () => {},
});
export function ThemeProvider({
  children,
  defaultTheme = "light",
  enableSystem = true,
}: ThemeProviderProps) {
  const theme = useSyncExternalStore<Theme>(
    subscribeTheme,
    () => {
      try {
        const stored = localStorage.getItem(storageKey);
        if (stored === "light" || stored === "dark" || stored === "system") return stored;
      } catch {
      }
      return defaultTheme;
    },
    () => defaultTheme
  );
  const systemDark = useSyncExternalStore<boolean>(
    subscribeTheme,
    () =>
      typeof window !== "undefined" &&
      enableSystem &&
      window.matchMedia("(prefers-color-scheme: dark)").matches,
    () => false
  );
  const resolvedTheme: ResolvedTheme =
    theme === "system" ? (systemDark ? "dark" : "light") : theme;
  useEffect(() => {
    applyHtmlClass(resolvedTheme);
  }, [resolvedTheme]);
  const setTheme = useCallback((next: Theme) => {
    try {
      localStorage.setItem(storageKey, next);
    } catch {
    }
    const nextResolved: ResolvedTheme =
      next === "system" && typeof window !== "undefined"
        ? window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light"
        : next === "dark"
          ? "dark"
          : "light";
    applyHtmlClass(nextResolved);
    notifyThemeListeners();
  }, []);
  const value = useMemo(
    () => ({ theme, resolvedTheme, setTheme }),
    [theme, resolvedTheme, setTheme]
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
export function useTheme() {
  return useContext(ThemeContext);
}