"use client";

import { ArrowUpRight, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { ScoreMark } from "@/components/jobs/score";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Dotted } from "@/components/ui/dotted";
import { Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useReplyToAgent } from "@/lib/api/agent";
import type { NotedJob, Proposal, Run, RunStep } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { closingLabel, EMPLOYMENT_LABELS, placeLabel, WORK_MODE_LABELS } from "@/lib/jobs";

/** A job to save with the reason for it, or an application with what would change. */
function ProposedJob({
  proposed: { job, note },
  update,
  only,
  ticked,
  onChange,
}: {
  proposed: NotedJob;
  update: boolean;
  /** Then the two buttons are all it takes. */
  only: boolean;
  ticked: boolean;
  onChange: (ticked: boolean) => void;
}) {
  const id = useId();
  const application = update ? job.application : null;
  return (
    <li className={cn("relative flex items-start gap-3 px-4 py-4 md:px-5", !only && "transition-colors hover:bg-surface")}>
      {only ? null : (
        <input
          id={id}
          type="checkbox"
          checked={ticked}
          onChange={(event) => onChange(event.target.checked)}
          className="relative z-10 mt-1 size-4 shrink-0 accent-accent-fill"
        />
      )}
      <div className="min-w-0 flex-1 space-y-1">
        {only ? (
          <p className="font-semibold leading-snug text-fg">{job.title}</p>
        ) : (
          // The label covers the whole row, except for the link.
          <label
            htmlFor={id}
            className={cn(
              "cursor-pointer font-semibold leading-snug transition-colors after:absolute after:inset-0",
              ticked ? "text-fg" : "text-fg-muted",
            )}
          >
            {job.title}
          </label>
        )}
        <Dotted className="text-sm text-fg-muted">
          <span className={cn("transition-colors", ticked && "text-fg")}>{job.company.name}</span>
          {placeLabel(job)}
        </Dotted>
        <p className={cn("text-sm leading-relaxed", update && ticked ? "text-fg" : "text-fg-muted")}>{note}</p>
        <Link
          href={application ? `/applications/${application.id}` : `/jobs/${job.id}`}
          className="relative z-10 inline-flex items-center gap-1 text-sm font-medium text-accent-text underline-offset-4 hover:underline"
        >
          {application ? "Look at the application" : "Look at the job"}
          <span className="sr-only">: {job.title}</span>
          <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
      {job.match && !update ? <ScoreMark match={job.match} /> : null}
    </li>
  );
}

/** The job behind a link, as we've read it. It isn't anywhere in the app yet. */
function NewJob({ job }: { job: NonNullable<Proposal["new_job"]> }) {
  const chips = [
    job.closes_on && closingLabel(job.closes_on),
    job.salary,
    job.work_mode && WORK_MODE_LABELS[job.work_mode],
    job.employment_type && EMPLOYMENT_LABELS[job.employment_type],
  ].filter((chip) => typeof chip === "string");
  return (
    <div className="space-y-3 px-4 py-4 md:px-5">
      <div className="space-y-1">
        <p className="font-semibold leading-snug text-fg [overflow-wrap:anywhere]">{job.title}</p>
        <Dotted className="text-sm text-fg-muted">
          <span className="text-fg">{job.company}</span>
          {job.location}
        </Dotted>
      </div>
      {chips.length ? (
        <ul aria-label="From the ad" className="flex flex-wrap gap-1.5">
          {chips.map((chip) => (
            <li key={chip} className="flex">
              <Chip>{chip}</Chip>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="text-sm leading-relaxed text-fg-muted">
        {job.save ? "It goes on your board too. " : null}Only you will see it, and you can correct it on its page.
      </p>
      {job.url ? (
        <a
          href={job.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-sm font-medium text-accent-text underline-offset-4 hover:underline"
        >
          Look at the ad <span className="sr-only">(opens in a new tab)</span>
          <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </a>
      ) : null}
    </div>
  );
}

function wordsFor(
  { jobs, changes, new_job: added }: Proposal,
  update: boolean,
  kept: number,
): { yes: string; no: string } {
  if (added) return { yes: added.save ? "Add and save it" : "Add it", no: "Don't add it" };
  if (!jobs.length || (update && jobs.length === 1)) {
    return { yes: changes.length > 1 ? "Make these changes" : "Make this change", no: "Leave it as it is" };
  }
  if (jobs.length === 1) return { yes: "Save it", no: "Don't save it" };
  const some = kept === jobs.length ? `all ${kept}` : `${kept} of ${jobs.length}`;
  return update
    ? { yes: `Change ${some}`, no: "Leave them as they are" }
    : { yes: `Save ${some}`, no: "Don't save any" };
}

/** What someone might want to add. */
function hintFor({ jobs, new_job: added }: Proposal, update: boolean): string {
  if (added) return "I know someone who works there";
  if (update) return "It was last week, not today";
  return jobs.length ? "Only jobs in Finland, please" : "Just for this month";
}

/** What the agent would like to change, and a yes or no. It waits until it has one. */
export function Approval({
  run,
  step: { position, kind },
  proposal,
}: {
  run: Pick<Run, "id" | "chat_id">;
  step: Pick<RunStep, "position" | "kind">;
  proposal: Proposal;
}) {
  const id = useId();
  const reply = useReplyToAgent(run);
  const [left, setLeft] = useState<number[]>([]);
  const [comment, setComment] = useState("");
  const { jobs, changes, new_job: added } = proposal;
  const kept = jobs.map(({ job }) => job.id).filter((job) => !left.includes(job));
  const update = kind === "update_application";
  const words = wordsFor(proposal, update, kept.length);

  function send(approved: boolean) {
    reply.mutate({
      step: position,
      approved,
      jobs: approved && jobs.length ? kept : null,
      comment: comment.trim() || null,
    });
  }

  return (
    <div className="mt-3 overflow-hidden rounded-xl bg-surface/50 ring-1 ring-hue/50">
      {added ? (
        <NewJob job={added} />
      ) : jobs.length ? (
        <ul className="divide-y divide-line" aria-label={update ? "Applications to change" : "Jobs to save"}>
          {jobs.map((proposed) => (
            <ProposedJob
              key={proposed.job.id}
              proposed={proposed}
              update={update}
              only={jobs.length === 1}
              ticked={!left.includes(proposed.job.id)}
              onChange={(ticked) =>
                setLeft(ticked ? left.filter((job) => job !== proposed.job.id) : [...left, proposed.job.id])
              }
            />
          ))}
        </ul>
      ) : (
        <ul className="space-y-1.5 px-4 py-4 text-sm text-fg md:px-5" aria-label="Changes">
          {changes.map((change) => (
            <li key={change}>{change}</li>
          ))}
        </ul>
      )}
      <div className="space-y-4 border-t border-line px-4 py-4 md:px-5">
        <Field id={id} label="Anything it should know?" optional>
          <Input
            id={id}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            maxLength={300}
            placeholder={hintFor(proposal, update)}
          />
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => send(true)} disabled={reply.isPending || (jobs.length > 0 && !kept.length)}>
            {reply.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {words.yes}
          </Button>
          <Button variant="secondary" onClick={() => send(false)} disabled={reply.isPending}>
            {words.no}
          </Button>
        </div>
        <Problem error={reply.error} />
      </div>
    </div>
  );
}
