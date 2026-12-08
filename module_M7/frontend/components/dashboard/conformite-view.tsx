"use client";

import { useRef, useState, type ChangeEvent } from "react";
import { Download, FileCheck2, FileJson, ShieldCheck, Upload } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { Alert } from "@/components/ui/alert";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import type { ComplianceCheckResponse, ComplianceLigne } from "@/types/api";

const STATUT_BADGE: Record<ComplianceLigne["statut"], { label: string; tone: BadgeTone }> = {
  conforme: { label: "Conforme", tone: "success" },
  a_corriger: { label: "À corriger", tone: "danger" },
  manquante: { label: "Manquante", tone: "warning" },
  a_verifier: { label: "À vérifier", tone: "info" },
};

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function ConformiteView() {
  const { notify } = useToast();
  const dceRef = useRef<HTMLInputElement>(null);
  const justifsRef = useRef<HTMLInputElement>(null);

  const tendersQuery = useApiQuery((signal) => api.listTenders({ page_size: 100 }, signal), []);
  const tenders = tendersQuery.data?.items ?? [];

  const [tenderId, setTenderId] = useState<string>("");
  const [dceFile, setDceFile] = useState<File | null>(null);
  const [justifs, setJustifs] = useState<File[]>([]);
  const [busy, setBusy] = useState<"tender" | "upload" | "docx" | "pdf" | null>(null);
  const [result, setResult] = useState<ComplianceCheckResponse | null>(null);

  const effectiveTenderId = tenderId || (tenders[0] ? String(tenders[0].id) : "");

  const onCheckFromTender = async () => {
    if (!effectiveTenderId) return;
    setBusy("tender");
    try {
      const data = await api.complianceFromTender(Number(effectiveTenderId), justifs);
      setResult(data);
      notify({
        tone: "success",
        title: "Contrôle de conformité terminé",
        description: `${data.rapport.lignes_depot.length} pièce(s) au dépôt analysée(s).`,
      });
    } catch (err) {
      notify({
        tone: "error",
        title: "Contrôle impossible",
        description: err instanceof ApiError ? err.message : "Vérifiez que l’appel d’offres possède un snapshot Module B.",
      });
    } finally {
      setBusy(null);
    }
  };

  const onCheckUpload = async () => {
    if (!dceFile) return;
    setBusy("upload");
    try {
      const data = await api.complianceUpload(dceFile, justifs);
      setResult(data);
      notify({
        tone: "success",
        title: "Contrôle de conformité terminé",
        description: `${data.rapport.lignes_depot.length} pièce(s) au dépôt analysée(s).`,
      });
    } catch (err) {
      notify({
        tone: "error",
        title: "Contrôle impossible",
        description: err instanceof ApiError ? err.message : "Vérifiez le fichier result.json et les justificatifs.",
      });
    } finally {
      setBusy(null);
    }
  };

  const onDownload = async (kind: "docx" | "pdf") => {
    if (!result) return;
    setBusy(kind);
    try {
      const blob =
        kind === "docx"
          ? await api.complianceDownloadDocx(result.id)
          : await api.complianceDownloadPdf(result.id);
      triggerDownload(blob, `conformite_${result.id}.${kind}`);
    } catch (err) {
      notify({
        tone: "error",
        title: "Téléchargement impossible",
        description: err instanceof ApiError ? err.message : "Erreur lors de l’export du rapport.",
      });
    } finally {
      setBusy(null);
    }
  };

  const onJustifsSelected = (event: ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) setJustifs(Array.from(event.target.files));
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Conformité anti-rejet"
        description="Module E — Vérification des pièces exigées, validité fiscale/CNSS, caution provisoire et feuille de route."
        actions={<Badge tone="ai">Module E</Badge>}
      />

      <Panel>
        <PanelHeader
          title="1. Pièces justificatives de votre entreprise (PDF / images)"
          description="Ex : attestation_cnss.pdf, attestation_fiscale.pdf, caution_provisoire.pdf — analysées par OCR."
        />
        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <input
              ref={justifsRef}
              type="file"
              multiple
              accept=".pdf,.png,.jpg,.jpeg"
              className="sr-only"
              aria-label="Sélectionner les justificatifs entreprise"
              onChange={onJustifsSelected}
            />
            <Button variant="secondary" icon={<Upload className="size-4" />} onClick={() => justifsRef.current?.click()}>
              Sélectionner des justificatifs ({justifs.length})
            </Button>
            {justifs.length > 0 ? (
              <span className="text-xs text-muted">{justifs.map((f) => f.name).join(", ")}</span>
            ) : (
              <span className="text-xs text-muted">Optionnel : vous pouvez aussi vérifier le DCE seul pour obtenir la checklist.</span>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-3 rounded-control border border-line bg-canvas/50 p-4">
              <p className="text-sm font-semibold text-ink">Lancer depuis un appel d’offres M7 (Pont B → E)</p>
              {tendersQuery.loading ? (
                <Skeleton className="h-10" />
              ) : (
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <SelectField
                      label="Appel d’offres"
                      hideLabel
                      compact
                      value={effectiveTenderId}
                      onChange={(e) => setTenderId(e.target.value)}
                      disabled={tenders.length === 0}
                    >
                      {tenders.length === 0 ? (
                        <option value="">Aucun appel d’offres</option>
                      ) : (
                        tenders.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.reference ? `${t.reference} — ` : ""}
                            {t.title}
                          </option>
                        ))
                      )}
                    </SelectField>
                  </div>
                  <Button
                    variant="primary"
                    loading={busy === "tender"}
                    disabled={!effectiveTenderId}
                    icon={<ShieldCheck className="size-4" />}
                    onClick={onCheckFromTender}
                  >
                    Vérifier
                  </Button>
                </div>
              )}
            </div>

            <div className="space-y-3 rounded-control border border-line bg-canvas/50 p-4">
              <p className="text-sm font-semibold text-ink">Ou importer un result.json Module B</p>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={dceRef}
                  type="file"
                  accept=".json,application/json"
                  className="sr-only"
                  aria-label="Sélectionner result.json Module B"
                  onChange={(e) => setDceFile(e.target.files?.[0] ?? null)}
                />
                <Button variant="secondary" icon={<FileJson className="size-4" />} onClick={() => dceRef.current?.click()}>
                  {dceFile ? dceFile.name : "Choisir result.json"}
                </Button>
                <Button
                  variant="primary"
                  loading={busy === "upload"}
                  disabled={!dceFile}
                  icon={<FileCheck2 className="size-4" />}
                  onClick={onCheckUpload}
                >
                  Contrôler
                </Button>
              </div>
            </div>
          </div>
        </div>
      </Panel>

      {!result ? (
        <Panel className="p-8">
          <EmptyState icon={<ShieldCheck className="size-6" />} title="Aucun contrôle de conformité exécuté">
            Choisissez un appel d’offres analysé par le Module B (ou importez result.json) puis lancez le contrôle.
          </EmptyState>
        </Panel>
      ) : (
        <div className="space-y-6">
          <Panel>
            <PanelHeader
              title={`Synthèse conformité${result.rapport.reference ? ` — ${result.rapport.reference}` : ""}`}
              description={`Référentiel v${result.rapport.version_referentiel}${result.rapport.date_limite_remise ? ` · Remise : ${result.rapport.date_limite_remise}` : ""}`}
              action={
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" loading={busy === "docx"} icon={<Download className="size-4" />} onClick={() => onDownload("docx")}>
                    Rapport .docx
                  </Button>
                  <Button size="sm" variant="primary" loading={busy === "pdf"} icon={<Download className="size-4" />} onClick={() => onDownload("pdf")}>
                    Rapport .pdf
                  </Button>
                </div>
              }
            />
            <div className="space-y-4 p-5">
              <div className="flex flex-wrap gap-2">
                {Object.entries(result.rapport.resume).map(([k, v]) => (
                  <Badge key={k} tone={k === "conforme" ? "success" : k === "a_corriger" ? "danger" : k === "manquante" ? "warning" : "info"}>
                    {k} : {v}
                  </Badge>
                ))}
              </div>

              {result.fichiers_non_reconnus.length > 0 ? (
                <Alert tone="warning" title="Fichiers non reconnus">
                  {result.fichiers_non_reconnus.join(", ")}
                </Alert>
              ) : null}

              <ul className="divide-y divide-line rounded-control border border-line bg-white">
                {result.rapport.lignes_depot.map((line, idx) => {
                  const st = STATUT_BADGE[line.statut];
                  return (
                    <li key={idx} className="space-y-1 p-3.5 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-ink">{line.piece.intitule_dce}</span>
                        <div className="flex items-center gap-2">
                          <Badge tone="neutral" dot={false}>
                            {line.piece.dossier}
                          </Badge>
                          <Badge tone={st.tone}>{st.label}</Badge>
                        </div>
                      </div>
                      {line.motif ? <p className="text-xs text-muted">{line.motif}</p> : null}
                      {line.validite?.motif ? <p className="text-xs text-muted">Validité : {line.validite.motif}</p> : null}
                      {line.caution?.motifs?.length ? (
                        <p className="text-xs text-danger">Caution : {line.caution.motifs.join(" · ")}</p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </div>
          </Panel>

          {result.feuille_route.length > 0 ? (
            <Panel>
              <PanelHeader title={`Feuille de route priorisée (${result.feuille_route.length} actions)`} />
              <ul className="divide-y divide-line p-5 text-sm">
                {result.feuille_route.map((step, idx) => (
                  <li key={idx} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                    <div>
                      <p className="font-medium text-ink">
                        #{step.priorite} — {step.piece}
                      </p>
                      <p className="text-xs text-muted">{step.action}</p>
                    </div>
                    {step.echeance_conseillee ? (
                      <Badge tone={step.risque_retard ? "danger" : "info"} dot={false}>
                        Échéance : {step.echeance_conseillee}
                      </Badge>
                    ) : null}
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}
        </div>
      )}
    </div>
  );
}
