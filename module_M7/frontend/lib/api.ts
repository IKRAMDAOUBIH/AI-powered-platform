import { API_BASE_PATH, AUTH_BASE_PATH } from "./config";
import type {
  BuyerStatsResponse,
  ChiffrageAnalyseResponse,
  Company,
  CompanyDocType,
  CompanyDocument,
  CompanyPayload,
  CompanyQuery,
  CompetitorsResponse,
  ComplianceCheckResponse,
  DCEAnalysisSnapshot,
  DashboardStats,
  DbCheckResponse,
  DocumentKind,
  HealthResponse,
  IndexTriggerResponse,
  LoginPayload,
  Page,
  PasswordChangePayload,
  PredictionRequest,
  PredictionResponse,
  ProposalDetail,
  ProposalSection,
  ProposalSectionKey,
  ProposalSummary,
  ProposalVersion,
  RegisterPayload,
  RetrieveResponse,
  TablesCheckResponse,
  Tender,
  TenderDocument,
  TenderFacets,
  TenderImportResult,
  TenderPayload,
  TenderQuery,
  UserProfile,
  VerificationReport,
} from "@/types/api";

/* -------------------------------------------------------------------------- */
/* Erreurs                                                                    */
/* -------------------------------------------------------------------------- */

export class ApiError extends Error {
  readonly status: number;
  readonly fieldErrors: Record<string, string>;

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

/** Événement émis quand le Backend refuse le jeton (401) alors qu’une session était supposée active. */
export const UNAUTHORIZED_EVENT = "m7:unauthorized";

const FIELD_MESSAGES: Record<string, string> = {
  email: "Adresse e-mail invalide.",
  password: "Le mot de passe doit contenir entre 8 caractères et 72 octets.",
  new_password: "Le mot de passe doit contenir entre 8 caractères et 72 octets.",
  full_name: "Le nom doit contenir entre 2 et 150 caractères.",
  name: "Le nom doit contenir entre 2 et 150 caractères.",
  title: "Le titre doit contenir au moins 3 caractères.",
  estimated_budget: "Le budget doit être un nombre positif.",
  relevance_score: "Le score doit être compris entre 0 et 100.",
  deadline: "Date limite invalide.",
  user_instructions: "Les consignes complémentaires ne doivent pas dépasser 2 000 caractères.",
};

const STATUS_MESSAGES: Record<number, string> = {
  401: "Votre session a expiré. Reconnectez-vous pour continuer.",
  403: "Vous n’avez pas les droits nécessaires pour cette action.",
  404: "L’élément demandé est introuvable.",
  413: "Le fichier est trop volumineux.",
  429: "Trop de tentatives. Patientez quelques minutes avant de réessayer.",
};

/** Convertit une réponse d’erreur FastAPI (`detail` texte ou liste 422) en `ApiError`. */
function toApiError(status: number, data: unknown): ApiError {
  const detail =
    data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : undefined;

  if (typeof detail === "string") return new ApiError(detail, status);

  if (Array.isArray(detail)) {
    const fieldErrors: Record<string, string> = {};
    for (const item of detail) {
      const loc = (item as { loc?: unknown[] }).loc;
      const field = Array.isArray(loc) ? String(loc[loc.length - 1]) : "";
      const msg = (item as { msg?: unknown }).msg;
      if (field) {
        fieldErrors[field] =
          FIELD_MESSAGES[field] ?? (typeof msg === "string" ? msg.replace(/^Value error, /, "") : "Valeur invalide.");
      }
    }
    return new ApiError(
      "Certaines informations sont invalides. Vérifiez les champs signalés.",
      status,
      fieldErrors,
    );
  }

  if (status >= 500) {
    return new ApiError("Le serveur est momentanément indisponible. Réessayez dans un instant.", status);
  }
  return new ApiError(STATUS_MESSAGES[status] ?? "La requête a échoué. Réessayez dans un instant.", status);
}

/* -------------------------------------------------------------------------- */
/* Transport                                                                  */
/* -------------------------------------------------------------------------- */

type Method = "GET" | "POST" | "PATCH" | "DELETE";

interface RequestOptions {
  method?: Method;
  /** Corps JSON (sérialisé) ou FormData (multipart). */
  body?: unknown;
  signal?: AbortSignal;
  base?: string;
  /** Si `false`, un 401 n’est pas considéré comme une expiration de session (ex. échec de connexion). */
  notifyUnauthorized?: boolean;
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const { method = "GET", body, signal, base = API_BASE_PATH } = options;

