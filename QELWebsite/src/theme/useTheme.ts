/* This module intentionally exports a shared hook rather than a render component. */
/* eslint react-refresh/only-export-components: off */
import { useContext } from "react";
import { ThemeContext } from "./ThemeContext";

export function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("useTheme must be used within ThemeProvider");
  return context;
}
