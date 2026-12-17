import { useI18n } from "../i18n/useI18n";

const languageOptions = [
  {
    locale: "zh-TW",
    labelKey: "common.languageTraditionalChinese",
    shortLabel: "繁中",
  },
  {
    locale: "en",
    labelKey: "common.languageEnglish",
    shortLabel: "EN",
  },
] as const;

export function LanguageSwitcher() {
  const { locale, setLocale, t } = useI18n();

  return (
    <div
      aria-label={t("common.languageLabel")}
      className="language-switch"
      role="group"
    >
      {languageOptions.map((option) => (
        <button
          aria-label={t(option.labelKey)}
          aria-pressed={locale === option.locale}
          className="language-switch__option"
          key={option.locale}
          onClick={() => setLocale(option.locale)}
          type="button"
        >
          <span aria-hidden="true">{option.shortLabel}</span>
        </button>
      ))}
    </div>
  );
}
