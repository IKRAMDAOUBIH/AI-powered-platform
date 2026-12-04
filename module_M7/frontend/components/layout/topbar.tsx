"use client";

import { usePathname } from "next/navigation";
import { Menu } from "lucide-react";
import { useMessages } from "@/components/providers/i18n-provider";
import { NotificationBell } from "./notification-bell";
import { UserMenu } from "./user-menu";
import { getNavItems, isActive } from "./nav-items";

export function Topbar({ onOpenMenu }: { onOpenMenu: () => void }) {
  const pathname = usePathname();
  const messages = useMessages();
  const { main, modules, secondary } = getNavItems(messages);
  const current = [...main, ...modules, ...secondary].find((item) => isActive(pathname, item));

  return (
    <div className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-line bg-white/95 px-4 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onOpenMenu}
        className="inline-flex size-10 items-center justify-center rounded-control text-marine-700 hover:bg-slate-soft lg:hidden"
        aria-label={messages.nav.openMenu}
        aria-controls="sidebar"
      >
        <Menu className="size-5" aria-hidden />
      </button>
      <p className="min-w-0 flex-1 truncate text-sm font-semibold text-marine-900">{current?.label ?? "Espace entreprise"}</p>
      <div className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden />
      <NotificationBell />
      <UserMenu />
    </div>
  );
}
