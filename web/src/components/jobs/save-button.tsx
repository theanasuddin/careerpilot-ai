"use client";

import { Bookmark } from "lucide-react";
import Link from "next/link";

import { Button, ButtonLink } from "@/components/ui/button";
import type { ApplicationRef, Job, JobSummary } from "@/lib/api/client";
import type { useSaveJob } from "@/lib/api/queries";
import { whereLabel } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { postedPhrase } from "@/lib/jobs";

type Save = ReturnType<typeof useSaveJob>;

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";
const iconClasses = "grid size-8 place-items-center rounded-md transition-colors hover:bg-line/60 hover:text-fg";

/** A small bookmark for a job in a list, next to the two thumbs. Once there's something in the
 * application it leads there, because taking the bookmark off would throw that away. */
export function SaveIcon({ job, save }: { job: JobSummary; save: Save }) {
  const { application } = job;
  if (application?.started) {
    return (
      <Link
        href={`/applications/${application.id}`}
        aria-label={`Your application: ${job.title}`}
        title="Your application"
        className={cn(iconClasses, "text-fg")}
      >
        <Bookmark className="size-4 fill-current" aria-hidden="true" />
      </Link>
    );
  }
  const saved = application !== null;
  return (
    <button
      type="button"
      data-key="s"
      aria-pressed={saved}
      aria-label={`Save: ${job.title}`}
      title={saved ? "Saved" : "Save"}
      disabled={save.isPending}
      onClick={() => save.mutate(!saved)}
      className={cn(iconClasses, saved ? "text-fg" : "text-fg-muted")}
    >
      <Bookmark className={cn("size-4", saved && "fill-current")} aria-hidden="true" />
    </button>
  );
}

/** The same on the page of a job. */
export function SaveButton({ job, save }: { job: Job; save: Save }) {
  const { application } = job;
  if (application?.started) {
    return (
      <ButtonLink href={`/applications/${application.id}`} variant="secondary" className="bg-hue/10 ring-hue/60">
        <Bookmark className="fill-current" aria-hidden="true" />
        Your application
      </ButtonLink>
    );
  }
  const saved = application !== null;
  return (
    <Button
      variant="secondary"
      aria-pressed={saved}
      disabled={save.isPending}
      onClick={() => save.mutate(!saved)}
      className={cn(saved && "bg-hue/10 ring-hue/60")}
    >
      <Bookmark className={cn(saved && "fill-current")} aria-hidden="true" />
      {saved ? "Saved" : "Save"}
    </Button>
  );
}

/** Where someone is with a job, and why it's there if it was the agent's idea. */
export function ApplicationNote({ application }: { application: ApplicationRef }) {
  const { stage, reason } = application;
  return (
    <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
      {stage === "saved" ? (
        <>
          You saved it {postedPhrase(application.created_at)}
          {reason ? <>, and the agent told you why: &ldquo;{reason}&rdquo;</> : "."}{" "}
        </>
      ) : (
        <>
          It&apos;s on your board under <span className="font-medium text-fg">{whereLabel(application)}</span>.{" "}
        </>
      )}
      <Link href={`/applications/${application.id}`} className={linkClasses}>
        {stage === "saved" ? "Work on your application" : "Open your application"}
      </Link>
    </p>
  );
}
