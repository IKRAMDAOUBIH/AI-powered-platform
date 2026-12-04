import type { Metadata, Viewport } from "next";
import "@fontsource-variable/public-sans";
import "@fontsource-variable/newsreader";
import "./globals.css";
import { Providers } from "@/components/providers/providers";
import { DEFAULT_LOCALE, LOCALES } from "@/lib/i18n";

export const metadata: Metadata = {
  title: {
    default: "AI-Powered Platform — Gestion des dossiers d’appels d’offres",
    template: "%s — AI-Powered Platform",
  },
  description:
    "Plateforme centralisée de gestion et de suivi des dossiers d’appels d’offres (DCE) pour les entreprises.",
};

export const viewport: Viewport = {
  themeColor: "#0b1f3a",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang={DEFAULT_LOCALE} dir={LOCALES[DEFAULT_LOCALE].dir} className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
