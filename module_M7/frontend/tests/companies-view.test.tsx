import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CompaniesView } from "@/components/dashboard/companies-view";
import { emptyPage, mockApi, renderWithProviders, sessionHandler, type Handler } from "./helpers";

const ATLAS = { id: 7, name: "Atlas Bâtiment", email: "contact@atlas.ma", description: "BTP", created_at: "2026-11-02T09:00:00", updated_at: null };
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 10, pages: 1 });
const list = (body: unknown | (() => unknown)): Handler => ({ method, url }) =>
  method === "GET" && url.startsWith("/api/backend/companies?") ? { json: typeof body === "function" ? (body as () => unknown)() : body } : undefined;

describe("CompaniesView (données réelles du Backend)", () => {
  it("affiche les entreprises renvoyées par l’API", async () => {
    const { calls } = mockApi(sessionHandler, list(page([ATLAS])));
    renderWithProviders(<CompaniesView />);
    expect(await screen.findByText("Atlas Bâtiment")).toBeInTheDocument();
    expect(screen.getByText("contact@atlas.ma")).toBeInTheDocument();
    expect(calls.find((c) => c.url.includes("/companies?"))?.url).toContain("sort=created_at&order=desc&page=1&page_size=10");
  });

  it("affiche un état vide avec appel à l’action", async () => {
    mockApi(sessionHandler, list(emptyPage));
    renderWithProviders(<CompaniesView />);
    expect(await screen.findByText("Aucune entreprise pour le moment")).toBeInTheDocument();
  });

  it("affiche l’erreur de chargement et permet de réessayer", async () => {
    let attempts = 0;
    mockApi(sessionHandler, ({ method, url }) => {
      if (method === "GET" && url.startsWith("/api/backend/companies?")) {
        attempts += 1;
        return attempts === 1 ? { status: 500, json: {} } : { json: page([ATLAS]) };
      }
    });
    renderWithProviders(<CompaniesView />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/indisponible/i);
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("Atlas Bâtiment")).toBeInTheDocument();
  });

  it("envoie la recherche au serveur (avec délai anti-rafale)", async () => {
    const { calls } = mockApi(sessionHandler, list(page([ATLAS])));
    renderWithProviders(<CompaniesView />);
    await screen.findByText("Atlas Bâtiment");
    await userEvent.type(screen.getByLabelText(/rechercher une entreprise/i), "atl");
    await waitFor(() => expect(calls.some((c) => c.url.includes("q=atl"))).toBe(true));
    expect(calls.filter((c) => c.url.includes("q=a&")).length).toBe(0); // pas un appel par frappe
  });

  it("crée une entreprise puis recharge la liste", async () => {
    let created = false;
    const { calls } = mockApi(
      sessionHandler,
      ({ method, url }) => (method === "POST" && url === "/api/backend/companies" ? ((created = true), { status: 201, json: { ...ATLAS, id: 8 } }) : undefined),
      list(() => page(created ? [ATLAS] : [])),
    );
    renderWithProviders(<CompaniesView />);
    await screen.findByText("Aucune entreprise pour le moment");
    await userEvent.click(screen.getAllByRole("button", { name: "Ajouter une entreprise" })[0]);
    await userEvent.type(screen.getByLabelText(/nom de l.entreprise/i), "Atlas Bâtiment");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter l’entreprise" }));
    expect(await screen.findByText("Atlas Bâtiment")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Atlas Bâtiment", email: null, description: null });
  });

  it("valide le formulaire côté client avant tout appel", async () => {
    const { calls } = mockApi(sessionHandler, list(emptyPage));
    renderWithProviders(<CompaniesView />);
    await screen.findByText("Aucune entreprise pour le moment");
    await userEvent.click(screen.getAllByRole("button", { name: "Ajouter une entreprise" })[0]);
    await userEvent.type(screen.getByLabelText(/adresse e-mail/i), "mauvais");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter l’entreprise" }));
    expect(await screen.findByText(/saisissez le nom/i)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("affiche le conflit 409 (nom déjà utilisé) sur le champ concerné", async () => {
    mockApi(
      sessionHandler,
      ({ method, url }) => (method === "POST" && url === "/api/backend/companies" ? { status: 409, json: { detail: "Une entreprise portant ce nom existe déjà" } } : undefined),
      list(page([ATLAS])),
    );
    renderWithProviders(<CompaniesView />);
    await screen.findByText("Atlas Bâtiment");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter une entreprise" }));
    await userEvent.type(screen.getByLabelText(/nom de l.entreprise/i), "Atlas Bâtiment");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter l’entreprise" }));
    expect(await screen.findByText("Une entreprise portant ce nom existe déjà")).toBeInTheDocument();
  });

  it("supprime après confirmation", async () => {
    let deleted = false;
    const { calls } = mockApi(
      sessionHandler,
      ({ method, url }) => (method === "DELETE" && url === "/api/backend/companies/7" ? ((deleted = true), { status: 204, empty: true }) : undefined),
      list(() => page(deleted ? [] : [ATLAS])),
    );
    renderWithProviders(<CompaniesView />);
    await userEvent.click(await screen.findByRole("button", { name: "Supprimer Atlas Bâtiment" }));
    const dialog = screen.getByRole("dialog", { name: /supprimer cette entreprise/i });
    await userEvent.click(within(dialog).getByRole("button", { name: "Supprimer" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
    expect(await screen.findByText("Aucune entreprise pour le moment")).toBeInTheDocument();
  });
});
