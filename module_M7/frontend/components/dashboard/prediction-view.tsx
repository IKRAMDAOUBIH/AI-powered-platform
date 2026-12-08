"use client";

import { useState } from "react";
import { Building2, Search, TrendingUp, Users } from "lucide-react";
import { useToast } from "@/components/providers/toast-provider";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectField, TextField } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Tabs } from "@/components/ui/tabs";
import { ApiError, api } from "@/lib/api";
import { formatMAD } from "@/lib/utils";
import type { BuyerStatsResponse, CompetitorsResponse, PredictionResponse } from "@/types/api";

type PredTab = "predict" | "buyers" | "competitors";

export function PredictionView() {
  const { notify } = useToast();
  const [tab, setTab] = useState<PredTab>("predict");

  // Onglet 1 : Prédiction
  const [categorie, setCategorie] = useState<"travaux" | "fournitures" | "services">("travaux");
  const [prixPropose, setPrixPropose] = useState("950000");
  const [estimation, setEstimation] = useState("1000000");
  const [nbOffres, setNbOffres] = useState("4");
  const [acheteur, setAcheteur] = useState("");
  const [aoParticipes, setAoParticipes] = useState("5");
  const [aoGagnes, setAoGagnes] = useState("2");
  const [predLoading, setPredLoading] = useState(false);
  const [predResult, setPredResult] = useState<PredictionResponse | null>(null);

  // Onglet 2 : Acheteurs
  const [buyerQuery, setBuyerQuery] = useState("");
  const [buyerLoading, setBuyerLoading] = useState(false);
  const [buyerStats, setBuyerStats] = useState<BuyerStatsResponse | null>(null);

  // Onglet 3 : Concurrents
  const [compCat, setCompCat] = useState<string>("");
  const [compLoading, setCompLoading] = useState(false);
  const [compData, setCompData] = useState<CompetitorsResponse | null>(null);

  const onPredict = async () => {
    setPredLoading(true);
    try {
      const res = await api.predictionPredict({
        categorie,
        prix_propose: Number(prixPropose),
        estimation: estimation ? Number(estimation) : null,
        nb_offres_suppose: nbOffres ? Number(nbOffres) : null,
        acheteur: acheteur.trim() || null,
        entreprise: { ao_participes: Number(aoParticipes) || 0, ao_gagnes: Number(aoGagnes) || 0 },
      });
      setPredResult(res);
    } catch (err) {
      notify({
        tone: "error",
        title: "Prédiction impossible",
        description: err instanceof ApiError ? err.message : "Vérifiez les paramètres numériques.",
      });
    } finally {
      setPredLoading(false);
    }
  };

  const onSearchBuyer = async () => {
    if (!buyerQuery.trim()) return;
    setBuyerLoading(true);
    try {
      const res = await api.predictionBuyerStats(buyerQuery.trim());
      setBuyerStats(res);
    } catch (err) {
      setBuyerStats(null);
      notify({
        tone: "info",
        title: "Acheteur non trouvé ou ambigu",
        description: err instanceof ApiError ? err.message : "Précisez le nom de l’acheteur public.",
      });
    } finally {
      setBuyerLoading(false);
    }
  };

  const onLoadCompetitors = async () => {
    setCompLoading(true);
    try {
      const cat = compCat ? (compCat as "fournitures" | "services" | "travaux") : undefined;
      const res = await api.predictionCompetitors(cat);
      setCompData(res);
    } catch (err) {
      notify({
        tone: "error",
        title: "Chargement impossible",
        description: err instanceof ApiError ? err.message : "Impossible de récupérer les concurrents.",
      });
    } finally {
      setCompLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Intelligence Stratégique & Prédiction"
        description="Module F — Probabilité de gain (modèle ML entraîné sur PV réels), statistiques acheteurs et concurrents."
        actions={<Badge tone="ai">Module F</Badge>}
      />

      <Panel className="px-5 pt-2">
        <Tabs
          label="Vues du Module F"
          value={tab}
          onChange={(v) => setTab(v as PredTab)}
          tabs={[
            { id: "predict", label: "1. Prédiction de gain" },
            { id: "buyers", label: "2. Statistiques acheteur" },
            { id: "competitors", label: "3. Concurrents récurrents" },
          ]}
        />
      </Panel>

      {tab === "predict" ? (
        <div className="space-y-6">
          <Panel>
            <PanelHeader
              title="Paramètres de votre offre"
              description="Estime la probabilité d’attribution selon le prix, l’estimation, la concurrence et votre historique."
            />
            <div className="space-y-4 p-5">
              <div className="grid gap-4 sm:grid-cols-3">
                <SelectField
                  label="Catégorie"
                  value={categorie}
                  onChange={(e) => setCategorie(e.target.value as "travaux" | "fournitures" | "services")}
                >
                  <option value="travaux">Travaux</option>
                  <option value="fournitures">Fournitures</option>
                  <option value="services">Services</option>
                </SelectField>
                <TextField
                  label="Prix proposé (MAD)"
                  type="number"
                  min="1"
                  value={prixPropose}
                  onChange={(e) => setPrixPropose(e.target.value)}
                />
                <TextField
                  label="Estimation acheteur (MAD)"
                  type="number"
                  min="1"
                  value={estimation}
                  onChange={(e) => setEstimation(e.target.value)}
                />
                <TextField
                  label="Nb d’offres concurrentes attendu"
                  type="number"
                  min="2"
                  max="200"
                  value={nbOffres}
                  onChange={(e) => setNbOffres(e.target.value)}
                />
                <TextField
                  label="AO participés (historique)"
                  type="number"
                  min="0"
                  value={aoParticipes}
                  onChange={(e) => setAoParticipes(e.target.value)}
                />
                <TextField
                  label="AO gagnés (historique)"
                  type="number"
                  min="0"
                  value={aoGagnes}
                  onChange={(e) => setAoGagnes(e.target.value)}
                />
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[260px] flex-1">
                  <TextField
                    label="Acheteur public (optionnel)"
                    placeholder="Ex : Commune de Marrakech"
                    value={acheteur}
                    onChange={(e) => setAcheteur(e.target.value)}
                  />
                </div>
                <Button variant="primary" loading={predLoading} icon={<TrendingUp className="size-4" />} onClick={onPredict}>
                  Estimer la probabilité
                </Button>
              </div>
            </div>
          </Panel>

          {predResult ? (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-4">
                <div className="rounded-control border border-line bg-white p-4">
                  <p className="text-xs text-muted">Probabilité globale de gain</p>
                  <p className="mt-1 text-2xl font-bold text-royal-700">
                    {Math.round(predResult.probabilite_gagne * 100)} %
                  </p>
                </div>
                <div className="rounded-control border border-line bg-white p-4">
                  <p className="text-xs text-muted">Probabilité d’admission</p>
                  <p className="mt-1 text-xl font-bold text-ink">{Math.round(predResult.probabilite_admis * 100)} %</p>
                </div>
                <div className="rounded-control border border-line bg-white p-4">
                  <p className="text-xs text-muted">Gain si admis</p>
                  <p className="mt-1 text-xl font-bold text-ink">
                    {Math.round(predResult.probabilite_gagne_si_admis * 100)} %
                  </p>
                </div>
                <div className="rounded-control border border-line bg-white p-4">
                  <p className="text-xs text-muted">Confiance ({predResult.ao_apprentissage} AO)</p>
                  <div className="mt-1.5">
                    <Badge tone={predResult.confiance === "moyenne" ? "info" : "warning"}>{predResult.confiance}</Badge>
                  </div>
                </div>
              </div>

              {predResult.prix_gagnant_estime ? (
                <Alert tone="info" title="Repère prix gagnant estimé">
                  Médiane : <strong>{formatMAD(predResult.prix_gagnant_estime.prix_median)}</strong> (fourchette{" "}
                  {formatMAD(predResult.prix_gagnant_estime.fourchette[0])} –{" "}
                  {formatMAD(predResult.prix_gagnant_estime.fourchette[1])}, basé sur{" "}
                  {predResult.prix_gagnant_estime.lots_observes} lots).
                </Alert>
              ) : null}

              <div className="grid gap-4 md:grid-cols-2">
                <Panel>
                  <PanelHeader title="Scénarios de concurrence" />
                  <ul className="divide-y divide-line p-4 text-sm">
                    {predResult.scenarios.map((sc) => (
                      <li key={sc.nb_offres} className="flex items-center justify-between py-2">
                        <span>{sc.nb_offres} offres admises</span>
                        <span className="font-semibold tabular-nums">{Math.round(sc.probabilite_gagne * 100)} %</span>
                      </li>
                    ))}
                  </ul>
                </Panel>

                <Panel>
                  <PanelHeader title="Facteurs explicatifs" />
                  <ul className="divide-y divide-line p-4 text-sm">
                    {predResult.explication.map((ex, idx) => (
                      <li key={idx} className="flex items-center justify-between gap-2 py-2">
                        <span className="text-ink">{ex.facteur}</span>
                        <Badge tone={ex.effet_points >= 0 ? "success" : "warning"} dot={false}>
                          {ex.effet_points >= 0 ? "+" : ""}
                          {ex.effet_points.toFixed(1)} pts
                        </Badge>
                      </li>
                    ))}
                  </ul>
                </Panel>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {tab === "buyers" ? (
        <Panel>
          <PanelHeader
            title="Statistiques historiques d’un acheteur public"
            description="Données réelles issues des procès-verbaux d’ouverture des plis."
          />
          <div className="space-y-4 p-5">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[260px] flex-1">
                <TextField
                  label="Nom de l’acheteur public"
                  placeholder="Ex : Marrakech, ONEE, Ministère…"
                  value={buyerQuery}
                  onChange={(e) => setBuyerQuery(e.target.value)}
                />
              </div>
              <Button variant="primary" loading={buyerLoading} icon={<Building2 className="size-4" />} onClick={onSearchBuyer}>
                Rechercher
              </Button>
            </div>
            {buyerStats ? (
              <div className="space-y-3 rounded-control border border-line bg-canvas/40 p-4 text-sm">
                <p className="font-semibold text-ink">{buyerStats.acheteur}</p>
                <div className="flex flex-wrap gap-2">
                  <Badge tone="info">{buyerStats.nb_appels_offres} AO</Badge>
                  <Badge tone="neutral">{buyerStats.nb_lots} lots</Badge>
                  {buyerStats.nb_moyen_deposants !== null ? (
                    <Badge tone="muted">Moy. {buyerStats.nb_moyen_deposants.toFixed(1)} déposants</Badge>
                  ) : null}
                  <Badge tone="warning">Infructueux : {Math.round(buyerStats.infructueux.taux * 100)} %</Badge>
                </div>
              </div>
            ) : null}
          </div>
        </Panel>
      ) : null}

      {tab === "competitors" ? (
        <Panel>
          <PanelHeader
            title="Concurrents récurrents observés"
            description="Entreprises présentes sur au moins 2 appels d’offres dans les PV collectés."
          />
          <div className="space-y-4 p-5">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[200px]">
                <SelectField label="Catégorie" compact value={compCat} onChange={(e) => setCompCat(e.target.value)}>
                  <option value="">Toutes catégories</option>
                  <option value="travaux">Travaux</option>
                  <option value="fournitures">Fournitures</option>
                  <option value="services">Services</option>
                </SelectField>
              </div>
              <Button variant="primary" loading={compLoading} icon={<Search className="size-4" />} onClick={onLoadCompetitors}>
                Afficher les concurrents
              </Button>
            </div>

            {compData ? (
              <div className="space-y-2">
                <p className="text-xs text-muted">
                  <Users className="mr-1 inline size-3.5" />
                  {compData.concurrents.length} concurrent(s) sur {compData.appels_offres} AO.
                </p>
                <ul className="divide-y divide-line rounded-control border border-line bg-white text-sm">
                  {compData.concurrents.map((c) => (
                    <li key={c.entreprise} className="flex items-center justify-between px-4 py-2.5">
                      <span className="font-medium text-ink">{c.entreprise}</span>
                      <span className="text-xs text-muted">
                        {c.appels_offres} AO · {c.lots_deposes} déposés · <strong>{c.lots_gagnes} gagnés</strong>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </Panel>
      ) : null}
    </div>
  );
}
