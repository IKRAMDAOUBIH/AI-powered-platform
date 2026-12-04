import Link from "next/link";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8 shrink-0", className)} aria-hidden>
      <rect width="32" height="32" rx="8" className="fill-royal-600" />
      <path d="M10 7.5h8.2L23 12.3V24a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 9 24V9a1.5 1.5 0 0 1 1-1.5Z" fill="#fff" />
      <path d="M18.2 7.5v3.3a1.5 1.5 0 0 0 1.5 1.5H23" fill="#b9ccfb" />
      <rect x="12" y="15.5" width="8" height="1.6" rx=".8" className="fill-royal-600" />
      <rect x="12" y="19" width="5.5" height="1.6" rx=".8" className="fill-royal-200" />
    </svg>
  );
}

export function Logo({
  href = "/",
  inverted = false,
  compact = false,
  className,
}: {
  href?: string;
  inverted?: boolean;
  compact?: boolean;
  className?: string;
}) {
  return (
    <Link
      href={href}
      className={cn("inline-flex items-center gap-2.5 rounded-md", className)}
      aria-label="AI-Powered Platform — accueil"
    >
      <LogoMark />
      {compact ? null : (
        <span
          className={cn(
            "text-[15px] leading-none font-semibold tracking-tight",
            inverted ? "text-white" : "text-marine-900",
          )}
        >
          AI-Powered Platform
        </span>
      )}
    </Link>
  );
}
