import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { PulseDot } from "@/components/ui/pulse-dot";
import { timeLabel } from "@/lib/agent";
import type { WrittenText } from "@/lib/api/client";

import { MarkedText } from "./marked-text";
import { WritingSteps } from "./writing-steps";

/** A text at work, step by step. The one from before stays in sight. */
export function BeingWritten({ text, title }: { text: WrittenText; title: ReactNode }) {
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        {title}
        <p role="status" className="flex items-start gap-2 text-sm text-fg-muted">
          <PulseDot className="relative mt-1.5 size-2" />
          Being written. You can leave this page, and it will be here when you&apos;re back.
        </p>
      </header>
      <WritingSteps steps={text.steps} />
      {text.body ? (
        <div className="opacity-50">
          <MarkedText text={text} />
        </div>
      ) : null}
    </div>
  );
}

/** Why the last try brought nothing, and a way to try again. */
export function WritingProblem({
  text: { problem, retry_at: retryAt },
  pending,
  onRetry,
  brokeOff = "The last draft broke off halfway.",
}: {
  text: Pick<WrittenText, "problem" | "retry_at">;
  pending: boolean;
  onRetry: () => void;
  brokeOff?: string;
}) {
  if (!problem) return null;
  const free = retryAt ? new Date(retryAt) : null;
  const said = {
    models_busy: `The free models are all busy. ${free && free > new Date() ? `The first one is free again at ${timeLabel(free)}.` : "Try again in a few minutes."}`,
    models_missing: "There's no model on this server that could write one.",
    broke_off: brokeOff,
  }[problem];
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
      <p>{said}</p>
      {problem === "models_missing" ? null : (
        <Button size="sm" variant="secondary" disabled={pending} onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
