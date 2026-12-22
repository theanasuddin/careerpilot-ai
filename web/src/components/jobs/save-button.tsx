"use client";

import { Bookmark } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { Job, JobSummary, Saved } from "@/lib/api/client";
import type { useSaveJob } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { postedPhrase } from "@/lib/jobs";

type Save = ReturnType<typeof useSaveJob>;

/** A small bookmark for a job in a list, next to the two thumbs. */
export function SaveIcon({ job, save }: { job: JobSummary; save: Save }) {
  const saved = job.saved !== null;
  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={`Save: ${job.title}`}
      title={saved ? "Saved" : "Save"}
      disabled={save.isPending}
      onClick={() => save.mutate(!saved)}
      className={cn(
        "grid size-8 place-items-center rounded-md transition-colors hover:bg-line/60 hover:text-fg",
        saved ? "text-fg" : "text-fg-muted",
      )}
    >
      <Bookmark className={cn("size-4", saved && "fill-current")} aria-hidden="true" />
    </button>
  );
}

/** The same on the page of a job. */
export function SaveButton({ job, save }: { job: Job; save: Save }) {
  const saved = job.saved !== null;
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

/** When someone saved a job, and why if it was the agent's idea. */
export function SavedNote({ saved }: { saved: Saved }) {
  return (
    <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
      It&apos;s with your{" "}
      <Link href="/jobs?saved=yes" className="font-medium text-accent-text underline-offset-4 hover:underline">
        saved jobs
      </Link>
      . You saved it {postedPhrase(saved.created_at)}
      {saved.note ? <>, and the agent told you why: &ldquo;{saved.note}&rdquo;</> : "."}
    </p>
  );
}
