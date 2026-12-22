import { ChevronRight } from "lucide-react";

import { TimelineItem, type DotKind } from "@/components/ui/timeline-item";
import { countOf, durationLabel } from "@/lib/agent";
import type { WritingStep } from "@/lib/api/client";

const DOTS: Record<WritingStep["status"], DotKind> = { working: "working", done: "done", failed: "off" };

/** The sentences that were written again, before and after, and why. */
function Changes({ changes }: { changes: WritingStep["changes"] }) {
  if (!changes.length) return null;
  return (
    <details className="group">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" aria-hidden="true" />
        Show {countOf(changes.length, "change")}
      </summary>
      <ul className="mt-2 space-y-4 border-l border-line pl-3">
        {changes.map(({ was, now, why }) => (
          <li key={was} className="space-y-1">
            <p>
              <del>
                <span className="sr-only">Before: </span>
                {was}
              </del>
            </p>
            <p className="text-fg">
              {now ? (
                <>
                  <span className="sr-only">Now: </span>
                  {now}
                </>
              ) : why.length ? (
                "Left out, because there was nothing true to say."
              ) : (
                "Left out to make it fit."
              )}
            </p>
            {why.map((reason) => (
              <p key={reason} className="text-xs">
                {reason}
              </p>
            ))}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** How a text gets written, one dot for each step. */
export function WritingSteps({ steps }: { steps: WritingStep[] }) {
  return (
    <ol aria-label="Steps" aria-live="polite" aria-relevant="additions text">
      {steps.map((step, index) => (
        // Steps are only ever added at the end.
        <TimelineItem key={index} dot={DOTS[step.status]} last={index === steps.length - 1}>
          <div className="space-y-1 text-sm leading-relaxed text-fg-muted">
            <div className="flex items-baseline justify-between gap-4">
              <h3 className="font-medium leading-snug text-fg">{step.title}</h3>
              {step.status === "working" ? null : (
                <span className="shrink-0 font-mono text-xs">{durationLabel(step.milliseconds)}</span>
              )}
            </div>
            {step.found ? <p>{step.found}</p> : null}
            {step.made_by ? <p className="font-mono text-xs">{step.made_by}</p> : null}
            <Changes changes={step.changes} />
          </div>
        </TimelineItem>
      ))}
    </ol>
  );
}
