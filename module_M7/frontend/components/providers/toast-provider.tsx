"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from "lucide-react";
import { cn } from "@/lib/utils";

export type ToastTone = "success" | "error" | "info" | "warning";

export interface ToastInput {
  tone: ToastTone;
  title: string;
  description?: string;
}

export interface ToastItem extends ToastInput {
  id: number;
  at: number;
}

interface ToastContextValue {
  notify: (toast: ToastInput) => void;
  history: ToastItem[];
  clearHistory: () => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const ICONS = {
  success: CircleCheck,
  error: CircleAlert,
  info: Info,
  warning: TriangleAlert,
} as const;

const TONE_CLASS: Record<ToastTone, string> = {
  success: "text-ok",
  error: "text-danger",
  info: "text-royal-600",
  warning: "text-warn",
};

const AUTO_DISMISS_MS = 5000;
const HISTORY_LIMIT = 20;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [visible, setVisible] = useState<ToastItem[]>([]);
  const [history, setHistory] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setVisible((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback(
    (input: ToastInput) => {
      const now = Date.now();
      const item: ToastItem = { ...input, id: now + Math.random(), at: now };
      setVisible((current) => [...current.slice(-2), item]);
      setHistory((current) => [item, ...current].slice(0, HISTORY_LIMIT));
      window.setTimeout(() => dismiss(item.id), AUTO_DISMISS_MS);
    },
    [dismiss],
  );

  const clearHistory = useCallback(() => setHistory([]), []);

  const value = useMemo(
    () => ({ notify, history, clearHistory }),
    [notify, history, clearHistory],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed inset-x-3 bottom-3 z-[60] flex flex-col items-stretch gap-2 sm:inset-x-auto sm:right-4 sm:bottom-4 sm:w-96"
      >
        {visible.map((toast) => {
          const Icon = ICONS[toast.tone];
          return (
            <div
              key={toast.id}
              role={toast.tone === "error" ? "alert" : "status"}
              className="pointer-events-auto flex animate-toast-in items-start gap-3 rounded-panel border border-line bg-white p-3.5 shadow-lg shadow-marine-900/10"
            >
              <Icon className={cn("mt-0.5 size-5 shrink-0", TONE_CLASS[toast.tone])} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-ink">{toast.title}</p>
                {toast.description ? (
                  <p className="mt-0.5 text-sm text-muted">{toast.description}</p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                className="-m-1 rounded p-1 text-muted hover:bg-canvas hover:text-ink"
                aria-label="Fermer la notification"
              >
                <X className="size-4" aria-hidden />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast doit être utilisé dans <ToastProvider>.");
  return context;
}
