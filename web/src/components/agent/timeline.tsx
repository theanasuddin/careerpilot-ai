import { ChevronRight } from "lucide-react";
import Link from "next/link";

import { PulseDot } from "@/components/ui/pulse-dot";
import { countOf, durationLabel, isThinking } from "@/lib/agent";
import type { Run, RunStep } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { Approval } from "./approval";

const dotClasses = "absolute left-0 top-[0.3125rem] size-[0.6875rem]";
const linkClasses = "text-fg underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current";

const SAID: Partial<Record<RunStep["status"], string>> = {
  waiting: "Waiting for your answer",
  declined: "You said no",
  failed: "This didn't work",
};

function Dot({ status }: { status: RunStep["status"] }) {
  if (status === "working" || status === "approved") return <PulseDot className={dotClasses} />;
  return (
    <span
      className={cn(
        dotClasses,
        "rounded-full",
        status === "waiting" ? "bg-hue" : status === "done" ? "bg-fg-muted" : "border-2 border-field bg-fill",
      )}
      aria-hidden="true"
    />
  );
}

function JobLinks({ jobs }: { jobs: RunStep["jobs"] }) {
  return (
    <ul className="space-y-1">
      {jobs.map((job) => (
        <li key={job.id}>
          <Link href={`/jobs/${job.id}`} className={linkClasses}>
            {job.title}
          </Link>
          , {job.company}
        </li>
      ))}
    </ul>
  );
}

function StepJobs({ step }: { step: RunStep }) {
  if (!step.jobs.length) return null;
  // The list of jobs to save shows them already.
  if (step.status === "waiting") return null;
  if (step.jobs.length === 1) return <JobLinks jobs={step.jobs} />;
  return (
    <details className="group">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" aria-hidden="true" />
        Show {countOf(step.jobs.length, "job")}
      </summary>
      <div className="mt-1.5 border-l border-line pl-3">
        <JobLinks jobs={step.jobs} />
      </div>
    </details>
  );
}

function Step({ run, step, last }: { run: Run; step: RunStep; last: boolean }) {
  const said = SAID[step.status];
  return (
    <li className="relative pb-6 pl-7 last:pb-0">
      {last ? null : <span className="absolute left-[0.3125rem] top-3 h-full w-px bg-line" aria-hidden="true" />}
      <Dot status={step.status} />
      <div className="space-y-1 text-sm leading-relaxed text-fg-muted">
        <div className="flex items-baseline justify-between gap-4">
          <h3 className="font-medium leading-snug text-fg [overflow-wrap:anywhere]">{step.title}</h3>
          {step.status === "done" ? (
            <span className="shrink-0 font-mono text-xs">{durationLabel(step.milliseconds)}</span>
          ) : null}
        </div>
        {step.why ? <p>{step.why}</p> : null}
        {step.found ? <p className="text-fg">{step.found}</p> : null}
        <StepJobs step={step} />
        {said ? <p className={cn(step.status === "waiting" && "sr-only")}>{said}.</p> : null}
        {step.comment ? <p>You added: &ldquo;{step.comment}&rdquo;</p> : null}
      </div>
      {/* The step is stored a moment before the run has stopped to wait for the answer. */}
      {run.status === "waiting" && step.status === "waiting" && step.proposal ? (
        <Approval run={run} position={step.position} proposal={step.proposal} />
      ) : null}
    </li>
  );
}

/** What the agent does, one dot for each step, and the next one as soon as it begins. */
export function Timeline({ run }: { run: Run }) {
  const thinking = isThinking(run);
  if (!run.steps.length && !thinking) return null;
  return (
    <ol aria-label="Steps" aria-live="polite" aria-relevant="additions">
      {run.steps.map((step, index) => (
        <Step key={step.position} run={run} step={step} last={!thinking && index === run.steps.length - 1} />
      ))}
      {thinking ? (
        <li key="thinking" className="relative pl-7">
          <PulseDot className={dotClasses} />
          <p className="text-sm text-fg-muted">
            {run.steps.length ? "Thinking about the next step" : "Reading your question"}
          </p>
        </li>
      ) : null}
    </ol>
  );
}
