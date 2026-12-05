import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RedactionView } from "@/components/dashboard/redaction-view";
import { mockApi, renderWithProviders, sessionHandler, type Handler } from "./helpers";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/dashboard/redaction",
  useSearchParams: () => new URLSearchParams("tender=3"),
}));

const TENDER = { id: 3, reference: "AO-01/2026", title: "Travaux AGORA Rabat", documents_count: 2 };
const COMPANY = { id: 7, name: "BTP Atlas SARL" };

const DCE_SNAPSHOT = {
  id: 1,
  tender_id: 3,
  source: "manual_import",
  ref_consultation: "AO-01/2026",
  context: { objet_marche: "Travaux AGORA Rabat" },
  requirements: [
    {
      id: "REQ-01",
      category: "moyens_humains",
      text: "Ingénieur génie civil diplômé avec 10 ans d’expérience.",
      mandatory: true,
      target_sections: ["moyens_humains"],
      source: { file: "CPS.pdf", page: 12, verified: true },
    },
  ],
  administrative_checklist: [],
  unverified_requirement_ids: [],
  alerts: ["Délai de garantie de 12 mois exigé."],
  created_at: "2026-11-05T10:00:00Z",
};

const COMPANY_DOC = {
  id: 21,
  company_id: 7,
  original_name: "CV_Directeur.pdf",
  doc_type: "cv",
  content_type: "application/pdf",
  size_bytes: 4096,
  sha256: "b".repeat(64),
  page_count: 2,
  language: "fr",
  anonymized: true,
  anonymization_stats: { enabled: true, total_masked: 2 },
  metadata_json: null,
  index_status: "indexed",
  index_error: null,
  chunk_count: 4,
  created_at: "2026-11-05T10:00:00Z",
  updated_at: "2026-11-05T10:00:00Z",
};

const PROPOSAL_DETAIL = {
  id: 50,
  tender_id: 3,
  company_id: 7,
  snapshot_id: 1,
  title: "Mémoire Technique — Travaux AGORA Rabat",
  status: "draft",
  current_version: 1,
  created_at: "2026-11-05T10:00:00Z",
  updated_at: "2026-11-05T10:00:00Z",
  sections: [
    {
      id: 101,
      proposal_id: 50,
      section_key: "presentation_entreprise",
      title: "Présentation de l’entreprise",
      order_index: 1,
      content_markdown: "BTP Atlas SARL intervient depuis 15 ans [S1].",
      status: "generated",
      sources_json: [
        {
          citation_id: "S1",
          document_name: "CV_Directeur.pdf",
          doc_type: "cv",
          page_start: 1,
          page_end: 1,
          excerpt: "Ingénieur génie civil, 12 ans d’expérience.",
        },
      ],
      requirements_addressed: ["REQ-01"],
      missing_info: [{ text: "[INFORMATION MANQUANTE : Attestation ISO 14001]" }],
      generation_meta: null,
      is_edited: false,
      updated_at: "2026-11-05T10:00:00Z",
    },
  ],
  latest_verification: null,
};

const VERIFICATION_REPORT = {
  id: 9,
  proposal_id: 50,
  section_key: null,
  coverage_score: 0.9,
  faithfulness_score: 1.0,
  covered_requirements: [{ requirement_id: "REQ-01", text: "Ingénieur génie civil", status: "covered", reason: "Cité [S1]" }],
  partial_requirements: [],
  uncovered_requirements: [],
  unsupported_claims: [],
  warnings: [{ code: "missing_info", severity: "info", section_key: "presentation_entreprise", message: "1 balise à compléter." }],
  sources_summary: [],
  created_at: "2026-11-05T10:05:00Z",
};

const VERSION_1 = {
  id: 301,
  proposal_id: 50,
  version_number: 1,
  label: "Version initiale",
  docx_stored_name: "v1.docx",
  docx_size_bytes: 38_400,
  docx_sha256: "c".repeat(64),
  created_at: "2026-11-05T10:10:00Z",
};

function baseHandlers(extra: Handler[] = []): Handler[] {
  let latestVerification: typeof VERIFICATION_REPORT | null = null;
  const versions = [VERSION_1];

  return [
    sessionHandler,
    ...extra,
    ({ method, url }) => {
      if (method === "GET" && url.startsWith("/api/backend/tenders?")) {
        return { json: { items: [TENDER], total: 1, page: 1, page_size: 100, pages: 1 } };
      }
      if (method === "GET" && url.startsWith("/api/backend/companies?")) {
        return { json: { items: [COMPANY], total: 1, page: 1, page_size: 100, pages: 1 } };
      }
      if (method === "GET" && url === "/api/backend/tenders/3/dce-analysis") {
        return { json: DCE_SNAPSHOT };
      }
      if (method === "GET" && url.startsWith("/api/backend/company-documents?")) {
        return { json: { items: [COMPANY_DOC], total: 1, page: 1, page_size: 100, pages: 1 } };
      }
      if (method === "GET" && url.startsWith("/api/backend/proposals?")) {
        return { json: { items: [PROPOSAL_DETAIL], total: 1, page: 1, page_size: 50, pages: 1 } };
      }
      if (method === "GET" && url === "/api/backend/proposals/50") {
        return { json: { ...PROPOSAL_DETAIL, latest_verification: latestVerification } };
      }
      if (method === "GET" && url === "/api/backend/proposals/50/versions") {
        return { json: versions };
      }
      if (method === "POST" && url === "/api/backend/proposals/50/verify") {
        latestVerification = VERIFICATION_REPORT;
        return { json: VERIFICATION_REPORT };
      }
    },
  ];
}

