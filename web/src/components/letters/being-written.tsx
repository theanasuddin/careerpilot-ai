import type { ReactNode } from "react";

import { useWork } from "@/components/models/use-work";
import { Button } from "@/components/ui/button";
import { PulseDot } from "@/components/ui/pulse-dot";
import { timeLabel } from "@/lib/agent";
import type { WrittenText } from "@/lib/api/client";

import { MarkedText } from "./marked-text";
import { WritingSteps } from "./writing-steps";

/** A text at work, step by step. The one from before stays in sight. */
export function BeingWritten({
  text,
  title,
  recorded,
}: {
  text: WrittenText;
  title: ReactNode;
  /** It's played back, which the demo does. */
  recorded?: boolean;
}) {
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        {title}
        <p role="status" className="flex items-start gap-2 text-sm text-fg-muted">
          <PulseDot className="relative mt-1.5 size-2" />
          {recorded
            ? "A recording of a real model at work. It took a few seconds, and here it's slower, so you can follow."
            : "Being written. You can leave this page, and it will be here when you're back."}
        </p>
      </header>
      <WritingSteps steps={text.steps} />
      {text.body ? (
        <div className="opacity-60">
          <MarkedText text={text} />
        </div>
      ) : null}
    </div>
  );
}

/** A word about how a text came about, with a button that has it written again. */
function Notice({
  button,
  disabled,
  onPress,
  also,
  children,
}: {
  /** Left out when nothing can be done about it. */
  button?: string;
  disabled?: boolean;
  onPress: () => void;
  /** Another button in front of it. */
  also?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
      <p className="min-w-0 flex-1 basis-60">{children}</p>
      {button ? (
        <div className="flex flex-wrap gap-2">
          {also}
          <Button size="sm" variant="secondary" disabled={disabled} onClick={onPress}>
            {button}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

/** For a draft from a model that only stood in, or from before they picked one. */
export function BetterWriter({ onNew }: { onNew: () => void }) {
  const picked = useWork("writing")?.work.picked;
  return (
    <Notice button="Write a new draft" onPress={onNew}>
      {picked
        ? `${picked.title} didn't write this draft. It has time now, and a new one may read better.`
        : "The model that writes best was busy when you asked for this letter. It has time now, and a new draft may read better."}
    </Notice>
  );
}

/** For a letter in the demo that has a recording. */
export function Recording({
  pending,
  onWatch,
  onPickTone,
}: {
  pending: boolean;
  onWatch: () => void;
  /** Left out when there's just one. */
  onPickTone?: () => void;
}) {
  return (
    <Notice
      button="Watch it being written"
      disabled={pending}
      onPress={onWatch}
      also={
        onPickTone ? (
          <Button size="sm" variant="ghost" disabled={pending} onClick={onPickTone}>
            Pick a tone
          </Button>
        ) : null
      }
    >
      See how Landswell writes a letter for this job: what it chooses, the draft, and what the checks say. It&apos;s a
      recording of a real model.
    </Notice>
  );
}

/** Why the last try brought nothing, and a way to try again. */
export function WritingProblem({
  text: { problem, retry_at: retryAt },
  isHalf,
  pending,
  onRetry,
  brokeOff = "The last draft broke off halfway.",
}: {
  text: Pick<WrittenText, "problem" | "retry_at">;
  /** They wanted two, and one is there. */
  isHalf?: boolean;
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
    <Notice
      button={problem === "models_missing" ? undefined : isHalf ? "Write the other one" : "Try again"}
      disabled={pending}
      onPress={onRetry}
    >
      {isHalf ? "This is one draft instead of two. " : null}
      {said}
    </Notice>
  );
}
