"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import type { EmailSwitches } from "@/lib/api/client";
import { useEmailSwitches, useSaveEmailSwitches } from "@/lib/api/emails";
import { ApiError, messageOf } from "@/lib/api/errors";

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
        <FieldError>{messageOf(error)}</FieldError>
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!data) return <Skeleton className="mt-6 h-52 rounded-lg" />;

  // A switch moves at once, and back when it didn't work.
  const shown: EmailSwitches = save.isPending ? save.variables : data;
  const off = !data.daily && !data.alerts;
  return (
    <div className="mt-2 space-y-6">
      <p role="status" className="text-sm leading-relaxed text-fg-muted">
        {off
          ? "Done. CareerPilot won't send you any more of these. Sign-in links still come when you ask for one."
          : "Choose what CareerPilot may send you. It takes effect right away."}
      </p>
      <Switch
        label="Daily email"
        hint="Jobs picked for you, and what's coming up on your board."
        checked={shown.daily}
        disabled={save.isPending}
        onChange={(event) => save.mutate({ ...data, daily: event.target.checked })}
      />
      <Switch
        label="An email right away for a very good match"
        hint="When a new job scores high."
        checked={shown.alerts}
        disabled={save.isPending}
        onChange={(event) => save.mutate({ ...data, alerts: event.target.checked })}
      />
      <FieldError>{messageOf(save.error)}</FieldError>
      <div className="flex flex-wrap items-center gap-4 border-t border-line pt-5">
        {off ? null : (
          <Button disabled={save.isPending} onClick={() => save.mutate({ daily: false, alerts: false })}>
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
