"use client";

import { useState } from "react";
import { Building2, Mail, Pencil, Plus, Trash2 } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { PageHeader } from "@/components/ui/page-header";
import { Panel } from "@/components/ui/panel";
import { Button } from "@/components/ui/button";
import { SearchInput } from "@/components/ui/fields";
import { DataTable, type Column, type SortState } from "@/components/ui/data-table";
import { Dialog } from "@/components/ui/dialog";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { QueryError } from "@/components/ui/query-error";
import { Skeleton } from "@/components/ui/skeleton";
import { CompanyForm, CompanyFormActions, type CompanyDraft } from "@/components/forms/company-form";
import { ApiError, api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { formatDate } from "@/lib/utils";
import type { Company, CompanyQuery } from "@/types/api";

const FORM_ID = "company-form";
const PAGE_SIZE = 10;
const SORT_KEYS = { name: "name", created: "created_at" } as const;

export function CompaniesView() {
  const { notify } = useToast();

  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search.trim());
  const [sort, setSort] = useState<SortState>({ key: "created", direction: "desc" });
  const [page, setPage] = useState(1);

  const [editing, setEditing] = useState<Company | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [serverErrors, setServerErrors] = useState<{ name?: string; email?: string; description?: string }>({});
  const [toDelete, setToDelete] = useState<Company | null>(null);

  const query: CompanyQuery = {
    q: q || undefined,
    sort: SORT_KEYS[sort.key as keyof typeof SORT_KEYS] ?? "created_at",
    order: sort.direction,
    page,
    page_size: PAGE_SIZE,
  };
  const { data, error, loading, reload } = useApiQuery(
    (signal) => api.listCompanies(query, signal),
    [q, sort.key, sort.direction, page],
  );

  const openCreate = () => {
    setEditing(null);
    setFormError(null);
    setServerErrors({});
    setFormOpen(true);
  };
  const openEdit = (company: Company) => {
    setEditing(company);
    setFormError(null);
    setServerErrors({});
    setFormOpen(true);
  };
  const closeForm = () => {
    if (!saving) setFormOpen(false);
  };

  const save = async (draft: CompanyDraft) => {
    setSaving(true);
    setFormError(null);
    setServerErrors({});
    const payload = {
      name: draft.name,
      email: draft.email || null,
      description: draft.description || null,
    };
    try {
      if (editing) {
        await api.updateCompany(editing.id, payload);
        notify({ tone: "success", title: "Entreprise mise à jour", description: draft.name });
      } else {
        await api.createCompany(payload);
        notify({ tone: "success", title: "Entreprise ajoutée", description: draft.name });
      }
      setFormOpen(false);
      reload();
    } catch (caught) {
      if (caught instanceof ApiError) {
        setFormError(caught.message);
        if (caught.status === 409) setServerErrors({ name: caught.message });
        else
          setServerErrors({
            name: caught.fieldErrors.name,
            email: caught.fieldErrors.email,
            description: caught.fieldErrors.description,
          });
      } else setFormError("Une erreur inattendue est survenue.");
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    if (!toDelete) return;
    try {
      await api.deleteCompany(toDelete.id);
      notify({ tone: "success", title: "Entreprise supprimée", description: toDelete.name });
      // Si la page courante devient vide, on revient à la précédente.
      if (data && data.items.length === 1 && page > 1) setPage(page - 1);
      else reload();
    } catch (caught) {
      notify({
        tone: "error",
        title: "Suppression impossible",
        description: caught instanceof ApiError ? caught.message : "Une erreur inattendue est survenue.",
      });
    }
  };

  const columns: Column<Company>[] = [
    {
      key: "name",
      header: "Entreprise",
      primary: true,
      sortValue: (c) => c.name,
      cell: (c) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-ink">{c.name}</p>
          {c.description ? <p className="line-clamp-1 max-w-md text-[13px] text-muted">{c.description}</p> : null}
        </div>
      ),
    },
    {
      key: "email",
      header: "E-mail",
      hideOnMobile: true,
      cell: (c) =>
        c.email ? (
          <span className="inline-flex items-center gap-1.5 text-muted">
            <Mail className="size-3.5" aria-hidden />
            {c.email}
          </span>
        ) : (
          <span className="text-muted">—</span>
        ),
    },
    {
      key: "created",
      header: "Ajoutée le",
      hideOnMobile: true,
      sortValue: (c) => c.created_at ?? "",
      cell: (c) => <span className="text-muted">{c.created_at ? formatDate(c.created_at) : "—"}</span>,
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      cell: (c) => (
        <div className="flex justify-end gap-1" onClick={(event) => event.stopPropagation()}>
          <Button variant="ghost" size="sm" onClick={() => openEdit(c)} aria-label={`Modifier ${c.name}`}>
            <Pencil className="size-4" aria-hidden />
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setToDelete(c)} aria-label={`Supprimer ${c.name}`}>
            <Trash2 className="size-4 text-danger" aria-hidden />
          </Button>
        </div>
      ),
    },
  ];

  const filtersActive = q !== "";
  const total = data?.total ?? 0;

  return (
    <>
      <PageHeader
        title="Entreprises"
        description="Les entreprises pour lesquelles vous suivez des appels d’offres."
        actions={
          <Button icon={<Plus className="size-4" aria-hidden />} onClick={openCreate}>
            Ajouter une entreprise
          </Button>
        }
      />

      {error && !data ? <QueryError error={error} onRetry={reload} /> : null}

      <Panel>
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <SearchInput
            label="Rechercher une entreprise"
            placeholder="Nom, e-mail ou description…"
            value={search}
            onChange={(value) => {
              setSearch(value);
              setPage(1);
            }}
            className="w-full sm:max-w-xs"
          />
          <p className="ml-auto text-sm text-muted" aria-live="polite">
            {data ? `${total} entreprise${total > 1 ? "s" : ""}` : ""}
          </p>
        </div>

        {!data && !error ? (
          <div className="space-y-3 p-4" aria-busy="true">
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
          </div>
        ) : data ? (
          <DataTable
            caption="Liste des entreprises"
            rows={data.items}
            columns={columns}
            getRowId={(c) => String(c.id)}
            onRowClick={openEdit}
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
              loading,
            }}
            empty={
              <EmptyState
                icon={<Building2 className="size-5" aria-hidden />}
                title={filtersActive ? "Aucune entreprise ne correspond" : "Aucune entreprise pour le moment"}
                action={
                  filtersActive ? (
                    <Button variant="secondary" onClick={() => setSearch("")}>
                      Effacer la recherche
                    </Button>
                  ) : (
                    <Button icon={<Plus className="size-4" aria-hidden />} onClick={openCreate}>
                      Ajouter une entreprise
                    </Button>
                  )
                }
              >
                {filtersActive
                  ? "Modifiez votre recherche."
                  : "Ajoutez votre première entreprise pour y rattacher vos appels d’offres."}
              </EmptyState>
            }
          />
        ) : null}
      </Panel>

      <Dialog
        open={formOpen}
        onClose={closeForm}
        title={editing ? "Modifier l’entreprise" : "Ajouter une entreprise"}
        footer={<CompanyFormActions formId={FORM_ID} onCancel={closeForm} saving={saving} editing={Boolean(editing)} />}
      >
        {formOpen ? (
          <div className="space-y-4">
            {formError && !Object.values(serverErrors).some(Boolean) ? (
              <p role="alert" className="rounded-control bg-danger-soft p-3 text-sm text-danger">
                {formError}
              </p>
            ) : null}
            <CompanyForm formId={FORM_ID} initial={editing} serverErrors={serverErrors} onSubmit={save} />
          </div>
        ) : null}
      </Dialog>

      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={confirmDelete}
        title="Supprimer cette entreprise ?"
        confirmLabel="Supprimer"
        danger
      >
        « {toDelete?.name} » sera supprimée. Les appels d’offres qui lui sont rattachés sont conservés, sans entreprise associée.
      </ConfirmDialog>
    </>
  );
}
