import type { Metadata } from "next";
import { TrendingUp } from "lucide-react";
import { ModulePage } from "@/components/dashboard/module-page";

export const metadata: Metadata = { title: "Prédiction" };

export default function Page() {
  return (
    <ModulePage
      module={{
        title: "Prédiction",
        description: "Aide à la décision sur les opportunités de marchés.",
        icon: TrendingUp,
        objective:
          "Fournir des indicateurs d’aide à la décision pour prioriser les appels d’offres à traiter, à partir de leur pertinence et de l’historique disponible.",
        inputs: ["Les scores de pertinence produits par le module A.", "Les caractéristiques des appels d’offres (type, budget, région).", "L’historique des réponses de l’entreprise, lorsqu’il existera."],
        backendNeeds: ["Aucun endpoint de prédiction ni d’historique n’est exposé."],
      }}
    />
  );
}
