import type { EmailOtpType } from "@supabase/supabase-js";
import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";

import { safeNextPath } from "@/lib/redirect";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const EMAIL_LINK_TYPES: EmailOtpType[] = ["email", "magiclink", "invite", "signup", "recovery", "email_change"];

/**
 * Where sign-in links land. Handles both kinds:
 * - token_hash and type, from our email templates. Works in any browser, so a link sent
 *   from a laptop can be opened on a phone.
 * - code, from GitHub sign-in and Supabase's default templates. Needs the same browser.
 */
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const next = safeNextPath(params.get("next"));

  if (params.get("error_code") || params.get("error")) {
    const expired = params.get("error_code") === "otp_expired";
    redirect(`/sign-in?error=${expired ? "link_expired" : "sign_in_failed"}`);
  }

  const supabase = await createSupabaseServerClient();
  const tokenHash = params.get("token_hash");
  const type = params.get("type") as EmailOtpType | null;
  const code = params.get("code");

  if (tokenHash && type && EMAIL_LINK_TYPES.includes(type)) {
    const { error } = await supabase.auth.verifyOtp({ type, token_hash: tokenHash });
    if (!error) redirect(next);
    redirect("/sign-in?error=link_expired");
  }

  if (code) {
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) redirect(next);
    redirect("/sign-in?error=other_browser");
  }

  redirect("/sign-in?error=sign_in_failed");
}
