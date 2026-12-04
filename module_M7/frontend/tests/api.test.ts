import { describe, expect, it, vi } from "vitest";
import { ApiError, UNAUTHORIZED_EVENT, api } from "@/lib/api";
import { mockApi } from "./helpers";

describe("client API centralisé", () => {
  it("login passe par /api/auth/login sans jamais manipuler de jeton", async () => {
    const { calls } = mockApi(({ url }) => (url === "/api/auth/login" ? { json: { ok: true } } : undefined));
    await api.login({ email: "a@b.ma", password: "motdepasse1" });
    expect(calls[0]).toMatchObject({ method: "POST", url: "/api/auth/login", body: { email: "a@b.ma", password: "motdepasse1" } });
    expect(calls[0].headers.authorization).toBeUndefined();
  });

  it("construit la query string en ignorant les valeurs vides", async () => {
    const { calls } = mockApi(() => ({ json: { items: [], total: 0, page: 1, page_size: 10, pages: 1 } }));
    await api.listTenders({ q: "route", follow_up: "", type: "travaux", domain: undefined, page: 2, page_size: 10, sort: "deadline", order: "asc" });
    expect(calls[0].url).toBe("/api/backend/tenders?q=route&type=travaux&page=2&page_size=10&sort=deadline&order=asc");
  });

  it("transforme une erreur 422 FastAPI en erreurs par champ", async () => {
    mockApi(() => ({
      status: 422,
      json: { detail: [{ loc: ["body", "email"], msg: "invalid", type: "value_error" }, { loc: ["body", "name"], msg: "Value error, Trop court", type: "x" }] },
    }));
    const error = await api.createCompany({ name: "X" }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(422);
    expect((error as ApiError).fieldErrors.email).toMatch(/e-mail/i);
    expect((error as ApiError).fieldErrors.name).toBeDefined();
  });

  it("reprend le message `detail` du Backend (409, 400…)", async () => {
    mockApi(() => ({ status: 409, json: { detail: "Une entreprise portant ce nom existe déjà" } }));
    await expect(api.createCompany({ name: "Atlas" })).rejects.toMatchObject({ status: 409, message: "Une entreprise portant ce nom existe déjà" });
  });

  it("signale l’expiration de session (401) mais pas un échec de connexion", async () => {
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    mockApi(() => ({ status: 401, json: { detail: "Session expirée ou jeton invalide" } }));

    await expect(api.listCompanies()).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);

    await expect(api.login({ email: "a@b.ma", password: "x" })).rejects.toMatchObject({ status: 401 });
    await expect(api.me()).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1); // login et me ne déclenchent pas l’événement
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
  });

  it("gère une réponse 204 et un Backend injoignable", async () => {
    mockApi(() => ({ status: 204, empty: true }));
    await expect(api.deleteCompany(3)).resolves.toBeUndefined();

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.health()).rejects.toMatchObject({ status: 0 });
  });

  it("téléverse un document en multipart (sans Content-Type forcé)", async () => {
    const { calls } = mockApi(() => ({ status: 201, json: { id: 9 } }));
    const file = new File(["%PDF-1.4"], "cps.pdf", { type: "application/pdf" });
    await api.uploadDocument(4, file, "CPS");
    expect(calls[0].url).toBe("/api/backend/tenders/4/documents");
    expect(calls[0].body).toBeInstanceOf(FormData);
    expect((calls[0].body as FormData).get("kind")).toBe("CPS");
    expect(calls[0].headers["content-type"]).toBeUndefined();
  });
});
