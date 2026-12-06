/**
 * Utilitaires SERVEUR uniquement (Route Handlers). Ne jamais importer depuis un composant client :
 * le jeton JWT ne doit jamais être accessible au JavaScript du navigateur.
 */
import { SESSION_COOKIE } from "./constants";

export { SESSION_COOKIE };

/** URL du Backend FastAPI (variable serveur, jamais exposée au navigateur). */
export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

/** Délai maximal d’un appel au Backend (téléversements DCE et génération LLM locale sur CPU). */
export const BACKEND_TIMEOUT_MS = 300_000;

/** Expiration (secondes Unix) lue dans le JWT, sans vérification de signature. */
export function jwtExpiry(token: string): number | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const json = Buffer.from(part.replace(/-/g, "+").replace(/_/g, "/"), "base64").toString("utf8");
    const exp = (JSON.parse(json) as { exp?: unknown }).exp;
    return typeof exp === "number" ? exp : null;
  } catch {
    return null;
  }
}

/**
 * Le cookie est `Secure` en production. Pour un déploiement HTTP interne (ou un test local
 * avec `next start`), définir SESSION_COOKIE_SECURE=false.
 */
function cookieSecure(): boolean {
  const override = process.env.SESSION_COOKIE_SECURE;
  if (override === "true") return true;
  if (override === "false") return false;
  return process.env.NODE_ENV === "production";
}

export function sessionCookieOptions(token: string) {
  const exp = jwtExpiry(token);
  const maxAge = exp ? Math.max(exp - Math.floor(Date.now() / 1000), 0) : 30 * 60;
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: cookieSecure(),
    path: "/",
    maxAge,
  };
}

export const clearedCookieOptions = {
  httpOnly: true,
  sameSite: "lax" as const,
  secure: cookieSecure(),
  path: "/",
  maxAge: 0,
};

/**
 * Défense CSRF complémentaire à `SameSite=Lax` : pour les requêtes qui modifient des données,
 * l’en-tête Origin (s’il est présent) doit correspondre à l’hôte de l’application.
 */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true; // appel non navigateur (curl, tests) : pas de cookie inter-site possible
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

export function jsonError(status: number, detail: string, headers?: HeadersInit) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store", ...headers } });
}

export const BACKEND_UNREACHABLE =
  "Impossible de joindre le Backend. Vérifiez qu’il est démarré et que BACKEND_URL est correct.";
