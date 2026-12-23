/** Has the token for a visitor's own copy of the demo. It's a cookie, because proxy.ts has to let
 * them in on the server. Scripts can read it: all it opens is a made-up person's job search. */
export const DEMO_COOKIE = "cp-demo";
const LASTS_SECONDS = 24 * 60 * 60;

/** Marks the page before the first paint, so the bar at the top doesn't push it down later. In
 * CSS, that's the `demo:` variant. */
export const DEMO_SCRIPT = `(function(){if(/(^|; )${DEMO_COOKIE}=./.test(document.cookie))document.documentElement.dataset.demo=""})()`;

function readCookie(): string | null {
  const start = `${DEMO_COOKIE}=`;
  const found = document.cookie.split("; ").find((each) => each.startsWith(start));
  return found?.slice(start.length) || null;
}

let token: string | null | undefined;

/**
 * The token when this page is the demo's, or else null. It's read once, so someone who opens the
 * demo in another tab goes on with their own account in this one.
 */
export function demoToken(): string | null {
  if (token === undefined) token = readCookie();
  return token;
}

function writeCookie(value: string, seconds: number): void {
  const secure = window.location.protocol === "https:" ? "; secure" : "";
  document.cookie = `${DEMO_COOKIE}=${value}; path=/; max-age=${seconds}; samesite=lax${secure}`;
}

/** From the next full page load on, the pages show this copy. */
export function startDemo(newToken: string): void {
  writeCookie(newToken, LASTS_SECONDS);
}

export function endDemo(): void {
  writeCookie("", 0);
}
