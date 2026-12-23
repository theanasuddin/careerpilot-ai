import { getApi } from "@/lib/api/client";
import { call } from "@/lib/api/errors";
import { endDemo } from "@/lib/demo";
import { getSupabase } from "@/lib/supabase/client";

/** Sign out on this device and start fresh on the sign-in page. */
export async function signOut(): Promise<void> {
  await getSupabase().auth.signOut({ scope: "local" });
  // A full page load drops every cached query along with the session.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
  window.location.assign("/sign-in");
}

/** Throw a visitor's copy away, which makes room for somebody else's. Someone with an account is
 * back in it after this. */
export async function leaveDemo(): Promise<void> {
  // It's gone after a day in any case.
  await call(getApi().DELETE("/demo")).catch(() => {});
  endDemo();
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears the copy's data
  window.location.assign("/");
}
