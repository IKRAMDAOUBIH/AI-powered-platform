import { Suspense } from "react";
import type { Metadata } from "next";
import { AnalysesView } from "@/components/dashboard/analyses-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Analyse DCE" };

export default function AnalysesPage() {
  // useSearchParams (?tender=ID) exige une frontière Suspense avec Cache Components.
  return (
    <Suspense fallback={<Skeleton className="h-48" />}>
      <AnalysesView />
    </Suspense>
  );
}
