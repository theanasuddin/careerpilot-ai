"use client";

import { Inbox } from "lucide-react";

import { JobCard } from "@/components/jobs/job-card";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { BestMatches as Best } from "@/lib/api/client";
import { useBestMatches, usePicks } from "@/lib/api/queries";
import { openSince } from "@/lib/jobs";

import { Section } from "./section";

type Counts = Pick<Best, "strong" | "strong_left" | "possible" | "new_strong" | "new_days" | "long_open">;

/** `othersFirst`: whether there's a strong one in the list that comes before those open for years. */
export function countLabel(counts: Counts, othersFirst = true): string {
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
  if (!old || !othersFirst) return which;
  const last = old === 1 ? "The one that has been open for over a year comes" : `The ${old} that have been open for over a year come`;
  return `${which} ${last} last.`;
}

/** Today's picks have a list of their own, and they may have taken all but those open for years. */
function beginsWithAnother([first]: Best["items"]): boolean {
  return first?.match?.strength === "strong" && !openSince(first.listed_at);
}

/** The best jobs that someone hasn't looked at yet, apart from today's picks. Saying good or bad
 * makes room for others. */
export function BestMatches() {
  const { data: best, isPending, error, refetch } = useBestMatches();
  const { data: picks } = usePicks();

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
    // They haven't been through everything while there are jobs in the list above this one.
    if (picks?.jobs.length) return null;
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
    <Section
      id="best-matches"
      title="Best matches"
      description={countLabel(best, beginsWithAnother(best.items))}
      link={{ href: best.strong ? "/jobs?fit=strong" : "/jobs?fit=possible", label: "See them all" }}
    >
      <ul className="space-y-3">
        {best.items.map((job) => (
          <JobCard key={job.id} job={job} />
        ))}
      </ul>
    </Section>
  );
}
