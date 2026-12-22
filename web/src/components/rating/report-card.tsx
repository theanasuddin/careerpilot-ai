"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { RatingReport } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useRatingReport, useStartRating } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { RATINGS, WAY_LABELS } from "@/lib/match";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";
const percent = (share: number) => `${Math.round(100 * share)}%`;

function FarOff({ jobs }: { jobs: RatingReport["far_off"] }) {
  const id = useId();
  if (!jobs.length) {
    return (
      <p className="text-sm leading-relaxed text-fg-muted">
        No score was far off: you wouldn&apos;t turn down any of the strong matches, or apply to any of
        the weak ones.
      </p>
    );
  }
  return (
    <section aria-labelledby={id} className="space-y-3">
      <div className="space-y-1">
        <h3 id={id} className="text-sm font-semibold text-fg">
          Where they were far off
        </h3>
        <p className="text-sm text-fg-muted">
          Open one to see how its score was made. If the same thing goes wrong again and again,{" "}
          <Link href="/settings#scoring" className={linkClasses}>
            change what counts
          </Link>
          .
        </p>
      </div>
      <ul className="divide-y divide-line text-sm">
        {jobs.map((job) => (
          <li key={job.job_id} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-2.5">
            <span className="min-w-0">
              <Link href={`/jobs/${job.job_id}`} className="font-medium text-fg underline-offset-4 hover:underline">
                {job.title}
              </Link>
              <span className="text-fg-muted">, {job.company}</span>
            </span>
            <span className="text-xs text-fg-muted">
              Scored <span className="tabular-nums text-fg">{job.score}</span>. You said{" "}
              <span className="text-fg">{RATINGS.find((option) => option.value === job.rating)?.label}</span>.
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const headClasses = "px-2 pb-2 text-right align-bottom text-xs font-normal text-fg-muted last:pr-0 sm:px-3";
const cellClasses = "px-2 py-2.5 text-right align-top tabular-nums last:pr-0 sm:px-3";

function Ways({ ways }: { ways: RatingReport["ways"] }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="space-y-3">
      <h3 id={id} className="text-sm font-semibold text-fg">
        Next to other ways of ranking the same jobs
      </h3>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="pb-2 text-left align-bottom text-xs font-normal text-fg-muted">
              Ranked by
            </th>
            <th scope="col" className={headClasses}>
              I&apos;d apply
            </th>
            <th scope="col" className={cn(headClasses, "hidden sm:table-cell")}>
              Or maybe
            </th>
            <th scope="col" className={headClasses}>
              Top ten
            </th>
            <th scope="col" className={headClasses}>
              Pairs
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {ways.map(({ name, quality }) => (
            <tr key={name} className={name === "score" ? "font-medium text-fg" : "font-normal text-fg-muted"}>
              <th scope="row" className="py-2.5 pr-2 text-left align-top [font-weight:inherit]">
                {WAY_LABELS[name]}
              </th>
              <td className={cellClasses}>{quality.top_strong}</td>
              <td className={cn(cellClasses, "hidden sm:table-cell")}>{quality.top_possible}</td>
              <td className={cellClasses}>{percent(quality.ndcg)}</td>
              <td className={cellClasses}>{percent(quality.right_order)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="max-w-prose text-xs leading-relaxed text-fg-muted">
        &ldquo;I&apos;d apply&rdquo; counts those jobs among the ten that each way puts first
        <span className="hidden sm:inline">, and &ldquo;or maybe&rdquo; adds the ones you&apos;d think about</span>.
        &ldquo;Top ten&rdquo; is 100% when no other choice or order of ten would suit you better (NDCG).
        &ldquo;Pairs&rdquo; takes every two jobs you rated differently, and says how often the better one is
        higher up. A coin toss gets 50%.
      </p>
    </section>
  );
}

/** How well the scores agree with someone's own ratings. */
export function ReportCard({
  rated,
  total,
  onBack,
  onNew,
}: {
  rated: number;
  total: number;
  onBack: () => void;
  onNew: () => void;
}) {
  const id = useId();
  const { data: report, isPending, error, refetch } = useRatingReport(true);
  const start = useStartRating();
  const [asking, setAsking] = useState(false);
  const done = rated === total;

  if (isPending) return <Skeleton className="h-96 rounded-xl" />;
  if (error) return <LoadError error={error} onRetry={() => void refetch()} />;

  return (
    <Card aria-labelledby={id} className="space-y-8">
      <header className="space-y-1.5">
        <h2 id={id} className="text-xl font-semibold leading-tight text-fg">
          {report
            ? `The scores agree with you on ${report.agree} of ${report.rated} jobs`
            : "Not enough ratings for the numbers yet"}
        </h2>
        <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
          {report
            ? "They agree when you'd apply to a strong match, think about a possible one, and leave a weak one."
            : "With so few, the numbers would say more about chance than about the scores."}
          {report && !done ? ` You haven't rated ${total - rated} of the jobs, so the numbers can still move.` : ""}
        </p>
      </header>
      {report ? (
        <>
          <FarOff jobs={report.far_off} />
          <Ways ways={report.ways} />
        </>
      ) : null}
      <div className="flex flex-wrap gap-2 border-t border-line pt-5">
        <Button variant={done ? "secondary" : "primary"} size="sm" onClick={onBack}>
          {done ? "Go through your ratings" : "Go on rating"}
        </Button>
        <Button variant="secondary" size="sm" onClick={() => setAsking(true)}>
          Rate other jobs
        </Button>
      </div>
      <ConfirmDialog
        open={asking}
        onOpenChange={setAsking}
        title="Rate other jobs?"
        description="You get a new set of 40 jobs. Your ratings of these are deleted, and so are the numbers."
        confirm="Get new jobs"
        pending={start.isPending}
        error={messageOf(start.error)}
        onConfirm={() =>
          start.mutate(undefined, {
            onSuccess: () => {
              setAsking(false);
              onNew();
            },
          })
        }
      />
    </Card>
  );
}
