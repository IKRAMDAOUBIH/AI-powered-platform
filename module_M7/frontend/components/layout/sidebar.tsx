"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { useMessages } from "@/components/providers/i18n-provider";
import { cn } from "@/lib/utils";
import { Logo, LogoMark } from "./logo";
import { getNavItems, isActive, type NavItem } from "./nav-items";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function NavLink({ item, active, collapsed, onNavigate }: { item: NavItem; active: boolean; collapsed: boolean; onNavigate: () => void }) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={collapsed ? item.label : undefined}
      className={cn(
        "group relative flex h-10 items-center gap-3 rounded-control px-3 text-sm font-medium transition-colors",
        collapsed && "lg:justify-center lg:px-0",
        active
          ? "bg-marine-700 text-white"
          : "text-marine-200 hover:bg-marine-800 hover:text-white",
      )}
    >
      {active ? (
        <span className="absolute top-2 bottom-2 left-0 w-0.5 rounded-full bg-royal-200" aria-hidden />
      ) : null}
      <Icon className="size-[18px] shrink-0" aria-hidden />
      <span className={cn(collapsed && "lg:sr-only")}>{item.label}</span>
    </Link>
  );
}

export function Sidebar({ collapsed, onToggleCollapsed, mobileOpen, onCloseMobile }: SidebarProps) {
  const pathname = usePathname();
  const messages = useMessages();
  const { main, modules, secondary } = getNavItems(messages);

  return (
    <>
      {mobileOpen ? (
        <button
          type="button"
          aria-label={messages.nav.closeMenu}
          onClick={onCloseMobile}
          className="fixed inset-0 z-40 animate-fade-in bg-marine-950/50 lg:hidden"
        />
      ) : null}

      <aside
        id="sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-72 flex-col bg-marine-900 transition-[transform,width,visibility] duration-200",
          "lg:sticky lg:top-0 lg:z-20 lg:h-dvh lg:translate-x-0 lg:shrink-0",
          collapsed ? "lg:w-[4.5rem]" : "lg:w-64",
          mobileOpen ? "translate-x-0 visible" : "max-lg:invisible max-lg:-translate-x-full",
        )}
      >
        <div className={cn("flex h-16 items-center justify-between border-b border-white/10 px-4", collapsed && "lg:justify-center lg:px-0")}>
          <div className={cn(collapsed && "lg:hidden")}>
            <Logo href="/dashboard" inverted />
          </div>
          {collapsed ? <LogoMark className="max-lg:hidden" /> : null}
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1.5 text-marine-200 hover:bg-marine-800 hover:text-white lg:hidden"
            aria-label={messages.nav.closeMenu}
          >
            <X className="size-5" aria-hidden />
          </button>
        </div>

        <nav aria-label="Navigation principale" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {main.map((item) => (
            <NavLink key={item.href} item={item} active={isActive(pathname, item)} collapsed={collapsed} onNavigate={onCloseMobile} />
          ))}
          <p
            className={cn(
              "px-3 pt-5 pb-1.5 text-xs font-semibold text-marine-400",
              collapsed && "lg:mx-3 lg:mt-3 lg:border-t lg:border-white/10 lg:px-0 lg:pt-3 lg:pb-0 lg:text-[0px]",
            )}
          >
            {messages.sidebar.modulesHeading}
          </p>
          {modules.map((item) => (
            <NavLink key={item.href} item={item} active={isActive(pathname, item)} collapsed={collapsed} onNavigate={onCloseMobile} />
          ))}
        </nav>

        <div className="space-y-1 border-t border-white/10 px-3 py-3">
          {secondary.map((item) => (
            <NavLink key={item.href} item={item} active={isActive(pathname, item)} collapsed={collapsed} onNavigate={onCloseMobile} />
          ))}
          <button
            type="button"
            onClick={onToggleCollapsed}
            className={cn(
              "hidden h-10 w-full items-center gap-3 rounded-control px-3 text-sm font-medium text-marine-300 hover:bg-marine-800 hover:text-white lg:flex",
              collapsed && "justify-center px-0",
            )}
            aria-label={collapsed ? messages.sidebar.expand : messages.sidebar.collapse}
            aria-expanded={!collapsed}
            aria-controls="sidebar"
          >
            {collapsed ? <PanelLeftOpen className="size-[18px]" aria-hidden /> : <PanelLeftClose className="size-[18px]" aria-hidden />}
            <span className={cn(collapsed && "sr-only")}>{messages.sidebar.collapse}</span>
          </button>
        </div>
      </aside>
    </>
  );
}
