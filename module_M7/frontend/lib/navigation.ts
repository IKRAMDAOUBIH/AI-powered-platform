/**
 * Destination après connexion : paramètre `?next=` posé par proxy.ts, limité aux chemins
 * internes de l’espace connecté (protection contre les redirections ouvertes).
 */
export function safeNextPath(fallback = "/dashboard"): string {
  if (typeof window === "undefined") return fallback;
  const next = new URLSearchParams(window.location.search).get("next");
  if (!next || !next.startsWith("/dashboard") || next.startsWith("//") || next.includes("\\")) {
    return fallback;
  }
  return next;
}
