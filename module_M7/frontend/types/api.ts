/**
 * Contrats des endpoints du Backend M7 (module_M7/backend).
 * Sources : app/schemas.py, app/auth.py, app/api/*.py, main.py.
 * Toute modification doit suivre le Backend (voir README du Backend).
 */

/* ---------- Commun ---------- */

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

/* ---------- Authentification ---------- */

/** POST /auth/register */
export interface RegisterPayload {
  full_name: string; // 2 à 150 caractères
  email: string;
  password: string; // 8 caractères minimum, 72 octets maximum
}

/** POST /auth/login */
export interface LoginPayload {
  email: string;
  password: string;
}

/** GET /auth/me, PATCH /auth/me */
export interface UserProfile {
  id: number;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string | null;
}

/** POST /auth/change-password */
export interface PasswordChangePayload {
  current_password: string;
  new_password: string;
}

/* ---------- Entreprises ---------- */

export interface Company {
  id: number;
  name: string;
  email: string | null;
  description: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface CompanyPayload {
  name: string;
  email?: string | null;
  description?: string | null;
}

export interface CompanyQuery {
  q?: string;
  sort?: "name" | "created_at" | "id";
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

/* ---------- Appels d'offres ---------- */

export type TenderType = "travaux" | "fournitures" | "services";
export type FollowUp = "a_etudier" | "en_preparation" | "depose" | "cloture";
export type DocumentKind = "RC" | "CPS" | "AE" | "BPDE" | "ANNEXES";

export interface Tender {
  id: number;
  company_id: number | null;
  reference: string | null;
  title: string;
  buyer: string | null;
  region: string | null;
  execution_location: string | null;
  type: TenderType | null;
  domain: string | null;
  /** Décimal sérialisé en chaîne par le Backend (Pydantic Decimal). */
  estimated_budget: string | number | null;
  deadline: string | null;
  deadline_text: string | null;
  source: string | null;
  url: string | null;
  dce_url: string | null;
  relevance_score: number | null;
  relevance_label: string | null;
  follow_up: FollowUp;
  notes: string | null;
  extra: Record<string, unknown> | null;
  documents_count: number;
  created_at: string;
  updated_at: string;
}

/** POST /tenders (création) et PATCH /tenders/{id} (champs partiels). */
export interface TenderPayload {
  reference?: string | null;
  title?: string;
  buyer?: string | null;
  region?: string | null;
  execution_location?: string | null;
  type?: TenderType | null;
  domain?: string | null;
  estimated_budget?: number | null;
  deadline?: string | null;
  deadline_text?: string | null;
  source?: string | null;
  url?: string | null;
  dce_url?: string | null;
  relevance_score?: number | null;
  follow_up?: FollowUp;
  notes?: string | null;
  company_id?: number | null;
}

export interface TenderQuery {
  q?: string;
  follow_up?: FollowUp | "";
  type?: TenderType | "";
  domain?: string;
  region?: string;
  company_id?: number;
  min_score?: number;
  deadline_from?: string;
  deadline_to?: string;
  sort?: "deadline" | "relevance_score" | "estimated_budget" | "created_at" | "title";
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface TenderFacets {
  domains: string[];
  regions: string[];
  types: string[];
  sources: string[];
}

export interface ImportIssue {
  index: number;
  reference: string | null;
  message: string;
}

/** POST /tenders/import */
export interface TenderImportResult {
  created: number;
  updated: number;
  skipped: number;
  errors: ImportIssue[];
  warnings: ImportIssue[];
}

/* ---------- Documents DCE ---------- */

export interface TenderDocument {
  id: number;
  tender_id: number;
  original_name: string;
  kind: DocumentKind;
  content_type: string | null;
  size_bytes: number;
  sha256: string;
  created_at: string;
}

/* ---------- Tableau de bord ---------- */

export interface CountByLabel {
  label: string;
  count: number;
}

export interface TenderBrief {
  id: number;
  reference: string | null;
  title: string;
  buyer: string | null;
  deadline: string | null;
  follow_up: FollowUp;
  relevance_score: number | null;
  estimated_budget: string | number | null;
}

/** GET /dashboard/stats */
export interface DashboardStats {
  companies_count: number;
  tenders_count: number;
  documents_count: number;
  active_tenders_count: number;
  average_relevance: number | null;
  pipeline_budget: string | number;
  by_follow_up: CountByLabel[];
  by_type: CountByLabel[];
  by_domain: CountByLabel[];
  upcoming_deadlines: TenderBrief[];
  recent_tenders: TenderBrief[];
}

/* ---------- Supervision ---------- */

export interface HealthResponse {
  status: string;
}

/** GET /db-check (HTTP 503 + `database: "error"` en cas d'échec) */
export interface DbCheckResponse {
  database: "connected" | "error";
  message: string;
}

/** GET /tables-check */
export interface TablesCheckResponse {
  tables: string[];
  count: number;
  missing: string[];
  migration: string | null;
  up_to_date: boolean;
}

/* ---------- Module C : Documents entreprise, RAG, Mémoires Techniques ---------- */

export type CompanyDocType =
  | "memoire_technique"
  | "cv"
  | "reference_projet"
  | "rh"
  | "materiel"
  | "methodologie"
  | "certification"
  | "autre";

export type ProposalSectionKey =
  | "presentation_entreprise"
  | "comprehension_besoin"
  | "methodologie"
  | "organisation_projet"
  | "moyens_humains"
  | "moyens_materiels"
  | "planning"
  | "assurance_qualite"
  | "securite_risques";

export interface CompanyDocument {
  id: number;
  company_id: number;
  original_name: string;
  doc_type: CompanyDocType;
  content_type: string | null;
  size_bytes: number;
  sha256: string;
  page_count: number;
  language: string;
  anonymized: boolean;
  anonymization_stats: { enabled?: boolean; total_masked?: number; counts?: Record<string, number> } | null;
  metadata_json: Record<string, unknown> | null;
  index_status: "pending" | "indexing" | "indexed" | "error";
  index_error: string | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface IndexTriggerResponse {
  status: "queued" | "completed";
  documents_targeted: number;
  indexed_count: number;
  error_count: number;
}

export interface RetrieveHit {
  citation_id: string;
  chunk_uid: string;
  document_id: number | null;
  document_name: string;
  doc_type: CompanyDocType;
  section_title: string | null;
  page_start: number;
  page_end: number;
  excerpt: string;
  text: string;
  score_semantic: number;
  score_lexical: number;
  score_final: number;
}

export interface RetrieveResponse {
  query: string;
  hybrid_used: boolean;
  evidences: RetrieveHit[];
  total_candidates: number;
  filtered_out_low_score: number;
  duration_ms: number;
  warnings: string[];
}

export interface NormalizedRequirementItem {
  id: string;
  category: string;
  text: string;
  mandatory: boolean;
  target_sections: ProposalSectionKey[];
  source: {
    file?: string | null;
    page?: number | null;
    excerpt?: string | null;
    confidence?: number;
    verified?: boolean;
  };
}

export interface DCEAnalysisSnapshot {
  id: number;
  tender_id: number;
  source: string;
  ref_consultation: string | null;
  context: Record<string, unknown>;
  requirements: NormalizedRequirementItem[];
  administrative_checklist: NormalizedRequirementItem[];
  unverified_requirement_ids: string[];
  alerts: string[];
  created_at: string;
}

export interface ProposalSection {
  id: number;
  proposal_id: number;
  section_key: ProposalSectionKey;
  title: string;
  order_index: number;
  content_markdown: string;
  status: string;
  sources_json: Array<{
    citation_id: string;
    document_name: string;
    doc_type: string;
    page_start: number;
    page_end: number;
    excerpt: string;
  }> | null;
  requirements_addressed: string[] | null;
  missing_info: Array<{ text: string; requirement_ids?: string[] }> | null;
  generation_meta: Record<string, unknown> | null;
  is_edited: boolean;
  updated_at: string;
}

export interface VerificationReport {
  id: number;
  proposal_id: number;
  section_key: string | null;
  coverage_score: number;
  faithfulness_score: number;
  covered_requirements: Array<{ requirement_id: string; text: string; status: string; reason: string }> | null;
  partial_requirements: Array<{ requirement_id: string; text: string; status: string; reason: string }> | null;
  uncovered_requirements: Array<{ requirement_id: string; text: string; status: string; reason: string }> | null;
  unsupported_claims: Array<{
    section_key: string;
    claim_type: string;
    severity: "high" | "medium";
    claim_text: string;
    reason: string;
  }> | null;
  warnings: Array<{ code: string; severity: "high" | "medium" | "info"; section_key?: string | null; message: string }> | null;
  sources_summary: Array<{ document_name: string; doc_type: string; pages: number[]; citation_ids: string[] }> | null;
  created_at: string;
}

export interface ProposalSummary {
  id: number;
  tender_id: number;
  company_id: number;
  snapshot_id: number | null;
  title: string;
  status: string;
  current_version: number;
  created_at: string;
  updated_at: string;
}

export interface ProposalDetail extends ProposalSummary {
  sections: ProposalSection[];
  latest_verification: VerificationReport | null;
}

export interface ProposalVersion {
  id: number;
  proposal_id: number;
  version_number: number;
  label: string | null;
  docx_stored_name: string | null;
  docx_size_bytes: number | null;
  docx_sha256: string | null;
  created_at: string;
}

/* ---------- Module D : Chiffrage et Devis ---------- */

export interface ChiffrageLigneCalculee {
  numero_prix: string;
  designation: string;
  unite: string;
  quantite: number;
  prix_unitaire_ht: number;
  montant_ht: number;
  taux_tva: number;
  montant_tva: number;
  montant_ttc: number;
  lot: string;
  categorie: string;
}

export interface ChiffrageAnomalie {
  numero_prix: string | null;
  type_anomalie: string;
  niveau: string;
  message: string;
}

export interface ChiffrageScenario {
  nom: string;
  description: string;
  total_ht_brut: number;
  remise_globale_pct: number;
  total_ht_net: number;
  total_tva: number;
  total_ttc: number;
  ecart_vs_base_ht: number;
  ecart_vs_base_pct: number;
  ecart_vs_reference_pct: number | null;
  est_conforme_seuils: boolean;
  nb_alertes_critiques: number;
  alertes_seuils: string[];
}

export interface ChiffrageAlerteSeuil {
  seuil_id: string;
  nom: string;
  niveau: string;
  message: string;
  valeur_observee: number;
  limite: string;
}

export interface ChiffrageAnalyseResponse {
  chiffrage: {
    titre: string;
    devise: string;
    total_ht_brut: number;
    remise_globale_pct: number;
    montant_remise_ht: number;
    total_ht_net: number;
    total_tva: number;
    total_ttc: number;
    lignes: ChiffrageLigneCalculee[];
    anomalies: ChiffrageAnomalie[];
  };
  comparaison_reference: {
    taux_couverture_pct: number;
    total_devis_ht_compare: number;
    total_reference_ht_compare: number;
    ecart_global_pct: number | null;
  };
  seuils_reglementaires: {
    conforme: boolean;
    procedure_recommandee: string;
    montant_evalue_ht: number;
    alertes: ChiffrageAlerteSeuil[];
    nb_info: number;
    nb_warnings: number;
    nb_errors: number;
  };
  simulation_scenarios: {
    total_base_ht_net: number;
    scenarios: ChiffrageScenario[];
    scenario_recommande: string | null;
    raison_recommandation: string;
  };
}

/* ---------- Module E : Conformité anti-rejet ---------- */

export interface ComplianceLigne {
  piece: {
    intitule_dce: string;
    dossier: string;
    obligatoire: boolean;
    quand: string;
    id_referentiel: string | null;
    score_rapprochement: number;
    source_fichier: string | null;
    source_page: number | null;
  };
  statut: "conforme" | "a_corriger" | "manquante" | "a_verifier";
  validite: {
    statut: string;
    date_emission: string | null;
    date_expiration: string | null;
    motif: string;
  } | null;
  caution: {
    statut: string;
    montant_dce_mad: number | null;
    montant_banque_mad: number | null;
    reference_trouvee: boolean | null;
    motifs: string[];
  } | null;
  motif: string;
}

export interface ComplianceEtape {
  priorite: number;
  piece: string;
  statut: string;
  action: string;
  organisme?: string | null;
  delai_jours?: number | null;
  echeance_conseillee?: string | null;
  risque_retard?: boolean;
}

export interface ComplianceCheckResponse {
  id: string;
  rapport: {
    reference: string | null;
    date_limite_remise: string | null;
    version_referentiel: string;
    lignes_depot: ComplianceLigne[];
    lignes_attributaire: ComplianceLigne[];
    resume: Record<string, number>;
  };
  feuille_route: ComplianceEtape[];
  fichiers_non_reconnus: string[];
}

/* ---------- Module F : Intelligence stratégique & Prédiction ---------- */

export interface PredictionRequest {
  categorie: "fournitures" | "services" | "travaux";
  prix_propose: number;
  estimation?: number | null;
  nb_offres_suppose?: number | null;
  acheteur?: string | null;
  procedure?: "AOO" | "AOOS" | "AOOI";
  medical?: boolean;
  nb_lots?: number;
  groupement?: boolean;
  entreprise?: { ao_participes: number; ao_gagnes: number };
}

export interface PredictionResponse {
  probabilite_gagne: number;
  probabilite_admis: number;
  probabilite_gagne_si_admis: number;
  taux_moyen_gagne: number;
  confiance: "faible" | "moyenne";
  methode: string;
  ecart_estimation_pct: number | null;
  prix_gagnant_estime: {
    prix_median: number;
    fourchette: [number, number];
    ecart_median_pct: number;
    lots_observes: number;
    selection: string;
  } | null;
  explication: Array<{ facteur: string; effet_points: number }>;
  scenarios: Array<{ nb_offres: number; probabilite_gagne_si_admis: number; probabilite_gagne: number }>;
  limites: string[];
  ao_apprentissage: number;
  acheteur: { trouve: boolean; nom: string | null; nb_appels_offres: number; noms_proches: string[] } | null;
}

export interface CompetitorItem {
  entreprise: string;
  nom_sur_un_pv: string;
  appels_offres: number;
  lots_deposes: number;
  lots_gagnes: number;
}

export interface BuyerStatsResponse {
  acheteur: string;
  nb_appels_offres: number;
  nb_lots: number;
  periode: { debut: string | null; fin: string | null };
  nb_moyen_deposants: number | null;
  infructueux: { lots: number; taux: number; ic95: [number, number] };
  concurrence: { lots_avec_au_moins_2_offres: number; lots_gagnes_par_le_moins_cher: number | null };
  ecart_prix_gagnant_estimation_pct: { lots: number; mediane: number | null };
  delai_jugement_jours: { appels_offres: number; median: number | null; moyen: number | null };
  offres_ecartees: { offres_jugees: number; ecartees_admin_ou_technique: number; taux: number | null };
  concurrents_recurrents: CompetitorItem[];
  criteres_attribution: string[];
  limites: string[];
}

export interface CompetitorsResponse {
  categorie: string | null;
  appels_offres: number;
  concurrents: CompetitorItem[];
  limites: string[];
}
