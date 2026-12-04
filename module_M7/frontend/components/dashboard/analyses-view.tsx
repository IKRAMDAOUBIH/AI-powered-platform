"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { Download, FileText, ScanSearch, Trash2, UploadCloud } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/ui/fields";
import { EmptyState } from "@/components/ui/empty-state";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { QueryError } from "@/components/ui/query-error";
import { Skeleton } from "@/components/ui/skeleton";
import { FileDropzone } from "@/components/forms/file-dropzone";
import { ApiError, api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { DOCUMENT_KIND_LABELS, DOCUMENT_KIND_SHORT } from "@/lib/labels";
import { formatBytes, formatDate } from "@/lib/utils";
import type { DocumentKind, TenderDocument } from "@/types/api";

const EXPECTED_OUTPUTS = [
  "Résumé du marché et exigences clés",
  "Conditions d’éligibilité",
  "Pièces administratives obligatoires",
  "Délais et dates importantes",
  "Points de vigilance",
];

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/**
 * Dossier de consultation (DCE) : documents réellement téléversés dans le Backend (stockage disque + base).
 * L’analyse automatique dépend d’un moteur d’analyse qui n’est pas relié au Backend M7 : aucun résultat simulé.
 */
export function AnalysesView() {
  const { notify } = useToast();
  const params = useSearchParams();
  const initial = Number(params.get("tender"));
  const [tenderId, setTenderId] = useState<number | null>(Number.isInteger(initial) && initial > 0 ? initial : null);
  const [kind, setKind] = useState<DocumentKind>("ANNEXES");
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [toDelete, setToDelete] = useState<TenderDocument | null>(null);

  const tenders = useApiQuery((signal) => api.listTenders({ page_size: 100, sort: "title", order: "asc" }, signal), []);
  const documents = useApiQuery((signal) => api.listDocuments(tenderId as number, signal), [tenderId], {
    enabled: tenderId !== null,
  });

  const tenderItems = tenders.data?.items ?? [];
  const selected = tenderItems.find((t) => t.id === tenderId);
  const docs = documents.data ?? [];

  const upload = async () => {
    if (tenderId === null || files.length === 0) return;
    setUploading(true);
    const failures: string[] = [];
    let done = 0;
    for (const file of files) {
      try {
        await api.uploadDocument(tenderId, file, kind);
        done += 1;
      } catch (caught) {
        failures.push(`${file.name} : ${caught instanceof ApiError ? caught.message : "échec du téléversement"}`);
      }
    }
    setUploading(false);
    setFiles([]);
    documents.reload();
    tenders.reload();
    if (done > 0) notify({ tone: "success", title: `${done} document${done > 1 ? "s" : ""} ajouté${done > 1 ? "s" : ""}` });
    if (failures.length > 0) notify({ tone: "error", title: "Certains fichiers ont été refusés", description: failures.join(" — ") });
  };

  const download = async (doc: TenderDocument) => {
    try {
      saveBlob(await api.downloadDocument(doc.id), doc.original_name);
    } catch (caught) {
      notify({ tone: "error", title: "Téléchargement impossible", description: caught instanceof ApiError ? caught.message : undefined });
    }
  };

  const confirmDelete = async () => {
    if (!toDelete) return;
    try {
      await api.deleteDocument(toDelete.id);
      notify({ tone: "success", title: "Document supprimé", description: toDelete.original_name });
      documents.reload();
      tenders.reload();
    } catch (caught) {
      notify({ tone: "error", title: "Suppression impossible", description: caught instanceof ApiError ? caught.message : undefined });
    }
  };

  return (
    <>
      <PageHeader
        title="Analyse DCE"
        description="Rassemblez le dossier de consultation d’un appel d’offres et préparez son analyse."
      />

      {tenders.error && !tenders.data ? <QueryError error={tenders.error} onRetry={tenders.reload} /> : null}

      <Panel aria-labelledby="pick-title">
        <PanelHeader id="pick-title" title="Appel d’offres concerné" />
        <div className="p-5">
          {!tenders.data && !tenders.error ? (
            <Skeleton className="h-11 max-w-md" />
          ) : tenderItems.length === 0 && !tenders.error ? (
            <EmptyState icon={<ScanSearch className="size-5" aria-hidden />} title="Aucun appel d’offres">
              Ajoutez ou importez d’abord un appel d’offres depuis la page « Appels d’offres ».
            </EmptyState>
          ) : (
            <div className="max-w-xl">
              <SelectField
                label="Choisissez un appel d’offres"
                value={tenderId ?? ""}
                onChange={(event) => {
                  setTenderId(event.target.value ? Number(event.target.value) : null);
                  setFiles([]);
                }}
                hint={tenders.data && tenders.data.total > tenderItems.length ? `Les ${tenderItems.length} premiers sur ${tenders.data.total} sont listés.` : undefined}
              >
                <option value="">Sélectionner…</option>
                {tenderItems.map((tender) => (
                  <option key={tender.id} value={tender.id}>
                    {[tender.reference, tender.title].filter(Boolean).join(" — ").slice(0, 90)}
                  </option>
                ))}
              </SelectField>
            </div>
          )}
        </div>
      </Panel>

      {tenderId !== null && tenders.data && !selected ? (
        <Alert tone="warning" title="Appel d’offres introuvable">
          Cet appel d’offres n’existe plus ou n’est pas dans la liste affichée.
        </Alert>
      ) : null}

      {tenderId !== null && selected ? (
        <div className="grid gap-6 xl:grid-cols-5">
          <div className="space-y-6 xl:col-span-3">
            <Panel aria-labelledby="upload-title">
              <PanelHeader id="upload-title" title="Ajouter des documents" description={selected.title} />
              <div className="space-y-4 p-5">
                <FileDropzone files={files} onFilesChange={setFiles} />
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-56 flex-1">
                    <SelectField label="Nature des documents" value={kind} onChange={(e) => setKind(e.target.value as DocumentKind)}>
                      {(Object.keys(DOCUMENT_KIND_LABELS) as DocumentKind[]).map((value) => (
                        <option key={value} value={value}>
                          {DOCUMENT_KIND_LABELS[value]}
                        </option>
                      ))}
                    </SelectField>
                  </div>
                  <Button
                    onClick={upload}
                    loading={uploading}
                    disabled={files.length === 0}
                    icon={<UploadCloud className="size-4" aria-hidden />}
                  >
                    Téléverser{files.length ? ` (${files.length})` : ""}
                  </Button>
                </div>
              </div>
            </Panel>

            <Panel aria-labelledby="docs-title">
              <PanelHeader id="docs-title" title="Documents du dossier" description={documents.data ? `${docs.length} document${docs.length > 1 ? "s" : ""}` : undefined} />
              {documents.error && !documents.data ? (
                <div className="p-5">
                  <QueryError error={documents.error} onRetry={documents.reload} />
                </div>
              ) : !documents.data ? (
                <div className="space-y-3 p-5" aria-busy="true">
                  <Skeleton className="h-12" />
                  <Skeleton className="h-12" />
                </div>
              ) : docs.length === 0 ? (
                <EmptyState icon={<FileText className="size-5" aria-hidden />} title="Aucun document pour cet appel d’offres">
                  Glissez le règlement de consultation, le CPS ou les annexes dans la zone ci-dessus.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-line">
                  {docs.map((doc) => (
                    <li key={doc.id} className="flex items-center gap-3 px-5 py-3.5">
                      <FileText className="size-5 shrink-0 text-muted" aria-hidden />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-ink">{doc.original_name}</p>
                        <p className="text-[13px] text-muted">
                          {formatBytes(doc.size_bytes)} · ajouté le {formatDate(doc.created_at)}
                        </p>
                      </div>
                      <Badge tone="neutral" dot={false} className="max-sm:hidden">
                        {DOCUMENT_KIND_SHORT[doc.kind]}
                      </Badge>
                      <Button variant="ghost" size="sm" onClick={() => download(doc)} aria-label={`Télécharger ${doc.original_name}`}>
                        <Download className="size-4" aria-hidden />
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setToDelete(doc)} aria-label={`Supprimer ${doc.original_name}`}>
                        <Trash2 className="size-4 text-danger" aria-hidden />
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>

          <Panel className="self-start xl:col-span-2" aria-labelledby="analysis-title">
            <PanelHeader id="analysis-title" title="Analyse du dossier" action={<Badge tone="muted">Non connectée</Badge>} />
            <div className="space-y-4 p-5">
              <Alert tone="info" title="Moteur d’analyse non relié au Backend">
                Le Backend M7 ne propose pas encore d’analyse automatique des documents. Aucun résultat n’est simulé :
                vos documents sont conservés et prêts pour l’analyse dès que le module correspondant sera intégré.
              </Alert>
              <section aria-label="Résultats attendus">
                <h3 className="text-sm font-semibold text-ink">Ce que l’analyse produira</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
                  {EXPECTED_OUTPUTS.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>
            </div>
          </Panel>
        </div>
      ) : null}

      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={confirmDelete}
        title="Supprimer ce document ?"
        confirmLabel="Supprimer"
        danger
      >
        « {toDelete?.original_name} » sera définitivement supprimé du serveur.
      </ConfirmDialog>
    </>
  );
}