describe("RedactionView (Module C)", () => {
  it("affiche les exigences Module B et les alertes DCE", async () => {
    mockApi(...baseHandlers());
    renderWithProviders(<RedactionView />);

    expect(await screen.findByText("REQ-01")).toBeInTheDocument();
    expect(screen.getByText(/Ingénieur génie civil diplômé/)).toBeInTheDocument();
    expect(screen.getByText(/Délai de garantie de 12 mois exigé/)).toBeInTheDocument();
  });

  it("affiche le corpus entreprise, lance l’indexation et la recherche hybride", async () => {
    const { calls } = mockApi(
      ...baseHandlers([
        ({ method, url }) => {
          if (method === "POST" && url === "/api/backend/company-documents/index") {
            return { json: { status: "completed", documents_targeted: 1, indexed_count: 1, error_count: 0 } };
          }
          if (method === "POST" && url === "/api/backend/company-documents/retrieve") {
            return {
              json: {
                query: "génie civil",
                hybrid_used: true,
                evidences: [
                  {
                    citation_id: "S1",
                    chunk_uid: "chk-1",
                    document_id: 21,
                    document_name: "CV_Directeur.pdf",
                    doc_type: "cv",
                    section_title: "Expérience",
                    page_start: 1,
                    page_end: 1,
                    excerpt: "Directeur travaux génie civil 12 ans.",
                    text: "Directeur travaux génie civil 12 ans.",
                    score_semantic: 0.88,
                    score_lexical: 0.45,
                    score_final: 0.81,
                  },
                ],
                total_candidates: 4,
                filtered_out_low_score: 0,
                duration_ms: 42,
                warnings: [],
              },
            };
          }
        },
      ]),
    );

    renderWithProviders(<RedactionView />);
    await screen.findByText("REQ-01");

    await userEvent.click(screen.getByRole("tab", { name: /2\. Corpus & Indexation/i }));
    expect(await screen.findByText("CV_Directeur.pdf")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Indexer le corpus/i }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url === "/api/backend/company-documents/index")).toBe(true),
    );

    await userEvent.type(screen.getByLabelText(/Requête de recherche/i), "génie civil");
    await userEvent.click(screen.getByRole("button", { name: /^Rechercher$/i }));
    expect(await screen.findByText(/Directeur travaux génie civil 12 ans/)).toBeInTheDocument();
  });

  it("permet de modifier une section, lancer le contrôle qualité C.6 et exporter en DOCX", async () => {
    const { calls } = mockApi(
      ...baseHandlers([
        ({ method, url }) => {
          if (method === "PATCH" && url === "/api/backend/proposals/50/sections/presentation_entreprise") {
            return { json: { ...PROPOSAL_DETAIL.sections[0], is_edited: true, status: "edited" } };
          }
          if (method === "POST" && url === "/api/backend/proposals/50/export/docx") {
            return { status: 201, json: { ...VERSION_1, id: 302, version_number: 2, label: "Finale" } };
          }
        },
      ]),
    );

    renderWithProviders(<RedactionView />);
    await screen.findByText("REQ-01");

    // Onglet 3 : Rédaction & Édition
    await userEvent.click(screen.getByRole("tab", { name: /3\. Rédaction/i }));
    const editor = await screen.findByLabelText(/Contenu Markdown de la section/i);
    expect(editor).toHaveValue("BTP Atlas SARL intervient depuis 15 ans [S1].");
    expect(screen.getByText(/INFORMATION MANQUANTE : Attestation ISO 14001/)).toBeInTheDocument();

    await userEvent.type(editor, " Complément validé.");
    await userEvent.click(screen.getByRole("button", { name: /Enregistrer/i }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.method === "PATCH" && c.url === "/api/backend/proposals/50/sections/presentation_entreprise",
        ),
      ).toBe(true),
    );

    // Onglet 4 : Contrôle qualité
    await userEvent.click(screen.getByRole("tab", { name: /4\. Contrôle qualité/i }));
    await userEvent.click(screen.getByRole("button", { name: /Vérifier le mémoire/i }));
    expect(await screen.findByText("90 %")).toBeInTheDocument();
    expect(screen.getByText("100 %")).toBeInTheDocument();

    // Onglet 5 : Export DOCX & Versions
    await userEvent.click(screen.getByRole("tab", { name: /5\. Export DOCX/i }));
    expect(await screen.findByText("Version initiale")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Libellé de version/i), "Finale");
    await userEvent.click(screen.getByRole("button", { name: /Exporter en Word/i }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url === "/api/backend/proposals/50/export/docx")).toBe(true),
    );
  });
});
