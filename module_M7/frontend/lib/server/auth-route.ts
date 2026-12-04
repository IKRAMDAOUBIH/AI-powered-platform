import { NextResponse } from "next/server";
import {
  BACKEND_TIMEOUT_MS,
  BACKEND_UNREACHABLE,
  BACKEND_URL,
  SESSION_COOKIE,
  isSameOrigin,
  jsonError,
  sessionCookieOptions,
} from "./backend";

/**
 * Relaie /auth/login ou /auth/register vers le Backend puis dépose le JWT dans un cookie HttpOnly.
 * Le jeton n’est jamais renvoyé au navigateur dans le corps de la réponse.
 */
export async function authenticate(request: Request, backendPath: "/auth/login" | "/auth/register") {
  if (!isSameOrigin(request)) return jsonError(403, "Origine de la requête refusée.");

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return jsonError(400, "Corps de requête JSON invalide.");
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}${backendPath}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
  } catch {
    return jsonError(502, BACKEND_UNREACHABLE);
  }

  const data = (await upstream.json().catch(() => null)) as
    | { access_token?: string; detail?: unknown }
    | null;

  if (!upstream.ok || !data?.access_token) {
    const headers: Record<string, string> = { "Cache-Control": "no-store" };
    const retryAfter = upstream.headers.get("retry-after");
    if (retryAfter) headers["Retry-After"] = retryAfter;
    if (upstream.ok) return jsonError(502, "Réponse inattendue du Backend.");
    return NextResponse.json(data ?? { detail: "La requête a échoué." }, {
      status: upstream.status,
      headers,
    });
  }

  const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  response.cookies.set(SESSION_COOKIE, data.access_token, sessionCookieOptions(data.access_token));
  return response;
}
