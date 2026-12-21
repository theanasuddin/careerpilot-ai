import { createBrowserClient } from "@supabase/ssr";

import { publicEnv } from "@/lib/env";

type BrowserClient = ReturnType<typeof createBrowserClient>;

let client: BrowserClient | undefined;

/** The browser's Supabase client. It keeps the session in cookies the proxy can read. */
export function getSupabase(): BrowserClient {
  if (!client) {
    const { supabaseUrl, supabaseKey } = publicEnv();
    client = createBrowserClient(supabaseUrl, supabaseKey);
  }
  return client;
}
