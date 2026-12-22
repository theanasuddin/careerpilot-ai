"use client";

import { ArrowLeft, ArrowUpRight, CircleAlert, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button, buttonClasses } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { ConfirmDialog } from "@/components/ui/dialog";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import type { Job } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { useDeleteJob, useJob } from "@/lib/api/queries";
import { allPlacesLabel, minutesAgoLabel, placeLabel, postedPhrase } from "@/lib/jobs";

import { EnglishCard } from "./english-card";
import { JobAd } from "./job-ad";
import { JobChips } from "./job-card";
import { JOBS_LIST_KEY } from "./jobs-view";
import { RequirementsCard } from "./requirements-card";

function readListUrl(): string {
  return sessionStorage.getItem(JOBS_LIST_KEY) ?? "/jobs";
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

function ExternalLink({ href, variant, children }: { href: string; variant: "primary" | "secondary"; children: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={buttonClasses(variant)}>
      {children}
      <ArrowUpRight aria-hidden="true" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

function DeleteButton({ job, backHref }: { job: Job; backHref: string }) {
  const [open, setOpen] = useState(false);
  const remove = useDeleteJob();
  const router = useRouter();
  const error = remove.error instanceof ApiError ? remove.error.message : remove.error ? "Something went wrong. Try again." : null;

  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        <Trash2 aria-hidden="true" />
        Delete
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title={`Delete ${job.title}?`}
        description="You added this ad yourself, so it's gone once you delete it. You can paste it in again."
        confirm="Delete"
        pending={remove.isPending}
        error={error}
        onConfirm={() => remove.mutate(job.id, { onSuccess: () => router.push(backHref) })}
      />
    </>
  );
}

function Header({ job, backHref }: { job: Job; backHref: string }) {
  const places = allPlacesLabel(job);
  return (
    <header className="space-y-4">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{job.title}</h1>
        <p className="text-fg-muted">
          {job.company.website ? (
            <a
              href={job.company.website}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-fg underline-offset-4 hover:underline"
            >
              {job.company.name}
            </a>
          ) : (
            <span className="font-medium text-fg">{job.company.name}</span>
          )}
          <span aria-hidden="true"> · </span>
          {placeLabel(job)}
        </p>
      </div>
      <div className="flex flex-wrap gap-1.5 empty:hidden">
        <JobChips job={job} />
        {job.department ? <Chip>{job.department}</Chip> : null}
      </div>
      {places ? <p className="text-sm text-fg-muted">Open in {places}.</p> : null}
      <div className="flex flex-wrap items-center gap-3 empty:hidden">
        {job.pasted ? (
          <>
            {job.url ? (
              <ExternalLink href={job.url} variant="primary">
                Open the ad
              </ExternalLink>
            ) : null}
            <DeleteButton job={job} backHref={backHref} />
          </>
        ) : (
          <>
            {!job.closed_at && (job.apply_url ?? job.url) ? (
              <ExternalLink href={(job.apply_url ?? job.url)!} variant="primary">
                Apply on the employer&apos;s site
              </ExternalLink>
            ) : null}
            {job.url ? (
              <ExternalLink href={job.url} variant="secondary">
                Original ad
              </ExternalLink>
            ) : null}
          </>
        )}
      </div>
    </header>
  );
}

export function JobDetail({ id }: { id: number }) {
  const { data: job, isPending, error, refetch } = useJob(id);
  const backHref = useClientValue(readListUrl, "/jobs");

  return (
    <article className="space-y-6">
      <Link
        href={backHref}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to jobs
      </Link>

      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <>
          <Header job={job} backHref={backHref} />

          {job.closed_at ? (
            <Card className="flex items-start gap-3" role="status">
              <CircleAlert className="mt-0.5 size-5 shrink-0 text-accent-text" aria-hidden="true" />
              <p className="text-sm text-fg">
                This job is no longer on {job.company.name}&apos;s career site. It was last seen on{" "}
                {formatDate(job.last_seen_at)}, so it has probably been filled.
              </p>
            </Card>
          ) : null}

          <EnglishCard job={job} />
          <RequirementsCard job={job} />

          <Card aria-labelledby="ad-heading">
            <h2 id="ad-heading" className="mb-4 text-lg font-semibold leading-tight text-fg">
              The ad
            </h2>
            <div lang={job.language ?? undefined}>
              <JobAd html={job.description_html} />
            </div>
          </Card>

          <p className="text-xs leading-relaxed text-fg-muted">
            {job.pasted ? (
              <>You added this ad {postedPhrase(job.first_seen_at)}. Only you can see it.</>
            ) : (
              <>
                Posted {postedPhrase(job.listed_at)}. CareerPilot last saw this ad on the
                employer&apos;s site {minutesAgoLabel(job.last_seen_at)}. The text is the employer&apos;s
                own, with only unsafe formatting removed.
              </>
            )}
          </p>
        </>
      )}
    </article>
  );
}
