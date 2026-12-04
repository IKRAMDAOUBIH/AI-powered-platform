import { LoaderCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <span role="status" className="inline-flex items-center">
      <LoaderCircle className={cn("size-4 animate-spin", className)} aria-hidden />
      <span className="sr-only">{label ?? "Chargement…"}</span>
    </span>
  );
}
