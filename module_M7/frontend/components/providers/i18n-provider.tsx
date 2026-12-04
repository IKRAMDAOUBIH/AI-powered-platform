"use client";

import { createContext, useContext, type ReactNode } from "react";
import { DEFAULT_LOCALE, getMessages, type Locale, type Messages } from "@/lib/i18n";

interface I18nValue {
  locale: Locale;
  messages: Messages;
}

const I18nContext = createContext<I18nValue>({
  locale: DEFAULT_LOCALE,
  messages: getMessages(DEFAULT_LOCALE),
});

export function I18nProvider({
  locale = DEFAULT_LOCALE,
  children,
}: {
  locale?: Locale;
  children: ReactNode;
}) {
  return (
    <I18nContext.Provider value={{ locale, messages: getMessages(locale) }}>
      {children}
    </I18nContext.Provider>
  );
}

export const useI18n = () => useContext(I18nContext);
export const useMessages = () => useContext(I18nContext).messages;
