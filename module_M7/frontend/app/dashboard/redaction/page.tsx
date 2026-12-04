import type { Metadata } from "next";
import { PenLine } from "lucide-react";
import { ModulePage } from "@/components/dashboard/module-page";

export const metadata: Metadata = { title: "Rédaction" };

export default function Page() {
  return (
    <ModulePage
      module={{
        title: "Rédaction",
        description: "Préparation des pièces rédactionnelles de la réponse à un appel d’offres.",
        icon: PenLine,
        objective:
          "Accompagner la préparation des documents rédactionnels de la réponse, à partir des exigences identifiées dans l’analyse du dossier de consultation.",
        inputs: ["Les exigences et critères issus de l’analyse du DCE.", "La liste des documents obligatoires du dossier.", "Le profil de votre entreprise."],
        backendNeeds: ["Aucun endpoint de rédaction ou de génération de documents n’est exposé."],
      }}
    />
  );
}
