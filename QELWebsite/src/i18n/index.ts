export {
  DEFAULT_LOCALE,
  LOCALE_STORAGE_KEY,
  SUPPORTED_LOCALES,
  isLocale,
} from "./config";
export { I18nProvider } from "./I18nProvider";
export { useI18n } from "./useI18n";
export { resources, pluralResources } from "./resources";
export type {
  Locale,
  PluralKey,
  TranslationKey,
  TranslationParams,
} from "./resources";
export {
  formatDate,
  formatNumber,
  resolveTranslation,
  translate,
  translatePlural,
} from "./translate";
