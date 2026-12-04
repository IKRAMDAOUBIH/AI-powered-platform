import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TendersView } from "@/components/dashboard/tenders-view";
import { emptyPage, mockApi, renderWithProviders, sessionHandler, type Handler } from "./helpers";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/dashboard/appels-offres",
  useSearchParams: () => new URLSearchParams(),
}));

const TENDER = {
  id: 3, company_id: null, reference: "AO-2026-001", title: "Travaux de construction d’un établissement scolaire",
  buyer: "Ministère de l’Éducation Nationale", region: "Souss-Massa", execution_location: null, type: "travaux", domain: "BTP",
  estimated_budget: "2500000.00", deadline: "2026-12-15T00:00:00Z", deadline_text: "2026-12-15", source: "marchespublics.gov.ma",
  url: null, dce_url: null, relevance_score: 10, relevance_label: "Not sufficiently relevant", follow_up: "a_etudier", notes: null,
  extra: null, documents_count: 2, created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-01T10:00:00Z",
};
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 10, pages: 1 });
const lists = (items: unknown[]): Handler => ({ method, url }) => {
  if (method !== "GET") return;
  if (url.startsWith("/api/backend/tenders?")) return { json: page(items) };
  if (url === "/api/backend/tenders/facets") return { json: { domains: ["BTP", "Informatique"], regions: ["Souss-Massa"], types: ["travaux"], sources: [] } };
  if (url.startsWith("/api/backend/companies?")) return { json: emptyPage };
};

describe("TendersView (données réelles du Backend)", () => {
  it("affiche la liste, le budget et le suivi", async () => {
    mockApi(sessionHandler, lists([TENDER]));
    renderWithProviders(<TendersView />);
    expect(await screen.findByText(/Travaux de construction/)).toBeInTheDocument();
    expect(screen.getAllByText("Travaux").length).toBeGreaterThan(0);
    expect(screen.getAllByText("À étudier").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/2\s?500\s?000/).length).toBeGreaterThan(0);
  });

  it("affiche les états vides (aucun résultat vs aucune donnée)", async () => {
    mockApi(sessionHandler, lists([]));
    renderWithProviders(<TendersView />);
    expect(await screen.findByText("Aucun appel d’offres pour le moment")).toBeInTheDocument();
  });

  it("transmet les filtres au serveur et revient en page 1", async () => {
    const { calls } = mockApi(sessionHandler, lists([TENDER]));
    renderWithProviders(<TendersView />);
    await screen.findByText(/Travaux de construction/);
    await userEvent.selectOptions(screen.getByLabelText("Suivi"), "en_preparation");
    await userEvent.selectOptions(screen.getByLabelText("Domaine"), "BTP");
    await waitFor(() => {
      const url = calls.filter((c) => c.url.startsWith("/api/backend/tenders?")).at(-1)?.url ?? "";
      expect(url).toContain("follow_up=en_preparation");
      expect(url).toContain("domain=BTP");
      expect(url).toContain("page=1");
    });
  });

  it("ouvre le détail et met à jour le suivi (PATCH)", async () => {
    const { calls } = mockApi(
      sessionHandler,
      ({ method, url }) => (method === "PATCH" && url === "/api/backend/tenders/3" ? { json: { ...TENDER, follow_up: "depose" } } : undefined),
      lists([TENDER]),
    );
    renderWithProviders(<TendersView />);
    await userEvent.click(await screen.findByText(/Travaux de construction/));
    const drawer = await screen.findByRole("dialog", { name: /Travaux de construction/ });
    expect(within(drawer).getByText("Ministère de l’Éducation Nationale")).toBeInTheDocument();
    expect(within(drawer).getByRole("link", { name: /Dossier DCE \(2\)/ })).toHaveAttribute("href", "/dashboard/analyses?tender=3");
    await userEvent.selectOptions(within(drawer).getByLabelText("Suivi"), "depose");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ follow_up: "depose" }));
  });

  it("importe un fichier JSON du module A", async () => {
    const { calls } = mockApi(
      sessionHandler,
      ({ method, url }) => (method === "POST" && url === "/api/backend/tenders/import" ? { json: { created: 2, updated: 0, skipped: 0, errors: [], warnings: [] } } : undefined),
      lists([]),
    );
    renderWithProviders(<TendersView />);
    await screen.findByText("Aucun appel d’offres pour le moment");
    await userEvent.click(screen.getAllByRole("button", { name: /Importer \(module A\)/ })[0]);
    const items = [{ id: "AO-1", title: "Un appel d’offres" }, { reference: "AO-2", title: "Un autre" }];
    const file = new File([JSON.stringify(items)], "enriched_tenders.json", { type: "application/json" });
    await userEvent.upload(screen.getByLabelText(/choisir un fichier/i, { selector: "input" }), file);
    await userEvent.click(await screen.findByRole("button", { name: /Importer \(2\)/ }));
    expect((await screen.findAllByText(/Import terminé/)).length).toBeGreaterThan(0);
    expect(calls.find((c) => c.url.endsWith("/tenders/import"))?.body).toEqual({ items, company_id: null, on_conflict: "update" });
  });

  it("refuse un fichier d’import qui n’est pas une liste JSON", async () => {
    const { calls } = mockApi(sessionHandler, lists([]));
    renderWithProviders(<TendersView />);
    await screen.findByText("Aucun appel d’offres pour le moment");
    await userEvent.click(screen.getAllByRole("button", { name: /Importer \(module A\)/ })[0]);
    await userEvent.upload(screen.getByLabelText(/choisir un fichier/i, { selector: "input" }), new File(["{\"a\":1}"], "x.json", { type: "application/json" }));
    expect(await screen.findByText(/liste non vide/i)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("/tenders/import"))).toBe(false);
  });
});
