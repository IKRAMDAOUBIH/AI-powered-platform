"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { FilePlus2, PenLine } from "lucide-react";
import {
  CompanyCorpusTab,
  DceRequirementsTab,
  ExportVersionsTab,
  ProposalEditorTab,
  VerificationTab,
} from "@/components/dashboard/redaction-tabs";
import { Badge } from "@/components/ui/badge";
import { Button, LinkButton } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/page-header";
import { Panel } from "@/components/ui/panel";
import { QueryError } from "@/components/ui/query-error";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/providers/toast-provider";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { ApiError, api } from "@/lib/api";

type RedactionTabId = "dce" | "corpus" | "editor" | "verify" | "export";

/**
 * Vue principale du Module C : Rédaction assistée du Mémoire Technique.
 * Connectée aux endpoints /tenders/{id}/dce-analysis, /company-documents et /proposals.
 */
export function RedactionView() {
  const searchParams = useSearchParams();
  const toast = useToast();

  const tendersQuery = useApiQuery((signal) => api.listTenders({ page_size: 100 }, signal), []);
  const companiesQuery = useApiQuery((signal) => api.listCompanies({ page_size: 100 }, signal), []);

  const tenders = tendersQuery.data?.items ?? [];
  const companies = companiesQuery.data?.items ?? [];

  const initialTenderId = Number(searchParams.get("tender")) || null;
  const initialProposalId = Number(searchParams.get("proposal")) || null;

  const [selectedTenderId, setSelectedTenderId] = useState<number | null>(initialTenderId);
  const [selectedCompanyId, setSelectedCompanyId] = useState<number | null>(null);
  const [selectedProposalId, setSelectedProposalId] = useState<number | null>(initialProposalId);
  const [activeTab, setActiveTab] = useState<RedactionTabId>("dce");
  const [creatingProposal, setCreatingProposal] = useState(false);

  const effectiveTenderId =
    selectedTenderId && tenders.some((t) => t.id === selectedTenderId)
      ? selectedTenderId
      : (tenders[0]?.id ?? null);

  const effectiveCompanyId =
    selectedCompanyId && companies.some((c) => c.id === selectedCompanyId)
      ? selectedCompanyId
      : (companies[0]?.id ?? null);

  const dceQuery = useApiQuery(
    (signal) =>
      effectiveTenderId ? api.getTenderDceAnalysis(effectiveTenderId, signal) : Promise.resolve(null),
    [effectiveTenderId],
    { enabled: effectiveTenderId !== null },
  );

  const docsQuery = useApiQuery(
    (signal) =>
      effectiveCompanyId
        ? api.listCompanyDocuments({ company_id: effectiveCompanyId, page_size: 100 }, signal)
        : Promise.resolve(null),
    [effectiveCompanyId],
    { enabled: effectiveCompanyId !== null },
  );

  const proposalsQuery = useApiQuery(
    (signal) =>
      effectiveTenderId && effectiveCompanyId
        ? api.listProposals({ tender_id: effectiveTenderId, company_id: effectiveCompanyId, page_size: 50 }, signal)
        : Promise.resolve(null),
    [effectiveTenderId, effectiveCompanyId],
    { enabled: effectiveTenderId !== null && effectiveCompanyId !== null },
  );

  const proposals = proposalsQuery.data?.items ?? [];
  const effectiveProposalId =
    selectedProposalId && proposals.some((p) => p.id === selectedProposalId)
      ? selectedProposalId
      : (proposals[0]?.id ?? null);

  const proposalDetailQuery = useApiQuery(
    (signal) =>
      effectiveProposalId ? api.getProposal(effectiveProposalId, signal) : Promise.resolve(null),
    [effectiveProposalId],
    { enabled: effectiveProposalId !== null },
  );

  const versionsQuery = useApiQuery(
    (signal) =>
      effectiveProposalId ? api.listProposalVersions(effectiveProposalId, signal) : Promise.resolve([]),
    [effectiveProposalId],
    { enabled: effectiveProposalId !== null },
  );

  const onCreateProposal = async () => {
    if (!effectiveTenderId || !effectiveCompanyId) return;
    setCreatingProposal(true);
    try {
      const created = await api.createProposal({
        tender_id: effectiveTenderId,
        company_id: effectiveCompanyId,
      });
      setSelectedProposalId(created.id);
      setActiveTab("editor");
      toast.notify({ tone: "success", title: "Mémoire technique créé", description: created.title });
      proposalsQuery.reload();
      proposalDetailQuery.reload();
    } catch (err) {
      toast.notify({
        tone: "error",
        title: "Création impossible",
        description: err instanceof ApiError ? err.message : "Impossible de créer le mémoire technique.",
      });
    } finally {
      setCreatingProposal(false);
    }
  };

  const initialLoading = tendersQuery.loading || companiesQuery.loading;
  const initialError = tendersQuery.error ?? companiesQuery.error;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Rédaction du Mémoire Technique"
        description="Module C — Génération assistée par RAG hybride, contrôle anti-hallucination et export Word (.docx)."
        actions={<Badge tone="ai">Module C</Badge>}
      />

      {initialLoading ? (
        <Skeleton className="h-44" />
      ) : initialError ? (
        <QueryError
          error={initialError}
          onRetry={() => {
            tendersQuery.reload();
            companiesQuery.reload();
          }}
        />
      ) : tenders.length === 0 || companies.length === 0 ? (
        <Panel className="p-8">
          <EmptyState
            icon={<PenLine className="size-6" />}
            title={
              tenders.length === 0
                ? "Aucun appel d’offres enregistré"
                : "Aucune entreprise enregistrée"
            }
            action={
              <div className="flex flex-wrap gap-2">
                <LinkButton href="/dashboard/entreprises" variant="secondary">
                  Gérer les entreprises
                </LinkButton>
                <LinkButton href="/dashboard/appels-offres" variant="primary">
                  Gérer les appels d’offres
                </LinkButton>
              </div>
            }
          >
            Créez d’abord une entreprise et un appel d’offres dans la plateforme pour rédiger votre mémoire technique.
          </EmptyState>
        </Panel>
      ) : (
        <>
          <Panel className="p-5">
            <div className="grid gap-4 md:grid-cols-3">
              <SelectField
                label="Appel d’offres"
                compact
                value={effectiveTenderId ?? ""}
                onChange={(e) => {
                  setSelectedTenderId(Number(e.target.value));
                  setSelectedProposalId(null);
                }}
              >
                {tenders.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.reference ? `${t.reference} — ` : ""}
                    {t.title}
                  </option>
                ))}
              </SelectField>

              <SelectField
                label="Entreprise candidate"
                compact
                value={effectiveCompanyId ?? ""}
                onChange={(e) => {
                  setSelectedCompanyId(Number(e.target.value));
                  setSelectedProposalId(null);
                }}
              >
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </SelectField>

              <div className="flex items-end gap-2">
                <div className="min-w-0 flex-1">
                  <SelectField
                    label="Mémoire technique"
                    compact
                    value={effectiveProposalId ?? ""}
                    onChange={(e) => setSelectedProposalId(e.target.value ? Number(e.target.value) : null)}
                    disabled={proposals.length === 0}
                  >
                    {proposals.length === 0 ? (
                      <option value="">Aucun mémoire existant</option>
                    ) : (
                      proposals.map((p) => (
                        <option key={p.id} value={p.id}>
                          #{p.id} — {p.title} (v{p.current_version})
                        </option>
                      ))
                    )}
                  </SelectField>
                </div>
                <Button
                  size="sm"
                  variant="primary"
                  loading={creatingProposal}
                  icon={<FilePlus2 className="size-4" />}
                  onClick={onCreateProposal}
                  className="h-10"
                >
                  Nouveau
                </Button>
              </div>
            </div>

            <div className="mt-5">
              <Tabs
                label="Étapes de rédaction du mémoire technique"
                value={activeTab}
                onChange={(id) => setActiveTab(id as RedactionTabId)}
                tabs={[
                  {
                    id: "dce",
                    label: "1. Exigences DCE",
                    count: dceQuery.data?.requirements.length,
                  },
                  {
                    id: "corpus",
                    label: "2. Corpus & Indexation",
                    count: docsQuery.data?.total,
                  },
                  {
                    id: "editor",
                    label: "3. Rédaction (9 sections)",
                    count: proposalDetailQuery.data?.sections.length,
                  },
                  {
                    id: "verify",
                    label: "4. Contrôle qualité",
                  },
                  {
                    id: "export",
                    label: "5. Export DOCX & Versions",
                    count: versionsQuery.data?.length,
                  },
                ]}
              />
            </div>
          </Panel>

          {activeTab === "dce" && effectiveTenderId !== null ? (
            <DceRequirementsTab
              tenderId={effectiveTenderId}
              snapshot={dceQuery.data}
              loading={dceQuery.loading}
              error={dceQuery.error}
              onReload={dceQuery.reload}
            />
          ) : null}

          {activeTab === "corpus" && effectiveCompanyId !== null ? (
            <CompanyCorpusTab
              companyId={effectiveCompanyId}
              documents={docsQuery.data?.items ?? []}
              loading={docsQuery.loading}
              error={docsQuery.error}
              onReload={docsQuery.reload}
            />
          ) : null}

          {(activeTab === "editor" || activeTab === "verify" || activeTab === "export") && !effectiveProposalId ? (
            <Panel className="p-8">
              <EmptyState
                icon={<FilePlus2 className="size-6" />}
                title="Aucun mémoire technique créé pour ce couple appel d’offres / entreprise"
                action={
                  <Button
                    variant="primary"
                    loading={creatingProposal}
                    icon={<FilePlus2 className="size-4" />}
                    onClick={onCreateProposal}
                  >
                    Créer un mémoire technique
                  </Button>
                }
              >
                Créez un mémoire technique pour initialiser les 9 sections réglementaires, générer le contenu par IA et exporter le document Word.
              </EmptyState>
            </Panel>
          ) : null}

          {activeTab === "editor" && effectiveProposalId ? (
            proposalDetailQuery.loading && !proposalDetailQuery.data ? (
              <Skeleton className="h-64" />
            ) : proposalDetailQuery.error ? (
              <QueryError error={proposalDetailQuery.error} onRetry={proposalDetailQuery.reload} />
            ) : proposalDetailQuery.data ? (
              <ProposalEditorTab
                proposal={proposalDetailQuery.data}
                onProposalUpdated={() => {
                  proposalDetailQuery.reload();
                  proposalsQuery.reload();
                }}
              />
            ) : null
          ) : null}

          {activeTab === "verify" && effectiveProposalId ? (
            proposalDetailQuery.loading && !proposalDetailQuery.data ? (
              <Skeleton className="h-48" />
            ) : proposalDetailQuery.error ? (
              <QueryError error={proposalDetailQuery.error} onRetry={proposalDetailQuery.reload} />
            ) : proposalDetailQuery.data ? (
              <VerificationTab
                proposal={proposalDetailQuery.data}
                onVerified={() => proposalDetailQuery.reload()}
              />
            ) : null
          ) : null}

          {activeTab === "export" && effectiveProposalId ? (
            proposalDetailQuery.data ? (
              <ExportVersionsTab
                proposal={proposalDetailQuery.data}
                versions={versionsQuery.data ?? []}
                loading={versionsQuery.loading}
                error={versionsQuery.error}
                onReload={() => {
                  versionsQuery.reload();
                  proposalDetailQuery.reload();
                }}
                onRestored={() => {
                  proposalDetailQuery.reload();
                  proposalsQuery.reload();
                }}
              />
            ) : (
              <Skeleton className="h-48" />
            )
          ) : null}
        </>
      )}
    </div>
  );
}
