import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { ThemeContext } from "./ThemeContext";
import type { ThemeContextValue } from "./ThemeContext";
import { readStoredMode, resolveAppearance, THEME_STORAGE_KEY } from "./theme";

const mediaQuery = "(prefers-color-scheme: dark)";

function getSystemDarkSnapshot(): boolean {
  try {
    return (
      typeof window.matchMedia === "function" &&
      window.matchMedia(mediaQuery).matches
    );
  } catch {
    return false;
  }
}

function subscribeToSystemAppearance(onChange: () => void): () => void {
  if (typeof window.matchMedia !== "function") return () => undefined;
  const query = window.matchMedia(mediaQuery);
  if (query.addEventListener) {
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }
  query.addListener(onChange);
  return () => query.removeListener(onChange);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState(readStoredMode);
  const systemDark = useSyncExternalStore(
    subscribeToSystemAppearance,
    getSystemDarkSnapshot,
    getSystemDarkSnapshot,
  );
  const resolvedAppearance = resolveAppearance(mode, systemDark);

  const setMode = useCallback((nextMode: ThemeContextValue["mode"]) => {
    setModeState(nextMode);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, nextMode);
    } catch {
      // Keep the current session usable when storage is unavailable.
    }
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = resolvedAppearance;
    document.documentElement.style.colorScheme = resolvedAppearance;
  }, [resolvedAppearance]);

  const value = useMemo(
    () => ({ mode, resolvedAppearance, setMode }),
    [mode, resolvedAppearance, setMode],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}
