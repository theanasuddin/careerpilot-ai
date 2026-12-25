import { NextResponse, type NextRequest } from "next/server";

import { DEMO_COOKIE } from "@/lib/demo";
import { HOME_PATH, safeNextPath } from "@/lib/redirect";
import { redirectKeepingCookies, updateSession } from "@/lib/supabase/proxy";

// Next reads this list at build time, so it has to be written out in full. Every page in
// app/(app) needs a line here, which proxy.test.ts checks.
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

/** Another site can send someone to this page with a link or a text in the address. */
function bringsAnAd({ nextUrl: { searchParams }, headers }: NextRequest): boolean {
  // Old browsers don't say where someone comes from.
  const from = headers.get("sec-fetch-site");
  const theirs = from === "same-origin" || from === "none";
  return !theirs && !searchParams.has("ask") && ["title", "text", "url"].some((name) => searchParams.has(name));
}

/** Then nothing is opened or read before they press the button. */
function askFirst(request: NextRequest): NextResponse {
  const url = request.nextUrl.clone();
  url.searchParams.set("ask", "1");
  return NextResponse.redirect(url);
}

/**
 * Optimistic routing only: send signed-out visitors to sign-in and signed-in ones past
 * it. The API checks the token on every request, so this is about comfort, not security.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  // It only sends people on, wherever they come from.
  if (pathname === "/jobs/share") return NextResponse.next();
  if (pathname === "/jobs/add" && bringsAnAd(request)) return askFirst(request);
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
