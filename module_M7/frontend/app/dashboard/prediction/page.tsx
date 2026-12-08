import { Suspense } from "react";
import type { Metadata } from "next";
import { PredictionView } from "@/components/dashboard/prediction-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Prédiction" };

export default function PredictionPage() {
  return (
    <Suspense fallback={<Skeleton className="h-48" />}>
      <PredictionView />
    </Suspense>
  );
}
