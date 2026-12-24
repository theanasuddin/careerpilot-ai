import type { EmailOtpType } from "@supabase/supabase-js";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { NextResponse, type NextRequest } from "next/server";

import { DEMO_COOKIE } from "@/lib/demo";
import { safeNextPath } from "@/lib/redirect";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const EMAIL_LINK_TYPES: EmailOtpType[] = ["email", "magiclink", "invite", "signup", "recovery", "email_change"];

/**
 * Where sign-in links land. Handles both kinds:
 * - token_hash and type, from our email templates. Works in any browser, so a link sent
 *   from a laptop can be opened on a phone. It leads to a page with a button, which signs in.
 * - code, from GitHub sign-in and Supabase's default templates. Needs the same browser.
 */
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;

  if (params.get("error_code") || params.get("error")) {
    const expired = params.get("error_code") === "otp_expired";
    redirect(`/sign-in?error=${expired ? "link_expired" : "sign_in_failed"}`);
  }

  if (params.get("token_hash")) redirect(`/sign-in/link?${params}`);

  const code = params.get("code");
  if (code) {
    const supabase = await createSupabaseServerClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (error) redirect("/sign-in?error=other_browser");
    await leaveDemo();
    redirect(safeNextPath(params.get("next")));
  }

  redirect("/sign-in?error=sign_in_failed");
}

/** The button behind the links in our emails. */
export async function POST(request: NextRequest) {
  const form = await request.formData();
  const [tokenHash, type, next] = ["token_hash", "type", "next"].map((name) => String(form.get(name) ?? ""));

  let problem = "sign_in_failed";
  if (EMAIL_LINK_TYPES.includes(type as EmailOtpType)) {
    const supabase = await createSupabaseServerClient();
    const { error } = await supabase.auth.verifyOtp({ type: type as EmailOtpType, token_hash: tokenHash });
    if (!error) {
      await leaveDemo();
      return see(safeNextPath(next), request);
    }
    if (error.code === "otp_expired") problem = type === "invite" ? "invite_expired" : "link_expired";
  }
  return see(`/sign-in?error=${problem}`, request);
}

/** After a form, a browser only opens the next page the normal way with a 303. */
function see(path: string, request: NextRequest): NextResponse {
  return NextResponse.redirect(new URL(path, request.url), 303);
}

/** Someone who looked around in the demo before is in their own account from here on. */
async function leaveDemo(): Promise<void> {
  (await cookies()).delete(DEMO_COOKIE);
}
