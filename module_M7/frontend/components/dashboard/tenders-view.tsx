"use client";

import { useState } from "react";
import { FileUp, Landmark, Plus } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { PageHeader } from "@/components/ui/page-header";
import { Panel } from "@/components/ui/panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SearchInput, SelectField } from "@/components/ui/fields";
import { DataTable, type Column, type SortState } from "@/components/ui/data-table";
import { Dialog } from "@/components/ui/dialog";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { QueryError } from "@/components/ui/query-error";
import { RelevanceBar } from "@/components/ui/relevance-bar";
import { Skeleton } from "@/components/ui/skeleton";
import { TenderForm, TenderFormActions } from "@/components/forms/tender-form";
import { TenderDetailDrawer } from "./tender-detail-drawer";
import { TenderImportDialog } from "./tender-import-dialog";
import { ApiError, api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { useToday } from "@/lib/hooks/use-today";
import { FOLLOW_UP_LABELS, FOLLOW_UP_ORDER, FOLLOW_UP_TONES, TENDER_TYPE_LABELS } from "@/lib/labels";
import { cn, daysBetween, formatDate, formatMAD } from "@/lib/utils";
import type { FollowUp, Tender, TenderPayload, TenderQuery, TenderType } from "@/types/api";

const FORM_ID = "tender-form";
const PAGE_SIZE = 10;
const SORT_KEYS: Record<string, NonNullable<TenderQuery["sort"]>> = {
  title: "title",
  deadline: "deadline",
  budget: "estimated_budget",
  relevance: "relevance_score",
  created: "created_at",
};

function Deadline({ tender, today }: { tender: Tender; today: string | null }) {
  if (!tender.deadline) return <span className="text-muted">—</span>;
  const remaining = today ? daysBetween(today, tender.deadline.slice(0, 10)) : null;
  const closed = tender.follow_up === "cloture" || tender.follow_up === "depose";
  return (
    <div className="whitespace-nowrap">
      <p className="text-ink">{formatDate(tender.deadline)}</p>
      {remaining !== null && !closed ? (
        <p className={cn("text-[13px]", remaining < 0 ? "text-danger" : remaining <= 7 ? "text-warn" : "text-muted")}>
          {remaining < 0 ? "Échéance dépassée" : remaining === 0 ? "Aujourd’hui" : `Dans ${remaining} j`}
        </p>
      ) : null}
    </div>
  );
}

export function TendersView() {
  const { notify } = useToast();
  const today = useToday();

  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search.trim());
  const [followUp, setFollowUp] = useState<FollowUp | "">("");
  const [type, setType] = useState<TenderType | "">("");
  const [domain, setDomain] = useState("");
  const [region, setRegion] = useState("");
  const [sort, setSort] = useState<SortState>({ key: "created", direction: "desc" });
  const [page, setPage] = useState(1);

  const [selected, setSelected] = useState<Tender | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Tender | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [toDelete, setToDelete] = useState<Tender | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const query: TenderQuery = {
    q: q || undefined,
    follow_up: followUp,
    type,
    domain: domain || undefined,
    region: region || undefined,
    sort: SORT_KEYS[sort.key] ?? "created_at",
    order: sort.direction,
    page,
    page_size: PAGE_SIZE,
  };
  const list = useApiQuery(
    (signal) => api.listTenders(query, signal),
    [q, followUp, type, domain, region, sort.key, sort.direction, page],
  );
  const facets = useApiQuery((signal) => api.tenderFacets(signal), []);
  const companies = useApiQuery((signal) => api.listCompanies({ page_size: 100, sort: "name", order: "asc" }, signal), []);
  const companyItems = companies.data?.items ?? [];

  const refreshAll = () => {
    list.reload();
    facets.reload();
  };

  const filtersActive = q !== "" || followUp !== "" || type !== "" || domain !== "" || region !== "";
  const resetFilters = () => {
    setSearch("");
    setFollowUp("");
    setType("");
    setDomain("");
    setRegion("");
    setPage(1);
  };
  const onFilter = <T,>(setter: (value: T) => void) => (value: T) => {
    setter(value);
    setPage(1);
  };

  const openCreate = () => {
    setEditing(null);
    setFormError(null);
    setServerErrors({});
    setFormOpen(true);
  };
  const openEdit = (tender: Tender) => {
    setSelected(null);
    setEditing(tender);
    setFormError(null);
    setServerErrors({});
    setFormOpen(true);
  };
  const closeForm = () => {
    if (!saving) setFormOpen(false);
  };

  const save = async (payload: TenderPayload) => {
    setSaving(true);
    setFormError(null);
    setServerErrors({});
    try {
      if (editing) {
        await api.updateTender(editing.id, payload);
        notify({ tone: "success", title: "Appel d’offres mis à jour" });
      } else {
        await api.createTender(payload);
        notify({ tone: "success", title: "Appel d’offres ajouté" });
      }
      setFormOpen(false);
      refreshAll();
    } catch (caught) {
      if (caught instanceof ApiError) {
        setFormError(caught.message);
        if (caught.status === 409) setServerErrors({ reference: caught.message });
        else setServerErrors(caught.fieldErrors);
      } else setFormError("Une erreur inattendue est survenue.");
    } finally {
      setSaving(false);
    }
  };

  const changeFollowUp = async (tender: Tender, status: FollowUp) => {
    setUpdatingStatus(true);
    try {
      const updated = await api.updateTender(tender.id, { follow_up: status });
      setSelected(updated);
      notify({ tone: "success", title: "Suivi mis à jour", description: FOLLOW_UP_LABELS[status] });
      refreshAll();
    } catch (caught) {
      notify({
        tone: "error",
        title: "Mise à jour impossible",
        description: caught instanceof ApiError ? caught.message : "Une erreur inattendue est survenue.",
      });
    } finally {
      setUpdatingStatus(false);
    }
  };

  const confirmDelete = async () => {
    if (!toDelete) return;
    try {
      await api.deleteTender(toDelete.id);
      notify({ tone: "success", title: "Appel d’offres supprimé" });
      setSelected(null);
      if (list.data && list.data.items.length === 1 && page > 1) setPage(page - 1);
      else refreshAll();
    } catch (caught) {
      notify({
        tone: "error",
        title: "Suppression impossible",
        description: caught instanceof ApiError ? caught.message : "Une erreur inattendue est survenue.",
      });
    }
  };

  const columns: Column<Tender>[] = [
    {
      key: "title",
      header: "Appel d’offres",
      primary: true,
      sortValue: (t) => t.title,
      cell: (t) => (
        <div className="min-w-0 max-w-md">
          <p className="line-clamp-2 font-medium text-ink">{t.title}</p>
          <p className="truncate text-[13px] text-muted">
            {[t.reference, t.buyer].filter(Boolean).join(" · ") || "—"}
          </p>
        </div>
      ),
    },
    {
      key: "deadline",
      header: "Échéance",
      sortValue: (t) => t.deadline ?? "",
      cell: (t) => <Deadline tender={t} today={today} />,
    },
    {
      key: "type",
      header: "Type",
      hideOnMobile: true,
      cell: (t) =>
        t.type ? (
          <Badge tone="neutral" dot={false}>
            {TENDER_TYPE_LABELS[t.type]}
          </Badge>
        ) : (
          <span className="text-muted">—</span>
        ),
    },
    {
      key: "budget",
      header: "Budget estimé",
      align: "right",
      hideOnMobile: true,
      sortValue: (t) => Number(t.estimated_budget ?? 0),
      cell: (t) => (t.estimated_budget != null ? formatMAD(Number(t.estimated_budget)) : <span className="text-muted">—</span>),
    },
    {
      key: "relevance",
      header: "Pertinence",
      hideOnMobile: true,
      sortValue: (t) => t.relevance_score ?? -1,
      cell: (t) => (t.relevance_score != null ? <RelevanceBar score={t.relevance_score} /> : <span className="text-muted">—</span>),
    },
    {
      key: "follow_up",
      header: "Suivi",
      cell: (t) => <Badge tone={FOLLOW_UP_TONES[t.follow_up]}>{FOLLOW_UP_LABELS[t.follow_up]}</Badge>,
    },
  ];

  const data = list.data;
  const total = data?.total ?? 0;

  return (
    <>
      <PageHeader
        title="Appels d’offres"
        description="Suivez vos consultations, de la veille à la remise du dossier."
        actions={
          <>
            <Button variant="secondary" icon={<FileUp className="size-4" aria-hidden />} onClick={() => setImportOpen(true)}>
              Importer (module A)
            </Button>
            <Button icon={<Plus className="size-4" aria-hidden />} onClick={openCreate}>
              Ajouter
            </Button>
          </>
        }
      />

      {list.error && !data ? <QueryError error={list.error} onRetry={list.reload} /> : null}

      <Panel>
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))]">
          <SearchInput
            label="Rechercher un appel d’offres"
            placeholder="Intitulé, acheteur, référence…"
            value={search}
            onChange={onFilter(setSearch)}
            className="sm:col-span-2 lg:col-span-1"
          />
          <SelectField label="Suivi" hideLabel compact value={followUp} onChange={(e) => onFilter(setFollowUp)(e.target.value as FollowUp | "")}>
            <option value="">Tous les suivis</option>
            {FOLLOW_UP_ORDER.map((status) => (
              <option key={status} value={status}>
                {FOLLOW_UP_LABELS[status]}
              </option>
            ))}
          </SelectField>
          <SelectField label="Type" hideLabel compact value={type} onChange={(e) => onFilter(setType)(e.target.value as TenderType | "")}>
            <option value="">Tous les types</option>
            {(Object.keys(TENDER_TYPE_LABELS) as TenderType[]).map((value) => (
              <option key={value} value={value}>
                {TENDER_TYPE_LABELS[value]}
              </option>
            ))}
          </SelectField>
          <SelectField label="Domaine" hideLabel compact value={domain} onChange={(e) => onFilter(setDomain)(e.target.value)}>
            <option value="">Tous les domaines</option>
            {(facets.data?.domains ?? []).map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </SelectField>
          <SelectField label="Région" hideLabel compact value={region} onChange={(e) => onFilter(setRegion)(e.target.value)}>
            <option value="">Toutes les régions</option>
            {(facets.data?.regions ?? []).map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </SelectField>
        </div>

        <div className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm text-muted" aria-live="polite">
          <span>{data ? `${total} appel${total > 1 ? "s" : ""} d’offres` : ""}</span>
          {filtersActive ? (
            <Button variant="ghost" size="sm" onClick={resetFilters}>
              Réinitialiser les filtres
            </Button>
          ) : null}
        </div>

        {!data && !list.error ? (
          <div className="space-y-3 p-4" aria-busy="true">
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
          </div>
        ) : data ? (
          <DataTable
            caption="Liste des appels d’offres"
            rows={data.items}
            columns={columns}
            getRowId={(t) => String(t.id)}
            onRowClick={setSelected}
            remote={{
              page,
              pageSize: PAGE_SIZE,
              total,
              onPageChange: setPage,
              sort,
              onSortChange: (next) => {
                setSort(next);
                setPage(1);
              },
              loading: list.loading,
            }}
            empty={
              <EmptyState
                icon={<Landmark className="size-5" aria-hidden />}
                title={filtersActive ? "Aucun appel d’offres ne correspond" : "Aucun appel d’offres pour le moment"}
                action={
                  filtersActive ? (
                    <Button variant="secondary" onClick={resetFilters}>
                      Réinitialiser les filtres
                    </Button>
                  ) : (
                    <div className="flex flex-wrap justify-center gap-2">
                      <Button variant="secondary" icon={<FileUp className="size-4" aria-hidden />} onClick={() => setImportOpen(true)}>
                        Importer (module A)
                      </Button>
                      <Button icon={<Plus className="size-4" aria-hidden />} onClick={openCreate}>
                        Ajouter
                      </Button>
                    </div>
                  )
                }
              >
                {filtersActive
                  ? "Modifiez ou réinitialisez vos filtres."
                  : "Ajoutez une consultation manuellement ou importez le résultat de la veille du module A."}
              </EmptyState>
            }
          />
        ) : null}
      </Panel>

      <TenderDetailDrawer
        tender={selected}
        companies={companyItems}
        onClose={() => setSelected(null)}
        onEdit={openEdit}
        onDelete={setToDelete}
        onFollowUpChange={changeFollowUp}
        busy={updatingStatus}
      />

      <Dialog
        open={formOpen}
        onClose={closeForm}
        title={editing ? "Modifier l’appel d’offres" : "Ajouter un appel d’offres"}
        footer={<TenderFormActions formId={FORM_ID} onCancel={closeForm} saving={saving} editing={Boolean(editing)} />}
      >
        {formOpen ? (
          <div className="space-y-4">
            {formError && Object.keys(serverErrors).length === 0 ? (
              <p role="alert" className="rounded-control bg-danger-soft p-3 text-sm text-danger">
                {formError}
              </p>
            ) : null}
            <TenderForm formId={FORM_ID} initial={editing} companies={companyItems} serverErrors={serverErrors} onSubmit={save} />
          </div>
        ) : null}
      </Dialog>

      <TenderImportDialog
        open={importOpen}
        onClose={() => setImportOpen(false)}
        companies={companyItems}
        onImported={(result) => {
          refreshAll();
          notify({
            tone: result.errors.length ? "warning" : "success",
            title: "Import terminé",
            description: `${result.created} créé(s), ${result.updated} mis à jour`,
          });
        }}
      />

      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={confirmDelete}
        title="Supprimer cet appel d’offres ?"
        confirmLabel="Supprimer"
        danger
      >
        « {toDelete?.title} » et tous ses documents DCE seront définitivement supprimés.
      </ConfirmDialog>
    </>
  );
}
