import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AnalysesView } from "@/components/dashboard/analyses-view";
import { mockApi, renderWithProviders, sessionHandler, type Handler } from "./helpers";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/dashboard/analyses",
  useSearchParams: () => new URLSearchParams("tender=3"),
}));

const TENDER = { id: 3, reference: "AO-1", title: "Marché de voirie", documents_count: 1 };
const DOC = { id: 11, tender_id: 3, original_name: "CPS.pdf", kind: "CPS", content_type: "application/pdf", size_bytes: 2048, sha256: "a".repeat(64), created_at: "2026-11-05T10:00:00Z" };

const base: Handler = ({ method, url }) => {
  if (method === "GET" && url.startsWith("/api/backend/tenders?")) return { json: { items: [TENDER], total: 1, page: 1, page_size: 100, pages: 1 } };
};

describe("AnalysesView (documents DCE réels)", () => {
  it("liste les documents du dossier et indique que le moteur d’analyse n’est pas relié", async () => {
    mockApi(sessionHandler, base, ({ url }) => (url === "/api/backend/tenders/3/documents" ? { json: [DOC] } : undefined));
    renderWithProviders(<AnalysesView />);
    expect(await screen.findByText("CPS.pdf")).toBeInTheDocument();
    expect(screen.getByText("Non connectée")).toBeInTheDocument();
    expect(screen.getByText(/Aucun résultat n’est simulé/)).toBeInTheDocument();
  });

  it("téléverse un document avec sa nature (multipart)", async () => {
    let uploaded = false;
    const { calls } = mockApi(
      sessionHandler,
      base,
      ({ method, url }) => (method === "POST" && url === "/api/backend/tenders/3/documents" ? ((uploaded = true), { status: 201, json: DOC }) : undefined),
      ({ url }) => (url === "/api/backend/tenders/3/documents" ? { json: uploaded ? [DOC] : [] } : undefined),
    );
    renderWithProviders(<AnalysesView />);
    await screen.findByText(/Aucun document pour cet appel d’offres/);
    const file = new File(["%PDF-1.4 contenu"], "RC.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByLabelText(/glissez vos documents/i, { selector: "input" }), file);
    await userEvent.selectOptions(screen.getByLabelText(/nature des documents/i), "RC");
    await userEvent.click(screen.getByRole("button", { name: /Téléverser \(1\)/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const form = calls.find((c) => c.method === "POST")?.body as FormData;
    expect(form.get("kind")).toBe("RC");
    expect((form.get("file") as File).name).toBe("RC.pdf");
    expect(await screen.findByText("CPS.pdf")).toBeInTheDocument();
  });

  it("rejette côté client un format non autorisé", async () => {
    const { calls } = mockApi(sessionHandler, base, ({ url }) => (url === "/api/backend/tenders/3/documents" ? { json: [] } : undefined));
    renderWithProviders(<AnalysesView />);
    await screen.findByText(/Aucun document pour cet appel d’offres/);
    await userEvent.upload(screen.getByLabelText(/glissez vos documents/i, { selector: "input" }), new File(["MZ"], "virus.exe"), { applyAccept: false });
    expect(await screen.findByText(/format non pris en charge/i)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});
