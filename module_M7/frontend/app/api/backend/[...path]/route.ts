import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import {
  BACKEND_TIMEOUT_MS,
  BACKEND_UNREACHABLE,
  BACKEND_URL,
  SESSION_COOKIE,
  clearedCookieOptions,
  isSameOrigin,
  jsonError,
} from "@/lib/server/backend";

/**
 * Proxy authentifié vers le Backend FastAPI.
 *
 * - Ajoute `Authorization: Bearer <JWT>` à partir du cookie HttpOnly (le navigateur ne voit jamais le jeton).
 * - Liste blanche des ressources : aucune route inconnue n’est relayée.
 * - /auth/login et /auth/register sont exclus : ils passent par /api/auth/* qui gère le cookie.
 * - Les corps de requête (JSON ou multipart) sont relayés en flux, sans mise en mémoire.
 */

const ALLOWED_ROOTS = new Set([
  "auth",
  "companies",
  "company-documents",
  "tenders",
  "documents",
  "proposals",
  "chiffrage",
  "compliance",
  "prediction",
  "dashboard",
  "health",
  "db-check",
  "tables-check",
]);
const BLOCKED_PATHS = new Set(["auth/login", "auth/register"]);
const SEGMENT = /^[A-Za-z0-9._~-]+$/;
const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "retry-after",
  "x-content-type-options",
];

async function handle(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const { path } = await context.params;

  if (!path.length || !path.every((segment) => SEGMENT.test(segment) && segment !== "." && segment !== "..")) {
    return jsonError(404, "Ressource introuvable.");
  }
  const joined = path.join("/");
  if (!ALLOWED_ROOTS.has(path[0]) || BLOCKED_PATHS.has(joined)) {
    return jsonError(404, "Ressource introuvable.");
  }

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  if (hasBody && !isSameOrigin(request)) return jsonError(403, "Origine de la requête refusée.");

  const token = (await cookies()).get(SESSION_COOKIE)?.value;

  const headers = new Headers({ Accept: "application/json" });
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    cache: "no-store",
    signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
  };
  if (hasBody && request.body) {
    init.body = request.body;
    init.duplex = "half";
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}/${joined}${request.nextUrl.search}`, init);
  } catch (err) {
    if (err instanceof Error && (err.name === "TimeoutError" || err.name === "AbortError")) {
      return jsonError(
        504,
        "Le délai de réponse du serveur IA a été dépassé. Patientez quelques instants puis actualisez la page.",
      );
    }
    return jsonError(502, BACKEND_UNREACHABLE);
  }

  const responseHeaders = new Headers({ "Cache-Control": "private, no-store" });
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }

  const response = new Response(upstream.status === 204 ? null : upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });

  // Jeton refusé par le Backend (expiré, compte supprimé ou désactivé) : on retire le cookie.
  if (upstream.status === 401 && token) {
    const parts = [`${SESSION_COOKIE}=`, "Path=/", "Max-Age=0", "HttpOnly", "SameSite=Lax"];
    if (clearedCookieOptions.secure) parts.push("Secure");
    response.headers.append("Set-Cookie", parts.join("; "));
  }
  return response;
}

export { handle as GET, handle as POST, handle as PATCH, handle as DELETE };
