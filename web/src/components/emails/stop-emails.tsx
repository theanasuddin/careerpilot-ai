"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import type { EmailSwitches } from "@/lib/api/client";
import { useEmailSwitches, useSaveEmailSwitches } from "@/lib/api/emails";
import { ApiError } from "@/lib/api/errors";

const EMAILS: { name: keyof EmailSwitches; label: string; hint: string }[] = [
  { name: "daily", label: "Daily email", hint: "Jobs picked for you, and what's coming up on your board." },
  {
    name: "alerts",
    label: "An email right away for a very good match",
    hint: "When a new job scores high.",
  },
  {
    name: "closing",
    label: "A note the evening before a saved job closes",
    hint: "With what's ready for it and what isn't.",
  },
  {
    name: "interviews",
    label: "The evening before an interview",
    hint: "When and where it is, and what to have at hand.",
  },
  {
    name: "weekly",
    label: "Your week, on Fridays",
    hint: "What you sent, who answered, and which jobs are still open.",
  },
];
const NONE: EmailSwitches = { daily: false, alerts: false, closing: false, interviews: false, weekly: false };

export function StopEmails() {
  const token = useSearchParams().get("token");
  return token ? <Switches token={token} /> : <NoSuchLink />;
}

/** Opening the page changes nothing, because mail programs open links to look at them. */
function Switches({ token }: { token: string }) {
  const { data, error, refetch } = useEmailSwitches(token);
  const save = useSaveEmailSwitches(token);

  if (error && !data) {
    if (error instanceof ApiError && [404, 422].includes(error.status)) return <NoSuchLink />;
    return (
      <div className="mt-4 space-y-4">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!data) return <Skeleton className="mt-6 h-52 rounded-lg" />;

  // A switch moves at once, and back when it didn't work.
  const shown: EmailSwitches = save.isPending ? save.variables : data;
  const off = EMAILS.every(({ name }) => !data[name]);
  return (
    <div className="mt-2 space-y-6">
      <p role="status" className="text-sm leading-relaxed text-fg-muted">
        {off
          ? "Done. Landswell won't send you any more of these. Sign-in links still come when you ask for one."
          : "Choose what Landswell may send you. It takes effect right away."}
      </p>
      {EMAILS.map(({ name, label, hint }) => (
        <Switch
          key={name}
          label={label}
          hint={hint}
          checked={shown[name]}
          disabled={save.isPending}
          onChange={(event) => save.mutate({ ...data, [name]: event.target.checked })}
        />
      ))}
      <Problem error={save.error} />
      <div className="flex flex-wrap items-center gap-4 border-t border-line pt-5">
        {off ? null : (
          <Button disabled={save.isPending} onClick={() => save.mutate(NONE)}>
            Stop all of them
          </Button>
        )}
        <Link
          href="/settings#emails"
          className="text-sm text-fg-muted underline decoration-dotted underline-offset-4 hover:text-fg"
        >
          More settings
        </Link>
      </div>
    </div>
  );
}

function NoSuchLink() {
  return (
    <p className="mt-2 text-sm leading-relaxed text-fg-muted">
      This link doesn&apos;t work any more. You can choose your emails{" "}
      <Link href="/settings#emails" className="font-medium text-accent-text underline-offset-4 hover:underline">
        in Settings
      </Link>
      .
    </p>
  );
}
