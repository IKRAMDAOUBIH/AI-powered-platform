"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { ChevronDown, LogOut, UserRound } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { useMessages } from "@/components/providers/i18n-provider";
import { useDismiss } from "@/lib/hooks/use-dismiss";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { initials } from "@/lib/utils";

export function UserMenu() {
  const { user, logout } = useAuth();
  const { notify } = useToast();
  const messages = useMessages();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);

  if (!user) return null;

  const handleLogout = async () => {
    await logout();
    notify({ tone: "info", title: "Vous êtes déconnecté" });
    router.replace("/login");
  };

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex h-10 items-center gap-2.5 rounded-control pr-2 pl-1 hover:bg-slate-soft"
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={`Menu du compte de ${user.full_name}`}
      >
        <span className="flex size-8 items-center justify-center rounded-full bg-marine-900 text-xs font-semibold text-white">
          {initials(user.full_name)}
        </span>
        <span className="hidden max-w-36 truncate text-sm font-medium text-ink md:block">{user.full_name}</span>
        <ChevronDown className="hidden size-4 text-muted md:block" aria-hidden />
      </button>

      {open ? (
        <div className="absolute right-0 z-30 mt-2 w-64 animate-pop-in rounded-panel border border-line bg-white p-1.5 shadow-xl shadow-marine-900/10">
          <div className="border-b border-line px-3 py-2.5">
            <p className="truncate text-sm font-semibold text-ink">{user.full_name}</p>
            {user.email ? <p className="truncate text-[13px] text-muted">{user.email}</p> : null}
          </div>
          <Link
            href="/dashboard/compte"
            onClick={close}
            className="mt-1.5 flex h-9 items-center gap-2.5 rounded-md px-3 text-sm text-ink hover:bg-slate-soft"
          >
            <UserRound className="size-4 text-muted" aria-hidden />
            {messages.sidebar.account}
          </Link>
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              setConfirming(true);
            }}
            className="flex h-9 w-full items-center gap-2.5 rounded-md px-3 text-sm text-danger hover:bg-danger-soft"
          >
            <LogOut className="size-4" aria-hidden />
            {messages.common.logout}
          </button>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={handleLogout}
        title="Se déconnecter ?"
        confirmLabel="Se déconnecter"
      >
        Votre session sera fermée sur cet appareil. Vous devrez saisir à nouveau vos identifiants pour revenir.
      </ConfirmDialog>
    </div>
  );
}
