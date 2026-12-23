import { getApi } from "@/lib/api/client";
import { call } from "@/lib/api/errors";
import { endDemo } from "@/lib/demo";
import { startLeaving } from "@/lib/leaving";
import { getSupabase } from "@/lib/supabase/client";

/** Sign out on this device and start fresh on the sign-in page. */
export async function signOut(): Promise<void> {
  await getSupabase().auth.signOut({ scope: "local" });
  // A full page load drops every cached query along with the session.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
  window.location.assign("/sign-in");
}

/** For when the account is gone: the browser still remembers it. */
export async function sayGoodbye(): Promise<void> {
  await getSupabase().auth.signOut({ scope: "local" });
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the account
  window.location.assign("/goodbye");
}

/** Delete the account and everything in it, for good. */
export async function deleteAccount(): Promise<void> {
  await call(getApi().DELETE("/me"));
  await sayGoodbye();
}

/** Throw a visitor's copy away, which makes room for somebody else's. Someone with an account is
 * back in it after this. */
export async function leaveDemo(): Promise<void> {
  // The page may still be loading, and won't get any further without the copy.
  startLeaving();
  // It's gone after a day in any case.
  await call(getApi().DELETE("/demo")).catch(() => {});
  endDemo();
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears the copy's data
  window.location.assign("/");
}
