import en from "./locales/en";
import zhTW from "./locales/zh-TW";

type MatchingNamespaces<Reference> = {
  [Namespace in keyof Reference]: Record<keyof Reference[Namespace], string>;
};

export const resources = {
  "zh-TW": zhTW satisfies MatchingNamespaces<typeof en>,
  en,
} as const;

export const pluralResources = {
  en: {
    resultCount: {
      one: "{count} result",
      other: "{count} results",
    },
  },
  "zh-TW": {
    resultCount: {
      other: "{count} 個結果",
    },
  },
} as const;

export type Locale = keyof typeof resources;
export type ResourceNamespace = keyof typeof en;
export type TranslationKey = {
  [
    Namespace in ResourceNamespace
  ]: `${Namespace & string}.${keyof (typeof en)[Namespace] & string}`;
}[ResourceNamespace];
export type PluralKey = keyof (typeof pluralResources)["en"];
export type PluralCategory = "zero" | "one" | "two" | "few" | "many" | "other";
export type TranslationParams = Readonly<
  Record<string, string | number | boolean>
>;
