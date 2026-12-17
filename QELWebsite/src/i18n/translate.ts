import { DEFAULT_LOCALE } from "./config";
import {
  pluralResources,
  resources,
  type Locale,
  type PluralCategory,
  type PluralKey,
  type TranslationKey,
  type TranslationParams,
} from "./resources";

type TranslationResolution = {
  value: string;
  locale: Locale;
  usedFallback: boolean;
  missing: boolean;
};

type MessageTable = Partial<
  Record<Locale, Record<string, Record<string, string>>>
>;

function lookup(
  key: string,
  locale: Locale,
  table: MessageTable = resources as unknown as MessageTable,
): string | undefined {
  const separator = key.indexOf(".");
  if (separator < 1) return undefined;
  const namespace = key.slice(0, separator);
  const messageKey = key.slice(separator + 1);
  const messages = table[locale];
  return messages?.[namespace]?.[messageKey];
}

function interpolate(message: string, params: TranslationParams = {}): string {
  return message.replace(
    /\{([a-zA-Z0-9_]+)\}/g,
    (placeholder, name: string) => {
      const value = params[name];
      return value === undefined ? placeholder : String(value);
    },
  );
}

export function resolveTranslation(
  key: string,
  locale: Locale = DEFAULT_LOCALE,
  table?: MessageTable,
): TranslationResolution {
  const localized = lookup(key, locale, table);
  if (localized !== undefined) {
    return { value: localized, locale, usedFallback: false, missing: false };
  }
  const english = lookup(key, "en", table);
  if (english !== undefined) {
    return {
      value: english,
      locale: "en",
      usedFallback: locale !== "en",
      missing: false,
    };
  }
  return { value: key, locale, usedFallback: false, missing: true };
}

export function translate(
  key: TranslationKey,
  locale: Locale = DEFAULT_LOCALE,
  params: TranslationParams = {},
): string {
  return interpolate(resolveTranslation(key, locale).value, params);
}

export function translatePlural(
  key: PluralKey,
  count: number,
  locale: Locale = DEFAULT_LOCALE,
  params: TranslationParams = {},
): string {
  const category = new Intl.PluralRules(locale).select(count) as PluralCategory;
  const current = pluralResources[locale][key] as Partial<
    Record<PluralCategory, string>
  >;
  const fallback = pluralResources.en[key] as Partial<
    Record<PluralCategory, string>
  >;
  const message =
    current[category] ?? current.other ?? fallback[category] ?? fallback.other;
  return interpolate(message ?? "{count}", { ...params, count });
}

export function formatNumber(
  value: number,
  locale: Locale = DEFAULT_LOCALE,
  options?: Intl.NumberFormatOptions,
): string {
  return new Intl.NumberFormat(locale, options).format(value);
}

export function formatDate(
  value: Date | number,
  locale: Locale = DEFAULT_LOCALE,
  options?: Intl.DateTimeFormatOptions,
): string {
  return new Intl.DateTimeFormat(locale, options).format(value);
}
