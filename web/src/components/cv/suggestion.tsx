"use client";

import { Check, ChevronRight, LoaderCircle, Pencil } from "lucide-react";
import type { ReactNode } from "react";

import { SourceLines } from "@/components/jobs/source-lines";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import type { CvChange } from "@/lib/api/client";
import { useDecideOnChange } from "@/lib/api/cvs";
import { messageOf } from "@/lib/api/errors";
import { settledWords, suggestionWords } from "@/lib/cv";

import { usePlace } from "./place";

/** A change that waits for a yes or no: what it'd be, why, and what to ask yourself. */
export function Suggestion({
  change,
  onEdit,
  children,
}: {
  change: CvChange;
  /** Say it another way. Only for texts. */
  onEdit?: () => void;
  children: ReactNode;
}) {
  const { applicationId, locked } = usePlace();
  const decide = useDecideOnChange(applicationId);
  const words = suggestionWords(change);
  const chosen = decide.isPending ? decide.variables.state : null;
  const disabled = locked || decide.isPending;

  return (
    <div
      data-open
      className="relative -mx-3 space-y-2.5 rounded-lg bg-surface px-3 py-3 ring-1 ring-line sm:-mx-4 sm:px-4"
    >
      <span className="absolute -left-1 -top-1 size-2.5 rounded-full bg-hue ring-4 ring-input" aria-hidden="true" />
      {children}
      {change.why ? <p className="text-sm leading-relaxed text-fg-muted">{change.why}</p> : null}
      {change.doubts.map((doubt) => (
        <p key={doubt} className="text-sm font-medium leading-relaxed text-fg">
          {doubt}
        </p>
      ))}
      {change.ad.length ? (
        <details className="group">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
            <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" aria-hidden="true" />
            What the ad says
          </summary>
          <dl className="mt-2 border-l border-line pl-3">
            <SourceLines from="In the ad" lines={change.ad} />
          </dl>
        </details>
      ) : null}
      <div className="flex flex-wrap items-center gap-1.5">
        <Button
          size="sm"
          variant="secondary"
          disabled={disabled}
          onClick={() => decide.mutate({ id: change.id, state: "accepted" })}
        >
          {chosen === "accepted" ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <Check aria-hidden="true" />
          )}
          {words.use}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={disabled}
          onClick={() => decide.mutate({ id: change.id, state: "skipped" })}
        >
          {chosen === "skipped" ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {words.keep}
        </Button>
        {onEdit ? (
          <Button size="sm" variant="ghost" disabled={disabled} onClick={onEdit}>
            <Pencil aria-hidden="true" />
            Edit
          </Button>
        ) : null}
      </div>
      <FieldError>{messageOf(decide.error)}</FieldError>
    </div>
  );
}

/** What someone decided about a change, and a way back. */
export function Settled({ change }: { change: CvChange }) {
  const { applicationId, locked } = usePlace();
  const decide = useDecideOnChange(applicationId);
  const { said, back, state } = settledWords(change);
  return (
    <div className="mt-0.5 space-y-1">
      <p className="flex flex-wrap items-center gap-x-2 text-xs leading-relaxed text-fg-muted">
        {said}
        <button
          type="button"
          disabled={locked || decide.isPending}
          onClick={() => decide.mutate({ id: change.id, state })}
          className="font-medium text-accent-text underline-offset-4 hover:underline disabled:opacity-50"
        >
          {back}
        </button>
      </p>
      <FieldError>{messageOf(decide.error)}</FieldError>
    </div>
  );
}
