"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Download,
  FileDown,
  FileJson,
  FileText,
  History,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField, TextAreaField, TextField } from "@/components/ui/fields";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { QueryError } from "@/components/ui/query-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast, type ToastTone } from "@/components/providers/toast-provider";
import { ApiError, api } from "@/lib/api";
import { cn, formatBytes, formatDate } from "@/lib/utils";
import type {
  CompanyDocType,
  CompanyDocument,
  DCEAnalysisSnapshot,
  ProposalDetail,
  ProposalSection,
  ProposalSectionKey,
  ProposalVersion,
  RetrieveResponse,
  VerificationReport,
} from "@/types/api";

export const DOC_TYPE_LABELS: Record<CompanyDocType, string> = {
  memoire_technique: "Mémoire technique",
  cv: "CV",
  reference_projet: "Référence projet",
  rh: "Ressources humaines",
  materiel: "Moyens matériels",
  methodologie: "Méthodologie",
  certification: "Certification",
  autre: "Autre",
};

const INDEX_STATUS_MAP: Record<CompanyDocument["index_status"], { label: string; tone: BadgeTone }> = {
  pending: { label: "En attente", tone: "muted" },
  indexing: { label: "Indexation…", tone: "info" },
  indexed: { label: "Indexé", tone: "success" },
  error: { label: "Erreur", tone: "danger" },
};

const SECTION_STATUS_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  empty: { label: "À rédiger", tone: "muted" },
  pending: { label: "À rédiger", tone: "muted" },
  generated: { label: "Générée", tone: "ai" },
  edited: { label: "Modifiée", tone: "info" },
  skeleton_no_evidence: { label: "Preuves manquantes", tone: "warning" },
  error: { label: "Erreur", tone: "danger" },
};

const MAX_USER_INSTRUCTIONS = 2000;

function errorMessage(error: unknown, fallback: string): string {
  if (!(error instanceof ApiError)) return fallback;
  const details = Object.values(error.fieldErrors);
  if (details.length > 0) return details.join(" ");
  return error.message;
}

function usePushToast() {
  const { notify } = useToast();
  return (tone: ToastTone, title: string, description?: string) => notify({ tone, title, description });
}

/* -------------------------------------------------------------------------- */
/* Onglet 1 : Exigences DCE (Module B)                                        */
/* -------------------------------------------------------------------------- */

