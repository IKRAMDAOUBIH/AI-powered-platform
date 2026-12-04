import { cn } from "@/lib/utils";

/** Score de pertinence 0–100 (module A) : barre + valeur numérique. */
export function RelevanceBar({ score }: { score: number }) {
  const tone = score >= 70 ? "bg-teal-600" : score >= 35 ? "bg-royal-500" : "bg-marine-300";
  return (
    <div className="flex items-center gap-2.5" title={`Pertinence ${score} sur 100`}>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-soft" aria-hidden>
        <div className={cn("h-full rounded-full", tone)} style={{ width: `${Math.min(Math.max(score, 0), 100)}%` }} />
      </div>
      <span className="w-8 text-[13px] font-medium text-ink tabular-nums">{Math.round(score)}</span>
      <span className="sr-only">sur 100</span>
    </div>
  );
}
