import { ApiError } from "@/lib/api/errors";
import { sayGoodbye } from "@/lib/auth";
import { demoToken, endDemo } from "@/lib/demo";

let leaving = false;

/**
 * Leads people away from a page that has nothing for them any more. When a session ends, all
 * requests of the page fail together, and only the first of them decides where to go.
 */
export function leaveWhenOver(error: unknown): void {
  if (leaving || !(error instanceof ApiError) || error.status !== 401) return;
  leaving = true;
  // Someone who comes back with the back button may need it again.
  window.addEventListener("pageshow", ({ persisted }) => {
    if (persisted) leaving = false;
  });

  if (demoToken()) {
    endDemo();
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears the copy's data
    window.location.assign("/demo?over=1");
    return;
  }
  if (error.code === "account_deleted") {
    // In another window or on another device. The sign-in page would send them back here for
    // as long as their old token is good.
    void sayGoodbye();
    return;
  }
  const next = `${window.location.pathname}${window.location.search}`;
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
  window.location.assign(`/sign-in?next=${encodeURIComponent(next)}&reason=expired`);
}
