"use client";

import { LoaderCircle, NotebookPen, RotateCw, X } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import type { useOneWayToSayIt } from "@/lib/api/interviews";

/** An answer that a model has worded from the profile, for someone to make their own. It's gone
 * once they close it. */
export function OneWay({
  example,
  onTake,
}: {
  example: ReturnType<typeof useOneWayToSayIt>;
  /** Puts it in the notes. */
  onTake: (text: string) => void;
}) {
  const titleId = useId();
  const { data: said, isPending } = example;
  if (!said) return null;
  return (
    <section aria-labelledby={titleId} className="animate-fade space-y-3 rounded-lg bg-surface p-4 ring-1 ring-line">
      <header className="flex items-start justify-between gap-3">
        <div className="space-y-0.5">
          <h4 id={titleId} className="text-sm font-medium text-fg">
            One way to say it
          </h4>
          <p className="text-xs text-fg-muted">Say it in your own words. What&apos;s learnt by heart sounds like it.</p>
        </div>
        <button
          type="button"
          onClick={() => example.reset()}
          className="grid size-7 shrink-0 place-items-center rounded-md text-fg-muted hover:bg-line/60 hover:text-fg"
        >
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Close</span>
        </button>
      </header>
      {said.text ? (
        <p className="whitespace-pre-line text-sm leading-relaxed text-fg [overflow-wrap:anywhere]">{said.text}</p>
      ) : null}
      {said.asks ? <p className="text-sm leading-relaxed text-fg-muted">Only you know this: {said.asks}</p> : null}
      {said.doubts.map((doubt) => (
        <CheckNote key={doubt} className="flex">
          {doubt}
        </CheckNote>
      ))}
      <footer className="flex flex-wrap items-center gap-2">
        {said.text ? (
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              onTake(said.text);
              example.reset();
            }}
          >
            <NotebookPen aria-hidden="true" />
            Put it in my notes
          </Button>
        ) : null}
        <Button size="sm" variant="ghost" disabled={isPending} onClick={() => example.mutate()}>
          {isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <RotateCw aria-hidden="true" />}
          Another way
        </Button>
        {said.made_by ? <span className="ml-auto font-mono text-xs text-fg-muted">{said.made_by}</span> : null}
      </footer>
    </section>
  );
}
