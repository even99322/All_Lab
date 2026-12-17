import { createContext } from "react";
import type { ResolvedAppearance, ThemeMode } from "./theme";

export type ThemeContextValue = {
  mode: ThemeMode;
  resolvedAppearance: ResolvedAppearance;
  setMode: (mode: ThemeMode) => void;
};

export const ThemeContext = createContext<ThemeContextValue | null>(null);
