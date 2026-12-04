"use client";

import Link from "next/link";
import { CalendarClock, Inbox, Plus } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Badge } from "@/components/ui/badge";
import { buttonClasses } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { QueryError } from "@/components/ui/query-error";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { useToday } from "@/lib/hooks/use-today";
import { FOLLOW_UP_LABELS, TENDER_TYPE_LABELS } from "@/lib/labels";
import { cn, daysBetween, formatDate, formatMAD } from "@/lib/utils";
import type { CountByLabel, FollowUp, TenderBrief, TenderType } from "@/types/api";
import { SystemStatus } from "./system-status";

const STATUS_BAR: Record<FollowUp, string> = {
  a_etudier: "bg-marine-300",
  en_preparation: "bg-royal-500",
  depose: "bg-ok",
  cloture: "bg-line-strong",
};

function Metric({ label, value, caption }: { label: string; value: string; caption: string }) {
  return (
    <div className="px-5 py-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-serif text-[2rem] leading-none font-medium text-marine-900 tabular-nums">{value}</p>
      <p className="mt-2 text-[13px] text-muted">{caption}</p>
    </div>
  );
}

function Bars({ entries, barClass, labelOf }: { entries: CountByLabel[]; barClass: (label: string) => string; labelOf: (label: string) => string }) {
  const max = Math.max(...entries.map((entry) => entry.count), 1);
  return (
    <ul className="space-y-4 px-5 py-5">
      {entries.map(({ label, count }) => (
        <li key={label} className="grid grid-cols-[7.5rem_1fr_2rem] items-center gap-3 text-sm">
          <span className="truncate text-ink">{labelOf(label)}</span>
          <div className="h-2.5 overflow-hidden rounded-full bg-slate-soft" aria-hidden>
            <div className={cn("h-full rounded-full", barClass(label))} style={{ width: `${(count / max) * 100}%` }} />
          </div>
          <span className="text-right font-medium text-ink tabular-nums">{count}</span>
        </li>
      ))}
    </ul>
  );
}

function TenderLine({ tender, today }: { tender: TenderBrief; today: string | null }) {
  const remaining = today && tender.deadline ? daysBetween(today, tender.deadline.slice(0, 10)) : null;
  return (
    <li className="flex items-center justify-between gap-4 px-5 py-3.5">
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-ink">{tender.title}</p>
        <p className="truncate text-[13px] text-muted">{[tender.reference, tender.buyer].filter(Boolean).join(" · ") || "—"}</p>
      </div>
      <div className="shrink-0 text-right">
        <p className="text-sm font-medium text-ink">{tender.deadline ? formatDate(tender.deadline) : "Sans échéance"}</p>
        {remaining !== null && remaining >= 0 ? (
          <Badge tone={remaining <= 7 ? "warning" : "neutral"} dot={false}>
            {remaining === 0 ? "Aujourd’hui" : `J-${remaining}`}
          </Badge>
        ) : null}
      </div>
    </li>
  );
}

function firstName(fullName: string) {
  return fullName.split(/\s+/)[0] ?? fullName;
}

