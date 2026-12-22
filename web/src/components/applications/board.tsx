"use client";

import { useState, type DragEvent } from "react";

import type { Application } from "@/lib/api/client";
import {
  inOrder,
  OUTCOME_LABELS,
  OUTCOMES,
  STAGE_LABELS,
  STAGES,
  type OpenStage,
  type Outcome,
  type Stage,
} from "@/lib/applications";
import { cn } from "@/lib/cn";

import { ApplicationCard } from "./application-card";

const EMPTY: Record<OpenStage, string> = {
  saved: "Jobs you save land here.",
  applied: "Move a job here once you've sent your application.",
  interview: "For when they want to talk to you.",
  offer: "For when they want you.",
};

export type Move = (application: Application, stage: Stage, outcome: Outcome | null) => void;

/** Somewhere to drop a card. Lights up when one is above it. */
function useDropZone(active: boolean, onDrop: () => void) {
  const [over, setOver] = useState(false);
  return {
    over: active && over,
    handlers: {
      onDragOver: (event: DragEvent) => {
        if (!active) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        setOver(true);
      },
      onDragLeave: (event: DragEvent) => {
        // Moving onto a card inside the column isn't leaving the column.
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      },
      onDrop: (event: DragEvent) => {
        event.preventDefault();
        setOver(false);
        if (active) onDrop();
      },
    },
  };
}

function Column({
  stage,
  applications,
  shown,
  dragged,
  onDrag,
  onMove,
}: {
  stage: OpenStage;
  applications: Application[];
  /** On phones only one column is, the one picked above the board. */
  shown: boolean;
  dragged: Application | null;
  onDrag: (application: Application | null) => void;
  onMove: Move;
}) {
  const { over, handlers } = useDropZone(dragged !== null && dragged.stage !== stage, () => {
    if (dragged) onMove(dragged, stage, null);
  });
  const id = `stage-${stage}`;
  return (
    <section
      aria-labelledby={id}
      {...handlers}
      className={cn(
        "flex-col gap-3 rounded-xl p-3 ring-1 transition-colors md:flex",
        shown ? "flex" : "hidden",
        over ? "bg-hue/5 ring-hue/60" : "bg-surface/50 ring-line",
      )}
    >
      <h2 className="flex items-baseline justify-between gap-2 px-1 text-sm font-medium text-fg">
        <span id={id}>{STAGE_LABELS[stage]}</span>{" "}
        <span className="text-xs font-normal tabular-nums text-fg-muted">{applications.length || ""}</span>
      </h2>
      {applications.length ? (
        <ul className="space-y-2.5">
          {applications.map((application) => (
            <ApplicationCard
              key={application.id}
              application={application}
              dragged={dragged?.id === application.id}
              onMove={(next, outcome) => onMove(application, next, outcome)}
              // Changing the page in the same moment would end the drag in Chrome.
              onDragStart={() => setTimeout(() => onDrag(application))}
              onDragEnd={() => onDrag(null)}
            />
          ))}
        </ul>
      ) : (
        <p className="px-1 pb-2 text-xs leading-relaxed text-fg-muted">{EMPTY[stage]}</p>
      )}
    </section>
  );
}

function EndZone({ outcome, onDrop }: { outcome: Outcome; onDrop: () => void }) {
  const { over, handlers } = useDropZone(true, onDrop);
  return (
    <div
      {...handlers}
      className={cn(
        "flex-1 rounded-lg px-4 py-3 text-center text-sm ring-1 transition-colors",
        over ? "bg-hue/10 text-fg ring-hue/60" : "bg-surface text-fg-muted ring-line",
      )}
    >
      {OUTCOME_LABELS[outcome]}
    </div>
  );
}

/** Four columns from saved to offer. While someone drags a card, the ways to close it show up
 * at the bottom of the window. */
export function Board({
  applications,
  shown,
  onMove,
}: {
  applications: Application[];
  shown: Stage;
  onMove: Move;
}) {
  const [dragged, setDragged] = useState<Application | null>(null);
  const move: Move = (...args) => {
    setDragged(null);
    onMove(...args);
  };
  return (
    <>
      {/* The margins make room for focus rings, which the scrolling would cut off. */}
      <div className="md:-m-1 md:grid md:auto-cols-[minmax(13.5rem,1fr)] md:grid-flow-col md:gap-3 md:overflow-x-auto md:p-1">
        {STAGES.map((stage) => (
          <Column
            key={stage}
            stage={stage}
            applications={inOrder(applications.filter((application) => application.stage === stage))}
            shown={shown === stage}
            dragged={dragged}
            onDrag={setDragged}
            onMove={move}
          />
        ))}
      </div>
      {dragged ? (
        <div className="fixed inset-x-0 bottom-0 z-40 animate-fade border-t border-line bg-fill/95 px-5 py-4 backdrop-blur lg:left-64">
          <div className="mx-auto flex max-w-4xl items-center gap-3">
            <p className="shrink-0 text-sm text-fg-muted">Drop it here to close it</p>
            {OUTCOMES.map((outcome) => (
              <EndZone key={outcome} outcome={outcome} onDrop={() => move(dragged, "closed", outcome)} />
            ))}
          </div>
        </div>
      ) : null}
    </>
  );
}
