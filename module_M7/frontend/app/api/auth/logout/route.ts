import { NextResponse } from "next/server";
import { SESSION_COOKIE, clearedCookieOptions, isSameOrigin, jsonError } from "@/lib/server/backend";

/** Déconnexion : supprime le cookie de session (le JWT du Backend est sans état). */
export async function POST(request: Request) {
  if (!isSameOrigin(request)) return jsonError(403, "Origine de la requête refusée.");
  const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  response.cookies.set(SESSION_COOKIE, "", clearedCookieOptions);
  return response;
}
