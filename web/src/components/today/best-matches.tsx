"use client";

import { ArrowRight, Inbox } from "lucide-react";
import Link from "next/link";

import { JobCard } from "@/components/jobs/job-card";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { BestMatches as Best } from "@/lib/api/client";
import { useBestMatches } from "@/lib/api/queries";

type Counts = Pick<Best, "strong" | "strong_left" | "possible" | "new_strong" | "new_days" | "long_open">;

export function countLabel(counts: Counts): string {
  const { strong, possible, new_strong: fresh, new_days: days, long_open: old } = counts;
  if (!strong) return possible === 1 ? "One possible match so far." : `${possible} possible matches so far.`;
  if (!counts.strong_left) {
    return `You've been through ${strong === 1 ? "the one strong match" : `all ${strong} strong matches`}. These come next.`;
  }
  const matches = strong === 1 ? "One strong match" : `${strong} strong matches`;
  const which = !fresh
    ? `${matches} so far.`
    : fresh === strong
      ? `${matches}, found in the last ${days} days.`
      : `${matches}, ${fresh} of them found in the last ${days} days.`;
  if (!old || old === strong) return which;
  const last = old === 1 ? "The one that has been open for over a year comes" : `The ${old} that have been open for over a year come`;
  return `${which} ${last} last.`;
}

/** The best jobs that someone hasn't looked at yet. Saying good or bad makes room for others. */
export function BestMatches() {
  const { data: best, isPending, error, refetch } = useBestMatches();

  if (isPending) return <Skeleton className="h-64 rounded-xl" />;
  if (error) return <LoadError error={error} onRetry={() => void refetch()} />;
  if (!best.scored) {
    return (
      <EmptyState icon={Inbox} title="Your best matches will be here">
        <p>Once your CV is in, every job gets a score for how well it fits you, and the best ones land on this page.</p>
      </EmptyState>
    );
  }
  if (!best.items.length) {
    return (
      <EmptyState icon={Inbox} title="Nothing left to look at">
        <p>
          You&apos;ve been through every strong and possible match in your places. CareerPilot looks for
          new jobs every four hours.
        </p>
      </EmptyState>
    );
  }
  return (
    <section aria-labelledby="best-matches" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="space-y-1">
          <h2 id="best-matches" className="text-lg font-semibold leading-tight text-fg">
            Best matches
          </h2>
          <p className="text-sm text-fg-muted">{countLabel(best)}</p>
        </div>
        <Link
          href={best.strong ? "/jobs?fit=strong" : "/jobs?fit=possible"}
          className="group inline-flex items-center gap-1 text-sm font-medium text-accent-text"
        >
          See them all
          <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      </div>
      <ul className="space-y-3">
        {best.items.map((job) => (
          <JobCard key={job.id} job={job} />
        ))}
      </ul>
    </section>
  );
}
