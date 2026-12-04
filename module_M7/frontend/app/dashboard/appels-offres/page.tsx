import type { Metadata } from "next";
import { TendersView } from "@/components/dashboard/tenders-view";

export const metadata: Metadata = { title: "Appels d’offres" };

export default function TendersPage() {
  return <TendersView />;
}
