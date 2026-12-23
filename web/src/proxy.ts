import { NextResponse, type NextRequest } from "next/server";

import { DEMO_COOKIE } from "@/lib/demo";
import { HOME_PATH, safeNextPath } from "@/lib/redirect";
import { redirectKeepingCookies, updateSession } from "@/lib/supabase/proxy";

// Next reads this list at build time, so it has to be written out in full. Every page in
// app/(app) and app/print needs a line here, which proxy.test.ts checks.
export const config = {
  matcher: [
    "/",
    "/sign-in",
    "/today/:path*",
    "/jobs/:path*",
    "/applications/:path*",
    "/documents/:path*",
    "/profile/:path*",
    "/insights/:path*",
    "/agent/:path*",
    "/settings/:path*",
    "/print/:path*",
  ],
};

const SUBPAGES = "/:path*";

// Pages that need a signed-in user.
const APP_PATHS = config.matcher
  .filter((path) => path.endsWith(SUBPAGES))
  .map((path) => path.slice(0, -SUBPAGES.length));

function isAppPath(pathname: string): boolean {
  return APP_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

/**
 * Optimistic routing only: send signed-out visitors to sign-in and signed-in ones past
 * it. The API checks the token on every request, so this is about comfort, not security.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  // The demo needs no account, and nothing from Supabase.
  if (request.cookies.get(DEMO_COOKIE)?.value && isAppPath(pathname)) return NextResponse.next();

  const { response, signedIn } = await updateSession(request);

  if (!signedIn && isAppPath(pathname)) {
    const url = request.nextUrl.clone();
    url.pathname = "/sign-in";
    url.search = "";
    url.searchParams.set("next", `${pathname}${search}`);
    return redirectKeepingCookies(url, response);
  }

  if (signedIn && (pathname === "/" || pathname === "/sign-in")) {
    const target = safeNextPath(request.nextUrl.searchParams.get("next"), HOME_PATH);
    return redirectKeepingCookies(new URL(target, request.url), response);
  }

  return response;
}
