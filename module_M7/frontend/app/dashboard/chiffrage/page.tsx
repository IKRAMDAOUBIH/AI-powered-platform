import { Suspense } from "react";
import type { Metadata } from "next";
import { ChiffrageView } from "@/components/dashboard/chiffrage-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Chiffrage" };

export default function ChiffragePage() {
  return (
    <Suspense fallback={<Skeleton className="h-48" />}>
      <ChiffrageView />
    </Suspense>
  );
}
