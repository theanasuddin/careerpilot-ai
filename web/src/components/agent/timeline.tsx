import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { Ref } from "react";

import { TimelineItem, type DotKind } from "@/components/ui/timeline-item";
import { addJobHref } from "@/lib/adding";
import { countOf, durationLabel, isThinking, writtenBy } from "@/lib/agent";
import type { Run, RunStep } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { Approval } from "./approval";

const linkClasses = "text-fg underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current";

const SAID: Partial<Record<RunStep["status"], string>> = {
  waiting: "Waiting for your answer",
  declined: "You said no",
  failed: "This didn't work",
};

const DOTS: Record<RunStep["status"], DotKind> = {
  working: "working",
  approved: "working",
  waiting: "waiting",
  done: "done",
  declined: "off",
  failed: "off",
};

/** Steps that are about applications lead there, and the others to the ads. */
const ABOUT_APPLICATIONS: RunStep["kind"][] = [
  "list_applications",
  "update_application",
  "draft_cover_letter",
  "suggest_cv_changes",
  "prepare_interview",
];

function JobLinks({ step: { kind, jobs } }: { step: RunStep }) {
  return (
    <ul className="space-y-1">
      {jobs.map(({ id, title, company, application_id: application }) => (
        <li key={id}>
          <Link
            href={application && ABOUT_APPLICATIONS.includes(kind) ? `/applications/${application}` : `/jobs/${id}`}
            className={linkClasses}
          >
            {title}
          </Link>
          , {company}
        </li>
      ))}
    </ul>
  );
}

function StepJobs({ step }: { step: RunStep }) {
  // Until it's over, the title says which job it's about, or the list to say yes or no to.
  if (!step.jobs.length || !["done", "declined", "failed"].includes(step.status)) return null;
  const written = writtenBy(step);
  if (written) {
    return (
      <p>
        <Link href={written.href} className={linkClasses}>
          {written.action}
        </Link>
      </p>
    );
  }
  if (step.jobs.length === 1) return <JobLinks step={step} />;
  return (
    <details className="group">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" aria-hidden="true" />
        Show {countOf(step.jobs.length, "job")}
      </summary>
      <div className="mt-1.5 border-l border-line pl-3">
        <JobLinks step={step} />
      </div>
    </details>
  );
}

/** What came of a step. A letter has a line for each part of the work, as it's done. */
function Found({ text }: { text: string }) {
  const lines = text.split("\n");
  if (lines.length === 1) return <p className="text-fg">{text}</p>;
  return (
    <ul className="space-y-1 border-l border-line pl-3">
      {lines.map((line) => {
        const [title, ...rest] = line.split(": ");
        return (
          <li key={line}>
            <span className="text-fg">{title}</span>
            {rest.length ? `: ${rest.join(": ")}` : null}
          </li>
        );
      })}
    </ul>
  );
}

function Step({ run, step, last }: { run: Run; step: RunStep; last: boolean }) {
  const said = SAID[step.status];
  return (
    <TimelineItem dot={DOTS[step.status]} last={last}>
      <div className="space-y-1 text-sm leading-relaxed text-fg-muted">
        <div className="flex items-baseline justify-between gap-4">
          <h3 className="font-medium leading-snug text-fg [overflow-wrap:anywhere]">{step.title}</h3>
          {step.status === "done" ? (
            <span className="shrink-0 font-mono text-xs">{durationLabel(step.milliseconds)}</span>
          ) : null}
        </div>
        {step.why ? <p>{step.why}</p> : null}
        {step.found ? <Found text={step.found} /> : null}
        <StepJobs step={step} />
        {step.link ? (
          <p>
            <Link href={addJobHref({ link: step.link })} className={linkClasses}>
              Add it yourself
            </Link>
          </p>
        ) : null}
        {said ? <p className={cn(step.status === "waiting" && "sr-only")}>{said}.</p> : null}
        {step.comment ? <p>You added: &ldquo;{step.comment}&rdquo;</p> : null}
      </div>
      {/* The step is stored a moment before the run has stopped to wait for the answer. */}
      {run.status === "waiting" && step.status === "waiting" && step.proposal ? (
        <Approval run={run} step={step} proposal={step.proposal} />
      ) : null}
    </TimelineItem>
  );
}

/** What the agent does, one dot for each step, and the next one as soon as it begins. */
export function Timeline({ run, ref }: { run: Run; ref?: Ref<HTMLOListElement> }) {
  const thinking = isThinking(run);
  if (!run.steps.length && !thinking) return null;
  return (
    <ol
      ref={ref}
      aria-label="Steps"
      aria-live="polite"
      aria-relevant="additions"
      // Room around the newest step when the page scrolls to it.
      className="*:scroll-mb-24 *:scroll-mt-20"
    >
      {run.steps.map((step, index) => (
        <Step key={step.position} run={run} step={step} last={!thinking && index === run.steps.length - 1} />
      ))}
      {thinking ? (
        <TimelineItem key="thinking" dot="working" last>
          <p className="text-sm text-fg-muted">
            {run.steps.length ? "Thinking about the next step" : "Reading your question"}
          </p>
        </TimelineItem>
      ) : null}
    </ol>
  );
}
