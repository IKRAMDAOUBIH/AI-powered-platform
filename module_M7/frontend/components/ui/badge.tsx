import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type BadgeTone = "neutral" | "info" | "ai" | "success" | "warning" | "danger" | "muted";

const TONES: Record<BadgeTone, string> = {
  neutral: "bg-slate-soft text-marine-700",
  info: "bg-royal-50 text-royal-700",
  ai: "bg-teal-50 text-teal-800",
  success: "bg-ok-soft text-ok",
  warning: "bg-warn-soft text-warn",
  danger: "bg-danger-soft text-danger",
  muted: "bg-canvas text-muted ring-1 ring-inset ring-line",
};

const DOTS: Record<BadgeTone, string> = {
  neutral: "bg-marine-400",
  info: "bg-royal-500",
  ai: "bg-teal-500",
  success: "bg-ok",
  warning: "bg-warn",
  danger: "bg-danger",
  muted: "bg-marine-300",
};

export function Badge({
  tone = "neutral",
  dot = true,
  children,
  className,
}: {
  tone?: BadgeTone;
  dot?: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {dot ? <span className={cn("size-1.5 rounded-full", DOTS[tone])} aria-hidden /> : null}
      {children}
    </span>
  );
}