export function Overview() {
  const { user } = useAuth();
  const today = useToday();
  const { data, error, reload } = useApiQuery((signal) => api.dashboardStats(signal), []);

  const dueSoon =
    data && today
      ? data.upcoming_deadlines.filter((t) => t.deadline && daysBetween(today, t.deadline.slice(0, 10)) <= 14).length
      : null;

  return (
    <>
      <PageHeader
        title={`Bonjour${user ? `, ${firstName(user.full_name)}` : ""}`}
        description="Vue d’ensemble de vos dossiers d’appels d’offres et de l’état de la plateforme."
        actions={
          <Link href="/dashboard/appels-offres" className={buttonClasses("primary", "md")}>
            <Plus className="size-4" aria-hidden />
            <span className="ml-2">Appels d’offres</span>
          </Link>
        }
      />

      {error ? <QueryError error={error} onRetry={reload} title="Indicateurs indisponibles" /> : null}

      <Panel aria-label="Indicateurs clés">
        {!data && !error ? (
          <div className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-4" aria-busy="true">
            {Array.from({ length: 4 }, (_, i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        ) : (
          <div className="grid divide-line sm:grid-cols-2 sm:divide-x max-sm:divide-y xl:grid-cols-4">
            <Metric
              label="Appels d’offres suivis"
              value={data ? String(data.active_tenders_count) : "—"}
              caption={data ? `sur ${data.tenders_count} au total (hors clôturés)` : "Indisponible"}
            />
            <Metric
              label="Budget en cours"
              value={data ? formatMAD(Number(data.pipeline_budget)) : "—"}
              caption={
                data
                  ? data.average_relevance != null
                    ? `pertinence moyenne : ${data.average_relevance} / 100`
                    : "somme des budgets estimés"
                  : "Indisponible"
              }
            />
            <Metric
              label="Documents DCE"
              value={data ? String(data.documents_count) : "—"}
              caption={data ? "pièces téléversées" : "Indisponible"}
            />
            <Metric
              label="Entreprises"
              value={data ? String(data.companies_count) : "—"}
              caption={data ? (dueSoon ? `${dueSoon} échéance(s) sous 14 jours` : "dans votre espace") : "Indisponible"}
            />
          </div>
        )}
      </Panel>

      <div className="grid gap-6 xl:grid-cols-5">
        <Panel className="xl:col-span-3" aria-labelledby="chart-title">
          <PanelHeader id="chart-title" title="Dossiers par statut de suivi" description="Répartition des appels d’offres selon leur avancement." />
          {!data ? (
            <div className="space-y-4 p-5" aria-busy="true">
              <Skeleton className="h-6" />
              <Skeleton className="h-6" />
              <Skeleton className="h-6" />
            </div>
          ) : data.tenders_count === 0 ? (
            <EmptyState
              icon={<Inbox className="size-5" aria-hidden />}
              title="Aucun appel d’offres suivi"
              action={
                <Link href="/dashboard/appels-offres" className={buttonClasses("secondary", "sm")}>
                  Ajouter ou importer des appels d’offres
                </Link>
              }
            >
              Le graphique s’affichera dès que vous aurez des appels d’offres.
            </EmptyState>
          ) : (
            <>
              <Bars
                entries={data.by_follow_up}
                barClass={(label) => STATUS_BAR[label as FollowUp] ?? "bg-marine-300"}
                labelOf={(label) => FOLLOW_UP_LABELS[label as FollowUp] ?? label}
              />
              {data.by_type.length || data.by_domain.length ? (
                <div className="grid gap-px border-t border-line bg-line sm:grid-cols-2">
                  {data.by_type.length ? (
                    <div className="bg-white">
                      <h3 className="px-5 pt-4 text-sm font-semibold text-ink">Par type</h3>
                      <Bars
                        entries={data.by_type}
                        barClass={() => "bg-royal-500"}
                        labelOf={(label) => TENDER_TYPE_LABELS[label as TenderType] ?? label}
                      />
                    </div>
                  ) : null}
                  {data.by_domain.length ? (
                    <div className="bg-white">
                      <h3 className="px-5 pt-4 text-sm font-semibold text-ink">Par domaine</h3>
                      <Bars entries={data.by_domain} barClass={() => "bg-teal-600"} labelOf={(label) => label} />
                    </div>
                  ) : null}
                </div>
              ) : null}
            </>
          )}
        </Panel>

        <div className="xl:col-span-2">
          <SystemStatus />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel aria-labelledby="deadlines-title">
          <PanelHeader
            id="deadlines-title"
            title="Prochaines échéances"
            description="Remises d’offres à venir (dossiers non clôturés)."
            action={
              <Link href="/dashboard/appels-offres" className="text-sm font-medium text-royal-700 hover:underline">
                Voir tous les dossiers
              </Link>
            }
          />
          {!data ? (
            <div className="p-5" aria-busy="true">
              <Skeleton className="h-16" />
            </div>
          ) : data.upcoming_deadlines.length === 0 ? (
            <EmptyState icon={<CalendarClock className="size-5" aria-hidden />} title="Aucune échéance à venir" />
          ) : (
            <ul className="divide-y divide-line">
              {data.upcoming_deadlines.map((tender) => (
                <TenderLine key={tender.id} tender={tender} today={today} />
              ))}
            </ul>
          )}
        </Panel>

        <Panel aria-labelledby="recent-title">
          <PanelHeader id="recent-title" title="Derniers ajouts" description="Appels d’offres ajoutés ou importés récemment." />
          {!data ? (
            <div className="p-5" aria-busy="true">
              <Skeleton className="h-16" />
            </div>
          ) : data.recent_tenders.length === 0 ? (
            <EmptyState icon={<Inbox className="size-5" aria-hidden />} title="Rien à afficher pour le moment" />
          ) : (
            <ul className="divide-y divide-line">
              {data.recent_tenders.map((tender) => (
                <TenderLine key={tender.id} tender={tender} today={today} />
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </>
  );
}
