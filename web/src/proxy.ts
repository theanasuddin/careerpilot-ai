import type { NextRequest } from "next/server";

import { HOME_PATH, safeNextPath } from "@/lib/redirect";
import { redirectKeepingCookies, updateSession } from "@/lib/supabase/proxy";

// Pages that need a signed-in user. Keep in step with the matcher below.
const APP_PATHS = ["/today", "/jobs", "/applications", "/documents", "/insights", "/agent", "/settings"];

function isAppPath(pathname: string): boolean {
  return APP_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

/**
 * Optimistic routing only: send signed-out visitors to sign-in and signed-in ones past
 * it. The API checks the token on every request, so this is about comfort, not security.
 */
export async function proxy(request: NextRequest) {
  const { response, signedIn } = await updateSession(request);
  const { pathname, search } = request.nextUrl;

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

export const config = {
  matcher: [
    "/",
    "/sign-in",
    "/today/:path*",
    "/jobs/:path*",
    "/applications/:path*",
    "/documents/:path*",
    "/insights/:path*",
    "/agent/:path*",
    "/settings/:path*",
  ],
};
