import type { Metadata } from "next";
import { ShieldCheck } from "lucide-react";
import { ModulePage } from "@/components/dashboard/module-page";

export const metadata: Metadata = { title: "Conformité" };

export default function Page() {
  return (
    <ModulePage
      module={{
        title: "Conformité",
        description: "Vérification de la conformité d’un dossier de réponse.",
        icon: ShieldCheck,
        objective:
          "Vérifier que le dossier de réponse couvre les exigences, les critères d’éligibilité et les pièces obligatoires identifiés dans le DCE.",
        inputs: ["Les critères d’éligibilité et exigences issus de l’analyse.", "Les documents obligatoires à fournir.", "Les pièces constituées pour la réponse."],
        backendNeeds: ["Aucun endpoint de contrôle de conformité n’est exposé."],
      }}
    />
  );
}
