"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  /** `drawer` : panneau latéral (détails) — `modal` : fenêtre centrée (formulaire). */
  variant?: "modal" | "drawer";
  children: ReactNode;
  footer?: ReactNode;
}

/**
 * Basé sur l’élément <dialog> natif : piège de focus, fermeture par Échap
 * et inertie de l’arrière-plan gérés par le navigateur.
 */
export function Dialog({ open, onClose, title, description, variant = "modal", children, footer }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  const isDrawer = variant === "drawer";

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
      aria-label={title}
      className={cn(
        "max-h-none max-w-none bg-white p-0 backdrop:bg-marine-950/45 backdrop:backdrop-blur-[1px]",
        isDrawer
          ? "m-0 ml-auto h-dvh w-full sm:w-[28rem] open:animate-drawer-in"
          : "m-auto w-[calc(100%-1.5rem)] max-w-lg rounded-panel shadow-2xl open:animate-pop-in",
      )}
    >
      {open ? (
        <div className={cn("flex flex-col", isDrawer ? "h-dvh" : "max-h-[calc(100dvh-3rem)]")}>
          <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-ink">{title}</h2>
              {description ? <p className="mt-0.5 text-sm text-muted">{description}</p> : null}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="-m-1.5 rounded-md p-1.5 text-muted hover:bg-slate-soft hover:text-ink"
              aria-label="Fermer"
            >
              <X className="size-5" aria-hidden />
            </button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">{children}</div>
          {footer ? (
            <div className="flex flex-wrap justify-end gap-2 border-t border-line bg-canvas/60 px-5 py-3.5">
              {footer}
            </div>
          ) : null}
        </div>
      ) : null}
    </dialog>
  );
}
