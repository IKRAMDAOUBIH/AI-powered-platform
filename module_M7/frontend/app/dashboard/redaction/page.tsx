import { Suspense } from "react";
import type { Metadata } from "next";
import { RedactionView } from "@/components/dashboard/redaction-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Rédaction" };

export default function RedactionPage() {
  // useSearchParams (?tender=ID&proposal=ID) exige une frontière Suspense avec Cache Components.
  return (
    <Suspense fallback={<Skeleton className="h-48" />}>
      <RedactionView />
    </Suspense>
  );
}
