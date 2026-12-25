"use client";

import { CalendarDays, MessagesSquare, PenLine } from "lucide-react";
import Link from "next/link";
import type { DragEvent } from "react";

import { ClosingChip } from "@/components/jobs/job-card";
import { Dotted } from "@/components/ui/dotted";
import type { Application } from "@/lib/api/client";
import { appliedLabel, dayLabel, daysUntil, papersLabel, type Outcome, type Stage } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { whenLabel } from "@/lib/interviews";
import { placeLabel } from "@/lib/jobs";
import { STRENGTH_TONES, STRENGTH_WORDS } from "@/lib/match";

import { MoveMenu } from "./move-menu";

/** What comes next, and when. One that's late is amber. */
export function NextLine({ next, className }: { next: NonNullable<Application["next"]>; className?: string }) {
  const days = next.on ? daysUntil(next.on) : null;
  return (
    <p
      className={cn(
        "flex items-start gap-1.5 text-xs leading-relaxed [overflow-wrap:anywhere]",
        days !== null && days < 0 ? "text-warning" : "text-fg",
        className,
      )}
    >
      <CalendarDays className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
      <span>
        {next.on ? <span className="font-medium">{dayLabel(next.on)}: </span> : null}
        {next.text}
      </span>
    </p>
  );
}

/** The next interview, with its time: "Tomorrow, 13:00: Technical interview". */
export function InterviewLine({ interview }: { interview: NonNullable<Application["interview"]> }) {
  return (
    <p className="flex items-start gap-1.5 text-xs leading-relaxed text-fg [overflow-wrap:anywhere]">
      <MessagesSquare className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
      <span>
        <span className="font-medium">{whenLabel({ ...interview, minutes: null })}: </span>
        {interview.name}
      </span>
    </p>
  );
}

function Score({ match }: { match: NonNullable<Application["job"]["match"]> }) {
  return (
    <span
      title={`${STRENGTH_WORDS[match.strength]} match`}
      className={cn("shrink-0 text-sm font-semibold tabular-nums", STRENGTH_TONES[match.strength])}
    >
      <span className="sr-only">Score </span>
      {match.score}
      <span className="sr-only">, {STRENGTH_WORDS[match.strength]}</span>
    </span>
  );
}

/** One application on the board. It can be dragged to another column, or moved with its menu. */
export function ApplicationCard({
  application,
  dragged,
  onMove,
  onDragStart,
  onDragEnd,
}: {
  application: Application;
  dragged: boolean;
  onMove: (stage: Stage, outcome: Outcome | null) => void;
  onDragStart: () => void;
  onDragEnd: () => void;
}) {
  const { job, stage, next, interview, applied_on: appliedOn } = application;
  const papers = papersLabel(application);

  function start(event: DragEvent) {
    event.dataTransfer.effectAllowed = "move";
    // Firefox only drags what has something to give.
    event.dataTransfer.setData("text/plain", job.title);
    onDragStart();
  }

  return (
    <li
      draggable
      onDragStart={start}
      onDragEnd={onDragEnd}
      className={cn(
        "group relative space-y-2 rounded-lg bg-fill p-3 ring-1 ring-line transition-[box-shadow,opacity] hover:ring-hue/50 md:cursor-grab md:active:cursor-grabbing",
        dragged && "opacity-40",
      )}
    >
      <div className="flex items-start justify-between gap-1">
        <h3 className="min-w-0 text-sm font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          <Link
            href={`/applications/${application.id}`}
            draggable={false}
            className="line-clamp-3 outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-hue"
          >
            {job.title}
          </Link>
        </h3>
        {/* On top of the link that covers the card. */}
        <div className="relative z-10 -my-1 -mr-1.5">
          <MoveMenu application={application} onMove={onMove} />
        </div>
      </div>
      <div className="flex items-end justify-between gap-3">
        <div className="min-w-0 text-xs leading-relaxed text-fg-muted">
          <Dotted>
            <span className="text-fg">{job.company.name}</span>
            {placeLabel(job)}
          </Dotted>
          {job.made_up ? <p>Made up for the demo</p> : null}
        </div>
        {job.match ? <Score match={job.match} /> : null}
      </div>
      {interview ? <InterviewLine interview={interview} /> : null}
      {next ? <NextLine next={next} /> : null}
      {papers ? (
        <p className="flex items-center gap-1.5 text-xs text-fg-muted">
          <PenLine className="size-3.5 shrink-0" aria-hidden="true" />
          {papers}
        </p>
      ) : null}
      {appliedOn ? <p className="text-xs text-fg-muted">{appliedLabel(appliedOn)}</p> : null}
      {stage === "saved" ? <ClosingChip job={job} /> : null}
    </li>
  );
}
