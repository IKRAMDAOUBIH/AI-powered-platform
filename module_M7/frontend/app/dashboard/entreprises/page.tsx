import type { Metadata } from "next";
import { CompaniesView } from "@/components/dashboard/companies-view";

export const metadata: Metadata = { title: "Entreprises" };

export default function CompaniesPage() {
  return <CompaniesView />;
}
