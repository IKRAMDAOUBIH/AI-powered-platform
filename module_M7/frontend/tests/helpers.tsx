import type { ReactElement } from "react";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { Providers } from "@/components/providers/providers";

export interface MockResponse {
  status?: number;
  json?: unknown;
  /** Réponse sans corps (204). */
  empty?: boolean;
}

export interface RecordedCall {
  method: string;
  url: string;
  body: unknown;
  headers: Record<string, string>;
}

export type Handler = (call: RecordedCall) => MockResponse | undefined;

export const USER = {
  id: 1,
  full_name: "Alice Martin",
  email: "alice@example.com",
  role: "user",
  is_active: true,
  created_at: "2026-11-01T10:00:00",
};

/** Remplace `fetch` : les handlers sont essayés dans l’ordre, le premier qui répond l’emporte. */
export function mockApi(...handlers: Handler[]) {
  const calls: RecordedCall[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers: Record<string, string> = {};
    new Headers(init?.headers).forEach((value, key) => (headers[key] = value));
    let body: unknown = init?.body ?? null;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        /* texte brut */
      }
    }
    const call: RecordedCall = { method: init?.method ?? "GET", url: String(input), body, headers };
    calls.push(call);

    for (const handler of handlers) {
      const result = handler(call);
      if (result) {
        if (result.empty || result.status === 204) return new Response(null, { status: 204 });
        return new Response(JSON.stringify(result.json ?? {}), {
          status: result.status ?? 200,
          headers: { "Content-Type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ detail: `Aucun mock pour ${call.method} ${call.url}` }), { status: 599 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

/** Handler de session : `/auth/me` renvoie l’utilisateur de test. */
export const sessionHandler: Handler = ({ url }) =>
  url === "/api/backend/auth/me" ? { json: USER } : undefined;

export const emptyPage = { items: [], total: 0, page: 1, page_size: 10, pages: 1 };

export function renderWithProviders(ui: ReactElement) {
  return render(<Providers>{ui}</Providers>);
}
