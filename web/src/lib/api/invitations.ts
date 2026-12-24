import { getApi } from "./client";
import { call } from "./errors";

/** For someone whose invitation has run out. Afterwards Supabase sends them a link when they ask. */
export function renewInvitation(email: string): Promise<unknown> {
  return call(getApi().POST("/invitations/renew", { body: { email } }));
}