  const headers: Record<string, string> = { Accept: "application/json" };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body; // le navigateur définit lui-même le Content-Type (frontière multipart)
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  try {
    return await fetch(`${base}${path}`, {
      method,
      headers,
      body: payload,
      signal,
      cache: "no-store",
      credentials: "same-origin",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      "Impossible de joindre le serveur. Vérifiez votre connexion et que le Backend est démarré.",
      0,
    );
  }
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options);

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!response.ok) {
    if (response.status === 401 && options.notifyUnauthorized !== false && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw toApiError(response.status, data);
  }
  return data as T;
}

/** Construit une query string en ignorant les valeurs vides. */
function qs(params: object | undefined): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/* -------------------------------------------------------------------------- */
/* Endpoints (uniquement ceux exposés par module_M7/backend)                  */
/* -------------------------------------------------------------------------- */

export const api = {
  /* Authentification : le jeton est déposé dans un cookie HttpOnly par /api/auth/*. */
  login: (payload: LoginPayload) =>
    request<{ ok: true }>("/login", {
      method: "POST",
      body: payload,
      base: AUTH_BASE_PATH,
      notifyUnauthorized: false,
    }),
  register: (payload: RegisterPayload) =>
    request<{ ok: true }>("/register", { method: "POST", body: payload, base: AUTH_BASE_PATH }),
  logout: () => request<{ ok: true }>("/logout", { method: "POST", base: AUTH_BASE_PATH }),

  me: (signal?: AbortSignal) =>
    request<UserProfile>("/auth/me", { signal, notifyUnauthorized: false }),
  updateMe: (payload: { full_name: string }) =>
    request<UserProfile>("/auth/me", { method: "PATCH", body: payload }),
  changePassword: (payload: PasswordChangePayload) =>
    request<void>("/auth/change-password", { method: "POST", body: payload }),

  /* Tableau de bord */
  dashboardStats: (signal?: AbortSignal) => request<DashboardStats>("/dashboard/stats", { signal }),

  /* Entreprises */
  listCompanies: (query?: CompanyQuery, signal?: AbortSignal) =>
    request<Page<Company>>(`/companies${qs(query)}`, { signal }),
  createCompany: (payload: CompanyPayload) =>
    request<Company>("/companies", { method: "POST", body: payload }),
  updateCompany: (id: number, payload: Partial<CompanyPayload>) =>
    request<Company>(`/companies/${id}`, { method: "PATCH", body: payload }),
  deleteCompany: (id: number) => request<void>(`/companies/${id}`, { method: "DELETE" }),

  /* Appels d'offres */
  listTenders: (query?: TenderQuery, signal?: AbortSignal) =>
    request<Page<Tender>>(`/tenders${qs(query)}`, { signal }),
  tenderFacets: (signal?: AbortSignal) => request<TenderFacets>("/tenders/facets", { signal }),
  getTender: (id: number, signal?: AbortSignal) => request<Tender>(`/tenders/${id}`, { signal }),
  createTender: (payload: TenderPayload) =>
    request<Tender>("/tenders", { method: "POST", body: payload }),
  updateTender: (id: number, payload: TenderPayload) =>
    request<Tender>(`/tenders/${id}`, { method: "PATCH", body: payload }),
  deleteTender: (id: number) => request<void>(`/tenders/${id}`, { method: "DELETE" }),
  importTenders: (items: unknown[], options: { company_id?: number | null; on_conflict?: "update" | "skip" } = {}) =>
    request<TenderImportResult>("/tenders/import", {
      method: "POST",
      body: { items, company_id: options.company_id ?? null, on_conflict: options.on_conflict ?? "update" },
    }),

  /* Documents DCE */
  listDocuments: (tenderId: number, signal?: AbortSignal) =>
    request<TenderDocument[]>(`/tenders/${tenderId}/documents`, { signal }),
  uploadDocument: (tenderId: number, file: File, kind: DocumentKind) => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    return request<TenderDocument>(`/tenders/${tenderId}/documents`, { method: "POST", body: form });
  },
  deleteDocument: (id: number) => request<void>(`/documents/${id}`, { method: "DELETE" }),
  /** Télécharge le fichier (erreurs API gérées comme les autres appels). */
  downloadDocument: async (id: number): Promise<Blob> => {
    const response = await send(`/documents/${id}/download`, {});
    if (!response.ok) {
      if (response.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      throw toApiError(response.status, await response.json().catch(() => null));
    }
    return response.blob();
  },

  /* Supervision */
  health: (signal?: AbortSignal) => request<HealthResponse>("/health", { signal }),
  dbCheck: (signal?: AbortSignal) => request<DbCheckResponse>("/db-check", { signal }),
  tablesCheck: (signal?: AbortSignal) => request<TablesCheckResponse>("/tables-check", { signal }),

  /* Module C : Documents entreprise (C.1 / C.2 / C.3) */
  listCompanyDocuments: (
    query?: { company_id?: number; doc_type?: CompanyDocType; page?: number; page_size?: number },
    signal?: AbortSignal,
  ) => request<Page<CompanyDocument>>(`/company-documents${qs(query)}`, { signal }),
  uploadCompanyDocument: (
    companyId: number,
    file: File,
    options?: { doc_type?: CompanyDocType; anonymize?: boolean },
  ) => {
    const form = new FormData();
    form.append("company_id", String(companyId));
    form.append("file", file);
    if (options?.doc_type) form.append("doc_type", options.doc_type);
    if (options?.anonymize !== undefined) form.append("anonymize", String(options.anonymize));
    return request<CompanyDocument>("/company-documents", { method: "POST", body: form });
  },
  deleteCompanyDocument: (id: number) => request<void>(`/company-documents/${id}`, { method: "DELETE" }),
  indexCompanyDocuments: (payload: {
    company_id: number;
    document_ids?: number[];
    reindex?: boolean;
    async_mode?: boolean;
  }) => request<IndexTriggerResponse>("/company-documents/index", { method: "POST", body: payload }),
  retrieveCompanyDocuments: (payload: {
    company_id: number;
    query: string;
    doc_types?: CompanyDocType[];
    top_k?: number;
    min_score?: number;
    hybrid?: boolean;
  }) => request<RetrieveResponse>("/company-documents/retrieve", { method: "POST", body: payload }),

  /* Module C : Exigences Module B (snapshots DCE) */
  getTenderDceAnalysis: (tenderId: number, signal?: AbortSignal) =>
    request<DCEAnalysisSnapshot>(`/tenders/${tenderId}/dce-analysis`, { signal }),
  importTenderDceAnalysis: (tenderId: number, rawResultJson: Record<string, unknown>) =>
    request<DCEAnalysisSnapshot>(`/tenders/${tenderId}/dce-analysis/import`, {
      method: "POST",
      body: rawResultJson,
    }),
  syncTenderDceAnalysis: (tenderId: number, payload: { mode?: "auto" | "api" | "pipeline"; no_llm?: boolean } = {}) =>
    request<DCEAnalysisSnapshot>(`/tenders/${tenderId}/dce-analysis/sync`, { method: "POST", body: payload }),

  /* Module C : Propositions Techniques (C.4 / C.5 / C.6 / C.7) */
  listProposals: (query?: { tender_id?: number; company_id?: number; page_size?: number }, signal?: AbortSignal) =>
    request<Page<ProposalSummary>>(`/proposals${qs(query)}`, { signal }),
  createProposal: (payload: { tender_id: number; company_id: number; title?: string }) =>
    request<ProposalDetail>("/proposals", { method: "POST", body: payload }),
  getProposal: (id: number, signal?: AbortSignal) => request<ProposalDetail>(`/proposals/${id}`, { signal }),
  generateProposalSection: (
    proposalId: number,
    sectionKey: ProposalSectionKey,
    payload: { force_overwrite?: boolean; top_k?: number; user_instructions?: string } = {},
  ) =>
    request<ProposalSection>(`/proposals/${proposalId}/sections/${sectionKey}/generate`, {
      method: "POST",
      body: payload,
    }),
  generateAllProposalSections: (
    proposalId: number,
    payload: { force_overwrite?: boolean; async_mode?: boolean } = {},
  ) =>
    request<{ status: string; proposal_id: number }>(`/proposals/${proposalId}/generate-all`, {
      method: "POST",
      body: payload,
    }),
  editProposalSection: (proposalId: number, sectionKey: ProposalSectionKey, contentMarkdown: string) =>
    request<ProposalSection>(`/proposals/${proposalId}/sections/${sectionKey}`, {
      method: "PATCH",
      body: { content_markdown: contentMarkdown },
    }),
  verifyProposal: (proposalId: number, payload: { section_key?: ProposalSectionKey; use_llm?: boolean } = {}) =>
    request<VerificationReport>(`/proposals/${proposalId}/verify`, { method: "POST", body: payload }),
  exportProposalDocx: (proposalId: number, payload: { label?: string; include_verification_summary?: boolean } = {}) =>
    request<ProposalVersion>(`/proposals/${proposalId}/export/docx`, { method: "POST", body: payload }),
  listProposalVersions: (proposalId: number, signal?: AbortSignal) =>
    request<ProposalVersion[]>(`/proposals/${proposalId}/versions`, { signal }),
  downloadProposalVersion: async (proposalId: number, versionNumber: number): Promise<Blob> => {
    const response = await send(`/proposals/${proposalId}/versions/${versionNumber}/download`, {});
    if (!response.ok) {
      if (response.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      throw toApiError(response.status, await response.json().catch(() => null));
    }
    return response.blob();
  },
  restoreProposalVersion: (proposalId: number, versionNumber: number) =>
    request<ProposalDetail>(`/proposals/${proposalId}/versions/${versionNumber}/restore`, { method: "POST" }),

  /* Module D : Chiffrage et Devis */
  chiffrageImportAndAnalyze: (
    file: File,
    params?: { remise_globale_pct?: number; tva_taux_defaut?: number; estimation_acheteur_ht?: number },
  ) => {
    const form = new FormData();
    form.append("fichier", file);
    return request<ChiffrageAnalyseResponse>(`/chiffrage/importer-et-analyser${qs(params)}`, {
      method: "POST",
      body: form,
    });
  },
  chiffrageFromTender: (
    tenderId: number,
    params?: { remise_globale_pct?: number; tva_taux_defaut?: number },
  ) => request<ChiffrageAnalyseResponse>(`/chiffrage/from-tender/${tenderId}${qs(params)}`, { method: "POST" }),

  /* Module E : Conformité anti-rejet */
  complianceUpload: (dceJsonFile: File, justificatifs: File[], aujourdHui?: string) => {
    const form = new FormData();
    form.append("dce_json", dceJsonFile);
    for (const f of justificatifs) form.append("justificatifs", f);
    return request<ComplianceCheckResponse>(`/compliance/upload${qs({ aujourd_hui: aujourdHui })}`, {
      method: "POST",
      body: form,
    });
  },
  complianceFromTender: (tenderId: number, justificatifs: File[], aujourdHui?: string) => {
    const form = new FormData();
    for (const f of justificatifs) form.append("justificatifs", f);
    return request<ComplianceCheckResponse>(`/compliance/from-tender/${tenderId}${qs({ aujourd_hui: aujourdHui })}`, {
      method: "POST",
      body: form,
    });
  },
  complianceDownloadDocx: async (rid: string): Promise<Blob> => {
    const response = await send(`/compliance/${rid}/rapport.docx`, {});
    if (!response.ok) {
      if (response.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      throw toApiError(response.status, await response.json().catch(() => null));
    }
    return response.blob();
  },
  complianceDownloadPdf: async (rid: string): Promise<Blob> => {
    const response = await send(`/compliance/${rid}/rapport.pdf`, {});
    if (!response.ok) {
      if (response.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      throw toApiError(response.status, await response.json().catch(() => null));
    }
    return response.blob();
  },

  /* Module F : Intelligence stratégique & Prédiction */
  predictionPredict: (payload: PredictionRequest) =>
    request<PredictionResponse>("/prediction/predict", { method: "POST", body: payload }),
  predictionBuyerStats: (buyerName: string) =>
    request<BuyerStatsResponse>(`/prediction/buyers/${encodeURIComponent(buyerName)}/stats`),
  predictionCompetitors: (categorie?: "fournitures" | "services" | "travaux") =>
    request<CompetitorsResponse>(`/prediction/concurrents${qs({ categorie })}`),
};
