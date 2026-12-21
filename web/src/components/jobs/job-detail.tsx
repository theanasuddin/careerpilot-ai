"use client";

import { ArrowLeft, ArrowUpRight, CircleAlert } from "lucide-react";
import Link from "next/link";

import { buttonClasses } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import { useJob } from "@/lib/api/queries";
import { allPlacesLabel, minutesAgoLabel, placeLabel, postedPhrase } from "@/lib/jobs";

import { JobAd } from "./job-ad";
import { JobChips } from "./job-card";
import { JOBS_LIST_KEY } from "./jobs-view";

function readListUrl(): string {
  return sessionStorage.getItem(JOBS_LIST_KEY) ?? "/jobs";
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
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
          <header className="space-y-4">
            <div className="space-y-2">
              <h1 className="text-3xl font-bold tracking-tight text-fg">{job.title}</h1>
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
            <div className="flex flex-wrap gap-1.5">
              <JobChips job={job} />
              {job.department ? <Chip>{job.department}</Chip> : null}
            </div>
            {allPlacesLabel(job) ? (
              <p className="text-sm text-fg-muted">Open in {allPlacesLabel(job)}.</p>
            ) : null}
            <div className="flex flex-wrap items-center gap-3">
              {job.closed_at ? null : (
                <a
                  href={job.apply_url ?? job.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={buttonClasses("primary")}
                >
                  Apply on the employer&apos;s site
                  <ArrowUpRight aria-hidden="true" />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              )}
              <a
                href={job.url}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonClasses("secondary")}
              >
                Original ad
                <ArrowUpRight aria-hidden="true" />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </div>
          </header>

          {job.closed_at ? (
            <Card className="flex items-start gap-3" role="status">
              <CircleAlert className="mt-0.5 size-5 shrink-0 text-accent-text" aria-hidden="true" />
              <p className="text-sm text-fg">
                This job is no longer on {job.company.name}&apos;s career site. It was last seen on{" "}
                {formatDate(job.last_seen_at)}, so it has probably been filled.
              </p>
            </Card>
          ) : null}

          <Card>
            <JobAd html={job.description_html} />
          </Card>

          <p className="text-xs leading-relaxed text-fg-muted">
            Posted {postedPhrase(job.listed_at)}. CareerPilot last saw this ad on the
            employer&apos;s site {minutesAgoLabel(job.last_seen_at)}. The text is the employer&apos;s
            own, with only unsafe formatting removed.
          </p>
        </>
      )}
    </article>
  );
}
