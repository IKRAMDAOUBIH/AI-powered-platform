import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { CircleCheck, CircleDashed, Sparkles } from "lucide-react";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/alert";
import { buttonClasses } from "@/components/ui/button";

export interface ModuleDefinition {
  title: string;
  description: string;
  icon: LucideIcon;
  /** Objectif prévu du module (intention, pas une fonctionnalité livrée). */
  objective: string;
  inputs: string[];
  backendNeeds: string[];
}

/**
 * Page commune des modules intelligents (Rédaction, Chiffrage, Conformité, Prédiction).
 * Aucune fonctionnalité n’est simulée : la page décrit l’objectif et l’état réel de l’intégration.
 */
export function ModulePage({ module }: { module: ModuleDefinition }) {
  const Icon = module.icon;
  return (
    <>
      <PageHeader
        title={module.title}
        description={module.description}
        actions={
          <Badge tone="ai">
            <Sparkles className="size-3" aria-hidden />
            Intégration en cours
          </Badge>
        }
      />

      <Alert tone="info" title="Module non encore relié au Backend">
        Cette page est prête côté interface, mais le Backend M7 n’expose aucun endpoint pour ce module. Aucun résultat
        n’est simulé.
      </Alert>

      <div className="grid gap-6 lg:grid-cols-5">
        <Panel className="lg:col-span-3" aria-labelledby="objective-title">
          <PanelHeader id="objective-title" title="Objectif du module" />
          <div className="space-y-6 p-5">
            <div className="flex gap-4">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-control bg-teal-50 text-teal-700">
                <Icon className="size-5" aria-hidden />
              </span>
              <p className="max-w-prose text-[15px] leading-relaxed text-ink">{module.objective}</p>
            </div>
            <section aria-labelledby="inputs-title">
              <h3 id="inputs-title" className="mb-2 text-sm font-semibold text-ink">
                Ce que le module utilisera
              </h3>
              <ul className="space-y-2">
                {module.inputs.map((input) => (
                  <li key={input} className="flex gap-3 text-sm text-ink">
                    <CircleDashed className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
                    {input}
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </Panel>

        <Panel className="self-start lg:col-span-2" aria-labelledby="status-title">
          <PanelHeader id="status-title" title="État de l’intégration" />
          <ul className="divide-y divide-line">
            <li className="flex items-start gap-3 px-5 py-3.5">
              <CircleCheck className="mt-0.5 size-[18px] shrink-0 text-teal-600" aria-hidden />
              <div>
                <p className="text-sm font-medium text-ink">Interface</p>
                <p className="text-[13px] text-muted">Page et navigation en place.</p>
              </div>
            </li>
            {module.backendNeeds.map((need) => (
              <li key={need} className="flex items-start gap-3 px-5 py-3.5">
                <CircleDashed className="mt-0.5 size-[18px] shrink-0 text-warn" aria-hidden />
                <div>
                  <p className="text-sm font-medium text-ink">Backend</p>
                  <p className="text-[13px] text-muted">{need}</p>
                </div>
              </li>
            ))}
          </ul>
          <div className="border-t border-line px-5 py-4">
            <Link href="/dashboard/analyses" className={buttonClasses("secondary", "md")}>
              Voir l’analyse des DCE
            </Link>
          </div>
        </Panel>
      </div>
    </>
  );
}
