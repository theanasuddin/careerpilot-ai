"use client";

import { ArrowUpRight } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { buttonClasses } from "@/components/ui/button-classes";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useMoveJob } from "@/lib/api/applications";
import type { JobSummary } from "@/lib/api/client";

export function ExternalLink({
  href,
  variant,
  onClick,
  children,
}: {
  href: string;
  variant: "primary" | "secondary";
  onClick?: () => void;
  children: ReactNode;
}) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      onClick={onClick}
      className={buttonClasses(variant, "md", "max-w-full")}
    >
      <span className="truncate">{children}</span>
      <ArrowUpRight aria-hidden="true" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

/**
 * The link to the employer's form, with other buttons beside it. Someone who comes back from
 * there gets asked whether they've applied, and one click moves the job along.
 */
export function SendIt({
  job,
  applyUrl,
  children,
}: {
  job: JobSummary;
  /** Null when there's nowhere to send it. */
  applyUrl: string | null;
  children?: ReactNode;
}) {
  const [asking, setAsking] = useState(false);
  const move = useMoveJob(job);
  const sent = job.application !== null && job.application.stage !== "saved";
  useOnLeave(() => setAsking(false));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {applyUrl && !sent ? (
          <ExternalLink href={applyUrl} variant="primary" onClick={() => setAsking(true)}>
            {job.mine ? "Open the ad" : "Apply on the employer's site"}
          </ExternalLink>
        ) : null}
        {children}
      </div>
      {job.made_up && !job.closed_at && !sent ? (
        <p className="text-sm text-fg-muted">
          {job.company.name} is made up, so there&apos;s nowhere to send this. For a real job, the
          employer&apos;s form is one click away from here.
        </p>
      ) : null}
      {asking && !sent ? (
        <div
          role="status"
          className="flex animate-fade flex-wrap items-center gap-x-4 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm ring-1 ring-line"
        >
          <p className="flex-1 text-fg">Have you sent your application?</p>
          <div className="flex gap-2">
            <Button size="sm" disabled={move.isPending} onClick={() => move.mutate("applied")}>
              Yes, I applied
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setAsking(false)}>
              Not yet
            </Button>
          </div>
          <Problem error={move.error} />
        </div>
      ) : null}
    </div>
  );
}