export function DceRequirementsTab({
  tenderId,
  snapshot,
  loading,
  error,
  onReload,
}: {
  tenderId: number;
  snapshot: DCEAnalysisSnapshot | null;
  loading: boolean;
  error: ApiError | null;
  onReload: () => void;
}) {
  const pushToast = usePushToast();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<"import" | "sync" | null>(null);

  const onImportJson = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy("import");
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Record<string, unknown>;
      await api.importTenderDceAnalysis(tenderId, parsed);
      pushToast("success", "Analyse Module B importée", `${file.name} enregistré pour cet appel d’offres.`);
      onReload();
    } catch (err) {
      pushToast("error", "Import impossible", errorMessage(err, "Fichier JSON Module B invalide."));
    } finally {
      setBusy(null);
    }
  };

  const onSync = async () => {
    setBusy("sync");
    try {
      await api.syncTenderDceAnalysis(tenderId, { mode: "auto", no_llm: false });
      pushToast("success", "Analyse DCE synchronisée", "Les exigences Module B ont été extraites.");
      onReload();
    } catch (err) {
      pushToast("error", "Synchronisation impossible", errorMessage(err, "Vérifiez les pièces DCE ou l’API Module B."));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel>
      <PanelHeader
        title="Exigences DCE (Module B)"
        description="Exigences techniques, critères et alertes extraits du dossier de consultation."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".json,application/json"
              className="sr-only"
              aria-label="Importer result.json Module B"
              onChange={onImportJson}
            />
            <Button
              size="sm"
              variant="secondary"
              loading={busy === "import"}
              icon={<FileJson className="size-4" />}
              onClick={() => fileInputRef.current?.click()}
            >
              Importer result.json
            </Button>
            <Button
              size="sm"
              variant="primary"
              loading={busy === "sync"}
              icon={<RefreshCw className="size-4" />}
              onClick={onSync}
            >
              Synchroniser DCE
            </Button>
          </div>
        }
      />

      <div className="space-y-4 p-5">
        {loading ? (
          <Skeleton className="h-36" />
        ) : error && error.status !== 404 ? (
          <QueryError error={error} onRetry={onReload} />
        ) : !snapshot ? (
          <EmptyState
            icon={<FileJson className="size-6" />}
            title="Aucune analyse Module B associée"
          >
            Importez un fichier result.json produit par le Module B ou lancez la synchronisation sur les documents DCE de cet appel d’offres.
          </EmptyState>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <Badge tone="info">Source : {snapshot.source}</Badge>
              {snapshot.ref_consultation ? <Badge tone="neutral">Réf. {snapshot.ref_consultation}</Badge> : null}
              <Badge tone="success">{snapshot.requirements.length} exigences techniques</Badge>
              <Badge tone="muted">{snapshot.administrative_checklist.length} pièces administratives</Badge>
              {snapshot.unverified_requirement_ids.length > 0 ? (
                <Badge tone="warning">{snapshot.unverified_requirement_ids.length} à vérifier</Badge>
              ) : null}
            </div>

            {snapshot.alerts.length > 0 ? (
              <Alert tone="warning" title="Alertes Module B">
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {snapshot.alerts.map((alertText, idx) => (
                    <li key={idx}>{alertText}</li>
                  ))}
                </ul>
              </Alert>
            ) : null}

            {snapshot.requirements.length === 0 ? (
              <Alert tone="info">Aucune exigence technique n’a été listée dans ce snapshot.</Alert>
            ) : (
              <ul className="divide-y divide-line rounded-control border border-line bg-white">
                {snapshot.requirements.map((req) => (
                  <li key={req.id} className="space-y-1.5 p-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-marine-700">{req.id}</span>
                      <Badge tone="neutral" dot={false}>
                        {req.category}
                      </Badge>
                      {req.mandatory ? (
                        <Badge tone="danger" dot={false}>
                          Obligatoire
                        </Badge>
                      ) : (
                        <Badge tone="muted" dot={false}>
                          Optionnel
                        </Badge>
                      )}
                      {req.source?.verified === false ? (
                        <Badge tone="warning" dot={false}>
                          Source non vérifiée
                        </Badge>
                      ) : null}
                      {req.source?.file ? (
                        <span className="text-xs text-muted">
                          {req.source.file}
                          {req.source.page ? ` — p. ${req.source.page}` : ""}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-sm text-ink">{req.text}</p>
                    {req.target_sections.length > 0 ? (
                      <p className="text-xs text-muted">Sections cibles : {req.target_sections.join(", ")}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </Panel>
  );
}

/* -------------------------------------------------------------------------- */
/* Onglet 2 : Corpus entreprise & Indexation (C.1 / C.2 / C.3)                */
/* -------------------------------------------------------------------------- */

export function CompanyCorpusTab({
  companyId,
  documents,
  loading,
  error,
  onReload,
}: {
  companyId: number;
  documents: CompanyDocument[];
  loading: boolean;
  error: ApiError | null;
  onReload: () => void;
}) {
  const pushToast = usePushToast();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const [docType, setDocType] = useState<string>("");
  const [anonymize, setAnonymize] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [indexing, setIndexing] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [retrieveResult, setRetrieveResult] = useState<RetrieveResponse | null>(null);

  const onFileSelect = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setUploading(true);
    try {
      const created = await api.uploadCompanyDocument(companyId, file, {
        doc_type: docType ? (docType as CompanyDocType) : undefined,
        anonymize,
      });
      pushToast(
        "success",
        "Document ajouté au corpus",
        `${created.original_name} classé comme « ${DOC_TYPE_LABELS[created.doc_type]} » (${created.page_count} p.).`,
      );
      onReload();
    } catch (err) {
      pushToast("error", "Échec de l’envoi", errorMessage(err, "Formats acceptés : PDF et DOCX."));
    } finally {
      setUploading(false);
    }
  };

  const onIndexAll = async () => {
    setIndexing(true);
    try {
      const res = await api.indexCompanyDocuments({ company_id: companyId, async_mode: false });
      pushToast(
        res.error_count > 0 ? "info" : "success",
        "Indexation terminée",
        `${res.indexed_count}/${res.documents_targeted} document(s) indexé(s) dans pgvector.`,
      );
      onReload();
    } catch (err) {
      pushToast("error", "Échec de l’indexation", errorMessage(err, "Impossible d’indexer le corpus."));
    } finally {
      setIndexing(false);
    }
  };

  const onDeleteDoc = async (doc: CompanyDocument) => {
    setDeletingId(doc.id);
    try {
      await api.deleteCompanyDocument(doc.id);
      pushToast("success", "Document supprimé", doc.original_name);
      onReload();
    } catch (err) {
      pushToast("error", "Suppression impossible", errorMessage(err, "Erreur lors de la suppression."));
    } finally {
      setDeletingId(null);
    }
  };

  const onSearch = async () => {
    if (!query.trim()) return;
    setSearching(true);
    try {
      const res = await api.retrieveCompanyDocuments({
        company_id: companyId,
        query: query.trim(),
        top_k: 5,
        hybrid: true,
      });
      setRetrieveResult(res);
    } catch (err) {
      pushToast("error", "Recherche impossible", errorMessage(err, "Vérifiez que le corpus est indexé."));
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-6">
      <Panel>
        <PanelHeader
          title="Documents internes de l’entreprise (C.1 / C.2)"
          description="CV, références projets, anciens mémoires techniques, certifications et moyens matériels (PDF / DOCX)."
          action={
            <Button
              size="sm"
              variant="primary"
              loading={indexing}
              disabled={documents.length === 0}
              icon={<Database className="size-4" />}
              onClick={onIndexAll}
            >
              Indexer le corpus
            </Button>
          }
        />

        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-end gap-3 rounded-control border border-line bg-canvas/60 p-4">
            <div className="min-w-[200px] flex-1">
              <SelectField
                label="Type de document (optionnel)"
                compact
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
              >
                <option value="">Détection automatique</option>
                {Object.entries(DOC_TYPE_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </SelectField>
            </div>

            <label className="flex h-10 cursor-pointer items-center gap-2 rounded-control border border-line bg-white px-3 text-sm text-ink">
              <input
                type="checkbox"
                checked={anonymize}
                onChange={(e) => setAnonymize(e.target.checked)}
                className="size-4 accent-royal-600"
              />
              Anonymiser PII (CIN, RIB, tél.)
            </label>

            <div>
              <input
                ref={uploadInputRef}
                type="file"
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                className="sr-only"
                aria-label="Téléverser un document entreprise PDF ou DOCX"
                onChange={onFileSelect}
              />
              <Button
                variant="secondary"
                loading={uploading}
                icon={<Upload className="size-4" />}
                onClick={() => uploadInputRef.current?.click()}
              >
                Ajouter PDF / DOCX
              </Button>
            </div>
          </div>

          {loading ? (
            <Skeleton className="h-32" />
          ) : error ? (
            <QueryError error={error} onRetry={onReload} />
          ) : documents.length === 0 ? (
            <EmptyState
              icon={<FileText className="size-6" />}
              title="Aucun document dans le corpus entreprise"
            >
              Ajoutez vos CV, références projets et anciens mémoires pour alimenter le moteur RAG sans hallucination.
            </EmptyState>
          ) : (
            <ul className="divide-y divide-line rounded-control border border-line bg-white">
              {documents.map((doc) => {
                const status = INDEX_STATUS_MAP[doc.index_status];
                return (
                  <li key={doc.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate text-sm font-semibold text-ink">{doc.original_name}</p>
                        <Badge tone="neutral" dot={false}>
                          {DOC_TYPE_LABELS[doc.doc_type]}
                        </Badge>
                        <Badge tone={status.tone}>{status.label}</Badge>
                        {doc.anonymized ? (
                          <Badge tone="info" dot={false}>
                            Anonymisé
                          </Badge>
                        ) : null}
                      </div>
                      <p className="mt-0.5 text-xs text-muted">
                        {formatBytes(doc.size_bytes)} · {doc.page_count} page(s) · {doc.chunk_count} segment(s) · langue :{" "}
                        {doc.language}
                      </p>
                      {doc.index_error ? <p className="mt-1 text-xs text-danger">{doc.index_error}</p> : null}
                    </div>
                    <Button
                      size="sm"
                      variant="ghost"
                      loading={deletingId === doc.id}
                      aria-label={`Supprimer ${doc.original_name}`}
                      icon={<Trash2 className="size-4 text-danger" />}
                      onClick={() => onDeleteDoc(doc)}
                    >
                      Supprimer
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Panel>

      <Panel>
        <PanelHeader
          title="Test de recherche hybride (C.3)"
          description="Vérifiez quels passages [S1..Sn] du corpus sont retrouvés avant la génération."
        />
        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[260px] flex-1">
              <TextField
                label="Requête de recherche"
                placeholder="Ex : ingénieur génie civil 10 ans, ISO 9001, béton armé…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void onSearch();
                  }
                }}
              />
            </div>
            <Button
              variant="secondary"
              loading={searching}
              disabled={!query.trim()}
              icon={<Search className="size-4" />}
              onClick={onSearch}
            >
              Rechercher
            </Button>
          </div>

          {retrieveResult ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                <Badge tone="info">{retrieveResult.evidences.length} passage(s) retenu(s)</Badge>
                <span>{retrieveResult.duration_ms.toFixed(0)} ms</span>
                {retrieveResult.filtered_out_low_score > 0 ? (
                  <span>· {retrieveResult.filtered_out_low_score} filtré(s) hors-seuil</span>
                ) : null}
              </div>

              {retrieveResult.warnings.map((w, idx) => (
                <Alert key={idx} tone="warning">
                  {w}
                </Alert>
              ))}

              {retrieveResult.evidences.length === 0 ? (
                <Alert tone="info">Aucun passage suffisamment pertinent trouvé pour cette requête.</Alert>
              ) : (
                <ul className="space-y-2">
                  {retrieveResult.evidences.map((hit) => (
                    <li key={hit.chunk_uid} className="rounded-control border border-line bg-canvas/40 p-3 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone="ai" dot={false}>
                            {hit.citation_id}
                          </Badge>
                          <span className="font-medium text-ink">{hit.document_name}</span>
                          <span className="text-xs text-muted">
                            p. {hit.page_start}
                            {hit.page_end !== hit.page_start ? `–${hit.page_end}` : ""}
                          </span>
                        </div>
                        <span className="font-mono text-xs text-muted">
                          score {hit.score_final.toFixed(3)} (sem {hit.score_semantic.toFixed(2)} / lex{" "}
                          {hit.score_lexical.toFixed(2)})
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-ink">{hit.excerpt}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}
        </div>
      </Panel>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Onglet 3 : Rédaction & Édition des 9 sections (C.4 / C.5)                  */
/* -------------------------------------------------------------------------- */

export function ProposalEditorTab({
  proposal,
  onProposalUpdated,
}: {
  proposal: ProposalDetail;
  onProposalUpdated: () => void;
}) {
  const pushToast = usePushToast();
  const [selectedKey, setSelectedKey] = useState<ProposalSectionKey>(
    proposal.sections[0]?.section_key ?? "presentation_entreprise",
  );
  const currentSection: ProposalSection | undefined =
    proposal.sections.find((s) => s.section_key === selectedKey) ?? proposal.sections[0];

  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [instructions, setInstructions] = useState("");
  const [instructionsError, setInstructionsError] = useState<string | undefined>(undefined);
  const [generatingKey, setGeneratingKey] = useState<ProposalSectionKey | null>(null);
  const [generatingAll, setGeneratingAll] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [saving, setSaving] = useState(false);
  const [overwriteConfirm, setOverwriteConfirm] = useState<ProposalSectionKey | null>(null);

  const isGenerating = generatingKey !== null || generatingAll;

  useEffect(() => {
    if (!isGenerating) return;
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isGenerating]);

  const editorValue =
    currentSection !== undefined
      ? (drafts[currentSection.section_key] ?? currentSection.content_markdown)
      : "";
  const isDirty =
    currentSection !== undefined &&
    drafts[currentSection.section_key] !== undefined &&
    drafts[currentSection.section_key] !== currentSection.content_markdown;

  const triggerGenerate = async (sectionKey: ProposalSectionKey, forceOverwrite = false) => {
    if (isGenerating) return;
    const trimmedInstructions = instructions.trim();
    if (trimmedInstructions.length > MAX_USER_INSTRUCTIONS) {
      setInstructionsError(`Maximum ${MAX_USER_INSTRUCTIONS} caractères (${trimmedInstructions.length} saisis).`);
      return;
    }
    setInstructionsError(undefined);
    setElapsedSec(0);
    setGeneratingKey(sectionKey);
    try {
      const updated = await api.generateProposalSection(proposal.id, sectionKey, {
        force_overwrite: forceOverwrite,
        user_instructions: trimmedInstructions || undefined,
      });
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[sectionKey];
        return next;
      });
      const totalMs =
        typeof updated.generation_meta?.total_ms === "number" ? updated.generation_meta.total_ms : null;
      const durationLabel = totalMs ? ` · ${(totalMs / 1000).toFixed(1)} s` : "";
      pushToast(
        updated.status === "skeleton_no_evidence" ? "info" : "success",
        `Section « ${updated.title} » générée`,
        updated.status === "skeleton_no_evidence"
          ? "Aucune preuve suffisante dans le corpus : des balises [INFORMATION MANQUANTE] ont été insérées."
          : `${updated.sources_json?.length ?? 0} source(s) citée(s)${durationLabel}.`,
      );
      onProposalUpdated();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setOverwriteConfirm(sectionKey);
      } else {
        if (err instanceof ApiError && err.fieldErrors.user_instructions) {
          setInstructionsError(err.fieldErrors.user_instructions);
        }
        pushToast("error", "Génération impossible", errorMessage(err, "Vérifiez la configuration du LLM (Ollama)."));
      }
    } finally {
      setGeneratingKey(null);
    }
  };

  const triggerGenerateAll = async () => {
    if (isGenerating) return;
    setElapsedSec(0);
    setGeneratingAll(true);
    try {
      await api.generateAllProposalSections(proposal.id, { force_overwrite: false, async_mode: false });
      setDrafts({});
      pushToast("success", "Mémoire généré", "Toutes les sections non modifiées manuellement ont été générées.");
      onProposalUpdated();
    } catch (err) {
      pushToast("error", "Génération globale impossible", errorMessage(err, "Erreur lors de la génération."));
    } finally {
      setGeneratingAll(false);
    }
  };

  const onSaveSection = async () => {
    if (!currentSection) return;
    setSaving(true);
    try {
      await api.editProposalSection(proposal.id, currentSection.section_key, editorValue);
      setDrafts((prev) => {
        const next = { ...prev };
        delete next[currentSection.section_key];
        return next;
      });
      pushToast("success", "Modifications enregistrées", `Section « ${currentSection.title} » sauvegardée.`);
      onProposalUpdated();
    } catch (err) {
      pushToast("error", "Enregistrement impossible", errorMessage(err, "Impossible de sauvegarder la section."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-panel border border-line bg-white px-5 py-3.5">
        <div>
          <p className="text-sm font-semibold text-ink">{proposal.title}</p>
          <p className="text-xs text-muted">
            Version courante : v{proposal.current_version} · {proposal.sections.length} sections réglementaires
          </p>
        </div>
        <Button
          size="sm"
          variant="primary"
          loading={generatingAll}
          disabled={isGenerating}
          icon={<Sparkles className="size-4" />}
          onClick={triggerGenerateAll}
        >
          Générer toutes les sections
        </Button>
      </div>

      {isGenerating ? (
        <Alert tone="info" title={`Génération IA en cours… (${elapsedSec} s)`}>
          Recherche RAG hybride + rédaction par le modèle local Ollama. Merci de ne pas relancer la génération avant la
          fin du traitement.
        </Alert>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[270px_1fr]">
        <Panel className="self-start">
          <PanelHeader title="Plan du mémoire (9 sections)" />
          <nav aria-label="Sections du mémoire technique" className="divide-y divide-line">
            {proposal.sections.map((section) => {
              const active = section.section_key === currentSection?.section_key;
              const badge = SECTION_STATUS_MAP[section.status] ?? { label: section.status, tone: "muted" as BadgeTone };
              return (
                <button
                  key={section.section_key}
                  type="button"
                  onClick={() => setSelectedKey(section.section_key)}
                  className={cn(
                    "flex w-full flex-col gap-1 px-4 py-3 text-left transition-colors",
                    active ? "bg-royal-50/70" : "hover:bg-canvas/70",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-marine-700">Section {section.order_index}</span>
                    <Badge tone={badge.tone} dot={false}>
                      {badge.label}
                    </Badge>
                  </div>
                  <span className="text-sm font-medium text-ink">{section.title}</span>
                </button>
              );
            })}
          </nav>
        </Panel>

        {currentSection ? (
          <div className="space-y-4">
            <Panel>
              <PanelHeader
                title={`${currentSection.order_index}. ${currentSection.title}`}
                description={
                  currentSection.is_edited
                    ? "Modifiée manuellement — protégée contre l’écrasement automatique."
                    : "Contenu généré à partir du corpus entreprise et des exigences Module B."
                }
                action={
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={generatingKey === currentSection.section_key}
                      disabled={isGenerating}
                      icon={<Sparkles className="size-4" />}
                      onClick={() => triggerGenerate(currentSection.section_key, false)}
                    >
                      {generatingKey === currentSection.section_key ? `Génération (${elapsedSec} s)…` : "Générer cette section"}
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      loading={saving}
                      disabled={!isDirty}
                      icon={<Save className="size-4" />}
                      onClick={onSaveSection}
                    >
                      Enregistrer
                    </Button>
                  </div>
                }
              />

              <div className="space-y-4 p-5">
                <TextAreaField
                  label="Consignes complémentaires pour la régénération (optionnel)"
                  rows={3}
                  maxLength={MAX_USER_INSTRUCTIONS}
                  hint={`${instructions.length} / ${MAX_USER_INSTRUCTIONS} caractères`}
                  error={instructionsError}
                  placeholder="Ex : Insister sur l’expérience en marché public de Rabat et détailler les jalons."
                  value={instructions}
                  onChange={(e) => {
                    setInstructions(e.target.value);
                    if (instructionsError) setInstructionsError(undefined);
                  }}
                />

                <TextAreaField
                  label="Contenu Markdown de la section"
                  rows={14}
                  value={editorValue}
                  onChange={(e) =>
                    setDrafts((prev) => ({ ...prev, [currentSection.section_key]: e.target.value }))
                  }
                  placeholder="Cliquez sur « Générer cette section » ou rédigez directement le contenu…"
                  className="font-mono text-[13px] leading-relaxed"
                />
              </div>
            </Panel>

            <div className="grid gap-4 md:grid-cols-2">
              <Panel>
                <PanelHeader
                  title="Sources citées [S1..Sn]"
                  description="Passages du corpus utilisés pour ancrer cette section."
                />
                <div className="p-4">
                  {!currentSection.sources_json || currentSection.sources_json.length === 0 ? (
                    <p className="text-xs text-muted">Aucune source associée à cette section pour le moment.</p>
                  ) : (
                    <ul className="space-y-2">
                      {currentSection.sources_json.map((src) => (
                        <li key={src.citation_id} className="rounded-control border border-line bg-canvas/40 p-2.5 text-xs">
                          <div className="flex items-center gap-2 font-semibold text-ink">
                            <Badge tone="ai" dot={false}>
                              {src.citation_id}
                            </Badge>
                            <span className="truncate">{src.document_name}</span>
                            <span className="text-muted">p. {src.page_start}</span>
                          </div>
                          <p className="mt-1 line-clamp-3 text-muted">{src.excerpt}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </Panel>

              <Panel>
                <PanelHeader
                  title="Informations manquantes"
                  description="Éléments non trouvés dans le corpus et à compléter par l’équipe."
                />
                <div className="p-4">
                  {!currentSection.missing_info || currentSection.missing_info.length === 0 ? (
                    <p className="text-xs text-ok">Aucune balise [INFORMATION MANQUANTE] détectée dans cette section.</p>
                  ) : (
                    <ul className="space-y-2">
                      {currentSection.missing_info.map((item, idx) => (
                        <li
                          key={idx}
                          className="rounded-control border border-warn/30 bg-warn-soft/60 p-2.5 text-xs text-[#5f3f00]"
                        >
                          {item.text}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </Panel>
            </div>
          </div>
        ) : null}
      </div>

      <ConfirmDialog
        open={overwriteConfirm !== null}
        onClose={() => setOverwriteConfirm(null)}
        onConfirm={() => {
          if (overwriteConfirm) void triggerGenerate(overwriteConfirm, true);
        }}
        title="Écraser vos modifications manuelles ?"
        confirmLabel="Écraser et régénérer"
        danger
      >
        Cette section a été modifiée manuellement. Souhaitez-vous vraiment la régénérer et remplacer votre texte actuel ?
      </ConfirmDialog>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Onglet 4 : Contrôle qualité & anti-hallucination (C.6)                     */
/* -------------------------------------------------------------------------- */

export function VerificationTab({
  proposal,
  onVerified,
}: {
  proposal: ProposalDetail;
  onVerified: (report: VerificationReport) => void;
}) {
  const pushToast = usePushToast();
  const [running, setRunning] = useState(false);
  const report = proposal.latest_verification;

  const onRunVerify = async () => {
    setRunning(true);
    try {
      const res = await api.verifyProposal(proposal.id, { use_llm: false });
      pushToast(
        "success",
        "Contrôle qualité terminé",
        `Couverture : ${Math.round(res.coverage_score)} % · Fidélité : ${Math.round(res.faithfulness_score)} %.`,
      );
      onVerified(res);
    } catch (err) {
      pushToast("error", "Vérification impossible", errorMessage(err, "Erreur lors du contrôle qualité."));
    } finally {
      setRunning(false);
    }
  };

  return (
    <Panel>
      <PanelHeader
        title="Contrôle qualité & anti-hallucination (C.6)"
        description="Vérification de la couverture des exigences DCE, des citations [S1..Sn] et des chiffres."
        action={
          <Button
            size="sm"
            variant="primary"
            loading={running}
            icon={<ShieldCheck className="size-4" />}
            onClick={onRunVerify}
          >
            Vérifier le mémoire
          </Button>
        }
      />

      <div className="space-y-5 p-5">
        {!report ? (
          <EmptyState
            icon={<ShieldCheck className="size-6" />}
            title="Aucun rapport de vérification"
          >
            Lancez le contrôle qualité pour mesurer la couverture des exigences Module B et détecter toute affirmation non sourcée.
          </EmptyState>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-control border border-line bg-canvas/50 p-4">
                <p className="text-xs font-medium text-muted">Couverture DCE</p>
                <p className="mt-1 text-2xl font-bold text-ink">{Math.round(report.coverage_score)} %</p>
              </div>
              <div className="rounded-control border border-line bg-canvas/50 p-4">
                <p className="text-xs font-medium text-muted">Score de fidélité</p>
                <p className="mt-1 text-2xl font-bold text-ink">{Math.round(report.faithfulness_score)} %</p>
              </div>
              <div className="rounded-control border border-line bg-canvas/50 p-4">
                <p className="text-xs font-medium text-muted">Affirmations non sourcées</p>
                <p className="mt-1 text-2xl font-bold text-ink">{report.unsupported_claims?.length ?? 0}</p>
              </div>
            </div>

            {report.warnings && report.warnings.length > 0 ? (
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-ink">Alertes de relecture</h3>
                {report.warnings.map((w, idx) => (
                  <Alert
                    key={idx}
                    tone={w.severity === "high" ? "error" : w.severity === "medium" ? "warning" : "info"}
                    title={w.section_key ? `${w.code} (${w.section_key})` : w.code}
                  >
                    {w.message}
                  </Alert>
                ))}
              </div>
            ) : null}

            {report.unsupported_claims && report.unsupported_claims.length > 0 ? (
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-ink">Affirmations non étayées par les sources</h3>
                <ul className="divide-y divide-line rounded-control border border-danger/25 bg-danger-soft/40">
                  {report.unsupported_claims.map((claim, idx) => (
                    <li key={idx} className="space-y-1 p-3 text-xs">
                      <div className="flex items-center gap-2">
                        <Badge tone={claim.severity === "high" ? "danger" : "warning"} dot={false}>
                          {claim.claim_type}
                        </Badge>
                        <span className="font-mono text-muted">{claim.section_key}</span>
                      </div>
                      <p className="font-medium text-ink">« {claim.claim_text} »</p>
                      <p className="text-muted">{claim.reason}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <Alert tone="success" title="Aucune hallucination détectée">
                Toutes les affirmations vérifiées sont appuyées par le corpus entreprise.
              </Alert>
            )}

            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <CheckCircle2 className="size-4 text-ok" />
                  Exigences couvertes ({report.covered_requirements?.length ?? 0})
                </h3>
                <ul className="space-y-1.5 text-xs">
                  {(report.covered_requirements ?? []).map((req) => (
                    <li key={req.requirement_id} className="rounded-control border border-line bg-white p-2.5">
                      <span className="font-mono font-semibold text-ok">{req.requirement_id}</span> — {req.text}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  <AlertTriangle className="size-4 text-warn" />
                  Exigences partielles ou non couvertes (
                  {(report.partial_requirements?.length ?? 0) + (report.uncovered_requirements?.length ?? 0)})
                </h3>
                <ul className="space-y-1.5 text-xs">
                  {[...(report.partial_requirements ?? []), ...(report.uncovered_requirements ?? [])].map((req) => (
                    <li key={req.requirement_id} className="rounded-control border border-warn/30 bg-warn-soft/50 p-2.5">
                      <span className="font-mono font-semibold text-[#5f3f00]">{req.requirement_id}</span> — {req.text}
                      <p className="mt-0.5 text-muted">{req.reason}</p>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </>
        )}
      </div>
    </Panel>
  );
}

/* -------------------------------------------------------------------------- */
/* Onglet 5 : Export DOCX & Historique des versions (C.7)                     */
/* -------------------------------------------------------------------------- */

export function ExportVersionsTab({
  proposal,
  versions,
  loading,
  error,
  onReload,
  onRestored,
}: {
  proposal: ProposalDetail;
  versions: ProposalVersion[];
  loading: boolean;
  error: ApiError | null;
  onReload: () => void;
  onRestored: () => void;
}) {
  const pushToast = usePushToast();
  const [label, setLabel] = useState("");
  const [exporting, setExporting] = useState(false);
  const [downloadingVersion, setDownloadingVersion] = useState<number | null>(null);
  const [restoreTarget, setRestoreTarget] = useState<ProposalVersion | null>(null);
  const [restoring, setRestoring] = useState(false);

  const onExport = async () => {
    setExporting(true);
    try {
      const created = await api.exportProposalDocx(proposal.id, {
        label: label.trim() || undefined,
        include_verification_summary: true,
      });
      setLabel("");
      pushToast(
        "success",
        `Version v${created.version_number} générée`,
        created.docx_size_bytes ? `Document Word prêt (${formatBytes(created.docx_size_bytes)}).` : "Document Word prêt.",
      );
      onReload();
    } catch (err) {
      pushToast("error", "Export Word impossible", errorMessage(err, "Erreur lors de la génération du DOCX."));
    } finally {
      setExporting(false);
    }
  };

  const onDownload = async (version: ProposalVersion) => {
    setDownloadingVersion(version.version_number);
    try {
      const blob = await api.downloadProposalVersion(proposal.id, version.version_number);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `memoire_technique_${proposal.id}_v${version.version_number}.docx`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      pushToast("error", "Téléchargement impossible", errorMessage(err, "Fichier DOCX introuvable."));
    } finally {
      setDownloadingVersion(null);
    }
  };

  const onConfirmRestore = async () => {
    if (!restoreTarget) return;
    setRestoring(true);
    try {
      await api.restoreProposalVersion(proposal.id, restoreTarget.version_number);
      pushToast(
        "success",
        `Version v${restoreTarget.version_number} restaurée`,
        "Les 9 sections du mémoire ont été rétablies.",
      );
      onRestored();
    } catch (err) {
      pushToast("error", "Restauration impossible", errorMessage(err, "Erreur lors de la restauration."));
    } finally {
      setRestoring(false);
      setRestoreTarget(null);
    }
  };

  return (
    <Panel>
      <PanelHeader
        title="Export Word (.docx) & Versions (C.7)"
        description="Générez un mémoire technique mis en page (page de garde, sommaire, annexes sources) et gérez vos versions."
      />
      <div className="space-y-5 p-5">
        <div className="flex flex-wrap items-end gap-3 rounded-control border border-line bg-canvas/60 p-4">
          <div className="min-w-[240px] flex-1">
            <TextField
              label="Libellé de version (optionnel)"
              placeholder="Ex : Version relue avant dépôt"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </div>
          <Button
            variant="primary"
            loading={exporting}
            icon={<FileDown className="size-4" />}
            onClick={onExport}
          >
            Exporter en Word (.docx)
          </Button>
        </div>

        {loading ? (
          <Skeleton className="h-32" />
        ) : error ? (
          <QueryError error={error} onRetry={onReload} />
        ) : versions.length === 0 ? (
          <EmptyState
            icon={<History className="size-6" />}
            title="Aucune version exportée"
          >
            Cliquez sur « Exporter en Word (.docx) » pour créer un instantané téléchargeable de votre mémoire technique.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-line rounded-control border border-line bg-white">
            {versions.map((ver) => (
              <li key={ver.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="info" dot={false}>
                      v{ver.version_number}
                    </Badge>
                    <span className="text-sm font-semibold text-ink">{ver.label ?? "Instantané mémoire technique"}</span>
                  </div>
                  <p className="mt-0.5 text-xs text-muted">
                    Créée le {formatDate(ver.created_at)}
                    {ver.docx_size_bytes ? ` · ${formatBytes(ver.docx_size_bytes)}` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={downloadingVersion === ver.version_number}
                    icon={<Download className="size-4" />}
                    onClick={() => onDownload(ver)}
                  >
                    Télécharger (.docx)
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    loading={restoring && restoreTarget?.id === ver.id}
                    icon={<RotateCcw className="size-4" />}
                    onClick={() => setRestoreTarget(ver)}
                  >
                    Restaurer
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog
        open={restoreTarget !== null}
        onClose={() => setRestoreTarget(null)}
        onConfirm={onConfirmRestore}
        title={restoreTarget ? `Restaurer la version v${restoreTarget.version_number} ?` : "Restaurer cette version ?"}
        confirmLabel="Restaurer"
        danger
      >
        Les 9 sections actuelles du mémoire seront remplacées par le contenu enregistré dans cette version.
      </ConfirmDialog>
    </Panel>
  );
}
