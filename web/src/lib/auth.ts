import { getSupabase } from "@/lib/supabase/client";

/** Sign out on this device and start fresh on the sign-in page. */
export async function signOut(): Promise<void> {
  await getSupabase().auth.signOut({ scope: "local" });
  // A full page load drops every cached query along with the session.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
  window.location.assign("/sign-in");
}
