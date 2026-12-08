import { Suspense } from "react";
import type { Metadata } from "next";
import { ConformiteView } from "@/components/dashboard/conformite-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Conformité" };

export default function ConformitePage() {
  return (
    <Suspense fallback={<Skeleton className="h-48" />}>
      <ConformiteView />
    </Suspense>
  );
}
