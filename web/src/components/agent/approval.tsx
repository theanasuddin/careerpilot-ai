"use client";

import { ArrowUpRight, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { ScoreMark } from "@/components/jobs/score";
import { Button } from "@/components/ui/button";
import { Field, FieldError, Input } from "@/components/ui/field";
import { useReplyToAgent } from "@/lib/api/agent";
import type { NotedJob, Proposal, Run } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { placeLabel } from "@/lib/jobs";

function ProposedJob({
  proposed: { job, note },
  ticked,
  onChange,
}: {
  proposed: NotedJob;
  ticked: boolean;
  onChange: (ticked: boolean) => void;
}) {
  const id = useId();
  return (
    <li className="relative flex items-start gap-3 px-4 py-4 transition-colors hover:bg-surface md:px-5">
      <input
        id={id}
        type="checkbox"
        checked={ticked}
        onChange={(event) => onChange(event.target.checked)}
        className="relative z-10 mt-1 size-4 shrink-0 accent-accent-fill"
      />
      <div className={cn("min-w-0 flex-1 space-y-1 transition-opacity", !ticked && "opacity-60")}>
        {/* The label covers the whole row, except for the link. */}
        <label htmlFor={id} className="cursor-pointer font-semibold leading-snug text-fg after:absolute after:inset-0">
          {job.title}
        </label>
        <p className="text-sm text-fg-muted">
          <span className="text-fg">{job.company.name}</span>
          <span aria-hidden="true"> · </span>
          {placeLabel(job)}
        </p>
        <p className="text-sm leading-relaxed text-fg-muted">{note}</p>
        <Link
          href={`/jobs/${job.id}`}
          className="relative z-10 inline-flex items-center gap-1 text-sm font-medium text-accent-text underline-offset-4 hover:underline"
        >
          Look at the job
          <span className="sr-only">: {job.title}</span>
          <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
      {job.match ? <ScoreMark match={job.match} className={cn(!ticked && "opacity-60")} /> : null}
    </li>
  );
}

function wordsFor({ jobs, changes }: Proposal, kept: number): { yes: string; no: string } {
  if (!jobs.length) {
    return { yes: changes.length > 1 ? "Make these changes" : "Make this change", no: "Leave it as it is" };
  }
  if (jobs.length === 1) return { yes: "Save it", no: "Don't save it" };
  return { yes: kept === jobs.length ? `Save all ${kept}` : `Save ${kept} of ${jobs.length}`, no: "Don't save any" };
}

/** What the agent would like to change, and a yes or no. It waits until it has one. */
export function Approval({ run, position, proposal }: { run: Run; position: number; proposal: Proposal }) {
  const id = useId();
  const reply = useReplyToAgent(run);
  const [left, setLeft] = useState<number[]>([]);
  const [comment, setComment] = useState("");
  const { jobs, changes } = proposal;
  const kept = jobs.map(({ job }) => job.id).filter((job) => !left.includes(job));
  const words = wordsFor(proposal, kept.length);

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
      {jobs.length ? (
        <ul className="divide-y divide-line" aria-label="Jobs to save">
          {jobs.map((proposed) => (
            <ProposedJob
              key={proposed.job.id}
              proposed={proposed}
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
            placeholder={jobs.length ? "Only jobs in Finland, please" : "Just for this month"}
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
        <FieldError>{messageOf(reply.error)}</FieldError>
      </div>
    </div>
  );
}
