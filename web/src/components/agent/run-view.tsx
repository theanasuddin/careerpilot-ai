"use client";

import { ArrowRight, ChevronRight, LoaderCircle, RotateCw, Square } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { JobCard } from "@/components/jobs/job-card";
import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import {
  changedBoard,
  countOf,
  durationLabel,
  isOver,
  STATUS_WORDS,
  timeLabel,
  titleOf,
  writtenIn,
  type Written,
} from "@/lib/agent";
import { useStopAgent } from "@/lib/api/agent";
import type { Run } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { AnswerText } from "./answer-text";
import { Timeline } from "./timeline";
import { useFollow } from "./use-follow";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** A long question is no headline. */
const HEADLINE = 120;

function AtWork({ run }: { run: Run }) {
  const stop = useStopAgent();
  return (
    <div className="space-y-2">
      <div className="flex min-h-8 items-center gap-3 text-sm">
        {run.status === "working" ? (
          <PulseDot />
        ) : (
          <span className="size-2 rounded-full bg-hue" aria-hidden="true" />
        )}
        <p role="status" className="font-medium text-fg">
          {run.stopping ? "Stopping after this step" : STATUS_WORDS[run.status]}
        </p>
        {run.status === "waiting" || run.stopping ? null : (
          <Button variant="ghost" size="sm" onClick={() => stop.mutate(run.id)} disabled={stop.isPending}>
            {stop.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              // The button's own size for icons would make this one look heavy.
              <Square className="size-3! fill-current" aria-hidden="true" />
            )}
            Stop
          </Button>
        )}
      </div>
      <Problem error={stop.error} />
    </div>
  );
}

/** Steps, time, tokens and models in one line, which opens and closes the steps. */
function Facts({ run, open, onToggle }: { run: Run; open: boolean; onToggle: () => void }) {
  const took = durationLabel(run.milliseconds);
  const facts = [run.tokens ? countOf(run.tokens, "token") : null, ...run.models].filter(Boolean).join(", ");
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-fg-muted">
      {run.steps.length ? (
        <button
          type="button"
          aria-expanded={open}
          onClick={onToggle}
          className="inline-flex items-center gap-1 rounded transition-colors hover:text-fg"
        >
          <ChevronRight className={cn("size-4 transition-transform", open && "rotate-90")} aria-hidden="true" />
          {countOf(run.steps.length, "step")} in {took}
        </button>
      ) : (
        <span>Took {took}</span>
      )}
      {facts ? <span className="font-mono text-xs">{facts}</span> : null}
    </div>
  );
}

/** What to say when a run ended before its time, and a way to try again. */
function EndedEarly({ run, onAskAgain, pending }: { run: Run; onAskAgain: () => void; pending: boolean }) {
  const free = run.retry_at ? new Date(run.retry_at) : null;
  const said =
    run.status === "stopped"
      ? "You stopped it before it had an answer."
      : run.status === "failed"
        ? "Something broke on our side before it had an answer."
        : run.cut_short === "models_busy" && free && free > new Date()
          ? `The first one is free again at ${timeLabel(free)}.`
          : null;
  if (!said && !run.cut_short) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-3 text-sm text-fg-muted">
      {said ? <p>{said}</p> : null}
      {run.cut_short === "models_missing" ? null : (
        <Button variant="secondary" size="sm" onClick={onAskAgain} disabled={pending}>
          <RotateCw className={cn(pending && "animate-spin")} aria-hidden="true" />
          Ask again
        </Button>
      )}
    </div>
  );
}

/** A letter to read, CV changes to go through, or questions to practise. They wait on the
 * application's pages. */
function WrittenList({ written }: { written: Written[] }) {
  return (
    <ul className="animate-fade space-y-3">
      {written.map(({ name, hint, job, href }) => (
        <li key={href}>
          <Link
            href={href}
            className="group flex items-center justify-between gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-hue/50 transition-colors hover:bg-surface hover:ring-hue md:px-5"
          >
            <span className="min-w-0 space-y-1">
              <span className="block font-semibold leading-snug text-fg group-hover:text-accent-text">
                {name} for {job}
              </span>
              <span className="block text-sm text-fg-muted">{hint}</span>
            </span>
            <ArrowRight
              className="size-4 shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5 group-hover:text-accent-text"
              aria-hidden="true"
            />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** One question to the agent, the steps it took, and its answer. */
export function RunView({
  run,
  first,
  last,
  onAskAgain,
  asking,
}: {
  run: Run;
  first: boolean;
  last: boolean;
  onAskAgain: () => void;
  asking: boolean;
}) {
  const id = useId();
  const top = useRef<HTMLElement>(null);
  const steps = useRef<HTMLOListElement>(null);
  const answer = useRef<HTMLDivElement>(null);
  const over = isOver(run.status);
  // Someone who watched the steps keeps them. Someone who comes back later wants the answer.
  const [open, setOpen] = useState(!run.answer);
  const [justAsked] = useState(!first && !over);
  const title = titleOf(run);
  const written = over ? writtenIn(run.steps) : [];

  useEffect(() => {
    if (justAsked) top.current?.scrollIntoView({ block: "start" });
  }, [justAsked]);
  useFollow(run, () => answer.current ?? steps.current?.lastElementChild);

  return (
    <section
      ref={top}
      aria-labelledby={id}
      // Room for the steps that are still to come, so that the question can be at the top.
      className={cn("scroll-mt-20 space-y-6", justAsked && last && "min-h-[calc(100dvh-8rem)]")}
    >
      <header className="space-y-3">
        <h2
          id={id}
          className={cn(
            "whitespace-pre-line tracking-tight text-fg [overflow-wrap:anywhere]",
            title.length > HEADLINE
              ? "text-lg font-semibold leading-snug"
              : first
                ? "text-2xl font-bold md:text-3xl"
                : "text-xl font-bold md:text-2xl",
          )}
        >
          {title}
        </h2>
        {over ? <Facts run={run} open={open} onToggle={() => setOpen(!open)} /> : <AtWork run={run} />}
      </header>
      {open || !over ? <Timeline ref={steps} run={run} /> : null}
      {run.answer || written.length ? (
        <div ref={answer} className="scroll-mb-24 scroll-mt-20 space-y-5">
          {run.answer ? <AnswerText text={run.answer.text} /> : null}
          {written.length ? <WrittenList written={written} /> : null}
          {run.answer?.jobs.length ? (
            <ul className="animate-fade space-y-3">
              {run.answer.jobs.map(({ job, note }) => (
                <JobCard
                  key={job.id}
                  job={job}
                  note={note}
                  // With something in it, the application is where they go on.
                  href={job.application?.started ? `/applications/${job.application.id}` : undefined}
                />
              ))}
            </ul>
          ) : null}
          {over && changedBoard(run.steps) ? (
            <p className="text-sm">
              <Link href="/applications" className={linkClasses}>
                See everything on your board
              </Link>
            </p>
          ) : null}
        </div>
      ) : null}
      {over && last ? <EndedEarly run={run} onAskAgain={onAskAgain} pending={asking} /> : null}
    </section>
  );
}
