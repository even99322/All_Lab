import { createContext } from "react";
import type {
  Locale,
  PluralKey,
  TranslationKey,
  TranslationParams,
} from "./resources";

export type I18nContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: TranslationKey, params?: TranslationParams) => string;
  tPlural: (
    key: PluralKey,
    count: number,
    params?: TranslationParams,
  ) => string;
  formatNumber: (value: number, options?: Intl.NumberFormatOptions) => string;
  formatDate: (
    value: Date | number,
    options?: Intl.DateTimeFormatOptions,
  ) => string;
};

export const I18nContext = createContext<I18nContextValue | null>(null);
