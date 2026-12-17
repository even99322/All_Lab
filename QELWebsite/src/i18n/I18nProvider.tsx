import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { I18nContext, type I18nContextValue } from "./I18nContext";
import { LOCALE_STORAGE_KEY, readStoredLocale } from "./config";
import type { Locale } from "./resources";
import {
  formatDate,
  formatNumber,
  translate,
  translatePlural,
} from "./translate";

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState(readStoredLocale);

  const setLocale = useCallback((nextLocale: Locale) => {
    setLocaleState(nextLocale);
    try {
      window.localStorage.setItem(LOCALE_STORAGE_KEY, nextLocale);
    } catch {
      // Keep language changes available for this session if storage is blocked.
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const t = useCallback(
    (
      key: Parameters<typeof translate>[0],
      params?: Parameters<typeof translate>[2],
    ) => translate(key, locale, params),
    [locale],
  );
  const tPlural = useCallback(
    (
      key: Parameters<typeof translatePlural>[0],
      count: number,
      params?: Parameters<typeof translatePlural>[3],
    ) => translatePlural(key, count, locale, params),
    [locale],
  );
  const localizedNumber = useCallback(
    (value: number, options?: Intl.NumberFormatOptions) =>
      formatNumber(value, locale, options),
    [locale],
  );
  const localizedDate = useCallback(
    (value: Date | number, options?: Intl.DateTimeFormatOptions) =>
      formatDate(value, locale, options),
    [locale],
  );

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      setLocale,
      t,
      tPlural,
      formatNumber: localizedNumber,
      formatDate: localizedDate,
    }),
    [locale, setLocale, t, tPlural, localizedNumber, localizedDate],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
