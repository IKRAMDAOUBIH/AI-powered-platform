import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/server/constants";

/**
 * Protection des routes (première barrière, avant le rendu) :
 * - /dashboard/* sans session -> /login?next=…
 * - /login et /register avec session -> /dashboard
 *
 * La validité réelle du jeton est vérifiée par le Backend (/auth/me) ; ce proxy ne lit que la
 * présence du cookie. Il ne couvre volontairement PAS /api/* : Next.js met en mémoire tampon
 * (10 Mo) les corps de requête interceptés, ce qui casserait les téléversements de DCE.
 */
export function proxy(request: NextRequest) {
  const hasSession = Boolean(request.cookies.get(SESSION_COOKIE)?.value);
  const { pathname, search } = request.nextUrl;

  if (pathname.startsWith("/dashboard") && !hasSession) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }

  if ((pathname === "/login" || pathname === "/register") && hasSession) {
    const url = request.nextUrl.clone();
    url.pathname = "/dashboard";
    url.search = "";
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/login", "/register"],
};
