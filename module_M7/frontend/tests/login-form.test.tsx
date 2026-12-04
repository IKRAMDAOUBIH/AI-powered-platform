import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/components/forms/login-form";
import { USER, mockApi, renderWithProviders } from "./helpers";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => "/login",
  useSearchParams: () => new URLSearchParams(),
}));

describe("LoginForm", () => {
  beforeEach(() => {
    replace.mockClear();
    window.history.replaceState({}, "", "/login");
  });

  it("refuse un e-mail invalide sans appeler le Backend", async () => {
    const { calls } = mockApi(({ url }) => (url === "/api/backend/auth/me" ? { status: 401, json: { detail: "x" } } : undefined));
    renderWithProviders(<LoginForm />);
    await userEvent.type(screen.getByLabelText(/adresse e-mail/i), "pas-un-email");
    await userEvent.type(screen.getByLabelText(/^mot de passe/i), "motdepasse1");
    await userEvent.click(screen.getByRole("button", { name: /se connecter/i }));
    expect(await screen.findByText(/e-mail valide/i)).toBeInTheDocument();
    expect(calls.some((c) => c.url === "/api/auth/login")).toBe(false);
  });

  it("connecte l’utilisateur puis redirige (en respectant ?next=)", async () => {
    window.history.replaceState({}, "", "/login?next=%2Fdashboard%2Fentreprises");
    const { calls } = mockApi(
      ({ url }) => (url === "/api/backend/auth/me" ? (calls.some((c) => c.url === "/api/auth/login") ? { json: USER } : { status: 401, json: { detail: "x" } }) : undefined),
      ({ url }) => (url === "/api/auth/login" ? { json: { ok: true } } : undefined),
    );
    renderWithProviders(<LoginForm />);
    await userEvent.type(screen.getByLabelText(/adresse e-mail/i), "alice@example.com");
    await userEvent.type(screen.getByLabelText(/^mot de passe/i), "motdepasse1");
    await userEvent.click(screen.getByRole("button", { name: /se connecter/i }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard/entreprises"));
    const login = calls.find((c) => c.url === "/api/auth/login");
    expect(login?.body).toEqual({ email: "alice@example.com", password: "motdepasse1" });
  });

  it("affiche le message du Backend en cas d’identifiants incorrects", async () => {
    mockApi(
      ({ url }) => (url === "/api/backend/auth/me" ? { status: 401, json: { detail: "x" } } : undefined),
      ({ url }) => (url === "/api/auth/login" ? { status: 401, json: { detail: "Email ou mot de passe incorrect" } } : undefined),
    );
    renderWithProviders(<LoginForm />);
    await userEvent.type(screen.getByLabelText(/adresse e-mail/i), "alice@example.com");
    await userEvent.type(screen.getByLabelText(/^mot de passe/i), "mauvais-mdp");
    await userEvent.click(screen.getByRole("button", { name: /se connecter/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email ou mot de passe incorrect");
    expect(replace).not.toHaveBeenCalled();
  });
});
