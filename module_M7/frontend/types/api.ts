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
