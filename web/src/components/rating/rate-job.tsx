"use client";

import { ArrowLeft } from "lucide-react";
import { useEffect, useEffectEvent, useId, useRef } from "react";

import { EnglishCard } from "@/components/jobs/english-card";
import { JobAd } from "@/components/jobs/job-ad";
import { JobChips } from "@/components/jobs/job-card";
import { RequirementsCard } from "@/components/jobs/requirements-card";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dotted } from "@/components/ui/dotted";
import { FieldError } from "@/components/ui/field";
import { Kbd } from "@/components/ui/kbd";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { Job } from "@/lib/api/client";
import { useJob } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { allPlacesLabel, placeLabel } from "@/lib/jobs";
import { RATINGS, withoutComparison, type Rating } from "@/lib/match";

function Progress({ position, rated, total }: { position: number; rated: number; total: number }) {
  return (
    <div className="space-y-2">
      <p className="flex items-baseline justify-between gap-4 text-sm text-fg-muted">
        <span aria-live="polite">
          Job <span className="font-medium tabular-nums text-fg">{position + 1}</span> of {total}
        </span>
        <span className="text-xs tabular-nums">{rated} rated</span>
      </p>
      <div
        role="progressbar"
        aria-label="Jobs rated"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={rated}
        className="h-1 overflow-hidden rounded-full bg-line"
      >
        <div
          className="h-full rounded-full bg-hue transition-[width] duration-300"
          style={{ width: `${(100 * rated) / total}%` }}
        />
      </div>
    </div>
  );
}

function PlainJob({ job }: { job: Job }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const adTitle = useId();
  const places = allPlacesLabel(job);

  // Whoever rates with the keyboard or a screen reader goes on at the next job's title.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, []);

  return (
    <article className="space-y-6">
      <header className="space-y-3">
        <div className="space-y-1.5">
          <h2
            ref={heading}
            tabIndex={-1}
            className="text-2xl font-bold tracking-tight text-fg outline-none [overflow-wrap:anywhere]"
          >
            {job.title}
          </h2>
          <Dotted className="text-fg-muted">
            <span className="font-medium text-fg">{job.company.name}</span>
            {placeLabel(job)}
          </Dotted>
        </div>
        <div className="flex flex-wrap gap-1.5 empty:hidden">
          <JobChips job={job} />
        </div>
        {places ? <p className="text-sm text-fg-muted">Open in {places}.</p> : null}
      </header>
      <EnglishCard job={job} />
      <RequirementsCard job={job} plain />
      <Card aria-labelledby={adTitle}>
        <h3 id={adTitle} className="mb-4 text-lg font-semibold leading-tight text-fg">
          The ad
        </h3>
        <div lang={job.language ?? undefined}>
          <JobAd html={job.description_html} />
        </div>
      </Card>
    </article>
  );
}

/** One job of the sample, without anything that gives its score away. */
export function RateJob({
  id,
  rating,
  position,
  rated,
  total,
  error,
  onRate,
  onBack,
  onNumbers,
}: {
  id: number;
  rating: Rating | null;
  position: number;
  rated: number;
  total: number;
  error?: string;
  onRate: (rating: Rating) => void;
  onBack: (() => void) | null;
  onNumbers: (() => void) | null;
}) {
  const { data: job, error: loadError, refetch } = useJob(id);

  const pressed = useEffectEvent((event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    const target = event.target as HTMLElement;
    // A menu or a dialog that's open has the focus, and so does a text box in it.
    if (target.closest("input, textarea, select, [role=dialog], [role=menu]")) return;
    const found = RATINGS.find((option) => option.key === event.key);
    if (found && job) onRate(found.value);
    else if (event.key === "ArrowLeft") onBack?.();
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => pressed(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  return (
    <div className="space-y-8">
      <Progress position={position} rated={rated} total={total} />
      {job ? (
        <PlainJob job={withoutComparison(job)} />
      ) : loadError ? (
        <LoadError error={loadError} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-4">
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      )}
      <div className="sticky bottom-0 z-10 -mx-5 border-t border-line bg-fill/90 px-5 py-3 backdrop-blur md:-mx-10 md:px-10">
        <FieldError>{error}</FieldError>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div role="group" aria-label="Would you apply?" className="flex flex-1 gap-2 sm:flex-none">
            {RATINGS.map((option) => (
              <Button
                key={option.value}
                variant="secondary"
                aria-pressed={rating === option.value}
                aria-keyshortcuts={option.key}
                disabled={!job}
                onClick={() => onRate(option.value)}
                className={cn("flex-1 px-3 sm:flex-none sm:px-4", rating === option.value && "ring-hue!")}
              >
                {option.label}
                <span className="hidden md:inline" aria-hidden="true">
                  <Kbd>{option.key}</Kbd>
                </span>
              </Button>
            ))}
          </div>
          <div className="flex items-center gap-1">
            {onNumbers ? (
              <Button variant="ghost" size="sm" onClick={onNumbers}>
                See the numbers
              </Button>
            ) : null}
            {onBack ? (
              <Button variant="ghost" size="sm" onClick={onBack}>
                <ArrowLeft aria-hidden="true" />
                Back
              </Button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
