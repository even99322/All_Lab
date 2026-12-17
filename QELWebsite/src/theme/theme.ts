export type ThemeMode = "light" | "dark" | "system";
export type ResolvedAppearance = "light" | "dark";
export const THEME_STORAGE_KEY = "qel-theme-mode";
/** First visit (nothing saved) opens in dark mode; English is the default locale. */
export const DEFAULT_THEME_MODE: ThemeMode = "dark";

export function isThemeMode(value: string | null): value is ThemeMode {
  return value === "light" || value === "dark" || value === "system";
}

export function readStoredMode(): ThemeMode {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isThemeMode(stored) ? stored : DEFAULT_THEME_MODE;
  } catch {
    return DEFAULT_THEME_MODE;
  }
}

export function resolveAppearance(
  mode: ThemeMode,
  systemDark: boolean,
): ResolvedAppearance {
  return mode === "system" ? (systemDark ? "dark" : "light") : mode;
}
