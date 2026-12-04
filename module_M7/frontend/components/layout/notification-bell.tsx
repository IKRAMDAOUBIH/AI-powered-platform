"use client";

import { useCallback, useRef, useState } from "react";
import { Bell, CircleAlert, CircleCheck, Info, TriangleAlert } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { useDismiss } from "@/lib/hooks/use-dismiss";
import { cn, formatTime } from "@/lib/utils";

const ICONS = { success: CircleCheck, error: CircleAlert, info: Info, warning: TriangleAlert } as const;
const COLORS = { success: "text-ok", error: "text-danger", info: "text-royal-600", warning: "text-warn" } as const;

/** Journal des notifications de la session en cours (événements de l’interface). */
export function NotificationBell() {
  const { history, clearHistory } = useToast();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="relative inline-flex size-10 items-center justify-center rounded-control text-marine-700 hover:bg-slate-soft"
        aria-label={`Notifications${history.length ? ` (${history.length})` : ""}`}
        aria-expanded={open}
        aria-haspopup="true"
      >
        <Bell className="size-5" aria-hidden />
        {history.length > 0 ? (
          <span className="absolute top-2 right-2 size-2 rounded-full bg-royal-600 ring-2 ring-white" aria-hidden />
        ) : null}
      </button>

      {open ? (
        <div className="absolute right-0 z-30 mt-2 w-[min(22rem,calc(100vw-1.5rem))] animate-pop-in rounded-panel border border-line bg-white shadow-xl shadow-marine-900/10">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold text-ink">Notifications</h2>
            {history.length > 0 ? (
              <button type="button" onClick={clearHistory} className="text-[13px] font-medium text-royal-700 hover:underline">
                Tout effacer
              </button>
            ) : null}
          </div>
          {history.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-muted">
              Aucune notification pour cette session. Les confirmations et erreurs apparaîtront ici.
            </p>
          ) : (
            <ul className="max-h-80 divide-y divide-line overflow-y-auto">
              {history.map((item) => {
                const Icon = ICONS[item.tone];
                return (
                  <li key={item.id} className="flex gap-3 px-4 py-3">
                    <Icon className={cn("mt-0.5 size-[18px] shrink-0", COLORS[item.tone])} aria-hidden />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-ink">{item.title}</p>
                      {item.description ? <p className="mt-0.5 text-[13px] text-muted">{item.description}</p> : null}
                    </div>
                    <time className="shrink-0 text-xs text-muted tabular-nums" dateTime={new Date(item.at).toISOString()}>
                      {formatTime(item.at)}
                    </time>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  );
}
