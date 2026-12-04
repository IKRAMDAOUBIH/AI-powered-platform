import { fr, type Messages } from "./messages/fr";

export type Locale = "fr" | "ar" | "en";

export const DEFAULT_LOCALE: Locale = "fr";

/** Seul le français est livré ; `ar` (RTL) et `en` sont prévus par l’architecture. */
export const LOCALES: Record<Locale, { label: string; dir: "ltr" | "rtl"; available: boolean }> = {
  fr: { label: "Français", dir: "ltr", available: true },
  ar: { label: "العربية", dir: "rtl", available: false },
  en: { label: "English", dir: "ltr", available: false },
};

const dictionaries: Partial<Record<Locale, Messages>> = { fr };

export function getMessages(locale: Locale = DEFAULT_LOCALE): Messages {
  return dictionaries[locale] ?? fr;
}

export type { Messages };
