export const HOME_PATH = "/today";

/**
 * Turn a ?next= value into a path on this site, so a crafted sign-in link can't send
 * someone to another domain after they sign in.
 */
export function safeNextPath(value: string | null | undefined, fallback = HOME_PATH): string {
  if (!value || !value.startsWith("/")) return fallback;
  try {
    const base = "http://careerpilot.invalid";
    const url = new URL(value, base);
    if (url.origin !== base) return fallback;
    if (url.pathname === "/sign-in" || url.pathname.startsWith("/auth/")) return fallback;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return fallback;
  }
}
