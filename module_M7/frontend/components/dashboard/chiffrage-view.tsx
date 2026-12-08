"use client";

import { useRef, useState, type ChangeEvent } from "react";
import { Calculator, FileSpreadsheet, Play, TrendingDown } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { Alert } from "@/components/ui/alert";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { SelectField, TextField } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, api } from "@/lib/api";
import { useApiQuery } from "@/lib/hooks/use-api-query";
import { formatMAD } from "@/lib/utils";
import type { ChiffrageAnalyseResponse } from "@/types/api";

function alertTone(niveau: string): BadgeTone {
  const n = niveau.toUpperCase();
  if (n === "ERROR" || n === "CRITICAL") return "danger";
  if (n === "WARNING") return "warning";
  return "info";
}

export function ChiffrageView() {
  const { notify } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const tendersQuery = useApiQuery((signal) => api.listTenders({ page_size: 100 }, signal), []);
  const tenders = tendersQuery.data?.items ?? [];

  const [tenderId, setTenderId] = useState<string>("");
  const [remisePct, setRemisePct] = useState<string>("0");
  const [tvaPct, setTvaPct] = useState<string>("20");
  const [estimationHt, setEstimationHt] = useState<string>("");
  const [busy, setBusy] = useState<"file" | "tender" | null>(null);
  const [result, setResult] = useState<ChiffrageAnalyseResponse | null>(null);

  const effectiveTenderId = tenderId || (tenders[0] ? String(tenders[0].id) : "");

  const onFileUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy("file");
    try {
      const data = await api.chiffrageImportAndAnalyze(file, {
        remise_globale_pct: Number(remisePct) || 0,
        tva_taux_defaut: Number(tvaPct) || 20,
        estimation_acheteur_ht: estimationHt ? Number(estimationHt) : undefined,
      });
      setResult(data);
      notify({
        tone: "success",
        title: "Chiffrage calculé",
        description: `${data.chiffrage.lignes.length} ligne(s) analysée(s) — Total TTC : ${formatMAD(data.chiffrage.total_ttc)}.`,
      });
    } catch (err) {
      notify({
        tone: "error",
        title: "Analyse BPU impossible",
        description: err instanceof ApiError ? err.message : "Vérifiez le format du fichier (XLSX, CSV, PDF, JSON).",
      });
    } finally {
      setBusy(null);
    }
  };

  const onAnalyzeTender = async () => {
    if (!effectiveTenderId) return;
    setBusy("tender");
    try {
      const data = await api.chiffrageFromTender(Number(effectiveTenderId), {
        remise_globale_pct: Number(remisePct) || 0,
        tva_taux_defaut: Number(tvaPct) || 20,
      });
      setResult(data);
      notify({
        tone: "success",
        title: "Chiffrage Module B -> D terminé",
        description: `${data.chiffrage.lignes.length} poste(s) chiffré(s).`,
      });
    } catch (err) {
      notify({
        tone: "error",
        title: "Chiffrage depuis le DCE impossible",
        description: err instanceof ApiError ? err.message : "Importez d’abord le result.json Module B sur cet AO.",
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chiffrage & Devis Intelligent"
        description="Module D — Calcul BPU/DQE, comparaison référentiel, seuils réglementaires et simulation de scénarios."
        actions={<Badge tone="ai">Module D</Badge>}
      />

      <Panel>
        <PanelHeader
          title="Paramètres et source du bordereau des prix"
          description="Analysez un fichier BPU/DQE (Excel, CSV, PDF, JSON) ou directement le BPU extrait par le Module B."
        />
        <div className="space-y-4 p-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <TextField
              label="Remise globale (%)"
              type="number"
              min="0"
              max="100"
              step="0.5"
              value={remisePct}
              onChange={(e) => setRemisePct(e.target.value)}
            />
            <TextField
              label="TVA par défaut (%)"
              type="number"
              min="0"
              max="100"
              step="1"
              value={tvaPct}
              onChange={(e) => setTvaPct(e.target.value)}
            />
            <TextField
              label="Estimation acheteur HT (MAD, optionnel)"
              type="number"
              min="0"
              placeholder="Ex : 1250000"
              value={estimationHt}
              onChange={(e) => setEstimationHt(e.target.value)}
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="flex flex-col justify-between gap-3 rounded-control border border-line bg-canvas/50 p-4">
              <div>
                <p className="text-sm font-semibold text-ink">1. Importer un fichier BPU / DQE</p>
                <p className="text-xs text-muted">Formats pris en charge : .xlsx, .csv, .pdf, .json</p>
              </div>
              <div>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".xlsx,.csv,.pdf,.json"
                  className="sr-only"
                  aria-label="Importer un fichier BPU ou DQE"
                  onChange={onFileUpload}
                />
                <Button
                  variant="primary"
                  loading={busy === "file"}
                  icon={<FileSpreadsheet className="size-4" />}
                  onClick={() => fileRef.current?.click()}
                >
                  Importer et analyser
                </Button>
              </div>
            </div>

            <div className="flex flex-col justify-between gap-3 rounded-control border border-line bg-canvas/50 p-4">
              <div>
                <p className="text-sm font-semibold text-ink">2. Analyser depuis un appel d’offres (Pont B → D)</p>
                <p className="text-xs text-muted">Utilise le BPU/DQE déjà importé dans le snapshot Module B.</p>
              </div>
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
                    variant="secondary"
                    loading={busy === "tender"}
                    disabled={!effectiveTenderId}
                    icon={<Play className="size-4" />}
                    onClick={onAnalyzeTender}
                  >
                    Chiffrer
                  </Button>
                </div>
              )}
            </div>
          </div>
        </div>
      </Panel>

      {!result ? (
        <Panel className="p-8">
          <EmptyState icon={<Calculator className="size-6" />} title="Aucun chiffrage exécuté">
            Importez un fichier BPU/DQE ou sélectionnez un appel d’offres analysé par le Module B pour lancer le calcul.
          </EmptyState>
        </Panel>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-4">
            <div className="rounded-control border border-line bg-white p-4">
              <p className="text-xs text-muted">Total HT net</p>
              <p className="mt-1 text-xl font-bold text-ink">{formatMAD(result.chiffrage.total_ht_net)}</p>
            </div>
            <div className="rounded-control border border-line bg-white p-4">
              <p className="text-xs text-muted">TVA</p>
              <p className="mt-1 text-xl font-bold text-ink">{formatMAD(result.chiffrage.total_tva)}</p>
            </div>
            <div className="rounded-control border border-line bg-white p-4">
              <p className="text-xs text-muted">Total TTC</p>
              <p className="mt-1 text-xl font-bold text-ink">{formatMAD(result.chiffrage.total_ttc)}</p>
            </div>
            <div className="rounded-control border border-line bg-white p-4">
              <p className="text-xs text-muted">Conformité seuils</p>
              <div className="mt-1.5">
                <Badge tone={result.seuils_reglementaires.conforme ? "success" : "danger"}>
                  {result.seuils_reglementaires.conforme ? "Conforme" : "Alerte seuil"}
                </Badge>
              </div>
              <p className="mt-1 text-xs text-muted">{result.seuils_reglementaires.procedure_recommandee}</p>
            </div>
          </div>

          {result.seuils_reglementaires.alertes.length > 0 ? (
            <Panel>
              <PanelHeader title="Alertes seuils réglementaires" />
              <div className="space-y-2 p-5">
                {result.seuils_reglementaires.alertes.map((a, idx) => (
                  <Alert
                    key={idx}
                    tone={a.niveau.toUpperCase() === "ERROR" ? "error" : a.niveau.toUpperCase() === "WARNING" ? "warning" : "info"}
                    title={`${a.nom} (${a.limite})`}
                  >
                    {a.message}
                  </Alert>
                ))}
              </div>
            </Panel>
          ) : null}

          <Panel>
            <PanelHeader
              title="Simulation de scénarios tarifaires"
              description={result.simulation_scenarios.raison_recommandation || "Comparaison des stratégies de prix."}
              action={
                result.simulation_scenarios.scenario_recommande ? (
                  <Badge tone="success">Recommandé : {result.simulation_scenarios.scenario_recommande}</Badge>
                ) : null
              }
            />
            <div className="overflow-x-auto p-5">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line text-xs text-muted">
                  <tr>
                    <th className="py-2 pr-4">Scénario</th>
                    <th className="py-2 pr-4">Total HT net</th>
                    <th className="py-2 pr-4">Total TTC</th>
                    <th className="py-2 pr-4">Écart vs base</th>
                    <th className="py-2">Seuils</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {result.simulation_scenarios.scenarios.map((sc) => (
                    <tr key={sc.nom}>
                      <td className="py-2.5 pr-4 font-medium text-ink">
                        <div className="flex items-center gap-2">
                          <TrendingDown className="size-3.5 text-royal-600" />
                          <span>{sc.nom}</span>
                        </div>
                        <p className="text-xs text-muted">{sc.description}</p>
                      </td>
                      <td className="py-2.5 pr-4 tabular-nums">{formatMAD(sc.total_ht_net)}</td>
                      <td className="py-2.5 pr-4 tabular-nums font-semibold">{formatMAD(sc.total_ttc)}</td>
                      <td className="py-2.5 pr-4 tabular-nums">{sc.ecart_vs_base_pct.toFixed(1)} %</td>
                      <td className="py-2.5">
                        <Badge tone={sc.est_conforme_seuils ? "success" : "danger"} dot={false}>
                          {sc.est_conforme_seuils ? "OK" : `${sc.nb_alertes_critiques} alerte(s)`}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel>
            <PanelHeader
              title={`Détail des postes (${result.chiffrage.lignes.length})`}
              description={`Couverture référentiel prix : ${result.comparaison_reference.taux_couverture_pct.toFixed(1)} %`}
            />
            <div className="max-h-96 overflow-auto p-5">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-line text-muted">
                  <tr>
                    <th className="py-2 pr-3">N°</th>
                    <th className="py-2 pr-3">Désignation</th>
                    <th className="py-2 pr-3">Qté</th>
                    <th className="py-2 pr-3">P.U. HT</th>
                    <th className="py-2 text-right">Montant HT</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {result.chiffrage.lignes.slice(0, 100).map((ln, idx) => (
                    <tr key={`${ln.numero_prix}-${idx}`}>
                      <td className="py-2 pr-3 font-mono">{ln.numero_prix}</td>
                      <td className="py-2 pr-3 text-ink">{ln.designation}</td>
                      <td className="py-2 pr-3 tabular-nums">
                        {ln.quantite} {ln.unite}
                      </td>
                      <td className="py-2 pr-3 tabular-nums">{formatMAD(ln.prix_unitaire_ht)}</td>
                      <td className="py-2 text-right tabular-nums font-medium">{formatMAD(ln.montant_ht)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          {result.chiffrage.anomalies.length > 0 ? (
            <Panel>
              <PanelHeader title={`Anomalies détectées (${result.chiffrage.anomalies.length})`} />
              <ul className="divide-y divide-line p-5 text-xs">
                {result.chiffrage.anomalies.map((an, idx) => (
                  <li key={idx} className="flex items-center gap-2 py-2">
                    <Badge tone={alertTone(an.niveau)} dot={false}>
                      {an.type_anomalie}
                    </Badge>
                    <span className="text-ink">{an.message}</span>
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
