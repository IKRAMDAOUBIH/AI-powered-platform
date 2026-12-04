"use client";

import Link from "next/link";
import { useState } from "react";
import { Menu, X } from "lucide-react";
import { Logo } from "@/components/layout/logo";
import { useAuth } from "@/components/providers/auth-provider";
import { useMessages } from "@/components/providers/i18n-provider";
import { LinkButton } from "@/components/ui/button";

export function Navbar() {
  const m = useMessages();
  const { status } = useAuth();
  const [open, setOpen] = useState(false);
  const authenticated = status === "authenticated";

  const links = [
    { href: "#fonctionnalites", label: m.nav.features },
    { href: "#intelligence-artificielle", label: m.nav.ai },
    { href: "#avantages", label: m.nav.benefits },
  ];

  const actions = authenticated ? (
    <LinkButton href="/dashboard">{m.nav.dashboard}</LinkButton>
  ) : (
    <>
      <LinkButton href="/login" variant="ghost">
        {m.nav.login}
      </LinkButton>
      <LinkButton href="/register">{m.nav.register}</LinkButton>
    </>
  );

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-6 px-5 sm:px-8">
        <Logo />
        <nav aria-label="Navigation du site" className="hidden items-center gap-8 md:flex">
          {links.map((link) => (
            <a key={link.href} href={link.href} className="text-sm font-medium text-marine-700 hover:text-royal-700">
              {link.label}
            </a>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">{actions}</div>
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          className="inline-flex size-10 items-center justify-center rounded-control text-marine-700 hover:bg-slate-soft md:hidden"
          aria-expanded={open}
          aria-controls="menu-mobile"
          aria-label={open ? m.nav.closeMenu : m.nav.openMenu}
        >
          {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
        </button>
      </div>

      {open ? (
        <div id="menu-mobile" className="animate-fade-in border-t border-line bg-white px-5 pt-3 pb-5 md:hidden">
          <nav aria-label="Navigation du site (mobile)" className="flex flex-col">
            {links.map((link) => (
              <a
                key={link.href}
                href={link.href}
                onClick={() => setOpen(false)}
                className="rounded-md px-2 py-3 text-[15px] font-medium text-marine-800 hover:bg-slate-soft"
              >
                {link.label}
              </a>
            ))}
          </nav>
          <div className="mt-3 flex flex-col gap-2 border-t border-line pt-4 [&>a]:w-full">{actions}</div>
        </div>
      ) : null}
    </header>
  );
}

export function SkipLink() {
  return (
    <Link
      href="#contenu"
      className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:font-semibold focus:shadow-lg"
    >
      Aller au contenu
    </Link>
  );
}
