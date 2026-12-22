"use client";

import { ArrowLeft, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import type { Ratings } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useJob, useRateJob, useRatings, useStartRating } from "@/lib/api/queries";
import { nextUnrated, type Rating } from "@/lib/match";

import { RateJob } from "./rate-job";
import { ReportCard } from "./report-card";

function Start() {
  const start = useStartRating();
  return (
    <Card aria-label="How it works" className="space-y-6">
      <div className="max-w-prose space-y-3 text-sm leading-relaxed text-fg">
        <p>
          You get 40 open jobs, one at a time and without their scores. Some are CareerPilot&apos;s
          favourites, some are what other ways of searching would put first, and the rest are drawn at
          random. Say for each one whether you&apos;d apply.
        </p>
        <p>
          At the end you see how often the scores agree with you, where they were far off, and whether
          another way of ranking would do better.
        </p>
        <p className="text-fg-muted">
          It takes about 15 minutes. Every answer is saved, so you can stop and go on later.
        </p>
      </div>
      <div className="space-y-2">
        <Button onClick={() => start.mutate()} disabled={start.isPending}>
          {start.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {start.isPending ? "Choosing the jobs" : "Start rating"}
        </Button>
        <FieldError>{messageOf(start.error)}</FieldError>
      </div>
    </Card>
  );
}

function RateJobs({ ratings }: { ratings: Ratings }) {
  const { jobs, enough } = ratings;
  const rateJob = useRateJob();
  // Null for the first job without a rating.
  const [chosen, setChosen] = useState<number | null>(null);
  // Null for the numbers once every job is rated, and the jobs until then.
  const [screen, setScreen] = useState<"jobs" | "numbers" | null>(null);

  const rated = jobs.filter((job) => job.rating).length;
  const done = rated === jobs.length;
  const position = Math.min(chosen ?? nextUnrated(jobs, -1) ?? 0, jobs.length - 1);
  const following = nextUnrated(jobs, position) ?? (position + 1 < jobs.length ? position + 1 : null);
  // Loads the next job while this one is on screen.
  useJob(following === null ? 0 : jobs[following].job_id);

  function go(to: { job: number | null; screen: typeof screen }) {
    setChosen(to.job);
    setScreen(to.screen);
    window.scrollTo(0, 0);
  }

  if ((screen ?? (done ? "numbers" : "jobs")) === "numbers") {
    return (
      <ReportCard
        rated={rated}
        total={jobs.length}
        onBack={() => go({ job: done ? 0 : null, screen: "jobs" })}
        onNew={() => go({ job: null, screen: null })}
      />
    );
  }

  function rate(rating: Rating) {
    rateJob.mutate({ id: jobs[position].job_id, rating });
    // After the last one come the numbers.
    if (following === null) go({ job: null, screen: null });
    else go({ job: following, screen });
  }

  return (
    <RateJob
      key={jobs[position].job_id}
      id={jobs[position].job_id}
      rating={jobs[position].rating}
      position={position}
      rated={rated}
      total={jobs.length}
      error={messageOf(rateJob.error)}
      onRate={rate}
      onBack={position > 0 ? () => go({ job: position - 1, screen }) : null}
      onNumbers={rated >= enough ? () => go({ job: chosen, screen: "numbers" }) : null}
    />
  );
}

/** Someone rates a sample of jobs without seeing the scores, and then compares. */
export function RateView() {
  const { data: ratings, isPending, error, refetch } = useRatings();
  return (
    <>
      <Link
        href="/jobs"
        className="mb-6 inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        All jobs
      </Link>
      <PageHeader title="Would you apply?" description="Rate a sample of jobs, and see how often the scores are right." />
      {isPending ? (
        <Skeleton className="h-96 rounded-xl" />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : ratings.jobs.length ? (
        <RateJobs ratings={ratings} />
      ) : (
        <Start />
      )}
    </>
  );
}
