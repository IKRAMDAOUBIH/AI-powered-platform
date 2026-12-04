"use client";

import type { ReactNode } from "react";
import { I18nProvider } from "./i18n-provider";
import { ToastProvider } from "./toast-provider";
import { AuthProvider } from "./auth-provider";

export function Providers({ children }: { children: ReactNode }) {
  return (
    <I18nProvider>
      <ToastProvider>
        <AuthProvider>{children}</AuthProvider>
      </ToastProvider>
    </I18nProvider>
  );
}
