import type { Metadata } from "next";
import { Calculator } from "lucide-react";
import { ModulePage } from "@/components/dashboard/module-page";

export const metadata: Metadata = { title: "Chiffrage" };

export default function Page() {
  return (
    <ModulePage
      module={{
        title: "Chiffrage",
        description: "Estimation du coût d’une réponse à un appel d’offres.",
        icon: Calculator,
        objective:
          "Aider à estimer le coût d’une réponse en s’appuyant sur le bordereau des prix et les prescriptions techniques du dossier.",
        inputs: ["Le bordereau des prix et le détail estimatif du DCE.", "Les prescriptions techniques du CPS.", "Les budgets estimés des appels d’offres suivis."],
        backendNeeds: ["Aucun endpoint de chiffrage ni de gestion des prix n’est exposé."],
      }}
    />
  );
}
