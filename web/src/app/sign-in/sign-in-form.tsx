"use client";

import { CircleAlert, Mail, MailCheck } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { GitHubMark } from "@/components/brand/github-mark";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input } from "@/components/ui/field";
import { publicEnv } from "@/lib/env";
import { safeNextPath } from "@/lib/redirect";
import { getSupabase } from "@/lib/supabase/client";

const LINK_ERRORS: Record<string, string> = {
  link_expired: "That sign-in link has expired or was already used. Ask for a new one below.",
  invite_expired:
    "The link in your invite has expired or was already used. Type the email address it went to, and you get a new one.",
  other_browser:
    "That link was opened in a different browser from the one you asked for it in. Ask for a new link here, or open it in the browser you used before.",
  sign_in_failed: "We couldn't sign you in. Try again, or ask for a new link.",
};

const NOT_SENT = "We couldn't send the link just now. Try again in a minute.";

type Status =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; email: string }
  | { kind: "error"; message: string };

function looksLikeEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

function confirmUrl(next: string): string {
  return `${window.location.origin}/auth/confirm?next=${encodeURIComponent(next)}`;
}

/** Asks Supabase for a link, and tells what went wrong. */
async function askForLink(email: string, next: string) {
  const { error } = await getSupabase().auth.signInWithOtp({
    email,
    options: { shouldCreateUser: false, emailRedirectTo: confirmUrl(next) },
  });
  return error;
}

export function SignInForm() {
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const linkError = LINK_ERRORS[params.get("error") ?? ""];
  const sessionEnded = params.get("reason") === "expired";

  const [email, setEmail] = useState("");
  const [fieldError, setFieldError] = useState<string>();
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  async function sendLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const address = email.trim();
    if (!looksLikeEmail(address)) {
      setFieldError("Enter an email address, like name@example.com.");
      return;
    }
    setFieldError(undefined);
    setStatus({ kind: "sending" });

    let error = await askForLink(address, next);
    if (error?.code === "signup_disabled") {
      // They were invited and never came in. Supabase takes that for someone who wants to sign up.
      try {
        // Most people who sign in don't need it, so the page doesn't carry it along.
        const { renewInvitation } = await import("@/lib/api/invitations");
        await renewInvitation(address);
      } catch {
        setStatus({ kind: "error", message: NOT_SENT });
        return;
      }
      error = await askForLink(address, next);
      if (error?.code === "signup_disabled") {
        setStatus({ kind: "error", message: "We couldn't renew your invite. Ask the person who invited you for a new one." });
        return;
      }
    }

    if (!error) {
      setStatus({ kind: "sent", email: address });
      return;
    }
    if (error.status === 429 || error.code?.startsWith("over_")) {
      setStatus({ kind: "error", message: "Too many sign-in emails in a short time. Wait a minute, then try again." });
      return;
    }
    if (error.code === "email_address_invalid") {
      setStatus({ kind: "idle" });
      setFieldError("That email address doesn't look right. Check it and try again.");
      return;
    }
    if (error.code === "otp_disabled" || error.status === 422) {
      // No account for this address. Answer as if we sent a link, so the form can't be
      // used to find out who has an invite.
      setStatus({ kind: "sent", email: address });
      return;
    }
    setStatus({ kind: "error", message: NOT_SENT });
  }

  async function signInWithGitHub() {
    setStatus({ kind: "sending" });
    const { error } = await getSupabase().auth.signInWithOAuth({
      provider: "github",
      options: { redirectTo: confirmUrl(next) },
    });
    if (error) setStatus({ kind: "error", message: "GitHub sign-in isn't working right now. Use your email instead." });
  }

  if (status.kind === "sent") {
    return (
      <div className="mt-6 space-y-4" role="status">
        <div className="flex items-start gap-3 rounded-lg bg-fill p-4 ring-1 ring-line">
          <MailCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          <div className="space-y-1 text-sm">
            <p className="font-medium text-fg">Check your inbox</p>
            <p className="leading-relaxed text-fg-muted">
              If <span className="font-medium text-fg">{status.email}</span> has an invite, a sign-in
              link is on its way. It works once and expires after an hour.
            </p>
          </div>
        </div>
        <p className="text-xs leading-relaxed text-fg-muted">
          Nothing after five minutes? Look in your spam folder, check the address above, or ask
          the person who invited you.
        </p>
        <Button variant="ghost" size="sm" className="-ml-3" onClick={() => setStatus({ kind: "idle" })}>
          Use a different email
        </Button>
      </div>
    );
  }

  const notice = status.kind === "error" ? status.message : (linkError ?? (sessionEnded ? "Your session ended. Sign in again to carry on." : null));
  const sending = status.kind === "sending";

  return (
    <div className="mt-6 space-y-5">
      {notice ? (
        <p className="flex items-start gap-2 rounded-lg bg-fill p-3 text-sm text-fg ring-1 ring-line" role="alert">
          <CircleAlert className="mt-0.5 size-4 shrink-0 text-accent-text" aria-hidden="true" />
          <span>{notice}</span>
        </p>
      ) : null}

      <form onSubmit={sendLink} noValidate className="space-y-4">
        <Field id="email" label="Email" error={fieldError}>
          <Input
            id="email"
            type="email"
            name="email"
            autoComplete="email"
            inputMode="email"
            placeholder="name@example.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            {...describedBy("email", { error: fieldError })}
          />
        </Field>
        <Button type="submit" className="w-full" disabled={sending}>
          <Mail aria-hidden="true" />
          {sending ? "Sending..." : "Email me a sign-in link"}
        </Button>
      </form>

      {publicEnv().githubSignIn ? (
        <>
          <div className="flex items-center gap-3 text-xs text-fg-muted">
            <span className="h-px flex-1 bg-line" />
            or
            <span className="h-px flex-1 bg-line" />
          </div>
          <Button variant="secondary" className="w-full" onClick={signInWithGitHub} disabled={sending}>
            <GitHubMark />
            Continue with GitHub
          </Button>
        </>
      ) : null}
    </div>
  );
}
